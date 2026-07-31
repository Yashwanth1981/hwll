from datetime import datetime
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.budget import Budget
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.budget import (
    BudgetCategoryStatus,
    BudgetCreate,
    BudgetResponse,
    BudgetStatusResponse,
    BudgetUpdate,
)
from app.services.audit_service import audit_service
from app.services.rule_engine import rule_engine

router = APIRouter(prefix="/budgets", tags=["Budgets"])


@router.post("", response_model=BudgetResponse, status_code=status.HTTP_201_CREATED)
async def create_budget(
    payload: BudgetCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Check existing budget for same category and month
    existing = await db.execute(
        select(Budget).where(
            Budget.user_id == current_user.id,
            Budget.category == payload.category,
            Budget.month == payload.month,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Budget for category '{payload.category}' in month '{payload.month}' already exists",
        )

    budget = Budget(
        user_id=current_user.id,
        category=payload.category,
        monthly_limit=payload.monthly_limit,
        month=payload.month,
    )
    db.add(budget)
    await db.flush()

    await audit_service.log_audit(
        db,
        action="budget_create",
        entity_type="budget",
        user_id=current_user.id,
        entity_id=budget.id,
        metadata={"category": budget.category, "monthly_limit": float(budget.monthly_limit)},
    )

    await db.commit()
    return BudgetResponse.model_validate(budget)


@router.get("", response_model=list[BudgetResponse])
async def list_budgets(
    month: Optional[str] = Query(None, description="YYYY-MM"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Budget).where(Budget.user_id == current_user.id)
    if month:
        stmt = stmt.where(Budget.month == month)

    res = await db.execute(stmt.order_by(Budget.category.asc()))
    budgets = res.scalars().all()
    return [BudgetResponse.model_validate(b) for b in budgets]


@router.get("/status", response_model=BudgetStatusResponse)
async def get_budget_status(
    month: Optional[str] = Query(None, description="YYYY-MM"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    target_month = month or datetime.utcnow().strftime("%Y-%m")
    try:
        year_int, month_int = map(int, target_month.split("-"))
    except ValueError:
        target_month = datetime.utcnow().strftime("%Y-%m")
        year_int, month_int = datetime.utcnow().year, datetime.utcnow().month

    # Get defined budgets for that month
    budget_stmt = select(Budget).where(
        Budget.user_id == current_user.id,
        Budget.month == target_month,
    )
    budget_res = await db.execute(budget_stmt)
    defined_budgets = budget_res.scalars().all()

    # Get transactions for that month (debits) grouped by category
    tx_stmt = (
        select(Transaction.category, func.sum(Transaction.amount))
        .where(
            Transaction.user_id == current_user.id,
            Transaction.type == "debit",
            extract("year", Transaction.date) == year_int,
            extract("month", Transaction.date) == month_int,
        )
        .group_by(Transaction.category)
    )
    tx_res = await db.execute(tx_stmt)
    spend_map = {cat: (total or Decimal("0.00")) for cat, total in tx_res.all()}

    category_statuses = []
    total_budget = Decimal("0.00")
    total_spent = Decimal("0.00")

    # Combine budgets with actual spending
    seen_categories = set()

    for b in defined_budgets:
        seen_categories.add(b.category)
        spent = spend_map.get(b.category, Decimal("0.00"))
        status_info = rule_engine.compute_budget_status(b.monthly_limit, spent)

        total_budget += b.monthly_limit
        total_spent += spent

        category_statuses.append(
            BudgetCategoryStatus(
                category=b.category,
                monthly_limit=b.monthly_limit,
                current_spend=spent,
                remaining=status_info["remaining"],
                percentage_used=status_info["percentage_used"],
                is_over_budget=status_info["is_over_budget"],
            )
        )

    # Also include any categories spent in that weren't explicitly budgeted
    for cat, spent in spend_map.items():
        if cat not in seen_categories:
            status_info = rule_engine.compute_budget_status(Decimal("0.00"), spent)
            total_spent += spent

            category_statuses.append(
                BudgetCategoryStatus(
                    category=cat,
                    monthly_limit=Decimal("0.00"),
                    current_spend=spent,
                    remaining=status_info["remaining"],
                    percentage_used=100.0,
                    is_over_budget=True,
                )
            )

    return BudgetStatusResponse(
        month=target_month,
        total_budget=total_budget,
        total_spent=total_spent,
        categories=category_statuses,
    )


@router.patch("/{id}", response_model=BudgetResponse)
async def update_budget(
    id: int,
    payload: BudgetUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Budget).where(Budget.id == id, Budget.user_id == current_user.id)
    res = await db.execute(stmt)
    budget = res.scalar_one_or_none()

    if not budget:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Budget not found",
        )

    if payload.monthly_limit is not None:
        budget.monthly_limit = payload.monthly_limit

    await audit_service.log_audit(
        db,
        action="budget_update",
        entity_type="budget",
        user_id=current_user.id,
        entity_id=budget.id,
        metadata={"monthly_limit": float(budget.monthly_limit)},
    )

    await db.commit()
    return BudgetResponse.model_validate(budget)


@router.delete("/{id}", status_code=status.HTTP_200_OK)
async def delete_budget(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Budget).where(Budget.id == id, Budget.user_id == current_user.id)
    res = await db.execute(stmt)
    budget = res.scalar_one_or_none()

    if not budget:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Budget not found",
        )

    await db.delete(budget)
    await audit_service.log_audit(
        db,
        action="budget_delete",
        entity_type="budget",
        user_id=current_user.id,
        entity_id=id,
    )
    await db.commit()
    return {"message": f"Budget {id} deleted successfully"}
