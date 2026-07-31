from datetime import datetime
from pydantic import BaseModel


class WellnessScoreResponse(BaseModel):
    stress_score: float  # 0 to 100
    level: str  # Low, Moderate, High, Critical
    computed_at: datetime
    contributing_factors: dict
    ai_summary: str
