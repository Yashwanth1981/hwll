import math
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any


class RuleEngine:
    """
    Deterministic rule engine for SpareChange AI.
    Handles round-up calculations, financial math, budget tracking, and stress scoring.
    NO AI calls exist in this engine.
    """

    @staticmethod
    def calculate_round_up(amount: Decimal | float | str) -> Decimal:
        """
        Computes spare change round-up to the nearest dollar.
        Example: $3.25 -> $0.75
        Example: $4.00 -> $0.00 (or $1.00 if exact, but 0.00 is standard)
        """
        if not isinstance(amount, Decimal):
            amount = Decimal(str(amount))

        if amount <= 0:
            return Decimal("0.00")
        
        ceil_val = Decimal(str(math.ceil(amount)))
        diff = ceil_val - amount
        return diff.quantize(Decimal("0.01"))

    @staticmethod
    def compute_budget_status(
        monthly_limit: Decimal | float | str,
        current_spend: Decimal | float | str
    ) -> dict[str, Any]:
        """
        Calculates budget usage, remaining amount, and overrun status.
        """
        if not isinstance(monthly_limit, Decimal):
            monthly_limit = Decimal(str(monthly_limit))
        if not isinstance(current_spend, Decimal):
            current_spend = Decimal(str(current_spend))

        remaining = monthly_limit - current_spend
        pct = (float(current_spend / monthly_limit) * 100.0) if monthly_limit > 0 else 0.0
        is_over = current_spend > monthly_limit
        return {
            "monthly_limit": monthly_limit,
            "current_spend": current_spend,
            "remaining": remaining,
            "percentage_used": round(pct, 2),
            "is_over_budget": is_over,
        }

    @staticmethod
    def calculate_stress_score(
        monthly_income_or_budget: Decimal,
        monthly_spend: Decimal,
        monthly_savings: Decimal,
        over_budget_categories_count: int,
        total_categories_count: int
    ) -> tuple[float, str, dict[str, Any]]:
        """
        Calculates a 0-100 financial stress score.
        0 = No stress (healthy), 100 = Critical stress.
        Factors:
        - Spend Velocity Ratio (spend / income_or_budget): weight 45%
        - Savings Rate (savings / spend): weight 35%
        - Budget Overrun Ratio (over_budget_categories / total_categories): weight 20%
        """
        base_budget = monthly_income_or_budget if monthly_income_or_budget > 0 else Decimal("1000.00")
        spend_ratio = float(monthly_spend / base_budget)
        
        # Spend component (0-45 points)
        if spend_ratio <= 0.7:
            spend_score = 10.0
        elif spend_ratio <= 1.0:
            spend_score = 25.0
        elif spend_ratio <= 1.3:
            spend_score = 38.0
        else:
            spend_score = 45.0

        # Savings component (0-35 points, higher savings = lower stress)
        savings_ratio = float(monthly_savings / monthly_spend) if monthly_spend > 0 else 0.0
        if savings_ratio >= 0.20:
            savings_score = 5.0
        elif savings_ratio >= 0.10:
            savings_score = 15.0
        elif savings_ratio >= 0.05:
            savings_score = 25.0
        else:
            savings_score = 35.0

        # Overrun component (0-20 points)
        if total_categories_count > 0:
            overrun_ratio = over_budget_categories_count / total_categories_count
            overrun_score = overrun_ratio * 20.0
        else:
            overrun_score = 0.0

        total_score = round(min(100.0, max(0.0, spend_score + savings_score + overrun_score)), 1)

        if total_score < 30:
            level = "Low"
        elif total_score < 60:
            level = "Moderate"
        elif total_score < 85:
            level = "High"
        else:
            level = "Critical"

        contributing_factors = {
            "spend_ratio": round(spend_ratio, 2),
            "savings_ratio": round(savings_ratio, 2),
            "over_budget_categories_count": over_budget_categories_count,
            "total_categories_count": total_categories_count,
            "spend_stress_contribution": spend_score,
            "savings_stress_contribution": savings_score,
            "overrun_stress_contribution": overrun_score,
        }

        return total_score, level, contributing_factors

    @staticmethod
    def forecast_goal(
        target_amount: Decimal,
        current_amount: Decimal,
        daily_savings_rate: Decimal
    ) -> tuple[str | None, int | None, Decimal]:
        """
        Projects goal completion date given target, current amount, and daily savings rate.
        Returns (projected_date_iso, days_remaining, remaining_amount)
        """
        remaining = max(Decimal("0.00"), target_amount - current_amount)
        if remaining == 0:
            return datetime.utcnow().strftime("%Y-%m-%d"), 0, Decimal("0.00")

        if daily_savings_rate <= 0:
            return None, None, remaining

        days_needed = math.ceil(remaining / daily_savings_rate)
        projected_date = datetime.utcnow() + timedelta(days=days_needed)
        return projected_date.strftime("%Y-%m-%d"), days_needed, remaining


rule_engine = RuleEngine()
