"""
presentation/cli/commands/dashboard_commands.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Dashboard and config CLI commands.
"""

from __future__ import annotations

import typer
from rich.panel import Panel
from rich.prompt import Prompt

from infrastructure.container import Container
from infrastructure.i18n import get_translator, set_language
from presentation.cli.formatters import (
    console,
    format_dashboard,
    print_error,
    print_info,
    print_success,
)

dashboard_app = typer.Typer(help="Dashboard | لوحة القيادة")
config_app = typer.Typer(help="Configuration | الإعدادات")
notifications_app = typer.Typer(help="Notifications | الإشعارات")


def _t(key: str) -> str:
    return get_translator()(key)


def _require_login(c: Container):
    user = c.get_current_user()
    if not user:
        print_error(_t("not_logged_in"))
        raise typer.Exit(1)
    return user


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


@dashboard_app.callback(invoke_without_command=True)
def dashboard(ctx: typer.Context) -> None:
    """Show full dashboard | عرض لوحة القيادة الكاملة"""
    if ctx.invoked_subcommand is not None:
        return
    with Container() as c:
        user = _require_login(c)
        owner_id = user.id if user.is_owner else None
        summary = c.report_service.dashboard_summary(
            owner_id=owner_id, currency="QAR"
        )
        format_dashboard(summary)


@dashboard_app.command("summary")
def dashboard_summary() -> None:
    """Quick summary view | ملخص سريع"""
    with Container() as c:
        user = _require_login(c)
        owner_id = user.id if user.is_owner else None
        summary = c.report_service.dashboard_summary(owner_id=owner_id)

        t = get_translator()
        lang = t.locale
        console.print()
        console.print(Panel(
            f"[bold cyan]{'QatariProp' if lang == 'en' else 'QatariProp — نظام إدارة العقارات'}[/bold cyan]\n\n"
            f" {_t('total_properties')}: [bold]{summary['total_properties']}[/bold]  "
            f"({_t('occupied')}: [blue]{summary['occupied_properties']}[/blue]  "
            f"{_t('available')}: [green]{summary['available_properties']}[/green])\n"
            f" {_t('occupancy_rate')}: [bold yellow]{summary['occupancy_rate']}%[/bold yellow]\n\n"
            f" {_t('this_month')} {_t('collected')}: [bold green]{summary['month_collected']}[/bold green]\n"
            f"  {_t('overdue')}: [bold red]{summary['total_overdue']} ({summary['overdue_count']} records)[/bold red]\n\n"
            f" {_t('expiring_soon')}: [yellow]{summary['expiring_contracts_count']}[/yellow]  "
            f" {_t('open_requests')}: [magenta]{summary['open_maintenance_count']}[/magenta]\n\n"
            f"[dim]{_t('as_of')}: {summary['as_of']}[/dim]",
            title=f"[bold]{_t('summary')}[/bold]",
            border_style="cyan",
            padding=(1, 2),
        ))


@dashboard_app.command("alerts")
def dashboard_alerts() -> None:
    """Show active alerts | عرض التنبيهات النشطة"""
    with Container() as c:
        user = _require_login(c)
        owner_id = user.id if user.is_owner else None
        summary = c.report_service.dashboard_summary(owner_id=owner_id)

        alerts = []

        if int(summary["overdue_count"]) > 0:
            alerts.append(
                f"[red] {summary['overdue_count']} overdue payment(s) — "
                f"Total: {summary['total_overdue']}[/red]"
            )

        if int(summary["expiring_contracts_count"]) > 0:
            alerts.append(
                f"[yellow] {summary['expiring_contracts_count']} contract(s) expiring within 30 days[/yellow]"
            )

        if int(summary["open_maintenance_count"]) > 0:
            alerts.append(
                f"[magenta] {summary['open_maintenance_count']} open maintenance request(s)[/magenta]"
            )

        if not alerts:
            print_info(f" {_t('no_alerts')}")
            return

        console.print(f"\n[bold]{_t('alerts')}[/bold]\n")
        for alert in alerts:
            console.print(f"  • {alert}")
        console.print()


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


@config_app.command("language")
def set_lang(
    lang: str = typer.Argument(..., help="Language code: ar or en"),
) -> None:
    """Switch language | تغيير اللغة"""
    if lang not in ("ar", "en"):
        print_error("Supported languages: ar (Arabic), en (English)")
        raise typer.Exit(1)

    set_language(lang)
    if lang == "ar":
        print_success(" تم تغيير اللغة إلى العربية")
    else:
        print_success(" Language changed to English")


