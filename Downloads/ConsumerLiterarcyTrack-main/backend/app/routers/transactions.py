from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.saving import Saving
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.transaction import (
    CSVImportResult,
    TransactionListResponse,
    TransactionResponse,
)
from app.services.audit_service import audit_service
from app.services.csv_parser import parse_transactions_csv
from app.services.rule_engine import rule_engine

router = APIRouter(prefix="/transactions", tags=["Transactions"])


@router.post("/upload", response_model=CSVImportResult, status_code=status.HTTP_201_CREATED)
async def upload_transactions_csv(
    file: UploadFile = File(...),
    source_label: str = Query("csv_upload", description="csv_upload or demo_data"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not file.filename.endswith(".csv") and file.content_type != "text/csv":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be a CSV format document",
        )

    content = await file.read()
    parsed_transactions, errors = parse_transactions_csv(content, default_source=source_label)

    if not parsed_transactions:
        return CSVImportResult(
            imported_count=0,
            failed_count=len(errors),
            round_ups_generated=0,
            total_round_up_amount=0,
            errors=errors,
        )

    round_ups_count = 0
    total_round_up = Decimal("0.00")

    for tx_data in parsed_transactions:
        tx = Transaction(
            user_id=current_user.id,
            date=tx_data["date"],
            amount=tx_data["amount"],
            category=tx_data["category"],
            merchant=tx_data["merchant"],
            type=tx_data["type"],
            description=tx_data["description"],
            source=tx_data["source"],
        )
        db.add(tx)
        await db.flush()

        # Rule Engine: calculate round-up for debit transactions
        if tx.type == "debit":
            round_up_amt = rule_engine.calculate_round_up(tx.amount)
            if round_up_amt > Decimal("0.00"):
                saving = Saving(
                    user_id=current_user.id,
                    goal_id=None,
                    amount=round_up_amt,
                    source="round_up",
                    triggered_by_transaction_id=tx.id,
                )
                db.add(saving)
                round_ups_count += 1
                total_round_up += round_up_amt

    await audit_service.log_audit(
        db,
        action="transactions_upload",
        entity_type="transaction",
        user_id=current_user.id,
        metadata={
            "imported_count": len(parsed_transactions),
            "round_ups_count": round_ups_count,
            "total_round_up": float(total_round_up),
            "source": source_label,
        },
    )

    await db.commit()

    return CSVImportResult(
        imported_count=len(parsed_transactions),
        failed_count=len(errors),
        round_ups_generated=round_ups_count,
        total_round_up_amount=total_round_up,
        errors=errors,
    )


@router.get("", response_model=TransactionListResponse)
async def list_transactions(
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Transaction).where(Transaction.user_id == current_user.id)

    if category:
        stmt = stmt.where(Transaction.category.ilike(f"%{category}%"))

    if search:
        search_pattern = f"%{search}%"
        stmt = stmt.where(
            (Transaction.merchant.ilike(search_pattern))
            | (Transaction.description.ilike(search_pattern))
            | (Transaction.category.ilike(search_pattern))
        )

    # Count total
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_res = await db.execute(count_stmt)
    total = total_res.scalar_one()

    # Paginate and sort descending
    stmt = stmt.order_by(Transaction.date.desc(), Transaction.id.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(stmt)
    items = result.scalars().all()

    return TransactionListResponse(
        items=[TransactionResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{id}", response_model=TransactionResponse)
async def get_transaction(
    id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Transaction).where(
        Transaction.id == id, Transaction.user_id == current_user.id
    )
    res = await db.execute(stmt)
    tx = res.scalar_one_or_none()

    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )

    return TransactionResponse.model_validate(tx)
