from datetime import datetime, timedelta
from decimal import Decimal
from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.financial_health import FinancialHealth
from app.models.saving import Saving
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.educator import (
    CategorySpendingAggregate,
    EducatorOverviewResponse,
    EducatorTrendsResponse,
    TrendDataPoint,
)

router = APIRouter(prefix="/educator", tags=["Educator Dashboard"])


@router.get("/overview", response_model=EducatorOverviewResponse, status_code=status.HTTP_200_OK)
async def get_educator_overview(
    db: AsyncSession = Depends(get_db),
):
    # Total student count
    count_stmt = select(func.count(User.id))
    user_count_res = await db.execute(count_stmt)
    total_students = user_count_res.scalar() or 0

    # Total aggregate savings across ALL students
    sav_stmt = select(func.sum(Saving.amount))
    sav_res = await db.execute(sav_stmt)
    total_savings = sav_res.scalar() or Decimal("0.00")

    # Total aggregate spending across ALL students
    spend_stmt = select(func.sum(Transaction.amount)).where(Transaction.type == "debit")
    spend_res = await db.execute(spend_stmt)
    total_spending = spend_res.scalar() or Decimal("0.00")

    # Average savings rate (% of total spend saved)
    avg_savings_rate = (float(total_savings / total_spending) * 100.0) if total_spending > 0 else 0.0

    # Average stress score across all students (latest financial health record per student or average of recent)
    stress_stmt = select(func.avg(FinancialHealth.stress_score))
    stress_res = await db.execute(stress_stmt)
    avg_stress_score = float(stress_res.scalar() or 45.0)

    # Category spending breakdown aggregate across ALL students
    cat_stmt = (
        select(Transaction.category, func.sum(Transaction.amount))
        .where(Transaction.type == "debit")
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount).desc())
    )
    cat_res = await db.execute(cat_stmt)
    cat_rows = cat_res.all()

    category_breakdown = []
    for cat, cat_tot in cat_rows:
        cat_amount = cat_tot or Decimal("0.00")
        pct = (float(cat_amount / total_spending) * 100.0) if total_spending > 0 else 0.0
        category_breakdown.append(
            CategorySpendingAggregate(
                category=cat,
                total_spent=cat_amount,
                percentage_of_total=round(pct, 2),
            )
        )

    return EducatorOverviewResponse(
        total_students_count=total_students,
        avg_savings_rate_percentage=round(avg_savings_rate, 2),
        avg_stress_score=round(avg_stress_score, 1),
        total_aggregate_savings=total_savings,
        category_spending_breakdown=category_breakdown,
    )


@router.get("/trends", response_model=EducatorTrendsResponse, status_code=status.HTTP_200_OK)
async def get_educator_trends(
    db: AsyncSession = Depends(get_db),
):
    # Generates 6 monthly aggregate trend data points for dashboard visualization
    trends = []
    now = datetime.utcnow()

    for i in range(5, -1, -1):
        # Calculate month date range
        month_start = (now.replace(day=1) - timedelta(days=i * 30)).replace(day=1)
        if month_start.month == 12:
            month_end = month_start.replace(year=month_start.year + 1, month=1)
        else:
            month_end = month_start.replace(month=month_start.month + 1)

        date_label = month_start.strftime("%Y-%m")

        # Aggregate savings for this month
        sav_stmt = select(func.sum(Saving.amount)).where(
            Saving.created_at >= month_start, Saving.created_at < month_end
        )
        sav_res = await db.execute(sav_stmt)
        m_savings = sav_res.scalar() or Decimal("0.00")

        # Aggregate spending for this month
        spend_stmt = select(func.sum(Transaction.amount)).where(
            Transaction.type == "debit",
            Transaction.date >= month_start,
            Transaction.date < month_end,
        )
        spend_res = await db.execute(spend_stmt)
        m_spending = spend_res.scalar() or Decimal("0.00")

        # Aggregate stress score for this month
        stress_stmt = select(func.avg(FinancialHealth.stress_score)).where(
            FinancialHealth.computed_at >= month_start,
            FinancialHealth.computed_at < month_end,
        )
        stress_res = await db.execute(stress_stmt)
        m_stress = float(stress_res.scalar() or 45.0)

        trends.append(
            TrendDataPoint(
                date=date_label,
                avg_stress_score=round(m_stress, 1),
                total_savings_volume=m_savings,
                total_spending_volume=m_spending,
            )
        )

    return EducatorTrendsResponse(trends=trends)
