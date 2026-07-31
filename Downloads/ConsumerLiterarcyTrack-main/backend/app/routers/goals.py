from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.ai_recommendation import AIRecommendation
from app.models.goal import Goal
from app.models.saving import Saving
from app.models.user import User
from app.schemas.goal import (
    GoalCreate,
    GoalForecastResponse,
    GoalResponse,
    GoalUpdate,
)
from app.services.ai_engine import ai_engine
from app.services.audit_service import audit_service
from app.services.rule_engine import rule_engine

router = APIRouter(prefix="/goals", tags=["Goals"])


@router.post("", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
async def create_goal(
    payload: GoalCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    goal = Goal(
        user_id=current_user.id,
        title=payload.title,
        target_amount=payload.target_amount,
        current_amount=Decimal("0.00"),
        target_date=payload.target_date,
        category=payload.category,
        status="active",
    )
    db.add(goal)
    await db.flush()

    await audit_service.log_audit(
        db,
        action="goal_create",
        entity_type="goal",
        user_id=current_user.id,
        entity_id=goal.id,
        metadata={"title": goal.title, "target_amount": float(goal.target_amount)},
    )

    await db.commit()
    return GoalResponse.model_validate(goal)


@router.get("", response_model=list[GoalResponse])
async def list_goals(
    status_filter: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Goal).where(Goal.user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(Goal.status == status_filter)

    stmt = stmt.order_by(Goal.created_at.desc())
    res = await db.execute(stmt)
    goals = res.scalars().all()
    return [GoalResponse.model_validate(g) for g in goals]


@router.get("/{id}", response_model=GoalResponse)
async def get_goal(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Goal).where(Goal.id == id, Goal.user_id == current_user.id)
    res = await db.execute(stmt)
    goal = res.scalar_one_or_none()

    if not goal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Goal not found",
        )
    return GoalResponse.model_validate(goal)


@router.patch("/{id}", response_model=GoalResponse)
async def update_goal(
    id: int,
    payload: GoalUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Goal).where(Goal.id == id, Goal.user_id == current_user.id)
    res = await db.execute(stmt)
    goal = res.scalar_one_or_none()

    if not goal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Goal not found",
        )

    update_data = payload.model_dump(exclude_unset=True)
    for field, val in update_data.items():
        setattr(goal, field, val)

    audit_meta = payload.model_dump(exclude_unset=True, mode="json")
    await audit_service.log_audit(
        db,
        action="goal_update",
        entity_type="goal",
        user_id=current_user.id,
        entity_id=goal.id,
        metadata=audit_meta,
    )

    await db.commit()
    return GoalResponse.model_validate(goal)


@router.delete("/{id}", status_code=status.HTTP_200_OK)
async def delete_goal(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Goal).where(Goal.id == id, Goal.user_id == current_user.id)
    res = await db.execute(stmt)
    goal = res.scalar_one_or_none()

    if not goal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Goal not found",
        )

    await db.delete(goal)
    await audit_service.log_audit(
        db,
        action="goal_delete",
        entity_type="goal",
        user_id=current_user.id,
        entity_id=id,
    )
    await db.commit()
    return {"message": f"Goal {id} deleted successfully"}


@router.get("/{id}/forecast", response_model=GoalForecastResponse)
async def forecast_goal(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Goal).where(Goal.id == id, Goal.user_id == current_user.id)
    res = await db.execute(stmt)
    goal = res.scalar_one_or_none()

    if not goal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Goal not found",
        )

    # Compute savings velocity over past 30 days
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    savings_stmt = select(func.sum(Saving.amount)).where(
        Saving.user_id == current_user.id,
        Saving.created_at >= thirty_days_ago,
    )
    savings_res = await db.execute(savings_stmt)
    total_recent_savings = savings_res.scalar() or Decimal("0.00")

    daily_savings_rate = total_recent_savings / Decimal("30.00")
    if daily_savings_rate == Decimal("0.00"):
        daily_savings_rate = Decimal("1.50")  # Default minimal pace estimate for display

    proj_date, days_rem, remaining = rule_engine.forecast_goal(
        goal.target_amount, goal.current_amount, daily_savings_rate
    )

    # AI Engine narrative generation
    try:
        ai_narrative = await ai_engine.generate_goal_forecast_narrative(
            goal_title=goal.title,
            target_amount=float(goal.target_amount),
            current_amount=float(goal.current_amount),
            daily_savings_rate=float(daily_savings_rate),
            projected_date=proj_date,
            days_remaining=days_rem,
        )
    except Exception as e:
        ai_narrative = f"Goal forecasting is currently unavailable: {str(e)}"

    # Save to AI_Recommendations
    rec = AIRecommendation(
        user_id=current_user.id,
        type="dream_engine",
        input_context={
            "goal_id": goal.id,
            "title": goal.title,
            "target_amount": float(goal.target_amount),
            "current_amount": float(goal.current_amount),
            "daily_savings_rate": float(daily_savings_rate),
        },
        ai_response=ai_narrative,
    )
    db.add(rec)
    await db.commit()

    return GoalForecastResponse(
        goal_id=goal.id,
        title=goal.title,
        target_amount=goal.target_amount,
        current_amount=goal.current_amount,
        remaining_amount=remaining,
        daily_savings_rate=daily_savings_rate.quantize(Decimal("0.01")),
        projected_completion_date=proj_date,
        days_remaining=days_rem,
        ai_narrative=ai_narrative,
    )
