from decimal import Decimal
from pydantic import BaseModel


class NegotiatorEvaluateRequest(BaseModel):
    amount: Decimal
    category: str
    description: str


class NegotiatorEvaluateResponse(BaseModel):
    recommendation_id: int
    purchase_amount: Decimal
    category: str
    budget_impact: str
    goal_impact: str
    recommendation: str  # e.g., "BUY", "WAIT", "SKIP"
    ai_explanation: str
