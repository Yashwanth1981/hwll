from datetime import datetime, timedelta
from decimal import Decimal
from fastapi import APIRouter, Depends, status
from sqlalchemy import extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.budget import Budget
from app.models.financial_health import FinancialHealth
from app.models.saving import Saving
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.wellness import WellnessScoreResponse
from app.services.ai_engine import ai_engine
from app.services.rule_engine import rule_engine

router = APIRouter(prefix="/wellness", tags=["Financial Wellness"])


@router.get("/score", response_model=WellnessScoreResponse, status_code=status.HTTP_200_OK)
async def get_wellness_score(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.utcnow()
    thirty_days_ago = now - timedelta(days=30)
    cur_year = now.year
    cur_month_int = now.month
    cur_month_str = now.strftime("%Y-%m")

    # 1. Monthly total spend (debits past 30 days)
    tx_stmt = select(func.sum(Transaction.amount)).where(
        Transaction.user_id == current_user.id,
        Transaction.type == "debit",
        Transaction.date >= thirty_days_ago,
    )
    tx_res = await db.execute(tx_stmt)
    monthly_spend = tx_res.scalar() or Decimal("0.00")

    # 2. Monthly total savings (past 30 days)
    sav_stmt = select(func.sum(Saving.amount)).where(
        Saving.user_id == current_user.id,
        Saving.created_at >= thirty_days_ago,
    )
    sav_res = await db.execute(sav_stmt)
    monthly_savings = sav_res.scalar() or Decimal("0.00")

    # 3. Monthly budget limits and overrun categories
    budget_stmt = select(Budget).where(
        Budget.user_id == current_user.id,
        Budget.month == cur_month_str,
    )
    budget_res = await db.execute(budget_stmt)
    budgets = budget_res.scalars().all()
    total_budget_limit = sum([b.monthly_limit for b in budgets], Decimal("0.00"))

    # Category spending breakdown
    cat_tx_stmt = (
        select(Transaction.category, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == current_user.id,
            Transaction.type == "debit",
            extract("year", Transaction.date) == cur_year,
            extract("month", Transaction.date) == cur_month_int,
        )
        .group_by(Transaction.category)
    )
    cat_tx_res = await db.execute(cat_tx_stmt)
    cat_spend_map = {cat: (tot or Decimal("0.00")) for cat, tot in cat_tx_res.all()}

    overrun_count = 0
    for b in budgets:
        if cat_spend_map.get(b.category, Decimal("0.00")) > b.monthly_limit:
            overrun_count += 1

    # Rule Engine: Compute Stress Score
    score, level, factors = rule_engine.calculate_stress_score(
        monthly_income_or_budget=total_budget_limit,
        monthly_spend=monthly_spend,
        monthly_savings=monthly_savings,
        over_budget_categories_count=overrun_count,
        total_categories_count=len(budgets),
    )

    # Save to Financial_Health table
    health_record = FinancialHealth(
        user_id=current_user.id,
        stress_score=score,
        computed_at=now,
        contributing_factors=factors,
    )
    db.add(health_record)
    await db.flush()

    # AI Engine: Generate plain-language explanation
    try:
        ai_summary = await ai_engine.generate_wellness_summary(
            stress_score=score,
            level=level,
            contributing_factors=factors,
        )
    except Exception as e:
        ai_summary = f"Financial stress level is '{level}' (Score: {score}/100). AI explanation unavailable: {str(e)}"

    await db.commit()

    return WellnessScoreResponse(
        stress_score=score,
        level=level,
        computed_at=now,
        contributing_factors=factors,
        ai_summary=ai_summary,
    )
