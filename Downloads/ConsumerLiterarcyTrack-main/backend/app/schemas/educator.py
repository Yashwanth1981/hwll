from decimal import Decimal
from pydantic import BaseModel


class CategorySpendingAggregate(BaseModel):
    category: str
    total_spent: Decimal
    percentage_of_total: float


class EducatorOverviewResponse(BaseModel):
    total_students_count: int
    avg_savings_rate_percentage: float
    avg_stress_score: float
    total_aggregate_savings: Decimal
    category_spending_breakdown: list[CategorySpendingAggregate]


class TrendDataPoint(BaseModel):
    date: str
    avg_stress_score: float
    total_savings_volume: Decimal
    total_spending_volume: Decimal


class EducatorTrendsResponse(BaseModel):
    trends: list[TrendDataPoint]
