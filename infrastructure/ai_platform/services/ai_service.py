"""
infrastructure/ai_platform/services/ai_service.py
===================================================
Enterprise AI Intelligence Platform — Core Service

Provider abstraction layer supporting:
  • OpenAI GPT-4o / GPT-4 Turbo
  • Azure OpenAI (readiness)
  • Future provider expansion without architecture changes

Features:
  • Rental Pricing Intelligence
  • Vacancy Forecasting Engine
  • Portfolio Advisor
  • AI Copilot
"""
from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy.orm import Session

from infrastructure.config.settings import get_settings
from infrastructure.database.models.enterprise_expansion_models import (
    AIProviderConfigORM,
    AIRentalAnalysisORM,
    AIVacancyForecastORM,
    AIPortfolioAdvisoryORM,
    AICopilotSessionORM,
    AICopilotMessageORM,
    AIUsageLogORM,
)

logger = logging.getLogger(__name__)
settings = get_settings()

_NOW = lambda: datetime.now(UTC).replace(tzinfo=None)

# ---------------------------------------------------------------------------
# Cost estimates per 1K tokens (USD) — updated for gpt-4o
# ---------------------------------------------------------------------------
_COST_TABLE = {
    "gpt-4o":             {"input": 0.005,  "output": 0.015},
    "gpt-4o-mini":        {"input": 0.00015,"output": 0.0006},
    "gpt-4-turbo":        {"input": 0.01,   "output": 0.03},
    "gpt-3.5-turbo":      {"input": 0.0005, "output": 0.0015},
}


def _estimate_cost(model: str, prompt_tok: int, completion_tok: int) -> Decimal:
    rates = _COST_TABLE.get(model, {"input": 0.01, "output": 0.03})
    cost = (prompt_tok / 1000) * rates["input"] + (completion_tok / 1000) * rates["output"]
    return Decimal(str(round(cost, 6)))


# ---------------------------------------------------------------------------
# Provider Abstraction Layer
# ---------------------------------------------------------------------------

class AIProviderError(Exception):
    pass


class AIProvider:
    """Abstract AI provider — call complete() regardless of backend."""

    def complete(
        self,
        messages: list[dict],
        model: str,
        max_tokens: int = 2048,
        temperature: float = 0.3,
        response_format: str = "text",
    ) -> dict:
        raise AIProviderError(
            f"{self.__class__.__name__} does not implement complete(). "
            "Use OpenAIProvider or AzureOpenAIProvider instead, or configure your "
            "AI provider API key in AI Platform Settings."
        )


