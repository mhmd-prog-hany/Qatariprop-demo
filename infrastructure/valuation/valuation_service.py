"""
infrastructure/valuation/valuation_service.py
==============================================
Property Valuation Intelligence Suite
"""
from __future__ import annotations

import json
import logging
import secrets
import string
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from infrastructure.database.models.enterprise_expansion_models import (
    ValuationComparableORM,
    ValuationHistoryORM,
    ValuationRequestORM,
)

logger = logging.getLogger(__name__)
_NOW = lambda: datetime.now(UTC).replace(tzinfo=None)


def _gen_ref() -> str:
    chars = string.ascii_uppercase + string.digits
    return "VAL-" + "".join(secrets.choice(chars) for _ in range(8))


class ValuationService:
    """Property Valuation Intelligence — AI-powered market valuation engine."""

    def __init__(self, session: Session):
        self.session = session

    #  Request management 

    def create_valuation(
        self,
        owner_id: int,
        property_id: int | None,
        valuation_purpose: str = "market",
        requested_by_id: int | None = None,
    ) -> ValuationRequestORM:
        req = ValuationRequestORM(
            owner_id=owner_id,
            property_id=property_id,
            reference_code=_gen_ref(),
            valuation_purpose=valuation_purpose,
            status="pending",
            requested_by_id=requested_by_id,
        )
        self.session.add(req)
        self.session.flush()
        return req

    def run_ai_valuation(
        self,
        owner_id: int,
        valuation_id: int,
        property_details: dict,
        ai_service: Any,
    ) -> ValuationRequestORM:
        """Run AI-powered valuation analysis."""
        req = self.session.query(ValuationRequestORM).filter_by(id=valuation_id, owner_id=owner_id).first()
        if not req:
            raise ValueError("Valuation request not found")

        req.status = "processing"
        self.session.flush()

        system_prompt = """You are a certified property valuation expert specializing in the Qatar real estate market.
Provide comprehensive property valuation analysis. Return ONLY valid JSON."""

        prop_json = json.dumps(property_details, indent=2)
        user_msg = f"""Provide a comprehensive property valuation for this Qatar property:

{prop_json}

Return JSON:
{{
  "market_value_qar": <estimated market value in QAR>,
  "rental_value_monthly_qar": <monthly rental value in QAR>,
  "price_per_sqm": <QAR per sqm>,
  "district_avg_price_sqm": <district average QAR/sqm>,
  "appreciation_1y_pct": <1-year appreciation %>,
  "appreciation_3y_pct": <3-year appreciation %>,
  "appreciation_5y_pct": <5-year appreciation %>,
  "gross_rental_yield_pct": <gross yield %>,
  "cap_rate_pct": <capitalization rate %>,
  "investment_yield_pct": <investment yield %>,
  "confidence_score": <0-100>,
  "valuation_rationale": "<detailed rationale, 4-6 sentences>",
  "methodology_notes": "<valuation methodology explanation>",
  "comparable_count": <number of comparables considered>,
  "comparables": [
    {{
      "address": "<comparable address>",
      "district": "<district>",
      "property_type": "<type>",
      "bedrooms": <int>,
      "area_sqm": <number>,
      "sale_price_qar": <number or null>,
      "rental_monthly_qar": <number or null>,
      "price_per_sqm": <number>,
      "distance_km": <number>,
      "similarity_score": <0-100>,
      "transaction_date": "<YYYY-MM-DD>"
    }}
  ]
}}
Include 3-5 comparables."""

        result_data: dict = {}
        try:
            provider, cfg = ai_service._get_provider(owner_id)
            result_data = provider.complete(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg},
                ],
                model=cfg.model_name,
                max_tokens=3000,
                temperature=0.2,
                response_format="json",
            )
            parsed = json.loads(result_data["content"])

            req.market_value_qar = Decimal(str(parsed.get("market_value_qar", 0)))
            req.rental_value_monthly_qar = Decimal(str(parsed.get("rental_value_monthly_qar", 0)))
            req.price_per_sqm = Decimal(str(parsed.get("price_per_sqm", 0))) if parsed.get("price_per_sqm") else None
            req.district_avg_price_sqm = Decimal(str(parsed.get("district_avg_price_sqm", 0))) if parsed.get("district_avg_price_sqm") else None
            req.appreciation_1y_pct = Decimal(str(parsed.get("appreciation_1y_pct", 0))) if parsed.get("appreciation_1y_pct") is not None else None
            req.appreciation_3y_pct = Decimal(str(parsed.get("appreciation_3y_pct", 0))) if parsed.get("appreciation_3y_pct") is not None else None
            req.appreciation_5y_pct = Decimal(str(parsed.get("appreciation_5y_pct", 0))) if parsed.get("appreciation_5y_pct") is not None else None
            req.gross_rental_yield_pct = Decimal(str(parsed.get("gross_rental_yield_pct", 0))) if parsed.get("gross_rental_yield_pct") else None
            req.cap_rate_pct = Decimal(str(parsed.get("cap_rate_pct", 0))) if parsed.get("cap_rate_pct") else None
            req.investment_yield_pct = Decimal(str(parsed.get("investment_yield_pct", 0))) if parsed.get("investment_yield_pct") else None
            req.confidence_score = Decimal(str(parsed.get("confidence_score", 0)))
            req.valuation_rationale = parsed.get("valuation_rationale", "")
            req.methodology_notes = parsed.get("methodology_notes", "")
            req.comparable_count = int(parsed.get("comparable_count", 0))
            req.tokens_used = result_data.get("total_tokens", 0)
            req.ai_raw_response = result_data["content"]
            req.status = "completed"
            req.completed_at = _NOW()

            # Save comparables
            for comp in parsed.get("comparables", []):
                c = ValuationComparableORM(
                    valuation_id=req.id,
                    owner_id=owner_id,
                    comparable_address=comp.get("address", ""),
                    district=comp.get("district"),
                    property_type=comp.get("property_type"),
                    bedrooms=comp.get("bedrooms"),
                    area_sqm=Decimal(str(comp["area_sqm"])) if comp.get("area_sqm") else None,
                    sale_price_qar=Decimal(str(comp["sale_price_qar"])) if comp.get("sale_price_qar") else None,
                    rental_price_monthly_qar=Decimal(str(comp["rental_monthly_qar"])) if comp.get("rental_monthly_qar") else None,
                    price_per_sqm=Decimal(str(comp["price_per_sqm"])) if comp.get("price_per_sqm") else None,
                    distance_km=Decimal(str(comp["distance_km"])) if comp.get("distance_km") else None,
                    similarity_score=Decimal(str(comp.get("similarity_score", 0))),
                )
                if comp.get("transaction_date"):
                    try:
                        c.transaction_date = datetime.strptime(comp["transaction_date"], "%Y-%m-%d")
                    except Exception:
                        pass
                self.session.add(c)

            # Record history snapshot
            self._record_history(owner_id, req)

        except Exception as exc:
            req.status = "failed"
            req.valuation_rationale = f"Valuation failed: {exc}"
            logger.exception("Valuation AI error: %s", exc)

        ai_service._log_usage(owner_id, "valuation", result_data, reference_id=req.id)
        self.session.flush()
        return req

    def _record_history(self, owner_id: int, req: ValuationRequestORM) -> None:
        if not req.property_id:
            return
        # Check for previous valuations to compute change %
        prev = (
            self.session.query(ValuationHistoryORM)
            .filter_by(owner_id=owner_id, property_id=req.property_id)
            .order_by(ValuationHistoryORM.valuation_date.desc())
            .first()
        )
        change_pct = None
        if prev and prev.market_value_qar and req.market_value_qar:
            diff = float(req.market_value_qar) - float(prev.market_value_qar)
            change_pct = Decimal(str(round((diff / float(prev.market_value_qar)) * 100, 3)))

        hist = ValuationHistoryORM(
            owner_id=owner_id,
            property_id=req.property_id,
            valuation_request_id=req.id,
            market_value_qar=req.market_value_qar,
            rental_value_qar=req.rental_value_monthly_qar,
            confidence_score=req.confidence_score,
            value_change_pct=change_pct,
        )
        self.session.add(hist)

    def list_valuations(self, owner_id: int, page: int = 1, page_size: int = 20) -> tuple[list[ValuationRequestORM], int]:
        q = self.session.query(ValuationRequestORM).filter_by(owner_id=owner_id)
        total = q.count()
        items = q.order_by(ValuationRequestORM.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

    def get_valuation(self, owner_id: int, valuation_id: int) -> ValuationRequestORM | None:
        return self.session.query(ValuationRequestORM).filter_by(id=valuation_id, owner_id=owner_id).first()

    def get_property_history(self, owner_id: int, property_id: int) -> list[ValuationHistoryORM]:
        return (
            self.session.query(ValuationHistoryORM)
            .filter_by(owner_id=owner_id, property_id=property_id)
            .order_by(ValuationHistoryORM.valuation_date.asc())
            .all()
        )

    #  Statistical / comparable-sales algorithm 
    # Used when AI is unavailable or as a cross-check against the AI estimate.
    # Based on Qatar real-estate market benchmarks (2024-2025).

    # QAR / sqm baseline by district (median transaction prices)
    _DISTRICT_BENCHMARKS: dict[str, dict] = {
        "the pearl": {"sale": 16500, "rent_monthly_sqm": 95},
        "west bay":  {"sale": 14000, "rent_monthly_sqm": 85},
        "lusail":    {"sale": 12500, "rent_monthly_sqm": 75},
        "al waab":   {"sale": 9800,  "rent_monthly_sqm": 58},
        "al rayyan": {"sale": 8500,  "rent_monthly_sqm": 50},
        "al wakrah": {"sale": 7200,  "rent_monthly_sqm": 42},
        "al khor":   {"sale": 6500,  "rent_monthly_sqm": 38},
        "default":   {"sale": 9000,  "rent_monthly_sqm": 55},
    }

    # Annual appreciation rates by type
    _APPRECIATION: dict[str, dict] = {
        "residential": {"1y": 4.5, "3y": 14.2, "5y": 24.0},
        "commercial":  {"1y": 3.8, "3y": 12.0, "5y": 20.5},
        "villa":       {"1y": 5.2, "3y": 16.0, "5y": 28.0},
        "default":     {"1y": 4.0, "3y": 13.0, "5y": 22.0},
    }

    def run_statistical_valuation(
        self,
        owner_id: int,
        valuation_id: int,
        property_details: dict,
    ) -> ValuationRequestORM:
        """
        Pure statistical comparable-sales valuation.
        No external API required. Uses:
          1. District benchmark prices
          2. Property type multipliers
          3. Floor / age / amenity adjustments
          4. Historical internal transactions (if any)
          5. Weighted average → final estimate
        """
        req = self.session.query(ValuationRequestORM).filter_by(
            id=valuation_id, owner_id=owner_id
        ).first()
        if not req:
            raise ValueError("Valuation request not found")

        req.status = "processing"
        self.session.flush()

        try:
            area_sqm       = float(property_details.get("area_sqm") or 100)
            bedrooms       = int(property_details.get("bedrooms") or 2)
            property_type  = str(property_details.get("property_type") or "residential").lower()
            district       = str(property_details.get("district") or "").lower().strip()
            floor          = int(property_details.get("floor") or 1)
            age_years      = int(property_details.get("age_years") or 5)
            has_parking    = bool(property_details.get("has_parking"))
            has_pool       = bool(property_details.get("has_pool"))
            furnished      = bool(property_details.get("furnished"))

            # 1. Base price per sqm from district
            bench_key = next((k for k in self._DISTRICT_BENCHMARKS if k in district), "default")
            bench     = self._DISTRICT_BENCHMARKS[bench_key]
            base_sale_sqm  = Decimal(str(bench["sale"]))
            base_rent_sqm  = Decimal(str(bench["rent_monthly_sqm"]))

            # 2. Property-type multiplier
            type_mult = {
                "villa": Decimal("1.25"), "commercial": Decimal("1.10"),
                "residential": Decimal("1.00"), "apartment": Decimal("0.95"),
                "studio": Decimal("0.85"),
            }.get(property_type, Decimal("1.00"))

            # 3. Bedroom size adjustment (more bedrooms → slightly lower $/sqm but higher absolute)
            bed_mult = Decimal("1.0") + Decimal("0.02") * max(0, bedrooms - 2)

            # 4. Floor premium (floors 5-15 = +5%, 16+ = +8%, ground = -3%)
            floor_adj = Decimal("1.05") if 5 <= floor <= 15 else (
                Decimal("1.08") if floor > 15 else (
                Decimal("0.97") if floor == 0 else Decimal("1.00")))

            # 5. Age depreciation (1.5% per year, max 20%)
            age_depreciation = Decimal(str(max(0.0, min(0.20, age_years * 0.015))))
            age_mult = Decimal("1.0") - age_depreciation

            # 6. Amenity premium
            amenity_premium = Decimal("0")
            if has_parking: amenity_premium += Decimal("0.03")
            if has_pool:    amenity_premium += Decimal("0.06")
            if furnished:   amenity_premium += Decimal("0.04")
            amenity_mult = Decimal("1.0") + amenity_premium

            # 7. Weighted adjustments
            adjusted_sale_sqm = base_sale_sqm * type_mult * bed_mult * floor_adj * age_mult * amenity_mult
            adjusted_rent_sqm = base_rent_sqm * type_mult * bed_mult * age_mult * amenity_mult

            market_value    = (adjusted_sale_sqm * Decimal(str(area_sqm))).quantize(Decimal("1"))
            monthly_rent    = (adjusted_rent_sqm * Decimal(str(area_sqm))).quantize(Decimal("1"))

            # 8. Pull historical internal comparable transactions
            historical = (
                self.session.query(ValuationComparableORM)
                .filter(
                    ValuationComparableORM.owner_id == owner_id,
                    ValuationComparableORM.property_type == property_type,
                )
                .order_by(ValuationComparableORM.transaction_date.desc())
                .limit(10)
                .all()
            )

            if historical:
                hist_prices = [
                    float(c.price_per_sqm) for c in historical
                    if c.price_per_sqm and float(c.price_per_sqm) > 0
                ]
                if hist_prices:
                    # Blend: 60% statistical + 40% historical average
                    hist_avg = sum(hist_prices) / len(hist_prices)
                    blended_sqm = float(adjusted_sale_sqm) * 0.60 + hist_avg * 0.40
                    market_value = Decimal(str(int(blended_sqm * area_sqm)))

            # 9. Derived metrics
            annual_rent      = monthly_rent * 12
            gross_yield      = (annual_rent / market_value * 100).quantize(Decimal("0.01")) if market_value else Decimal("0")
            cap_rate         = (gross_yield * Decimal("0.75")).quantize(Decimal("0.01"))   # 75% of gross = conservative cap

            app_key = next((k for k in self._APPRECIATION if k in property_type), "default")
            app     = self._APPRECIATION[app_key]

            confidence = min(95, 60 + len(historical) * 3 + (5 if bench_key != "default" else 0))

            # Persist
            req.market_value_qar            = market_value
            req.rental_value_monthly_qar    = monthly_rent
            req.price_per_sqm               = adjusted_sale_sqm.quantize(Decimal("0.01"))
            req.district_avg_price_sqm      = base_sale_sqm
            req.appreciation_1y_pct         = Decimal(str(app["1y"]))
            req.appreciation_3y_pct         = Decimal(str(app["3y"]))
            req.appreciation_5y_pct         = Decimal(str(app["5y"]))
            req.gross_rental_yield_pct      = gross_yield
            req.cap_rate_pct                = cap_rate
            req.investment_yield_pct        = cap_rate
            req.confidence_score            = Decimal(str(confidence))
            req.comparable_count            = len(historical)
            req.valuation_rationale         = (
                f"تقييم إحصائي بالمقارنة السوقية. "
                f"سعر القياس للمنطقة ({bench_key}): {int(base_sale_sqm):,} ر.ق/م². "
                f"بعد تطبيق معاملات النوع والطابق والعمر والمرافق: {int(adjusted_sale_sqm):,} ر.ق/م². "
                f"{'دُمجت مع ' + str(len(historical)) + ' صفقة تاريخية داخلية.' if historical else 'لا توجد بيانات تاريخية داخلية — تقييم معياري.'}"
            )
            req.methodology_notes = (
                "Comparable Sales Method + Adjustment Grid. "
                "Factors: district baseline, property type, bedrooms, floor premium, "
                "age depreciation (1.5%/yr), amenity premium. "
                f"Blend: {'60% statistical + 40% historical' if historical else '100% statistical benchmark'}."
            )
            req.status       = "completed"
            req.completed_at = _NOW()

            self._record_history(owner_id, req)

        except Exception as exc:
            req.status = "failed"
            req.valuation_rationale = f"Statistical valuation failed: {exc}"
            logger.exception("Statistical valuation error: %s", exc)

        self.session.flush()
        return req