@config_app.command("show")
def show_config() -> None:
    """Show current configuration | عرض الإعدادات الحالية"""
    from rich import box
    from rich.table import Table

    from infrastructure.config.settings import get_settings

    settings = get_settings()

    table = Table(
        title=f"[bold cyan]{_t('config')}[/bold cyan]",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Setting", style="bold", width=28)
    table.add_column("Value", width=40)

    table.add_row("App Name", settings.APP_NAME)
    table.add_row("Version", settings.APP_VERSION)
    table.add_row("Environment", settings.APP_ENV)
    table.add_row(_t("language"), f"{settings.APP_LANG} ({'العربية' if settings.APP_LANG == 'ar' else 'English'})")
    table.add_row("Database", settings.DATABASE_URL.split("///")[-1][:40])
    table.add_row(_t("currency"), settings.DEFAULT_CURRENCY)
    table.add_row("Supported Currencies", settings.SUPPORTED_CURRENCIES)
    table.add_row(f"{_t('late_fee')} %", str(settings.LATE_FEE_PERCENTAGE))
    table.add_row(f"{_t('grace_period')} (days)", str(settings.GRACE_PERIOD_DAYS))
    table.add_row("WhatsApp", " Enabled" if settings.WHATSAPP_ENABLED else " Disabled")
    table.add_row("Email", " Enabled" if settings.EMAIL_ENABLED else " Disabled")
    table.add_row("Notifications", " Enabled" if settings.NOTIFICATION_ENABLED else " Disabled")

    console.print()
    console.print(table)
    console.print()


@config_app.command("currency")
def set_currency(
    currency: str = typer.Argument(..., help="Currency code: QAR, USD, EUR, GBP"),
) -> None:
    """Set default currency | تغيير العملة الافتراضية"""
    from domain.value_objects.money import CURRENCY_SYMBOLS
    if currency.upper() not in CURRENCY_SYMBOLS:
        print_error(f"Unsupported currency: {currency}. Use: {', '.join(CURRENCY_SYMBOLS.keys())}")
        raise typer.Exit(1)

    print_info(f"Default currency set to: {currency.upper()}")
    print_info("Note: Update DEFAULT_CURRENCY in your .env file to persist this setting.")


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


@notifications_app.command("send")
def send_notification(
    tenant_id: int = typer.Argument(..., help="Tenant ID to notify"),
) -> None:
    """Send a notification to a tenant | إرسال إشعار لمستأجر"""
    with Container() as c:
        user = _require_login(c)
        if not (user.is_admin or user.is_owner):
            print_error(_t("permission_denied"))
            raise typer.Exit(1)

        tenant = c.tenant_repository.get_by_id(tenant_id)
        if not tenant:
            print_error(f"Tenant #{tenant_id} not found")
            raise typer.Exit(1)

        from domain.models.enums import NotificationType
        console.print(f"\n[bold cyan] {_t('send_notification')} → {tenant.display_name()}[/bold cyan]\n")

        console.print("[bold]Notification type:[/bold]")
        types = list(NotificationType)
        for i, nt in enumerate(types, 1):
            console.print(f"  {i}. {nt.label_en} / {nt.label_ar}")
        type_idx = int(Prompt.ask("Select", default="9")) - 1
        notif_type = types[type_idx]

        message_en = Prompt.ask("Message (English)")
        message_ar = Prompt.ask("Message (Arabic / الرسالة بالعربي)")

        success = c.notification_service.send(
            recipient_name=tenant.display_name(),
            recipient_contact=tenant.contact.whatsapp_number,
            notification_type=notif_type,
            message_en=message_en,
            message_ar=message_ar,
        )

        if success:
            print_success(_t("notification_sent"))
        else:
            print_error("Notification failed to send")


@notifications_app.command("broadcast")
def broadcast_notification(
    type_: str = typer.Option("rent_due", "--type", "-t"),
) -> None:
    """Broadcast notification to all active tenants | بث إشعار لجميع المستأجرين"""
    with Container() as c:
        user = _require_login(c)
        if not current_user_is_authorized(user):
            print_error(_t("permission_denied"))
            raise typer.Exit(1)

        from domain.models.enums import NotificationType
        try:
            notif_type = NotificationType(type_)
        except ValueError:
            print_error(f"Invalid type: {type_}")
            raise typer.Exit(1)

        message_en = Prompt.ask("Broadcast message (English)")
        message_ar = Prompt.ask("Broadcast message (Arabic)")

        tenants, total = c.tenant_service.list_tenants(
            current_user=user, page=1, page_size=500
        )

        from rich.progress import Progress, SpinnerColumn, TextColumn
        sent_count = 0
        with Progress(SpinnerColumn(), TextColumn("{task.description}")) as progress:
            task = progress.add_task(f"Sending to {total} tenants...", total=total)
            for tenant in tenants:
                success = c.notification_service.send(
                    recipient_name=tenant.display_name(),
                    recipient_contact=tenant.contact.whatsapp_number,
                    notification_type=notif_type,
                    message_en=message_en,
                    message_ar=message_ar,
                )
                if success:
                    sent_count += 1
                progress.advance(task)

        print_success(f"Broadcast complete: {sent_count}/{total} sent")


def current_user_is_authorized(user) -> bool:
    return user.is_admin or user.is_owner
