"""
scripts/seed_data_patch.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~
Patches the seed_data run function to use TenantContext.
This is imported and called by seed_data.py's run_seed() — no changes
needed to existing seed data definitions.

The patch wraps each owner's seeding in a proper TenantContext so
all repositories behave correctly (owner_id is injected automatically).
"""
from __future__ import annotations

from infrastructure.multitenancy.context import TenantContext, tenant_scope
from domain.models.enums import UserRole


def seed_with_admin_context(container, fn, *args, **kwargs):
    """Run a seeding function as the admin user (bypasses all tenant filters)."""
    admin = container.user_repository.get_by_username("admin")
    if not admin:
        raise RuntimeError("Admin user must be seeded before other data")
    ctx = TenantContext(
        owner_id=admin.id,
        user_id=admin.id,
        username=admin.username,
        role=UserRole.ADMIN,
        is_admin=True,
    )
    with tenant_scope(ctx):
        return fn(*args, **kwargs)


def seed_with_owner_context(container, owner_id: int, fn, *args, **kwargs):
    """Run a seeding function as a specific owner."""
    owner = container.user_repository.get_by_id(owner_id)
    if not owner:
        raise RuntimeError(f"Owner {owner_id} not found")
    ctx = TenantContext(
        owner_id=owner.id,
        user_id=owner.id,
        username=owner.username,
        role=owner.role,
        is_admin=(owner.role == UserRole.ADMIN),
    )
    with tenant_scope(ctx):
        return fn(*args, **kwargs)
