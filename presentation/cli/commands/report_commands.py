"""
presentation/cli/commands/report_commands.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
CLI commands for financial reports and analytics.
أوامر CLI للتقارير المالية والتحليلات.
"""

from __future__ import annotations

from datetime import date

import typer
from rich import box
from rich.table import Table

from infrastructure.container import Container
from infrastructure.i18n import get_translator
from presentation.cli.formatters import (
    console,
    print_error,
    print_section,
)

app = typer.Typer(help="Financial reports & analytics | التقارير المالية")


def _t(key: str) -> str:
    return get_translator()(key)


def _require_login(c: Container):
    user = c.get_current_user()
    if not user:
        print_error(_t("not_logged_in"))
        raise typer.Exit(1)
    return user


def _fmt_money(m) -> str:
    return f"{m.currency} {m.amount:,.2f}"


# ---------------------------------------------------------------------------
# Income Report
# ---------------------------------------------------------------------------


@app.command("income")
def income_report(
    from_date: str | None = typer.Option(None, "--from", "-f", help="YYYY-MM-DD"),
    to_date: str | None = typer.Option(None, "--to", "-t", help="YYYY-MM-DD"),
    currency: str = typer.Option("QAR", "--currency", "-c"),
) -> None:
    """Income statement report | تقرير الدخل"""
    with Container() as c:
        user = _require_login(c)
        owner_id = user.id if user.is_owner else None

        today = date.today()
        d_from = date.fromisoformat(from_date) if from_date else date(today.year, today.month, 1)
        d_to = date.fromisoformat(to_date) if to_date else today

        summary = c.report_service.financial_summary(
            date_from=d_from, date_to=d_to,
            owner_id=owner_id, currency=currency,
        )

        print_section(_t("income_report"))

        table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
        table.add_column("Metric", style="bold cyan", width=30)
        table.add_column("Amount", justify="right", width=20)

        table.add_row(
            f"[dim]{_t('period')}[/dim]",
            f"[dim]{d_from} → {d_to}[/dim]",
        )
        table.add_row("", "")
        table.add_row(
            f" {_t('total_rent_collected')}",
            f"[green]{_fmt_money(summary['total_rent_collected'])}[/green]",
        )
        table.add_row(
            " Deposits Received",
            f"[green]{_fmt_money(summary['total_deposits_received'])}[/green]",
        )
        table.add_row(
            " Late Fees",
            f"[yellow]{_fmt_money(summary['total_late_fees'])}[/yellow]",
        )
        table.add_row(
            " Other Income",
            f"[green]{_fmt_money(summary['total_other_income'])}[/green]",
        )
        table.add_row("", "")
        table.add_row(
            f"[bold] {_t('total_income')}[/bold]",
            f"[bold green]{_fmt_money(summary['total_income'])}[/bold green]",
        )
        table.add_row(
            f"[bold] {_t('total_expenses')}[/bold]",
            f"[bold red]{_fmt_money(summary['total_expenses'])}[/bold red]",
        )
        table.add_row("", "")
        table.add_row(
            f"[bold] {_t('net_income')}[/bold]",
            f"[bold yellow]{_fmt_money(summary['net_income'])}[/bold yellow]",
        )
        table.add_row("", "")
        table.add_row(
            f"[red] {_t('overdue_payments')} ({summary['overdue_count']})[/red]",
            f"[red]{_fmt_money(summary['total_overdue'])}[/red]",
        )

        console.print(table)
        console.print(
            f"\n[dim]{_t('total_properties')}: {summary['total_properties']} | "
            f"{_t('occupancy_rate')}: {summary['occupancy_rate']}%[/dim]"
        )


# ---------------------------------------------------------------------------
# Occupancy Report
# ---------------------------------------------------------------------------


@app.command("occupancy")
def occupancy_report() -> None:
    """Property occupancy rate report | تقرير نسبة الإشغال"""
    with Container() as c:
        user = _require_login(c)
        owner_id = user.id if user.is_owner else None
        report = c.report_service.occupancy_report(owner_id=owner_id)

        print_section(_t("occupancy_report"))

        table = Table(
            title=f"[bold cyan]{_t('occupancy_report')}[/bold cyan]",
            box=box.ROUNDED,
            header_style="bold cyan",
        )
        table.add_column(_t("property_status"), width=20)
        table.add_column(_t("total"), justify="right", width=10)
        table.add_column("%", justify="right", width=10)

        status_colors = {
            "available": "green", "occupied": "blue",
            "maintenance": "yellow", "reserved": "cyan",
            "inactive": "dim", "for_sale": "magenta",
        }

        for row in report["breakdown"]:
            color = status_colors.get(row["status"], "white")
            table.add_row(
                f"[{color}]{row['status'].title()}[/{color}]",
                str(row["count"]),
                f"{row['percentage']}%",
            )

        table.add_section()
        table.add_row(
            "[bold]TOTAL[/bold]",
            f"[bold]{report['total_properties']}[/bold]",
            f"[bold yellow]{report['occupancy_rate']}%[/bold yellow]",
        )
        console.print(table)


