"""
infrastructure/enterprise/white_label/white_label_service.py
=============================================================
White Label Platform — per-tenant branding, domains, theme engine.
Additive — non-destructive. Integrates with existing templates via CSS vars.
"""
from __future__ import annotations

import logging
import secrets
from typing import Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class WhiteLabelService:
    """
    Manages white-label branding, custom domains, and theme configuration
    per company/tenant.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Brand management
    # ------------------------------------------------------------------

    def get_brand(self, company_id: int):
        from infrastructure.database.models.enterprise_models import WhiteLabelBrandORM
        return (
            self._session.query(WhiteLabelBrandORM)
            .filter_by(company_id=company_id, is_active=True)
            .first()
        )

    def create_or_update_brand(self, company_id: int, brand_data: dict) -> dict:
        from infrastructure.database.models.enterprise_models import WhiteLabelBrandORM

        brand = self.get_brand(company_id)
        if brand is None:
            brand = WhiteLabelBrandORM(company_id=company_id, brand_name="")
            self._session.add(brand)

        updatable = [
            "brand_name", "brand_name_ar", "tagline", "tagline_ar",
            "logo_light_url", "logo_dark_url", "logo_icon_url", "favicon_url",
            "color_primary", "color_secondary", "color_accent",
            "color_background", "color_surface", "color_text_primary",
            "color_text_secondary", "color_border", "color_error",
            "color_success", "color_warning",
            "font_heading", "font_body", "font_arabic",
            "company_legal_name", "company_legal_name_ar",
            "footer_text", "copyright_text",
            "email_from_name", "email_from_address", "email_header_color",
            "email_footer_text", "pdf_header_html", "pdf_footer_html",
            "report_cover_image_url", "custom_css",
        ]
        for field in updatable:
            if field in brand_data:
                setattr(brand, field, brand_data[field])

        self._session.flush()
        logger.info("White label brand updated for company_id=%s", company_id)

        return {"success": True, "brand_id": brand.id}

    def get_brand_as_dict(self, company_id: int) -> Optional[dict]:
        brand = self.get_brand(company_id)
        if brand is None:
            return None
        return {
            "brand_name": brand.brand_name,
            "brand_name_ar": brand.brand_name_ar,
            "tagline": brand.tagline,
            "tagline_ar": brand.tagline_ar,
            "logo_light_url": brand.logo_light_url,
            "logo_dark_url": brand.logo_dark_url,
            "logo_icon_url": brand.logo_icon_url,
            "favicon_url": brand.favicon_url,
            "colors": {
                "primary": brand.color_primary,
                "secondary": brand.color_secondary,
                "accent": brand.color_accent,
                "background": brand.color_background,
                "surface": brand.color_surface,
                "text_primary": brand.color_text_primary,
                "text_secondary": brand.color_text_secondary,
                "border": brand.color_border,
                "error": brand.color_error,
                "success": brand.color_success,
                "warning": brand.color_warning,
            },
            "typography": {
                "heading": brand.font_heading,
                "body": brand.font_body,
                "arabic": brand.font_arabic,
            },
            "identity": {
                "legal_name": brand.company_legal_name,
                "legal_name_ar": brand.company_legal_name_ar,
                "footer_text": brand.footer_text,
                "copyright": brand.copyright_text,
            },
            "email": {
                "from_name": brand.email_from_name,
                "from_address": brand.email_from_address,
                "header_color": brand.email_header_color,
                "footer_text": brand.email_footer_text,
            },
            "pdf": {
                "header_html": brand.pdf_header_html,
                "footer_html": brand.pdf_footer_html,
                "cover_image_url": brand.report_cover_image_url,
            },
            "css_variables": brand.to_css_variables(),
        }

    def generate_css_bundle(self, company_id: int) -> str:
        """
        Generate the complete CSS variable bundle for a company's brand.
        Inject into <head> as <style> for white-label theming.
        """
        brand = self.get_brand(company_id)
        if brand is None:
            return ""
        return brand.to_css_variables()

    # ------------------------------------------------------------------
    # Domain management
    # ------------------------------------------------------------------

    def add_domain(
        self,
        company_id: int,
        domain: str,
        domain_type: str = "subdomain",
        is_primary: bool = False,
    ) -> dict:
        from infrastructure.database.models.enterprise_models import WhiteLabelDomainORM

        # Check for existing
        existing = (
            self._session.query(WhiteLabelDomainORM)
            .filter_by(domain=domain)
            .first()
        )
        if existing:
            return {"success": False, "error": f"Domain {domain!r} is already registered."}

        token = secrets.token_urlsafe(24)
        d = WhiteLabelDomainORM(
            company_id=company_id,
            domain=domain,
            domain_type=domain_type,
            is_primary=is_primary,
            verification_token=token,
            is_verified=domain_type == "subdomain",  # subdomains auto-verified
            dns_record_type="CNAME",
            dns_record_value="app.qatariprop.qa",
        )
        self._session.add(d)
        self._session.flush()

        return {
            "success": True,
            "id": d.id,
            "domain": domain,
            "is_verified": d.is_verified,
            "verification_token": token,
            "dns_instructions": (
                f"Add a CNAME record: {domain} → app.qatariprop.qa\n"
                f"Then add TXT record: _qatariprop-verify.{domain} = {token}"
            ) if domain_type == "custom" else None,
        }

    def verify_domain(self, domain_id: int, company_id: int) -> dict:
        """Mark a domain as verified (after DNS validation)."""
        from infrastructure.database.models.enterprise_models import WhiteLabelDomainORM
        from datetime import UTC, datetime
        domain = (
            self._session.query(WhiteLabelDomainORM)
            .filter_by(id=domain_id, company_id=company_id)
            .first()
        )
        if domain is None:
            return {"success": False, "error": "Domain not found."}
        domain.is_verified = True
        domain.verified_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        return {"success": True, "domain": domain.domain}

    def list_domains(self, company_id: int) -> list[dict]:
        from infrastructure.database.models.enterprise_models import WhiteLabelDomainORM
        domains = (
            self._session.query(WhiteLabelDomainORM)
            .filter_by(company_id=company_id)
            .order_by(WhiteLabelDomainORM.is_primary.desc())
            .all()
        )
        return [
            {
                "id": d.id,
                "domain": d.domain,
                "domain_type": d.domain_type,
                "is_primary": d.is_primary,
                "is_verified": d.is_verified,
                "ssl_enabled": d.ssl_enabled,
                "created_at": d.created_at.isoformat(),
            }
            for d in domains
        ]

    def remove_domain(self, domain_id: int, company_id: int) -> bool:
        from infrastructure.database.models.enterprise_models import WhiteLabelDomainORM
        domain = (
            self._session.query(WhiteLabelDomainORM)
            .filter_by(id=domain_id, company_id=company_id)
            .first()
        )
        if domain is None:
            return False
        self._session.delete(domain)
        self._session.flush()
        return True

    def resolve_company_by_domain(self, host: str) -> Optional[int]:
        """
        Reverse-lookup: given a HTTP Host header, return the company_id.
        Used by middleware for domain-based tenant routing.
        """
        from infrastructure.database.models.enterprise_models import WhiteLabelDomainORM
        # Strip port if present
        domain = host.split(":")[0].lower()
        record = (
            self._session.query(WhiteLabelDomainORM)
            .filter_by(domain=domain, is_verified=True)
            .first()
        )
        return record.company_id if record else None

    # ------------------------------------------------------------------
    # Theme management
    # ------------------------------------------------------------------

    def create_theme(
        self,
        company_id: int,
        theme_name: str,
        theme_type: str,
        css_variables: dict,
    ) -> dict:
        from infrastructure.database.models.enterprise_models import WhiteLabelThemeORM
        import json
        theme = WhiteLabelThemeORM(
            company_id=company_id,
            theme_name=theme_name,
            theme_type=theme_type,
            css_variables_json=json.dumps(css_variables),
        )
        self._session.add(theme)
        self._session.flush()
        return {"success": True, "id": theme.id}

    def activate_theme(self, theme_id: int, company_id: int) -> bool:
        from infrastructure.database.models.enterprise_models import WhiteLabelThemeORM
        # Deactivate all themes for company
        self._session.query(WhiteLabelThemeORM).filter_by(company_id=company_id).update({"is_active": False})
        # Activate selected
        theme = (
            self._session.query(WhiteLabelThemeORM)
            .filter_by(id=theme_id, company_id=company_id)
            .first()
        )
        if theme is None:
            return False
        theme.is_active = True
        self._session.flush()
        return True

    def list_themes(self, company_id: int) -> list[dict]:
        from infrastructure.database.models.enterprise_models import WhiteLabelThemeORM
        themes = (
            self._session.query(WhiteLabelThemeORM)
            .filter_by(company_id=company_id)
            .all()
        )
        return [
            {
                "id": t.id,
                "theme_name": t.theme_name,
                "theme_type": t.theme_type,
                "is_active": t.is_active,
                "created_at": t.created_at.isoformat(),
            }
            for t in themes
        ]
