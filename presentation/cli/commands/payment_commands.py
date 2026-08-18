"""
presentation/cli/commands/payment_commands.py
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import typer
from rich.prompt import Confirm, Prompt

from application.dto import PaymentRecordDTO
from domain.models.enums import PaymentMethod
from infrastructure.container import Container
from infrastructure.i18n import get_translator
from presentation.cli.formatters import (
    console,
    format_payment_table,
    print_error,
    print_info,
    print_success,
)

app = typer.Typer(help="Payment management | إدارة المدفوعات")


def _t(key: str) -> str:
    return get_translator()(key)


def _require_login(c):
    user = c.get_current_user()
    if not user:
        print_error(_t("not_logged_in"))
        raise typer.Exit(1)
    return user


@app.command("list")
def list_payments(
    contract_id: int | None = typer.Option(None, "--contract"),
    tenant_id: int | None = typer.Option(None, "--tenant"),
    status: str | None = typer.Option(None, "--status", "-s"),
    page: int = typer.Option(1, "--page"),
) -> None:
    """List payments | قائمة المدفوعات"""
    with Container() as c:
        user = _require_login(c)
        payments, total = c.payment_service.list_payments(
            current_user=user, contract_id=contract_id,
            tenant_id=tenant_id, status=status, page=page,
        )
        if not payments:
            print_info(_t("no_payments"))
            return
        format_payment_table(payments, total)


@app.command("collect")
def collect_payment(
    payment_id: int = typer.Argument(..., help="Payment record ID"),
) -> None:
    """Record a rent payment | تسجيل دفعة إيجار"""
    with Container() as c:
        user = _require_login(c)
        payment = c.payment_service.get_payment(payment_id, user)

        console.print(f"\n[bold cyan] {_t('record_payment')} #{payment_id}[/bold cyan]")
        console.print(f"[dim]Outstanding: {payment.amount_outstanding}[/dim]\n")

        amount = Decimal(Prompt.ask(f"{_t('amount_paid')} ({payment.amount_due.currency})",
                                    default=str(payment.amount_outstanding.amount)))

        console.print(f"\n[bold]{_t('payment_method')}:[/bold]")
        for i, m in enumerate(PaymentMethod, 1):
            console.print(f"  {i}. {m.label_en} / {m.label_ar}")
        method_idx = int(Prompt.ask("Select", default="1")) - 1
        method = list(PaymentMethod)[method_idx]

        ref = Prompt.ask(f"{_t('transaction_ref')}", default="")
        notes = Prompt.ask(f"{_t('notes')}", default="")
        pay_date_str = Prompt.ask(f"{_t('payment_date')} (YYYY-MM-DD)", default=str(date.today()))

        try:
            dto = PaymentRecordDTO(
                amount=amount, payment_method=method,
                payment_date=date.fromisoformat(pay_date_str),
                transaction_reference=ref, notes=notes,
            )
            updated = c.payment_service.record_payment(payment_id, dto, user)
            print_success(f"{_t('payment_recorded')}: {updated.reference_number} — Status: {updated.status.label_en}")

            # Send notification
            tenant = c.tenant_repository.get_by_id(updated.tenant_id)
            if tenant:
                c.notification_service.notify_payment_received(
                    tenant_name=tenant.display_name(),
                    tenant_phone=tenant.contact.whatsapp_number,
                    amount=str(money_of(amount, updated.amount_due.currency)),
                    reference=updated.reference_number,
                    property_name=f"Property #{updated.property_id}",
                )
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


def money_of(amount, currency):
    from domain.value_objects.money import Money
    return Money.of(amount, currency)


@app.command("overdue")
def overdue_payments() -> None:
    """List overdue payments | المدفوعات المتأخرة"""
    with Container() as c:
        user = _require_login(c)
        payments = c.payment_service.get_overdue_payments(user)
        if not payments:
            print_info("No overdue payments ")
            return
        format_payment_table(payments, len(payments))
        console.print(f"[bold red] {len(payments)} overdue payment(s)[/bold red]")


@app.command("apply-late-fees")
def apply_late_fees() -> None:
    """Apply late fees to overdue payments (admin) | تطبيق غرامات التأخير"""
    with Container() as c:
        user = _require_login(c)
        if not Confirm.ask("Apply late fees to all overdue payments?", default=False):
            print_info(_t("operation_cancelled"))
            return
        try:
            applied = c.payment_service.apply_late_fees(user)
            print_success(f"Late fees applied to {len(applied)} payment(s)")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("generate-invoices")
def generate_invoices(contract_id: int = typer.Argument(...)) -> None:
    """Generate rent invoices for a contract | توليد فواتير الإيجار"""
    with Container() as c:
        user = _require_login(c)
        try:
            payments = c.payment_service.generate_rent_invoices(contract_id, user)
            print_success(f"{_t('invoices_generated')}: {len(payments)} invoices created")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("statement")
def tenant_statement(
    tenant_id: int = typer.Argument(...),
    from_date: str | None = typer.Option(None, "--from"),
    to_date: str | None = typer.Option(None, "--to"),
) -> None:
    """Tenant financial statement | كشف حساب المستأجر"""
    with Container() as c:
        _require_login(c)
        d_from = date.fromisoformat(from_date) if from_date else None
        d_to = date.fromisoformat(to_date) if to_date else None
        stmt = c.payment_service.get_tenant_statement(tenant_id, d_from, d_to)

        console.print(f"\n[bold cyan]{_t('tenant_statement')} — ID: {tenant_id}[/bold cyan]\n")
        console.print(f"[bold]{_t('total_collected')}:[/bold] [green]{stmt['total_paid']}[/green]")
        console.print(f"[bold]{_t('total_outstanding')}:[/bold] [red]{stmt['total_outstanding']}[/red]")
        console.print(f"[bold]Late Fees:[/bold] {stmt['total_late_fees']}")
        console.print(f"[dim]Total Records: {stmt['total_records']}[/dim]")