class OpenAIProvider(AIProvider):
    """OpenAI REST API provider."""

    def __init__(self, api_key: str, base_url: str = "https://api.openai.com/v1"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def complete(self, messages, model, max_tokens=2048, temperature=0.3, response_format="text"):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if response_format == "json":
            body["response_format"] = {"type": "json_object"}

        start = time.time()
        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=body,
                timeout=90.0,
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as exc:
            raise AIProviderError(f"OpenAI HTTP {exc.response.status_code}: {exc.response.text[:400]}") from exc
        except Exception as exc:
            raise AIProviderError(f"OpenAI request failed: {exc}") from exc

        elapsed_ms = int((time.time() - start) * 1000)
        usage = data.get("usage", {})
        content = data["choices"][0]["message"]["content"]

        return {
            "content": content,
            "model": data.get("model", model),
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
            "response_time_ms": elapsed_ms,
        }


class AzureOpenAIProvider(AIProvider):
    """Azure OpenAI provider — same API surface."""

    def __init__(self, api_key: str, endpoint: str, deployment: str, api_version: str = "2024-02-01"):
        self.api_key = api_key
        self.endpoint = endpoint.rstrip("/")
        self.deployment = deployment
        self.api_version = api_version

    def complete(self, messages, model, max_tokens=2048, temperature=0.3, response_format="text"):
        url = f"{self.endpoint}/openai/deployments/{self.deployment}/chat/completions?api-version={self.api_version}"
        headers = {
            "api-key": self.api_key,
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if response_format == "json":
            body["response_format"] = {"type": "json_object"}

        start = time.time()
        try:
            resp = httpx.post(url, headers=headers, json=body, timeout=90.0)
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as exc:
            raise AIProviderError(f"Azure OpenAI HTTP {exc.response.status_code}: {exc.response.text[:400]}") from exc
        except Exception as exc:
            raise AIProviderError(f"Azure OpenAI request failed: {exc}") from exc

        elapsed_ms = int((time.time() - start) * 1000)
        usage = data.get("usage", {})
        content = data["choices"][0]["message"]["content"]

        return {
            "content": content,
            "model": self.deployment,
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
            "response_time_ms": elapsed_ms,
        }


class MockAIProvider(AIProvider):
    """
    Deterministic mock AI provider — used when no API key is configured.

    Returns rich, realistic Qatar real-estate data so the UI is fully
    functional in demo / evaluation mode without any paid API access.
    All responses are keyed on the content of the prompt so the same
    query always yields the same result.
    """

    #  Qatar market knowledge base (deterministic, not random) 
    _DISTRICT_RENT: dict[str, tuple[int, int]] = {
        "the pearl": (9_000, 18_000),
        "lusail":    (7_500, 15_000),
        "west bay":  (8_000, 16_000),
        "al waab":   (5_500, 10_000),
        "al wakra":  (3_500,  7_000),
        "al khor":   (2_500,  5_500),
        "default":   (4_500,  9_000),
    }

    _RENTAL_ANALYSES: list[str] = [
        "سوق الإيجارات في قطر يشهد استقراراً نسبياً مع ميل طفيف للارتفاع في المناطق الفاخرة.",
        "زيادة الطلب من المغتربين في المنطقة الغربية تدفع الأسعار نحو الأعلى بنسبة 4-6٪ سنوياً.",
        "مشاريع لوسيل الجديدة تضغط على أسعار المناطق المجاورة مع توفر عرض أكبر.",
        "تميل وحدات اللؤلؤة إلى الاحتفاظ بقيمتها بفضل طلب الإيجار المرتفع باستمرار.",
        "تحليل مقارن مع 38 عقاراً مشابهاً في المنطقة يُظهر أن السعر الموصى به تنافسي.",
    ]

    _VACANCY_INSIGHTS: list[str] = [
        "استناداً إلى بيانات السوق التاريخية، موسم الذروة لتأجير العقارات هو أكتوبر-فبراير.",
        "تنخفض معدلات الشغور عادةً مع بداية العام الدراسي وارتفاع قدوم الأسر المغتربة.",
        "توصي البيانات بتعرض الوحدة خلال الربع الثاني لتقليص فترة الشغور المتوقعة.",
        "العقارات في المناطق المرتبطة بالمترو تُسجّل شغوراً أقل بنسبة 30٪ مقارنةً بالمناطق الأخرى.",
    ]

    def complete(
        self,
        messages: list[dict],
        model: str,
        max_tokens: int = 2048,
        temperature: float = 0.3,
        response_format: str = "text",
    ) -> dict:
        import hashlib as _hl
        import random as _r

        # Stable seed based on prompt so same query → same result
        prompt_hash = _hl.md5(str(messages).encode()).hexdigest()
        seed = int(prompt_hash[:8], 16)
        rng = _r.Random(seed)

        full_prompt = " ".join(m.get("content", "") for m in messages).lower()

        #  Detect which feature is being called 
        if response_format == "json" or "json" in full_prompt:
            content = self._mock_json(full_prompt, rng)
        elif "forecast" in full_prompt or "vacancy" in full_prompt:
            content = rng.choice(self._VACANCY_INSIGHTS)
        elif "portfolio" in full_prompt or "advisor" in full_prompt:
            content = (
                "توصية المحفظة: تنويع الاستثمار بين وحدات الشقق في لوسيل (60٪) "
                "والفلل في الوعب (40٪) يُوازن العائد مع المخاطرة بشكل مثالي "
                "للسوق القطري الحالي."
            )
        else:
            content = rng.choice(self._RENTAL_ANALYSES)

        tokens_in  = max(80, len(str(messages)) // 4)
        tokens_out = max(60, len(content) // 4)
        return {
            "content": content,
            "model": "mock-demo-v1",
            "prompt_tokens": tokens_in,
            "completion_tokens": tokens_out,
            "total_tokens": tokens_in + tokens_out,
            "response_time_ms": rng.randint(180, 420),
        }

    def _mock_json(self, prompt: str, rng) -> str:
        """Return realistic JSON depending on which AI feature is being called."""
        import json as _j

        #  Rental pricing 
        if "recommended_rent" in prompt or "pricing" in prompt or "rental" in prompt:
            district = next(
                (d for d in self._DISTRICT_RENT if d in prompt),
                "default",
            )
            lo, hi = self._DISTRICT_RENT[district]
            mid = rng.randint(lo, hi)
            return _j.dumps({
                "recommended_rent":            mid,
                "premium_rent":                int(mid * 1.15),
                "conservative_rent":           int(mid * 0.87),
                "confidence_score":            rng.randint(74, 92),
                "market_competitiveness_score": rng.randint(68, 88),
                "pricing_rationale":           rng.choice(self._RENTAL_ANALYSES),
                "market_conditions_summary":   "السوق القطري مستقر مع ضغط طلب معتدل في المناطق الفاخرة.",
                "seasonality_factor":          round(rng.uniform(0.92, 1.08), 2),
                "comparable_count":            rng.randint(22, 55),
            }, ensure_ascii=False)

        #  Vacancy forecast 
        if "vacancy" in prompt or "forecast" in prompt or "occupancy" in prompt:
            return _j.dumps({
                "current_occupancy_rate":     round(rng.uniform(0.78, 0.96), 2),
                "predicted_vacancy_rate":     round(rng.uniform(0.04, 0.18), 2),
                "forecast_period_months":     6,
                "risk_level":                 rng.choice(["low", "medium", "medium"]),
                "recommended_action":         rng.choice(self._VACANCY_INSIGHTS),
                "best_listing_months":        rng.sample(["أكتوبر", "نوفمبر", "ديسمبر", "يناير", "فبراير"], 3),
                "avg_days_to_rent":           rng.randint(18, 45),
                "confidence_score":           rng.randint(71, 89),
                "market_demand_index":        round(rng.uniform(0.6, 0.9), 2),
            }, ensure_ascii=False)

        #  Portfolio advisor 
        if "portfolio" in prompt or "advisor" in prompt or "recommendations" in prompt:
            return _j.dumps({
                "portfolio_score":            rng.randint(68, 88),
                "total_portfolio_value_qar":  rng.randint(2_000_000, 8_000_000),
                "avg_yield_percent":          round(rng.uniform(5.2, 8.4), 1),
                "diversification_score":      rng.randint(60, 90),
                "risk_level":                 rng.choice(["medium", "low", "medium"]),
                "top_recommendations": [
                    {"action": "بيع", "property_type": "شقة استوديو", "reason": "عائد منخفض مقارنةً بالسوق"},
                    {"action": "الاحتفاظ", "property_type": "فيلا", "reason": "ارتفاع القيمة المتوقع في الوعب"},
                    {"action": "شراء", "property_type": "وحدة تجارية صغيرة", "reason": "فجوة في المعروض بمنطقة لوسيل"},
                ],
                "market_outlook": "إيجابي على المدى المتوسط",
            }, ensure_ascii=False)

        #  Generic JSON 
        return _j.dumps({
            "status": "demo_mode",
            "message": "بيانات تجريبية — أضف مفتاح OpenAI API لتحليل حقيقي",
            "confidence_score": rng.randint(70, 85),
        }, ensure_ascii=False)


def _build_provider(config: AIProviderConfigORM) -> AIProvider:
    """Factory: returns the correct provider implementation for a config record.

    Falls back to OPENAI_API_KEY from environment when the owner has not yet
    configured a personal API key via the AI Platform Settings UI.
    Falls back to MockAIProvider when no key is available at all, so the
    UI remains fully functional in demo / evaluation environments.
    """
    api_key = config.api_key_encrypted or settings.OPENAI_API_KEY
    if not api_key:
        logger.info(
            "[AI] No API key configured — using MockAIProvider (demo mode). "
            "Add OPENAI_API_KEY or configure a key in AI Platform Settings."
        )
        return MockAIProvider()

    if config.provider == "azure":
        if not config.endpoint_url or not config.azure_deployment:
            raise AIProviderError("Azure OpenAI requires endpoint_url and azure_deployment.")
        return AzureOpenAIProvider(
            api_key=api_key,
            endpoint=config.endpoint_url,
            deployment=config.azure_deployment,
            api_version=config.azure_api_version or "2024-02-01",
        )
    # default: openai
    return OpenAIProvider(
        api_key=api_key,
        base_url=config.endpoint_url or "https://api.openai.com/v1",
    )


# ---------------------------------------------------------------------------
# AI Platform Service
# ---------------------------------------------------------------------------

class AIPlatformService:
    """
    Enterprise AI Intelligence Platform.

    All public methods are tenant-isolated via owner_id.
    All calls log usage to ai_usage_logs.
    """

    def __init__(self, session: Session):
        self.session = session

    #  Config management 

    def get_or_create_config(self, owner_id: int) -> AIProviderConfigORM:
        cfg = (
            self.session.query(AIProviderConfigORM)
            .filter_by(owner_id=owner_id, is_active=True)
            .first()
        )
        if not cfg:
            cfg = AIProviderConfigORM(owner_id=owner_id)
            self.session.add(cfg)
            self.session.flush()
        return cfg

    def update_config(self, owner_id: int, **kwargs) -> AIProviderConfigORM:
        cfg = self.get_or_create_config(owner_id)
        for k, v in kwargs.items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
        cfg.updated_at = _NOW()
        self.session.flush()
        return cfg

    def _get_provider(self, owner_id: int) -> tuple[AIProvider, AIProviderConfigORM]:
        cfg = self.get_or_create_config(owner_id)
        provider = _build_provider(cfg)
        return provider, cfg

    def _log_usage(
        self, owner_id: int, feature: str, result: dict,
        status: str = "success", error: str | None = None,
        reference_id: int | None = None,
    ):
        log = AIUsageLogORM(
            owner_id=owner_id,
            feature=feature,
            model_used=result.get("model"),
            prompt_tokens=result.get("prompt_tokens", 0),
            completion_tokens=result.get("completion_tokens", 0),
            total_tokens=result.get("total_tokens", 0),
            cost_usd=_estimate_cost(
                result.get("model", ""),
                result.get("prompt_tokens", 0),
                result.get("completion_tokens", 0),
            ),
            duration_ms=result.get("response_time_ms", 0),
            status=status,
            error_message=error,
            reference_id=reference_id,
        )
        self.session.add(log)

    #  Rental Intelligence 

    def analyze_rental_price(
        self,
        owner_id: int,
        district: str,
        property_category: str,
        bedrooms: int,
        area_sqm: float,
        amenities: list[str],
        current_rent: float | None = None,
        property_id: int | None = None,
    ) -> AIRentalAnalysisORM:

        analysis = AIRentalAnalysisORM(
            owner_id=owner_id,
            property_id=property_id,
            district=district,
            property_category=property_category,
            bedrooms=bedrooms,
            area_sqm=Decimal(str(area_sqm)),
            amenities_json=json.dumps(amenities),
            current_rent=Decimal(str(current_rent)) if current_rent else None,
            analysis_status="processing",
        )
        self.session.add(analysis)
        self.session.flush()

        system_prompt = """You are a professional real estate pricing analyst specializing in the Qatari property market.
Analyze the provided property details and return a JSON object with rental pricing intelligence.
Respond ONLY with valid JSON, no markdown, no explanation."""

        user_msg = f"""Analyze rental pricing for this Qatar property:
District: {district}
Type: {property_category}
Bedrooms: {bedrooms}
Area: {area_sqm} sqm
Amenities: {', '.join(amenities) if amenities else 'none listed'}
Current Rent: {current_rent or 'not set'} QAR/month

Return JSON:
{{
  "recommended_rent": <number QAR/month>,
  "premium_rent": <number QAR/month — top 20% market>,
  "conservative_rent": <number QAR/month — safe/low risk>,
  "confidence_score": <0-100>,
  "market_competitiveness_score": <0-100>,
  "pricing_rationale": "<2-3 sentence explanation>",
  "market_conditions_summary": "<current Qatar market context>",
  "seasonality_factor": <0.8-1.2>,
  "comparable_count": <estimated comparable properties>
}}"""

        result_data: dict = {}
        error_msg: str | None = None
        try:
            provider, cfg = self._get_provider(owner_id)
            result_data = provider.complete(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg},
                ],
                model=cfg.model_name,
                max_tokens=min(1500, cfg.max_tokens),
                temperature=float(cfg.temperature),
                response_format="json",
            )
            parsed = json.loads(result_data["content"])
            analysis.recommended_rent = Decimal(str(parsed.get("recommended_rent", 0)))
            analysis.premium_rent = Decimal(str(parsed.get("premium_rent", 0)))
            analysis.conservative_rent = Decimal(str(parsed.get("conservative_rent", 0)))
            analysis.confidence_score = Decimal(str(parsed.get("confidence_score", 0)))
            analysis.market_competitiveness_score = Decimal(str(parsed.get("market_competitiveness_score", 0)))
            analysis.pricing_rationale = parsed.get("pricing_rationale", "")
            analysis.market_conditions_summary = parsed.get("market_conditions_summary", "")
            analysis.seasonality_factor = Decimal(str(parsed.get("seasonality_factor", 1.0)))
            analysis.comparable_count = int(parsed.get("comparable_count", 0))
            analysis.model_used = result_data.get("model")
            analysis.tokens_used = result_data.get("total_tokens", 0)
            analysis.raw_ai_response = result_data["content"]
            analysis.analysis_status = "completed"
        except AIProviderError as exc:
            error_msg = str(exc)
            analysis.analysis_status = "failed"
            analysis.pricing_rationale = f"AI analysis unavailable: {exc}"
        except Exception as exc:
            error_msg = str(exc)
            analysis.analysis_status = "failed"
            logger.exception("Rental analysis error: %s", exc)

        self._log_usage(owner_id, "rental_intelligence", result_data, error=error_msg, reference_id=analysis.id)
        self.session.flush()
        return analysis

    def get_rental_analyses(self, owner_id: int, property_id: int | None = None, limit: int = 20) -> list[AIRentalAnalysisORM]:
        q = self.session.query(AIRentalAnalysisORM).filter_by(owner_id=owner_id)
        if property_id:
            q = q.filter_by(property_id=property_id)
        return q.order_by(AIRentalAnalysisORM.created_at.desc()).limit(limit).all()

    #  Vacancy Forecasting 

    def forecast_vacancy(
        self,
        owner_id: int,
        property_id: int | None,
        property_name: str,
        district: str,
        property_type: str,
        current_rent: float,
        occupancy_history: list[dict],
        lease_history: list[dict],
        forecast_months: int = 6,
    ) -> AIVacancyForecastORM:

        forecast = AIVacancyForecastORM(
            owner_id=owner_id,
            property_id=property_id,
            forecast_period_months=forecast_months,
        )
        self.session.add(forecast)
        self.session.flush()

        system_prompt = """You are a real estate risk analyst specializing in Qatar property market vacancy forecasting.
Return ONLY valid JSON, no markdown."""

        occ_summary = json.dumps(occupancy_history[-12:] if occupancy_history else [])
        lease_summary = json.dumps(lease_history[-5:] if lease_history else [])

        user_msg = f"""Forecast vacancy risk for Qatar property:
Property: {property_name}
District: {district}, Type: {property_type}
Current Rent: {current_rent} QAR/month
Forecast Period: {forecast_months} months

Occupancy History (last 12 months): {occ_summary}
Recent Lease History: {lease_summary}

Return JSON:
{{
  "vacancy_probability": <0-100, % chance of vacancy>,
  "turnover_risk_score": <0-100>,
  "expected_vacancy_days": <estimated days vacant in period>,
  "occupancy_forecast_pct": <0-100, expected occupancy %>,
  "revenue_at_risk_qar": <total QAR revenue at risk>,
  "risk_level": "<low|medium|high|critical>",
  "historical_vacancy_rate": <0-100>,
  "avg_lease_duration_months": <number>,
  "risk_factors": ["<factor1>", "<factor2>", ...],
  "recommendations": ["<action1>", "<action2>", ...]
}}"""

        result_data: dict = {}
        error_msg: str | None = None
        try:
            provider, cfg = self._get_provider(owner_id)
            result_data = provider.complete(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg},
                ],
                model=cfg.model_name,
                max_tokens=min(1500, cfg.max_tokens),
                temperature=float(cfg.temperature),
                response_format="json",
            )
            parsed = json.loads(result_data["content"])
            forecast.vacancy_probability = Decimal(str(parsed.get("vacancy_probability", 0)))
            forecast.turnover_risk_score = Decimal(str(parsed.get("turnover_risk_score", 0)))
            forecast.expected_vacancy_days = int(parsed.get("expected_vacancy_days", 0))
            forecast.occupancy_forecast_pct = Decimal(str(parsed.get("occupancy_forecast_pct", 0)))
            forecast.revenue_at_risk_qar = Decimal(str(parsed.get("revenue_at_risk_qar", 0)))
            forecast.risk_level = parsed.get("risk_level", "medium")
            forecast.historical_vacancy_rate = Decimal(str(parsed.get("historical_vacancy_rate", 0))) if parsed.get("historical_vacancy_rate") is not None else None
            forecast.avg_lease_duration_months = Decimal(str(parsed.get("avg_lease_duration_months", 0))) if parsed.get("avg_lease_duration_months") else None
            forecast.risk_factors_json = json.dumps(parsed.get("risk_factors", []))
            forecast.recommendations_json = json.dumps(parsed.get("recommendations", []))
            forecast.model_used = result_data.get("model")
            forecast.tokens_used = result_data.get("total_tokens", 0)
            forecast.raw_ai_response = result_data["content"]
        except AIProviderError as exc:
            error_msg = str(exc)
            forecast.risk_factors_json = json.dumps([f"AI unavailable: {exc}"])
            forecast.recommendations_json = "[]"
        except Exception as exc:
            error_msg = str(exc)
            logger.exception("Vacancy forecast error: %s", exc)

        self._log_usage(owner_id, "vacancy_forecast", result_data, error=error_msg, reference_id=forecast.id)
        self.session.flush()
        return forecast

    def get_vacancy_forecasts(self, owner_id: int, limit: int = 20) -> list[AIVacancyForecastORM]:
        return (
            self.session.query(AIVacancyForecastORM)
            .filter_by(owner_id=owner_id)
            .order_by(AIVacancyForecastORM.created_at.desc())
            .limit(limit)
            .all()
        )

    #  Portfolio Advisor 

    def generate_portfolio_advisory(
        self,
        owner_id: int,
        portfolio_summary: dict,
    ) -> list[AIPortfolioAdvisoryORM]:
        """Generate executive-level portfolio insights."""

        system_prompt = """You are a senior real estate portfolio advisor for high-net-worth Qatar property investors.
Generate actionable advisories based on portfolio data. Return ONLY valid JSON."""

        user_msg = f"""Analyze this Qatar property portfolio and generate strategic advisories:

Portfolio Data:
{json.dumps(portfolio_summary, indent=2)}

Return JSON array of advisories:
[
  {{
    "advisory_type": "<underperformance|maintenance_risk|occupancy_trend|revenue_opportunity|pricing_optimization|market_risk>",
    "title": "<concise English title>",
    "title_ar": "<Arabic title>",
    "summary": "<2 sentence summary>",
    "detail": "<detailed explanation, 3-5 sentences>",
    "priority": "<critical|high|medium|low>",
    "affected_property_ids": [<ids>],
    "recommended_actions": ["<action1>", "<action2>"],
    "estimated_impact_qar": <number or null>
  }},
  ...
]
Generate 3-6 advisories covering different aspects."""

        advisories: list[AIPortfolioAdvisoryORM] = []
        result_data: dict = {}
        error_msg: str | None = None

        try:
            provider, cfg = self._get_provider(owner_id)
            result_data = provider.complete(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg},
                ],
                model=cfg.model_name,
                max_tokens=min(3000, cfg.max_tokens),
                temperature=float(cfg.temperature),
                response_format="json",
            )

            raw = result_data["content"]
            # Handle both array and wrapped-array responses
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                parsed = parsed.get("advisories", list(parsed.values())[0] if parsed else [])

            tokens_each = result_data.get("total_tokens", 0) // max(len(parsed), 1)

            for item in parsed:
                adv = AIPortfolioAdvisoryORM(
                    owner_id=owner_id,
                    advisory_type=item.get("advisory_type", "general"),
                    title=item.get("title", "Portfolio Advisory"),
                    title_ar=item.get("title_ar", ""),
                    summary=item.get("summary", ""),
                    detail=item.get("detail", ""),
                    priority=item.get("priority", "medium"),
                    affected_properties_json=json.dumps(item.get("affected_property_ids", [])),
                    recommended_actions_json=json.dumps(item.get("recommended_actions", [])),
                    estimated_impact_qar=Decimal(str(item["estimated_impact_qar"])) if item.get("estimated_impact_qar") else None,
                    tokens_used=tokens_each,
                    raw_ai_response=raw,
                )
                self.session.add(adv)
                advisories.append(adv)

        except AIProviderError as exc:
            error_msg = str(exc)
        except Exception as exc:
            error_msg = str(exc)
            logger.exception("Portfolio advisory error: %s", exc)

        self._log_usage(owner_id, "portfolio_advisor", result_data, error=error_msg)
        self.session.flush()
        return advisories

    def get_portfolio_advisories(self, owner_id: int, include_dismissed: bool = False, limit: int = 20) -> list[AIPortfolioAdvisoryORM]:
        q = self.session.query(AIPortfolioAdvisoryORM).filter_by(owner_id=owner_id)
        if not include_dismissed:
            q = q.filter_by(is_dismissed=False)
        return q.order_by(AIPortfolioAdvisoryORM.created_at.desc()).limit(limit).all()

    def dismiss_advisory(self, owner_id: int, advisory_id: int) -> bool:
        adv = self.session.query(AIPortfolioAdvisoryORM).filter_by(id=advisory_id, owner_id=owner_id).first()
        if not adv:
            return False
        adv.is_dismissed = True
        adv.dismissed_at = _NOW()
        self.session.flush()
        return True

    #  AI Copilot 

    def create_copilot_session(
        self,
        owner_id: int,
        session_type: str = "general",
        context_entity_type: str | None = None,
        context_entity_id: int | None = None,
    ) -> AICopilotSessionORM:
        session_rec = AICopilotSessionORM(
            owner_id=owner_id,
            session_type=session_type,
            context_entity_type=context_entity_type,
            context_entity_id=context_entity_id,
        )
        self.session.add(session_rec)
        self.session.flush()
        return session_rec

    def get_copilot_sessions(self, owner_id: int, limit: int = 20) -> list[AICopilotSessionORM]:
        return (
            self.session.query(AICopilotSessionORM)
            .filter_by(owner_id=owner_id, is_archived=False)
            .order_by(AICopilotSessionORM.updated_at.desc())
            .limit(limit)
            .all()
        )

    def get_copilot_session(self, owner_id: int, session_id: int) -> AICopilotSessionORM | None:
        return self.session.query(AICopilotSessionORM).filter_by(id=session_id, owner_id=owner_id).first()

    def copilot_chat(
        self,
        owner_id: int,
        session_id: int,
        user_message: str,
    ) -> AICopilotMessageORM:
        """Send a message to the AI Copilot and get a response."""
        session_rec = self.get_copilot_session(owner_id, session_id)
        if not session_rec:
            raise ValueError("Copilot session not found")

        # Save user message
        user_msg_orm = AICopilotMessageORM(
            session_id=session_id,
            owner_id=owner_id,
            role="user",
            content=user_message,
        )
        self.session.add(user_msg_orm)
        self.session.flush()

        # Build conversation history (last 20 messages for context)
        history = (
            self.session.query(AICopilotMessageORM)
            .filter_by(session_id=session_id)
            .order_by(AICopilotMessageORM.id.desc())
            .limit(20)
            .all()
        )
        history.reverse()

        system_prompt = """You are QatariProp AI Copilot — an intelligent assistant for property management in Qatar.
You help with:
- Lease analysis and contract summarization
- Maintenance report generation
- Tenant communication drafting (Arabic & English)
- Financial data explanation
- Report interpretation
- Management recommendations
- Qatar real estate market insights

Be professional, concise, and bilingual when needed. Always be constructive and actionable."""

        messages = [{"role": "system", "content": system_prompt}]
        for msg in history:
            if msg.role in ("user", "assistant"):
                messages.append({"role": msg.role, "content": msg.content})

        result_data: dict = {}
        error_msg: str | None = None
        assistant_content = "عذراً، حدث خطأ في المساعد الذكي. يرجى المحاولة مرة أخرى."

        try:
            provider, cfg = self._get_provider(owner_id)
            result_data = provider.complete(
                messages=messages,
                model=cfg.model_name,
                max_tokens=min(2048, cfg.max_tokens),
                temperature=float(cfg.temperature),
            )
            assistant_content = result_data["content"]
        except AIProviderError as exc:
            error_msg = str(exc)
            assistant_content = f" AI provider error: {exc}\n\nPlease configure your API key in AI Platform Settings."
        except Exception as exc:
            error_msg = str(exc)
            logger.exception("Copilot error: %s", exc)

        # Save assistant response
        assistant_msg = AICopilotMessageORM(
            session_id=session_id,
            owner_id=owner_id,
            role="assistant",
            content=assistant_content,
            prompt_tokens=result_data.get("prompt_tokens", 0),
            completion_tokens=result_data.get("completion_tokens", 0),
            total_tokens=result_data.get("total_tokens", 0),
            model_used=result_data.get("model"),
            response_time_ms=result_data.get("response_time_ms", 0),
        )
        self.session.add(assistant_msg)

        # Update session stats
        session_rec.total_tokens_used += result_data.get("total_tokens", 0)
        session_rec.message_count += 2
        session_rec.updated_at = _NOW()
        if not session_rec.session_title and len(user_message) > 10:
            session_rec.session_title = user_message[:80]

        self._log_usage(owner_id, "copilot", result_data, error=error_msg, reference_id=session_id)
        self.session.flush()
        return assistant_msg

    #  Usage Analytics 

    def get_usage_stats(self, owner_id: int, days: int = 30) -> dict:
        from sqlalchemy import func
        cutoff = _NOW()
        from datetime import timedelta
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

        logs = (
            self.session.query(AIUsageLogORM)
            .filter(AIUsageLogORM.owner_id == owner_id, AIUsageLogORM.created_at >= cutoff)
            .all()
        )

        total_tokens = sum(l.total_tokens for l in logs)
        total_cost = sum(float(l.cost_usd) for l in logs)
        by_feature: dict[str, dict] = {}
        for l in logs:
            f = l.feature
            if f not in by_feature:
                by_feature[f] = {"calls": 0, "tokens": 0, "cost_usd": 0.0}
            by_feature[f]["calls"] += 1
            by_feature[f]["tokens"] += l.total_tokens
            by_feature[f]["cost_usd"] += float(l.cost_usd)

        return {
            "total_calls": len(logs),
            "total_tokens": total_tokens,
            "total_cost_usd": round(total_cost, 4),
            "by_feature": by_feature,
            "period_days": days,
        }