# ---------------------------------------------------------------------------
# Cash Flow Report
# ---------------------------------------------------------------------------


@app.command("cashflow")
def cashflow_report(
    year: int = typer.Option(date.today().year, "--year", "-y"),
    currency: str = typer.Option("QAR", "--currency", "-c"),
) -> None:
    """Monthly cash flow report | تقرير التدفق النقدي الشهري"""
    with Container() as c:
        user = _require_login(c)
        owner_id = user.id if user.is_owner else None
        monthly = c.report_service.monthly_cashflow(
            year=year, owner_id=owner_id, currency=currency
        )

        print_section(f"{_t('cashflow_report')} {year}")

        table = Table(box=box.ROUNDED, header_style="bold cyan")
        table.add_column(_t("month"), width=12)
        table.add_column(f" {_t('collected')}", justify="right", width=18)
        table.add_column(f" {_t('overdue')}", justify="right", width=18)
        table.add_column("# Payments", justify="right", width=12)

        total_collected = 0
        total_overdue = 0

        for row in monthly:
            collected = row["income"].amount
            overdue = row["overdue"].amount
            total_collected += collected
            total_overdue += overdue

            col_color = "green" if collected > 0 else "dim"
            ov_color = "red" if overdue > 0 else "dim"

            table.add_row(
                row["month_label"],
                f"[{col_color}]{currency} {collected:,.2f}[/{col_color}]",
                f"[{ov_color}]{currency} {overdue:,.2f}[/{ov_color}]",
                str(row["payment_count"]),
            )

        table.add_section()
        table.add_row(
            "[bold]TOTAL[/bold]",
            f"[bold green]{currency} {total_collected:,.2f}[/bold green]",
            f"[bold red]{currency} {total_overdue:,.2f}[/bold red]",
            "",
        )
        console.print(table)


# ---------------------------------------------------------------------------
# Owner Statement
# ---------------------------------------------------------------------------


@app.command("owner")
def owner_statement(
    owner_id: int | None = typer.Argument(None),
    from_date: str | None = typer.Option(None, "--from", "-f"),
    to_date: str | None = typer.Option(None, "--to", "-t"),
    currency: str = typer.Option("QAR", "--currency", "-c"),
) -> None:
    """Owner financial statement | كشف حساب المالك"""
    with Container() as c:
        user = _require_login(c)

        target_owner = owner_id or (user.id if user.is_owner else None)
        if not target_owner:
            print_error("Specify an owner ID or run as an owner user")
            raise typer.Exit(1)

        today = date.today()
        d_from = date.fromisoformat(from_date) if from_date else date(today.year, 1, 1)
        d_to = date.fromisoformat(to_date) if to_date else today

        report = c.report_service.owner_statement(
            owner_id=target_owner, date_from=d_from,
            date_to=d_to, currency=currency,
        )

        print_section(f"{_t('owner_statement')} — {d_from} → {d_to}")

        table = Table(box=box.ROUNDED, header_style="bold cyan")
        table.add_column(_t("reference_code"), width=16)
        table.add_column(_t("property_name"), width=25)
        table.add_column(_t("property_status"), width=12)
        table.add_column(_t("monthly_rent"), justify="right", width=16)
        table.add_column(_t("total_collected"), justify="right", width=18)
        table.add_column(_t("outstanding"), justify="right", width=18)

        for prop in report["properties"]:
            status_color = {"available": "green", "occupied": "blue",
                            "maintenance": "yellow"}.get(prop["status"], "white")
            table.add_row(
                prop["reference_code"],
                prop["property_name"][:24],
                f"[{status_color}]{prop['status']}[/{status_color}]",
                _fmt_money(prop["monthly_rent"]),
                f"[green]{_fmt_money(prop['income_collected'])}[/green]",
                f"[{'red' if prop['outstanding'].amount > 0 else 'dim'}]"
                f"{_fmt_money(prop['outstanding'])}"
                f"[/{'red' if prop['outstanding'].amount > 0 else 'dim'}]",
            )

        table.add_section()
        table.add_row(
            "", f"[bold]TOTAL ({report['total_properties']} properties)[/bold]",
            "", "",
            f"[bold green]{_fmt_money(report['grand_total_income'])}[/bold green]",
            "",
        )
        console.print(table)
