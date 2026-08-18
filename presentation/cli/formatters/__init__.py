"""
presentation/cli/formatters/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Rich-based formatters for beautiful terminal output.
منسّقات Rich للإخراج الجميل في المحطة الطرفية.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from domain.models.contract import Contract
from domain.models.enums import (
    ContractStatus,
    MaintenancePriority,
    MaintenanceStatus,
    PaymentStatus,
    PropertyStatus,
)
from domain.models.maintenance import MaintenanceRequest
from domain.models.payment import Payment
from domain.models.property import Property
from domain.models.tenant import Tenant
from infrastructure.i18n import get_translator

console = Console()


def _t(key: str) -> str:
    return get_translator()(key)


def _money(amount: Decimal, currency: str = "QAR") -> str:
    return f"{currency} {amount:,.2f}"


def _date(d: date | None) -> str:
    if d is None:
        return "—"
    return d.strftime("%d/%m/%Y")


def _dt(d: datetime | None) -> str:
    if d is None:
        return "—"
    return d.strftime("%d/%m/%Y %H:%M")


def _status_color(status: str, mapping: dict[str, str]) -> str:
    return mapping.get(status, "white")


# ---------------------------------------------------------------------------
# Success / Error / Info messages
# ---------------------------------------------------------------------------


def print_success(message: str) -> None:
    console.print(f"[bold green][/bold green] {message}")


def print_error(message: str) -> None:
    console.print(f"[bold red] {_t('error')}:[/bold red] {message}")


def print_warning(message: str) -> None:
    console.print(f"[bold yellow] {_t('warning')}:[/bold yellow] {message}")


def print_info(message: str) -> None:
    console.print(f"[bold cyan]ℹ[/bold cyan] {message}")  # noqa: RUF001


def print_section(title: str) -> None:
    console.rule(f"[bold cyan]{title}[/bold cyan]")


# ---------------------------------------------------------------------------
# Property formatters
# ---------------------------------------------------------------------------


def format_property_table(properties: list[Property], total: int, page: int = 1) -> None:
    """Render a paginated property list as a Rich table."""
    t = get_translator()
    table = Table(
        title=f"[bold]{t('property_list')}[/bold]",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold cyan",
        row_styles=["", "dim"],
    )

    table.add_column(t("id"), style="dim", width=5, justify="right")
    table.add_column(t("reference_code"), style="cyan", width=16)
    table.add_column(t("property_name"), width=28)
    table.add_column(t("property_type"), width=12)
    table.add_column(t("property_status"), width=14)
    table.add_column(t("monthly_rent"), justify="right", width=16)
    table.add_column(t("bedrooms"), justify="center", width=5)
    table.add_column(t("zone"), width=14)

    status_colors = {s.value: s.color for s in PropertyStatus}

    for prop in properties:
        status_color = status_colors.get(prop.status.value, "white")
        status_label = prop.status.label_ar if t.is_arabic() else prop.status.label_en
        ptype = prop.property_type.label_ar if t.is_arabic() else prop.property_type.label_en
        name = prop.display_name(t.locale)

        table.add_row(
            str(prop.id),
            prop.reference_code,
            name[:27],
            ptype,
            f"[{status_color}]{status_label}[/{status_color}]",
            _money(prop.monthly_rent.amount, prop.monthly_rent.currency),
            str(prop.bedrooms) if prop.bedrooms > 0 else "—",
            prop.address.zone[:13] if prop.address.zone else "—",
        )

    console.print(table)
    console.print(
        f"[dim]{_t('page')} {page} — {_t('total')}: {total} {_t('properties')}[/dim]"
    )


def format_property_detail(prop: Property) -> None:
    """Render full property details as a Rich panel."""
    t = get_translator()
    name = prop.display_name(t.locale)
    status_color = {s.value: s.color for s in PropertyStatus}.get(prop.status.value, "white")
    status_label = prop.status.label_ar if t.is_arabic() else prop.status.label_en
    ptype = prop.property_type.label_ar if t.is_arabic() else prop.property_type.label_en

    lines = [
        f"[bold]{t('reference_code')}:[/bold] [cyan]{prop.reference_code}[/cyan]",
        f"[bold]{t('property_name')}:[/bold] {name}",
        f"[bold]{t('property_type')}:[/bold] {ptype}",
        f"[bold]{t('property_status')}:[/bold] [{status_color}]{status_label}[/{status_color}]",
        "",
        f"[bold]{t('monthly_rent')}:[/bold] [green]{prop.monthly_rent}[/green]",
        f"[bold]{t('security_deposit')}:[/bold] {prop.security_deposit}",
        "",
        f"[bold]{t('bedrooms')}:[/bold] {prop.bedrooms}  "
        f"[bold]{t('bathrooms')}:[/bold] {prop.bathrooms}  "
        f"[bold]{t('area_sqm')}:[/bold] {prop.area_sqm:,.0f} m²",
        f"[bold]{t('furnishing')}:[/bold] "
        f"{prop.furnishing_status.label_ar if t.is_arabic() else prop.furnishing_status.label_en}",
        "",
        f"[bold]{t('zone')}:[/bold] {prop.address.zone or '—'}  "
        f"[bold]{t('city')}:[/bold] {prop.address.city}",
        f"[bold]{t('floor')}:[/bold] {prop.floor_number or '—'}",
        "",
    ]

    features = []
    if prop.has_pool:
        features.append(" Pool")
    if prop.has_gym:
        features.append(" Gym")
    if prop.has_elevator:
        features.append(" Elevator")
    if prop.has_balcony:
        features.append(" Balcony")
    if prop.has_garden:
        features.append(" Garden")
    if prop.pets_allowed:
        features.append(" Pets OK")
    if features:
        lines.append(f"[bold]Features:[/bold] {' • '.join(features)}")

    if prop.description:
        lines.append(f"\n[bold]{t('description')}:[/bold]\n{prop.description}")

    lines.append(f"\n[dim]{t('created_at')}: {_dt(prop.created_at)}[/dim]")

    console.print(
        Panel(
            "\n".join(lines),
            title=f"[bold cyan]{t('property_details')}: {name}[/bold cyan]",
            border_style="cyan",
            padding=(1, 2),
        )
    )


# ---------------------------------------------------------------------------
# Tenant formatters
# ---------------------------------------------------------------------------


def format_tenant_table(tenants: list[Tenant], total: int, page: int = 1) -> None:
    t = get_translator()
    table = Table(
        title=f"[bold]{t('tenant_list')}[/bold]",
        box=box.ROUNDED,
        header_style="bold cyan",
    )
    table.add_column(t("id"), style="dim", width=5, justify="right")
    table.add_column(t("reference_code"), style="cyan", width=16)
    table.add_column(t("full_name"), width=25)
    table.add_column(t("national_id"), width=15)
    table.add_column(t("phone"), width=16)
    table.add_column(t("nationality"), width=12)
    table.add_column(t("blacklisted"), width=10, justify="center")

    for tenant in tenants:
        name = tenant.display_name(t.locale)
        table.add_row(
            str(tenant.id), tenant.reference_code, name[:24],
            tenant.national_id, tenant.contact.phone,
            tenant.nationality,
            "[red] Blacklisted[/red]" if tenant.is_blacklisted else "[dim]—[/dim]",
        )

    console.print(table)
    console.print(f"[dim]{_t('total')}: {total} {_t('tenants')}[/dim]")


def format_tenant_detail(tenant: Tenant) -> None:
    t = get_translator()
    name = tenant.display_name(t.locale)
    lines = [
        f"[bold]{t('reference_code')}:[/bold] [cyan]{tenant.reference_code}[/cyan]",
        f"[bold]{t('full_name')}:[/bold] {name}",
        f"[bold]{t('national_id')}:[/bold] {tenant.national_id}",
        f"[bold]{t('phone')}:[/bold] {tenant.contact.phone}",
        f"[bold]{t('email')}:[/bold] {tenant.contact.email or '—'}",
        f"[bold]{t('nationality')}:[/bold] {tenant.nationality}",
        f"[bold]{t('occupation')}:[/bold] {tenant.occupation or '—'}",
        f"[bold]{t('employer')}:[/bold] {tenant.employer_name or '—'}",
    ]
    if tenant.is_corporate:
        lines.append(f"[bold]{t('company_name')}:[/bold] {tenant.company_name}")
    if tenant.is_blacklisted:
        lines.append(f"\n[bold red] {t('blacklisted').upper()}[/bold red]: {tenant.blacklist_reason}")
    lines.append(f"\n[dim]{t('created_at')}: {_dt(tenant.created_at)}[/dim]")
    console.print(Panel("\n".join(lines), title=f"[bold cyan]{t('tenant_details')}: {name}[/bold cyan]",
                        border_style="cyan", padding=(1, 2)))


# ---------------------------------------------------------------------------
# Contract formatters
# ---------------------------------------------------------------------------


def format_contract_table(contracts: list[Contract], total: int) -> None:
    t = get_translator()
    table = Table(title=f"[bold]{t('contract_list')}[/bold]", box=box.ROUNDED, header_style="bold cyan")
    table.add_column(t("id"), style="dim", width=5, justify="right")
    table.add_column(t("contract_number"), style="cyan", width=18)
    table.add_column(t("contract_status"), width=16)
    table.add_column(t("start_date"), width=12)
    table.add_column(t("end_date"), width=12)
    table.add_column(t("monthly_rent"), justify="right", width=16)
    table.add_column(t("days_remaining"), justify="right", width=14)

    status_colors = {s.value: s.color for s in ContractStatus}
    for c in contracts:
        sc = status_colors.get(c.status.value, "white")
        sl = c.status.label_ar if t.is_arabic() else c.status.label_en
        dr = c.days_remaining
        dr_str = f"[red]{dr}[/red]" if dr < 0 else (f"[yellow]{dr}[/yellow]" if dr < 30 else str(dr))
        table.add_row(str(c.id), c.contract_number, f"[{sc}]{sl}[/{sc}]",
                      _date(c.start_date), _date(c.end_date),
                      _money(c.monthly_rent.amount, c.monthly_rent.currency), dr_str)

    console.print(table)
    console.print(f"[dim]{_t('total')}: {total} {_t('contracts')}[/dim]")


# ---------------------------------------------------------------------------
# Payment formatters
# ---------------------------------------------------------------------------


def format_payment_table(payments: list[Payment], total: int) -> None:
    t = get_translator()
    table = Table(title=f"[bold]{t('payment_list')}[/bold]", box=box.ROUNDED, header_style="bold cyan")
    table.add_column(t("id"), style="dim", width=5, justify="right")
    table.add_column(t("transaction_ref"), style="cyan", width=18)
    table.add_column(t("property_status"), width=12)
    table.add_column(t("amount_due"), justify="right", width=16)
    table.add_column(t("amount_paid"), justify="right", width=16)
    table.add_column(t("outstanding"), justify="right", width=16)
    table.add_column(t("due_date"), width=12)
    table.add_column(t("overdue"), justify="center", width=10)

    status_colors = {s.value: s.color for s in PaymentStatus}
    for p in payments:
        sc = status_colors.get(p.status.value, "white")
        sl = p.status.label_ar if t.is_arabic() else p.status.label_en
        overdue_str = f"[red]{p.days_overdue}d[/red]" if p.days_overdue > 0 else "[dim]—[/dim]"
        table.add_row(
            str(p.id), p.reference_number, f"[{sc}]{sl}[/{sc}]",
            _money(p.amount_due.amount, p.amount_due.currency),
            _money(p.amount_paid.amount, p.amount_paid.currency),
            _money(p.amount_outstanding.amount, p.amount_due.currency),
            _date(p.due_date), overdue_str,
        )
    console.print(table)
    console.print(f"[dim]{_t('total')}: {total} {_t('payments')}[/dim]")


# ---------------------------------------------------------------------------
# Maintenance formatters
# ---------------------------------------------------------------------------


def format_maintenance_table(requests: list[MaintenanceRequest], total: int) -> None:
    t = get_translator()
    table = Table(title=f"[bold]{t('maintenance_list')}[/bold]", box=box.ROUNDED, header_style="bold cyan")
    table.add_column(t("id"), style="dim", width=5, justify="right")
    table.add_column(t("transaction_ref"), style="cyan", width=16)
    table.add_column(t("priority"), width=10)
    table.add_column(t("contract_status"), width=14)
    table.add_column(t("category"), width=14)
    table.add_column("Title", width=28)
    table.add_column(t("assign_to"), width=18)
    table.add_column(t("days_open"), justify="right", width=10)

    prio_colors = {p.value: p.color for p in MaintenancePriority}
    stat_colors = {s.value: s.color for s in MaintenanceStatus}
    for r in requests:
        pc = prio_colors.get(r.priority.value, "white")
        sc = stat_colors.get(r.status.value, "white")
        pl = r.priority.label_ar if t.is_arabic() else r.priority.label_en
        sl = r.status.label_ar if t.is_arabic() else r.status.label_en
        cl = r.category.label_ar if t.is_arabic() else r.category.label_en
        title = (r.title_ar if t.is_arabic() and r.title_ar else r.title)[:27]
        table.add_row(
            str(r.id), r.reference_number, f"[{pc}]{pl}[/{pc}]",
            f"[{sc}]{sl}[/{sc}]", cl, title,
            r.assigned_to_name[:17] or "—", str(r.days_open),
        )
    console.print(table)
    console.print(f"[dim]{_t('total')}: {total} {_t('maintenance')}[/dim]")


# ---------------------------------------------------------------------------
# Dashboard formatter
# ---------------------------------------------------------------------------


def format_dashboard(summary: dict) -> None:
    t = get_translator()
    console.print()
    console.rule(f"[bold cyan]{'لوحة القيادة' if t.is_arabic() else 'QatariProp Dashboard'}[/bold cyan]")

    # Stats row
    stats = [
        Panel(f"[bold green]{summary['total_properties']}[/bold green]\n[dim]{t('total_properties')}[/dim]",
              border_style="green"),
        Panel(f"[bold blue]{summary['occupied_properties']}[/bold blue]\n[dim]{t('occupied')}[/dim]",
              border_style="blue"),
        Panel(f"[bold cyan]{summary['available_properties']}[/bold cyan]\n[dim]{t('available')}[/dim]",
              border_style="cyan"),
        Panel(f"[bold yellow]{summary['occupancy_rate']}%[/bold yellow]\n[dim]{t('occupancy_rate')}[/dim]",
              border_style="yellow"),
    ]
    console.print(Columns(stats, equal=True, expand=True))

    # Financial row
    fin = [
        Panel(f"[bold green]{summary['month_collected']}[/bold green]\n[dim]{t('this_month')} {t('collected')}[/dim]",
              border_style="green"),
        Panel(f"[bold red]{summary['total_overdue']}[/bold red]\n[dim]{t('overdue')} ({summary['overdue_count']})[/dim]",
              border_style="red"),
        Panel(f"[bold yellow]{summary['expiring_contracts_count']}[/bold yellow]\n[dim]{t('expiring_soon')}[/dim]",
              border_style="yellow"),
        Panel(f"[bold magenta]{summary['open_maintenance_count']}[/bold magenta]\n[dim]{t('open_requests')}[/dim]",
              border_style="magenta"),
    ]
    console.print(Columns(fin, equal=True, expand=True))
    console.print(f"\n[dim]As of: {summary['as_of']}[/dim]")
