"""
identity/tenant_identity_mapper/mapper.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 13 — Tenant Identity Mapper.
ADDITIVE — zero changes to existing auth/user system.

Maps external SSO identities → QatariProp users/tenants.
Supports:
  - Just-in-time (JIT) provisioning
  - Role mapping from external groups
  - Multi-tenant isolation
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from identity.providers.base_provider import ExternalIdentity, IdentityProvider

logger = logging.getLogger(__name__)


@dataclass
class RoleMappingRule:
    """Maps external group names → QatariProp roles."""
    external_group: str            # e.g. "PropMgr-Admins" (Azure AD group)
    qatariprop_role: str           # e.g. "admin", "manager", "viewer"
    tenant_id: Optional[int] = None  # None = applies to all tenants


@dataclass
class IdentityMapping:
    """Stored mapping: external identity ↔ QatariProp user."""
    external_id:        str
    provider:           str
    email:              str
    qatariprop_user_id: Optional[int]
    tenant_id:          Optional[int]
    roles:              list[str] = field(default_factory=list)
    provisioned:        bool = False    # JIT provisioned
    created_at:         datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    last_seen_at:       datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    def to_dict(self) -> dict:
        return {
            "external_id":        self.external_id,
            "provider":           self.provider,
            "email":              self.email,
            "qatariprop_user_id": self.qatariprop_user_id,
            "tenant_id":          self.tenant_id,
            "roles":              self.roles,
            "provisioned":        self.provisioned,
            "last_seen_at":       self.last_seen_at.isoformat(),
        }


class TenantIdentityMapper:
    """
    Maps external SSO identities to QatariProp users.
    Does NOT modify existing user tables — reads user IDs only.
    Supports JIT provisioning (creating users on first SSO login).
    """

    def __init__(self, jit_provisioning: bool = True):
        self.jit_provisioning   = jit_provisioning
        self._mappings:         dict[tuple[str, str], IdentityMapping] = {}   # (provider, ext_id) → mapping
        self._role_rules:       list[RoleMappingRule] = []
        self._default_roles:    list[str] = ["viewer"]
        # User lookup callback — inject without coupling to user repo
        self._user_lookup_fn    = None   # fn(email) → Optional[int]
        self._user_create_fn    = None   # fn(email, name) → int

    #  Configuration 

    def set_user_lookup(self, fn) -> None:
        """Inject user lookup function (e.g. repo.find_by_email)."""
        self._user_lookup_fn = fn

    def set_user_create(self, fn) -> None:
        """Inject user creation function for JIT provisioning."""
        self._user_create_fn = fn

    def add_role_rule(self, rule: RoleMappingRule) -> None:
        """Add a group → role mapping rule."""
        self._role_rules.append(rule)
        logger.info(
            "[IdentityMapper] Role rule: '%s' → '%s' (tenant=%s)",
            rule.external_group, rule.qatariprop_role, rule.tenant_id,
        )

    def set_default_roles(self, roles: list[str]) -> None:
        self._default_roles = roles

    #  Core Mapping 

    def map_identity_to_user(
        self,
        identity: ExternalIdentity,
        tenant_id: Optional[int] = None,
    ) -> tuple[Optional[int], list[str]]:
        """
        Map an external identity to a QatariProp user ID + roles.
        Returns: (user_id, roles)
        """
        cache_key = (identity.provider.value, identity.external_id)

        # Check cache
        existing = self._mappings.get(cache_key)
        if existing:
            existing.last_seen_at = datetime.now(tz=timezone.utc)
            roles = self._resolve_roles(identity.groups, tenant_id)
            existing.roles = roles
            return existing.qatariprop_user_id, roles

        # Lookup by email in QatariProp
        user_id: Optional[int] = None
        if self._user_lookup_fn:
            try:
                user_id = self._user_lookup_fn(identity.email)
            except Exception as exc:
                logger.warning("[IdentityMapper] User lookup failed for %s: %s", identity.email, exc)

        # JIT provisioning if user not found
        if user_id is None and self.jit_provisioning and self._user_create_fn:
            try:
                user_id = self._user_create_fn(identity.email, identity.display_name)
                logger.info("[IdentityMapper] JIT provisioned user: %s → user_id=%s", identity.email, user_id)
            except Exception as exc:
                logger.error("[IdentityMapper] JIT provisioning failed for %s: %s", identity.email, exc)

        roles = self._resolve_roles(identity.groups, tenant_id)

        # Cache the mapping
        mapping = IdentityMapping(
            external_id=identity.external_id,
            provider=identity.provider.value,
            email=identity.email,
            qatariprop_user_id=user_id,
            tenant_id=tenant_id,
            roles=roles,
            provisioned=(user_id is not None),
        )
        self._mappings[cache_key] = mapping

        logger.info(
            "[IdentityMapper] Mapped %s (%s) → user_id=%s roles=%s",
            identity.email, identity.provider.value, user_id, roles,
        )
        return user_id, roles

    #  Role Resolution 

    def _resolve_roles(
        self,
        external_groups: list[str],
        tenant_id: Optional[int] = None,
    ) -> list[str]:
        """Resolve QatariProp roles from external group memberships."""
        resolved = set(self._default_roles)
        for rule in self._role_rules:
            if rule.tenant_id is not None and rule.tenant_id != tenant_id:
                continue
            if rule.external_group in external_groups:
                resolved.add(rule.qatariprop_role)
        return sorted(resolved)

    #  Queries 

    def get_mapping(self, provider: str, external_id: str) -> Optional[IdentityMapping]:
        return self._mappings.get((provider, external_id))

    def list_mappings(self, tenant_id: Optional[int] = None) -> list[IdentityMapping]:
        if tenant_id is None:
            return list(self._mappings.values())
        return [m for m in self._mappings.values() if m.tenant_id == tenant_id]

    def get_stats(self) -> dict:
        return {
            "total_mappings":    len(self._mappings),
            "jit_provisioning":  self.jit_provisioning,
            "role_rules":        len(self._role_rules),
            "default_roles":     self._default_roles,
            "providers":         list({m.provider for m in self._mappings.values()}),
        }


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_mapper_instance: Optional[TenantIdentityMapper] = None

def get_identity_mapper() -> TenantIdentityMapper:
    global _mapper_instance
    if _mapper_instance is None:
        _mapper_instance = TenantIdentityMapper(jit_provisioning=True)
    return _mapper_instance
