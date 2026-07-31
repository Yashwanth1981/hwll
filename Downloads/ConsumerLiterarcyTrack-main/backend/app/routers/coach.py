from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.ai_recommendation import AIRecommendation
from app.models.budget import Budget
from app.models.chat_history import ChatHistory
from app.models.goal import Goal
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.coach import (
    ChatMessageResponse,
    CoachChatRequest,
    CoachChatResponse,
)
from app.services.ai_engine import ai_engine

router = APIRouter(prefix="/coach", tags=["AI Coach"])


@router.post("/chat", response_model=CoachChatResponse, status_code=status.HTTP_200_OK)
async def chat_with_coach(
    payload: CoachChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Fetch recent 5 transactions for context
    tx_stmt = (
        select(Transaction)
        .where(Transaction.user_id == current_user.id)
        .order_by(Transaction.date.desc())
        .limit(5)
    )
    tx_res = await db.execute(tx_stmt)
    recent_txs = tx_res.scalars().all()
    tx_summary = ", ".join([f"${tx.amount} on {tx.merchant} ({tx.category})" for tx in recent_txs]) or "No recent transactions"

    # Fetch goals for context
    goal_stmt = select(Goal).where(Goal.user_id == current_user.id, Goal.status == "active")
    goal_res = await db.execute(goal_stmt)
    goals = goal_res.scalars().all()
    goal_summary = ", ".join([f"{g.title}: saved ${g.current_amount}/${g.target_amount}" for g in goals]) or "No active goals"

    # Fetch budgets for context
    cur_month = datetime.utcnow().strftime("%Y-%m")
    budget_stmt = select(Budget).where(Budget.user_id == current_user.id, Budget.month == cur_month)
    budget_res = await db.execute(budget_stmt)
    budgets = budget_res.scalars().all()
    budget_summary = ", ".join([f"{b.category}: limit ${b.monthly_limit}" for b in budgets]) or "No budgets defined for current month"

    # Fetch previous 4 chat history messages for context
    chat_ctx_stmt = (
        select(ChatHistory)
        .where(ChatHistory.user_id == current_user.id)
        .order_by(ChatHistory.created_at.desc())
        .limit(4)
    )
    chat_ctx_res = await db.execute(chat_ctx_stmt)
    prev_messages = list(reversed(chat_ctx_res.scalars().all()))
    chat_history_summary = " | ".join([f"{m.role}: {m.message}" for m in prev_messages])

    # Store user message
    user_msg_entry = ChatHistory(
        user_id=current_user.id,
        role="user",
        message=payload.message,
    )
    db.add(user_msg_entry)
    await db.flush()

    # Real AI call
    try:
        ai_response_text = await ai_engine.generate_coach_response(
            user_message=payload.message,
            user_name=current_user.full_name,
            recent_transactions_summary=tx_summary,
            goals_summary=goal_summary,
            budget_summary=budget_summary,
            chat_history_summary=chat_history_summary,
        )
    except Exception as e:
        ai_response_text = (
            f"I'm sorry, I am currently having trouble connecting to my AI reasoning engine ({str(e)}). "
            f"Please ensure Ollama container is running with llama3 model."
        )

    # Store assistant message
    ai_msg_entry = ChatHistory(
        user_id=current_user.id,
        role="assistant",
        message=ai_response_text,
    )
    db.add(ai_msg_entry)

    # Store in AI_Recommendations table
    rec = AIRecommendation(
        user_id=current_user.id,
        type="coach",
        input_context={"user_message": payload.message, "context": tx_summary},
        ai_response=ai_response_text,
    )
    db.add(rec)

    await db.commit()

    return CoachChatResponse(
        user_message=payload.message,
        ai_response=ai_response_text,
        timestamp=ai_msg_entry.created_at,
    )


@router.get("/history", response_model=list[ChatMessageResponse])
async def get_chat_history(
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(ChatHistory)
        .where(ChatHistory.user_id == current_user.id)
        .order_by(ChatHistory.created_at.asc())
        .limit(limit)
    )
    res = await db.execute(stmt)
    history = res.scalars().all()
    return [ChatMessageResponse.model_validate(h) for h in history]
