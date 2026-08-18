"""
presentation/cli/commands/tenant_commands.py
"""
from __future__ import annotations

import typer
from rich.prompt import Confirm, Prompt

from application.dto import TenantCreateDTO
from domain.exceptions import AuthorizationError, TenantNotFoundError
from infrastructure.container import Container
from infrastructure.i18n import get_translator
from presentation.cli.formatters import (
    console,
    format_tenant_detail,
    format_tenant_table,
    print_error,
    print_info,
    print_success,
)

app = typer.Typer(help="Tenant management | إدارة المستأجرين")


def _t(key: str) -> str:
    return get_translator()(key)


def _require_login(c):
    user = c.get_current_user()
    if not user:
        print_error(_t("not_logged_in"))
        raise typer.Exit(1)
    return user


@app.command("list")
def list_tenants(
    search: str | None = typer.Option(None, "--search", "-s"),
    blacklisted: bool = typer.Option(False, "--blacklisted"),
    page: int = typer.Option(1, "--page"),
) -> None:
    """List tenants | قائمة المستأجرين"""
    with Container() as c:
        user = _require_login(c)
        tenants, total = c.tenant_service.list_tenants(
            current_user=user, search=search,
            is_blacklisted=True if blacklisted else None,
            page=page,
        )
        if not tenants:
            print_info(_t("no_tenants"))
            return
        format_tenant_table(tenants, total, page)


@app.command("show")
def show_tenant(tenant_id: int = typer.Argument(...)) -> None:
    """Show tenant details | تفاصيل المستأجر"""
    with Container() as c:
        user = _require_login(c)
        try:
            tenant = c.tenant_service.get_tenant(tenant_id, user)
            format_tenant_detail(tenant)
        except (TenantNotFoundError, AuthorizationError) as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("add")
def add_tenant() -> None:
    """Register a new tenant | تسجيل مستأجر جديد"""
    with Container() as c:
        user = _require_login(c)
        if not (user.is_admin or user.is_owner):
            print_error(_t("permission_denied"))
            raise typer.Exit(1)

        console.print(f"\n[bold cyan] {_t('add_tenant')}[/bold cyan]\n")
        is_corporate = Confirm.ask(_t("corporate_tenant"), default=False)
        first_name = Prompt.ask(f"[cyan]{_t('first_name')}[/cyan]")
        last_name = Prompt.ask(f"[cyan]{_t('last_name')}[/cyan]")
        first_name_ar = Prompt.ask(f"[cyan]{_t('first_name')} (Arabic)[/cyan]", default="")
        last_name_ar = Prompt.ask(f"[cyan]{_t('last_name')} (Arabic)[/cyan]", default="")
        national_id = Prompt.ask(f"[cyan]{_t('national_id')}[/cyan]")
        phone = Prompt.ask(f"[cyan]{_t('phone')}[/cyan]")
        email = Prompt.ask(f"[cyan]{_t('email')}[/cyan]", default="")
        whatsapp = Prompt.ask("[cyan]WhatsApp[/cyan]", default="")
        nationality = Prompt.ask(f"[cyan]{_t('nationality')} (ISO code)[/cyan]", default="QA")
        occupation = Prompt.ask(f"[cyan]{_t('occupation')}[/cyan]", default="")
        employer_name = Prompt.ask(f"[cyan]{_t('employer')}[/cyan]", default="")
        company_name = ""
        if is_corporate:
            company_name = Prompt.ask(f"[cyan]{_t('company_name')}[/cyan]", default="")

        try:
            dto = TenantCreateDTO(
                first_name=first_name, last_name=last_name,
                first_name_ar=first_name_ar, last_name_ar=last_name_ar,
                national_id=national_id, phone=phone, email=email, whatsapp=whatsapp,
                nationality=nationality, occupation=occupation, employer_name=employer_name,
                is_corporate=is_corporate, company_name=company_name,
            )
            tenant = c.tenant_service.create_tenant(dto, user)
            print_success(f"{_t('tenant_created')}: [bold]{tenant.full_name}[/bold] ([cyan]{tenant.reference_code}[/cyan])")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("blacklist")
def blacklist_tenant(
    tenant_id: int = typer.Argument(...),
    reason: str = typer.Option(..., "--reason", "-r"),
) -> None:
    """Blacklist a tenant (admin only) | حظر مستأجر"""
    with Container() as c:
        user = _require_login(c)
        try:
            tenant = c.tenant_service.blacklist_tenant(tenant_id, reason, user)
            print_success(f"Tenant {tenant.full_name} blacklisted.")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)
