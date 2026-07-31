from datetime import datetime
from decimal import Decimal
from fastapi import APIRouter, Depends, status
from sqlalchemy import extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.ai_recommendation import AIRecommendation
from app.models.budget import Budget
from app.models.goal import Goal
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.negotiator import (
    NegotiatorEvaluateRequest,
    NegotiatorEvaluateResponse,
)
from app.services.ai_engine import ai_engine
from app.services.rule_engine import rule_engine

router = APIRouter(prefix="/negotiator", tags=["AI Negotiator"])


@router.post("/evaluate", response_model=NegotiatorEvaluateResponse, status_code=status.HTTP_200_OK)
async def evaluate_purchase(
    payload: NegotiatorEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cur_year = datetime.utcnow().year
    cur_month_int = datetime.utcnow().month
    cur_month_str = datetime.utcnow().strftime("%Y-%m")

    # Rule Engine calculation: Budget impact for category
    budget_stmt = select(Budget).where(
        Budget.user_id == current_user.id,
        Budget.category == payload.category,
        Budget.month == cur_month_str,
    )
    budget_res = await db.execute(budget_stmt)
    budget = budget_res.scalar_one_or_none()

    # Get actual category spending so far this month
    tx_stmt = select(func.sum(Transaction.amount)).where(
        Transaction.user_id == current_user.id,
        Transaction.type == "debit",
        Transaction.category == payload.category,
        extract("year", Transaction.date) == cur_year,
        extract("month", Transaction.date) == cur_month_int,
    )
    tx_res = await db.execute(tx_stmt)
    current_category_spend = tx_res.scalar() or Decimal("0.00")

    if budget:
        new_spend = current_category_spend + payload.amount
        status_info = rule_engine.compute_budget_status(budget.monthly_limit, new_spend)
        if status_info["is_over_budget"]:
            budget_impact_text = f"Exceeds monthly {payload.category} limit (${budget.monthly_limit}) by ${(new_spend - budget.monthly_limit):.2f}"
            suggested_action = "SKIP"
        elif status_info["percentage_used"] > 85.0:
            budget_impact_text = f"Consumes {status_info['percentage_used']:.1f}% of monthly {payload.category} budget (${budget.monthly_limit})"
            suggested_action = "WAIT"
        else:
            budget_impact_text = f"Within monthly {payload.category} budget limit (${budget.monthly_limit})"
            suggested_action = "BUY"
    else:
        budget_impact_text = f"No budget set for {payload.category}. Spent so far this month: ${current_category_spend}"
        suggested_action = "WAIT" if payload.amount > Decimal("50.00") else "BUY"

    # Rule Engine calculation: Goal impact
    goal_stmt = select(Goal).where(Goal.user_id == current_user.id, Goal.status == "active")
    goal_res = await db.execute(goal_stmt)
    goals = goal_res.scalars().all()

    if goals:
        closest_goal = min(goals, key=lambda g: (g.target_amount - g.current_amount))
        rem = closest_goal.target_amount - closest_goal.current_amount
        goal_impact_text = f"This ${payload.amount} represents {(float(payload.amount / rem) * 100.0 if rem > 0 else 100.0):.1f}% of remaining goal '{closest_goal.title}'"
    else:
        goal_impact_text = "No active goals affected"

    # AI Engine reasoning
    try:
        ai_explanation = await ai_engine.evaluate_purchase(
            purchase_amount=float(payload.amount),
            category=payload.category,
            description=payload.description,
            budget_status_summary=budget_impact_text,
            goals_summary=goal_impact_text,
        )
    except Exception as e:
        ai_explanation = f"Evaluated based on rules ({suggested_action}): {budget_impact_text}. AI call error: {str(e)}"

    # Save to AI_Recommendations
    rec = AIRecommendation(
        user_id=current_user.id,
        type="negotiator",
        input_context={
            "amount": float(payload.amount),
            "category": payload.category,
            "description": payload.description,
            "budget_impact": budget_impact_text,
            "goal_impact": goal_impact_text,
        },
        ai_response=ai_explanation,
    )
    db.add(rec)
    await db.commit()

    return NegotiatorEvaluateResponse(
        recommendation_id=rec.id,
        purchase_amount=payload.amount,
        category=payload.category,
        budget_impact=budget_impact_text,
        goal_impact=goal_impact_text,
        recommendation=suggested_action,
        ai_explanation=ai_explanation,
    )
