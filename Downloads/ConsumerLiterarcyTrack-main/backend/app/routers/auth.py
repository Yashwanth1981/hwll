from datetime import datetime, timedelta
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.models.user_session import UserSession
from app.schemas.auth import (
    GoogleLoginRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.audit_service import audit_service

router = APIRouter(prefix="/auth", tags=["Auth"])


async def create_user_session_and_token(
    db: AsyncSession,
    user: User,
    request: Request,
) -> TokenResponse:
    ip_address = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent", "unknown")

    expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    token_str, jti, expires_at = create_access_token(
        data={"sub": str(user.id), "email": user.email},
        expires_delta=expires_delta,
    )

    session_record = UserSession(
        user_id=user.id,
        jwt_token_id=jti,
        device_info=user_agent[:255] if user_agent else None,
        ip_address=ip_address,
        expires_at=expires_at.replace(tzinfo=None),
    )
    db.add(session_record)
    await db.commit()

    return TokenResponse(
        access_token=token_str,
        token_type="bearer",
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: UserRegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    # Check existing
    existing = await db.execute(select(User).where(User.email == payload.email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists",
        )

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        university=payload.university,
    )
    db.add(user)
    await db.flush()

    ip_address = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent", "unknown")

    await audit_service.log_security_event(
        db, user.id, "register", ip_address=ip_address, user_agent=user_agent
    )
    await audit_service.log_audit(
        db, "user_registered", "user", user_id=user.id, entity_id=user.id
    )

    return await create_user_session_and_token(db, user, request)


@router.post("/login", response_model=TokenResponse)
async def login_user(
    payload: UserLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    ip_address = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent", "unknown")

    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()

    if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
        if user:
            await audit_service.log_security_event(
                db, user.id, "login_failed", ip_address=ip_address, user_agent=user_agent
            )
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    await audit_service.log_security_event(
        db, user.id, "login", ip_address=ip_address, user_agent=user_agent
    )
    await audit_service.log_audit(
        db, "user_login", "user", user_id=user.id, entity_id=user.id
    )

    return await create_user_session_and_token(db, user, request)


@router.post("/google", response_model=TokenResponse)
async def google_auth(
    payload: GoogleLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    ip_address = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent", "unknown")

    # Verify Google ID token
    google_email = None
    google_sub = None
    google_name = None

    try:
        from google.oauth2 import id_token
        from google.auth.transport import requests as google_requests

        id_info = id_token.verify_oauth2_token(
            payload.id_token,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID if settings.GOOGLE_CLIENT_ID else None,
        )
        google_email = id_info.get("email")
        google_sub = id_info.get("sub")
        google_name = id_info.get("name", google_email.split("@")[0])
    except Exception as e:
        # Fallback to direct tokeninfo HTTP query if library verification failed or in dev mode
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.get(f"https://oauth2.googleapis.com/tokeninfo?id_token={payload.id_token}")
                if res.status_code == 200:
                    token_info = res.json()
                    google_email = token_info.get("email")
                    google_sub = token_info.get("sub")
                    google_name = token_info.get("name", google_email.split("@")[0] if google_email else "User")
                else:
                    raise ValueError(f"Google tokeninfo API rejected token: {res.text}")
        except Exception as fallback_err:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Google OAuth token verification failed: {str(e)} / {str(fallback_err)}",
            )

    if not google_email or not google_sub:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google token payload did not contain email or sub",
        )

    # Find existing user by oauth_id or email
    user_stmt = select(User).where(
        (User.oauth_provider == "google") & (User.oauth_id == google_sub)
    )
    result = await db.execute(user_stmt)
    user = result.scalar_one_or_none()

    if not user:
        # Check by email
        email_stmt = select(User).where(User.email == google_email)
        email_result = await db.execute(email_stmt)
        user = email_result.scalar_one_or_none()

        if user:
            # Link google account to existing email user
            user.oauth_provider = "google"
            user.oauth_id = google_sub
            if payload.university and not user.university:
                user.university = payload.university
            await audit_service.log_security_event(
                db, user.id, "oauth_link", ip_address=ip_address, user_agent=user_agent
            )
        else:
            # Create new user
            user = User(
                email=google_email,
                password_hash=None,
                full_name=google_name or "Google Student",
                university=payload.university,
                oauth_provider="google",
                oauth_id=google_sub,
            )
            db.add(user)
            await db.flush()
            await audit_service.log_security_event(
                db, user.id, "oauth_register", ip_address=ip_address, user_agent=user_agent
            )

    await audit_service.log_audit(
        db, "google_login", "user", user_id=user.id, entity_id=user.id
    )

    return await create_user_session_and_token(db, user, request)


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout_user(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    auth_header = request.headers.get("authorization", "")
    token = auth_header.replace("Bearer ", "").strip()

    payload = verify_password
    from app.core.security import verify_access_token
    decoded = verify_access_token(token)

    if decoded and "jti" in decoded:
        jti = decoded["jti"]
        stmt = select(UserSession).where(UserSession.jwt_token_id == jti)
        res = await db.execute(stmt)
        sess = res.scalar_one_or_none()
        if sess:
            sess.revoked_at = datetime.utcnow()
            await db.commit()

    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user
