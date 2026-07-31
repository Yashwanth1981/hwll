from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.user import User


class FinancialHealth(Base):
    __tablename__ = "financial_health"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
        autoincrement=True,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    stress_score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )

    computed_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
    )

    contributing_factors: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    user: Mapped["User"] = relationship(back_populates="financial_health_records")