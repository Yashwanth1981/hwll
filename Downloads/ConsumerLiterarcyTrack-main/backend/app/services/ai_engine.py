import httpx
from loguru import logger

from app.core.config import settings


class AIEngine:
    """
    AI Engine for SpareChange AI.
    Handles calls to local Ollama (Llama 3) for plain-language reasoning.
    All calls are dynamic inference requests - NO hardcoded canned responses allowed.
    """

    @staticmethod
    async def call_llama(system_prompt: str, user_prompt: str) -> str:
        """
        Executes a real LLM inference request to Ollama over HTTP.
        Retries once if a timeout/network error occurs.
        Raises an exception or returns a descriptive error if Ollama is unreachable.
        """
        url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate"
        payload = {
            "model": settings.OLLAMA_MODEL,
            "system": system_prompt,
            "prompt": user_prompt,
            "stream": False,
        }

        attempts = 2
        last_exception = None

        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.post(url, json=payload)
                    response.raise_for_status()
                    data = response.json()
                    generated_text = data.get("response", "").strip()
                    if generated_text:
                        return generated_text
                    raise ValueError("Ollama returned an empty response payload")
            except Exception as e:
                logger.warning(f"Ollama call attempt {attempt + 1} failed: {e}")
                last_exception = e

        # Explicit failure report (never mask or fake an AI response)
        raise RuntimeError(
            f"AI Engine failure: Unable to reach Ollama model '{settings.OLLAMA_MODEL}' at {url}. Error: {last_exception}"
        )

    async def generate_coach_response(
        self,
        user_message: str,
        user_name: str,
        recent_transactions_summary: str,
        goals_summary: str,
        budget_summary: str,
        chat_history_summary: str = ""
    ) -> str:
        system_prompt = (
            "You are SpareChange AI, an empathetic, smart financial coach for college students. "
            "Provide concise, practical, actionable advice without overwhelming financial jargon. "
            "Always align your response with the student's actual financial context."
        )
        user_prompt = (
            f"Student Name: {user_name}\n"
            f"Recent Transactions: {recent_transactions_summary}\n"
            f"Savings Goals: {goals_summary}\n"
            f"Budget Status: {budget_summary}\n"
            f"Previous Chat Context: {chat_history_summary}\n\n"
            f"Student Question: {user_message}\n\n"
            f"Answer the student directly with encouragement and actionable steps."
        )
        return await self.call_llama(system_prompt, user_prompt)

    async def evaluate_purchase(
        self,
        purchase_amount: float,
        category: str,
        description: str,
        budget_status_summary: str,
        goals_summary: str,
    ) -> str:
        system_prompt = (
            "You are the AI Negotiator for SpareChange AI. Your job is to analyze prospective student purchases "
            "and explain whether they should BUY, WAIT, or SKIP the purchase based on their budget and savings goals. "
            "Be objective, non-judgmental, and practical."
        )
        user_prompt = (
            f"Purchase Request: ${purchase_amount:.2f} for '{description}' (Category: {category})\n"
            f"Current Budget Status: {budget_status_summary}\n"
            f"Current Savings Goals: {goals_summary}\n\n"
            f"Provide a clear recommendation (BUY, WAIT, or SKIP) and explain why in 2-3 short, clear sentences."
        )
        return await self.call_llama(system_prompt, user_prompt)

    async def generate_goal_forecast_narrative(
        self,
        goal_title: str,
        target_amount: float,
        current_amount: float,
        daily_savings_rate: float,
        projected_date: str | None,
        days_remaining: int | None
    ) -> str:
        system_prompt = (
            "You are the Dream Engine for SpareChange AI. You deliver motivating and realistic narratives "
            "about when a college student will achieve their target savings goal."
        )
        user_prompt = (
            f"Goal: '{goal_title}'\n"
            f"Target Amount: ${target_amount:.2f}\n"
            f"Saved so far: ${current_amount:.2f}\n"
            f"Daily Savings Pace: ${daily_savings_rate:.2f}/day\n"
            f"Projected Completion Date: {projected_date if projected_date else 'Not reachable at current pace'}\n"
            f"Days Remaining: {days_remaining if days_remaining is not None else 'N/A'}\n\n"
            f"Write a short, engaging 2-sentence narrative offering advice on how to reach or accelerate this goal."
        )
        return await self.call_llama(system_prompt, user_prompt)

    async def generate_wellness_summary(
        self,
        stress_score: float,
        level: str,
        contributing_factors: dict
    ) -> str:
        system_prompt = (
            "You are the Financial Wellness Meter assistant for SpareChange AI. "
            "Explain the student's financial stress score in plain, supportive language."
        )
        user_prompt = (
            f"Financial Stress Score: {stress_score}/100 (Level: {level})\n"
            f"Contributing Factors: {contributing_factors}\n\n"
            f"Provide a 2-sentence explanation of what is driving this score and the single best action the student can take right now."
        )
        return await self.call_llama(system_prompt, user_prompt)


ai_engine = AIEngine()
