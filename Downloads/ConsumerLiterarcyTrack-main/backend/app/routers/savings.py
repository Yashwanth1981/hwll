from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.goal import Goal
from app.models.saving import Saving
from app.models.user import User
from app.schemas.saving import (
    SavingListResponse,
    SavingManualCreate,
    SavingResponse,
)
from app.services.audit_service import audit_service

router = APIRouter(prefix="/savings", tags=["Savings"])


@router.get("", response_model=SavingListResponse)
async def list_savings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Saving).where(Saving.user_id == current_user.id).order_by(Saving.created_at.desc())
    res = await db.execute(stmt)
    savings = res.scalars().all()

    total_stmt = select(func.sum(Saving.amount)).where(Saving.user_id == current_user.id)
    total_res = await db.execute(total_stmt)
    total_amount = total_res.scalar() or Decimal("0.00")

    return SavingListResponse(
        items=[SavingResponse.model_validate(s) for s in savings],
        total_amount=total_amount,
        count=len(savings),
    )


@router.post("/manual", response_model=SavingResponse, status_code=status.HTTP_201_CREATED)
async def add_manual_savings(
    payload: SavingManualCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if payload.amount <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Savings amount must be greater than zero",
        )

    # Check goal if provided
    goal = None
    if payload.goal_id:
        goal_stmt = select(Goal).where(Goal.id == payload.goal_id, Goal.user_id == current_user.id)
        goal_res = await db.execute(goal_stmt)
        goal = goal_res.scalar_one_or_none()
        if not goal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target goal not found",
            )
        goal.current_amount += payload.amount

    saving = Saving(
        user_id=current_user.id,
        goal_id=payload.goal_id,
        amount=payload.amount,
        source="manual",
    )
    db.add(saving)
    await db.flush()

    await audit_service.log_audit(
        db,
        action="manual_savings_add",
        entity_type="saving",
        user_id=current_user.id,
        entity_id=saving.id,
        metadata={"amount": float(payload.amount), "goal_id": payload.goal_id},
    )

    await db.commit()
    return SavingResponse.model_validate(saving)
