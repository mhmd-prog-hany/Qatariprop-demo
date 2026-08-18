"""
main.py
~~~~~~~~
QatariProp — Main CLI application entry point.
نقطة دخول التطبيق الرئيسية.

Usage:
    python main.py --help
    python main.py auth login
    python main.py properties list
    python main.py dashboard
"""

from __future__ import annotations

import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel

# ---------------------------------------------------------------------------
# Ensure project root is on sys.path when running as script
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

# ---------------------------------------------------------------------------
# Bootstrap: logging + i18n + DB
# ---------------------------------------------------------------------------

from infrastructure.config.logging_config import setup_logging  # noqa: E402
from infrastructure.i18n import get_translator, load_language_preference  # noqa: E402

# Load persisted language preference before anything else
_lang = load_language_preference()

setup_logging()

from infrastructure.config.settings import get_settings  # noqa: E402
from infrastructure.database.base import check_db_connection, init_db  # noqa: E402

# ---------------------------------------------------------------------------
# Import CLI command groups
# ---------------------------------------------------------------------------
from presentation.cli.commands import (  # noqa: E402
    auth_app,
    config_app,
    contracts_app,
    dashboard_app,
    maintenance_app,
    notifications_app,
    payments_app,
    properties_app,
    reports_app,
    tenants_app,
)

# ---------------------------------------------------------------------------
# Root Typer app
# ---------------------------------------------------------------------------

console = Console()

app = typer.Typer(
    name="qatariprop",
    help="""
    \b
    
          QatariProp — نظام إدارة العقارات           
          Professional Property Management System     
    
    """,
    rich_markup_mode="rich",
    no_args_is_help=True,
    invoke_without_command=True,
    add_completion=False,
)

# ---------------------------------------------------------------------------
# Register command groups
# ---------------------------------------------------------------------------

app.add_typer(auth_app,          name="auth",         help=" Authentication | المصادقة")
app.add_typer(properties_app,    name="properties",   help=" Properties | العقارات")
app.add_typer(tenants_app,       name="tenants",      help=" Tenants | المستأجرون")
app.add_typer(contracts_app,     name="contracts",    help=" Contracts | العقود")
app.add_typer(payments_app,      name="payments",     help=" Payments | المدفوعات")
app.add_typer(maintenance_app,   name="maintenance",  help=" Maintenance | الصيانة")
app.add_typer(reports_app,       name="reports",      help=" Reports | التقارير")
app.add_typer(dashboard_app,     name="dashboard",    help=" Dashboard | لوحة القيادة")
app.add_typer(notifications_app, name="notifications",help=" Notifications | الإشعارات")
app.add_typer(config_app,        name="config",       help="  Configuration | الإعدادات")


# ---------------------------------------------------------------------------
# Root callbacks
# ---------------------------------------------------------------------------


@app.callback()
def root_callback(
    ctx: typer.Context,
    version: bool = typer.Option(
        False, "--version", "-v", help="Show version and exit"
    ),
    lang: str = typer.Option(
        "", "--lang", "-l", help="Override language for this command (ar/en)"
    ),
) -> None:
    """QatariProp Property Management System"""
    settings = get_settings()

    if version:
        console.print(
            Panel(
                f"[bold cyan]QatariProp[/bold cyan] v{settings.APP_VERSION}\n"
                f"[dim]Python {sys.version.split()[0]} | "
                f"Env: {settings.APP_ENV}[/dim]",
                border_style="cyan",
            )
        )
        raise typer.Exit()

    # Apply language override
    if lang and lang in ("ar", "en"):
        t = get_translator()
        t.locale = lang
    else:
        t = get_translator()
        t.locale = _lang

    # Auto-init DB if needed (idempotent)
    if ctx.invoked_subcommand not in ("config", None):
        _ensure_db()


def _ensure_db() -> None:
    """Create DB tables if they don't exist yet (dev convenience)."""
    try:
        if not check_db_connection():
            console.print("[yellow] Cannot connect to database. Check DATABASE_URL in .env[/yellow]")
            return
        init_db()
    except Exception as e:
        console.print(f"[yellow] DB init warning: {e}[/yellow]")


# ---------------------------------------------------------------------------
# Seed command (top-level)
# ---------------------------------------------------------------------------


@app.command("seed")
def seed(
    clear: bool = typer.Option(False, "--clear", help="Clear existing data first"),
    minimal: bool = typer.Option(False, "--minimal", help="Seed minimal data only"),
) -> None:
    """ Seed sample data | تحميل بيانات تجريبية"""
    from scripts.seed_data import run_seed
    run_seed(clear=clear, minimal=minimal)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    app()
