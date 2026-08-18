"""
presentation/cli/commands/contract_commands.py
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import typer
from rich.prompt import Confirm, Prompt

from application.dto import ContractCreateDTO, ContractRenewDTO, ContractTerminateDTO
from domain.models.enums import TerminationReason
from infrastructure.container import Container
from infrastructure.i18n import get_translator
from presentation.cli.formatters import (
    console,
    format_contract_table,
    print_error,
    print_info,
    print_success,
)

app = typer.Typer(help="Contract management | إدارة العقود")


def _t(key: str) -> str:
    return get_translator()(key)


def _require_login(c):
    user = c.get_current_user()
    if not user:
        print_error(_t("not_logged_in"))
        raise typer.Exit(1)
    return user


@app.command("list")
def list_contracts(
    status: str | None = typer.Option(None, "--status", "-s"),
    property_id: int | None = typer.Option(None, "--property"),
    tenant_id: int | None = typer.Option(None, "--tenant"),
    page: int = typer.Option(1, "--page"),
) -> None:
    """List contracts | قائمة العقود"""
    with Container() as c:
        user = _require_login(c)
        contracts, total = c.contract_service.list_contracts(
            current_user=user, property_id=property_id,
            tenant_id=tenant_id, status=status, page=page,
        )
        if not contracts:
            print_info(_t("no_contracts"))
            return
        format_contract_table(contracts, total)


@app.command("create")
def create_contract() -> None:
    """Create a new rental contract | إنشاء عقد إيجار"""
    with Container() as c:
        user = _require_login(c)
        if not (user.is_admin or user.is_owner):
            print_error(_t("permission_denied"))
            raise typer.Exit(1)

        console.print(f"\n[bold cyan] {_t('create_contract')}[/bold cyan]\n")
        property_id = int(Prompt.ask("Property ID"))
        tenant_id = int(Prompt.ask("Tenant ID"))
        owner_id = user.id if user.is_owner else int(Prompt.ask("Owner ID", default=str(user.id)))
        start_str = Prompt.ask(f"{_t('start_date')} (YYYY-MM-DD)")
        end_str = Prompt.ask(f"{_t('end_date')} (YYYY-MM-DD)")
        start_date = date.fromisoformat(start_str)
        end_date = date.fromisoformat(end_str)
        monthly_rent = Decimal(Prompt.ask(f"{_t('monthly_rent')} (QAR)"))
        security_deposit = Decimal(Prompt.ask(f"{_t('security_deposit')} (QAR)", default="0"))
        grace_period = int(Prompt.ask(f"{_t('grace_period')} (days)", default="5"))
        late_fee_pct = Decimal(Prompt.ask(f"{_t('late_fee')} %", default="5.0"))
        auto_renew = Confirm.ask(f"{_t('auto_renew')}?", default=False)

        try:
            dto = ContractCreateDTO(
                property_id=property_id, tenant_id=tenant_id, owner_id=owner_id,
                start_date=start_date, end_date=end_date,
                monthly_rent=monthly_rent, security_deposit=security_deposit,
                grace_period_days=grace_period, late_fee_percentage=late_fee_pct,
                auto_renew=auto_renew,
            )
            contract = c.contract_service.create_contract(dto, user)
            if Confirm.ask("Activate contract now?", default=True):
                contract = c.contract_service.activate_contract(contract.id, user)
            print_success(f"{_t('contract_created')}: [bold]{contract.contract_number}[/bold]")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("activate")
def activate_contract(contract_id: int = typer.Argument(...)) -> None:
    """Activate a contract | تفعيل عقد"""
    with Container() as c:
        user = _require_login(c)
        try:
            contract = c.contract_service.activate_contract(contract_id, user)
            print_success(f"{_t('contract_activated')}: {contract.contract_number}")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("terminate")
def terminate_contract(contract_id: int = typer.Argument(...)) -> None:
    """Terminate a contract | إنهاء عقد"""
    with Container() as c:
        user = _require_login(c)
        console.print(f"\n[bold red] {_t('terminate_contract')} #{contract_id}[/bold red]\n")
        console.print("[bold]Termination reasons:[/bold]")
        for i, r in enumerate(TerminationReason, 1):
            console.print(f"  {i}. {r.label_en} / {r.label_ar}")
        reason_idx = int(Prompt.ask("Select reason", default="1")) - 1
        reason = list(TerminationReason)[reason_idx]
        notes = Prompt.ask("Notes", default="")
        eff_date_str = Prompt.ask("Effective date (YYYY-MM-DD or Enter for today)", default="")
        eff_date = date.fromisoformat(eff_date_str) if eff_date_str else None
        if not Confirm.ask(f"[red]{_t('are_you_sure')}[/red]", default=False):
            print_info(_t("operation_cancelled"))
            return
        try:
            contract = c.contract_service.terminate_contract(
                contract_id, ContractTerminateDTO(reason=reason, notes=notes, effective_date=eff_date), user
            )
            print_success(f"{_t('contract_terminated')}: {contract.contract_number}")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("renew")
def renew_contract(contract_id: int = typer.Argument(...)) -> None:
    """Renew a contract | تجديد عقد"""
    with Container() as c:
        user = _require_login(c)
        start_str = Prompt.ask(f"New {_t('start_date')} (YYYY-MM-DD)")
        end_str = Prompt.ask(f"New {_t('end_date')} (YYYY-MM-DD)")
        rent_str = Prompt.ask(f"New {_t('monthly_rent')} (Enter to keep current)", default="")
        deposit_str = Prompt.ask(f"New {_t('security_deposit')} (Enter to keep current)", default="")
        try:
            dto = ContractRenewDTO(
                new_start_date=date.fromisoformat(start_str),
                new_end_date=date.fromisoformat(end_str),
                new_monthly_rent=Decimal(rent_str) if rent_str else None,
                new_security_deposit=Decimal(deposit_str) if deposit_str else None,
            )
            old, new = c.contract_service.renew_contract(contract_id, dto, user)
            print_success(f"{_t('contract_renewed')}: {old.contract_number} → {new.contract_number}")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("expiring")
def expiring_contracts(
    days: int = typer.Option(30, "--days", "-d"),
) -> None:
    """Show contracts expiring soon | عقود تنتهي قريباً"""
    with Container() as c:
        _require_login(c)
        contracts = c.contract_service.get_expiring_soon(days=days)
        if not contracts:
            print_info(f"No contracts expiring in the next {days} days")
            return
        format_contract_table(contracts, len(contracts))
        print_info(f" {len(contracts)} contract(s) expiring within {days} days")
