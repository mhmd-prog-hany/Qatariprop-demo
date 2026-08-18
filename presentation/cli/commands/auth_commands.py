"""
presentation/cli/commands/auth_commands.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
CLI commands for authentication (login, logout, register, whoami).
أوامر CLI للمصادقة.
"""

from __future__ import annotations

import typer
from rich.console import Console
from rich.prompt import Prompt
from rich.table import Table

from application.dto import UserRegisterDTO
from domain.exceptions import (
    AuthenticationError,
    InvalidCredentialsError,
    UserAlreadyExistsError,
)
from domain.models.enums import UserRole
from infrastructure.container import Container
from infrastructure.i18n import get_translator
from presentation.cli.formatters import print_error, print_info, print_success

app = typer.Typer(help="Authentication commands | أوامر المصادقة")
console = Console()


def _t(key: str) -> str:
    return get_translator()(key)


@app.command("login")
def login() -> None:
    """Login to QatariProp | تسجيل الدخول"""
    console.print(f"\n[bold cyan]{' ' + _t('login')}[/bold cyan]\n")

    username = Prompt.ask(f"[cyan]{_t('username')}[/cyan]")
    password = Prompt.ask(f"[cyan]{_t('password')}[/cyan]", password=True)

    try:
        with Container() as c:
            user, _token = c.auth_service.login(username, password)
            print_success(
                f"{_t('login_success')} — {_t('welcome')}, "
                f"[bold]{user.display_name}[/bold] "
                f"([cyan]{user.role.label_ar if get_translator().is_arabic() else user.role.label_en}[/cyan])"
            )
    except (InvalidCredentialsError, AuthenticationError) as e:
        print_error(str(e))
        raise typer.Exit(1)
    except Exception as e:
        print_error(f"Login failed: {e}")
        raise typer.Exit(1)


@app.command("logout")
def logout() -> None:
    """Logout from QatariProp | تسجيل الخروج"""
    with Container() as c:
        session_info = c.session_store.get_current()
        if not session_info:
            print_info(_t("not_logged_in"))
            return
        _, token = session_info
        c.session_store.revoke(token)
        print_success(_t("logout_success"))


@app.command("register")
def register(
    role: str = typer.Option("tenant", "--role", "-r",
                              help="Role: admin/owner/tenant/staff"),
) -> None:
    """Register a new user | تسجيل مستخدم جديد"""
    console.print(f"\n[bold cyan]{' ' + _t('register')}[/bold cyan]\n")

    try:
        role_enum = UserRole(role.lower())
    except ValueError:
        print_error(f"Invalid role: {role}. Use: admin, owner, tenant, staff")
        raise typer.Exit(1)

    username = Prompt.ask(f"[cyan]{_t('username')}[/cyan]")
    email = Prompt.ask(f"[cyan]{_t('email')}[/cyan]")
    full_name = Prompt.ask("[cyan]Full Name (English)[/cyan]")
    full_name_ar = Prompt.ask("[cyan]Full Name (Arabic / بالعربي)[/cyan]", default="")
    phone = Prompt.ask(f"[cyan]{_t('phone')} (+974...)[/cyan]")
    password = Prompt.ask(f"[cyan]{_t('password')}[/cyan]", password=True)
    confirm = Prompt.ask("[cyan]Confirm Password[/cyan]", password=True)

    if password != confirm:
        print_error("Passwords do not match / كلمتا المرور غير متطابقتين")
        raise typer.Exit(1)

    if len(password) < 8:
        print_error("Password must be at least 8 characters")
        raise typer.Exit(1)

    try:
        dto = UserRegisterDTO(
            username=username, email=email, password=password,
            full_name=full_name, full_name_ar=full_name_ar,
            role=role_enum, phone=phone,
        )

        with Container() as c:
            # Check if admin is registering another admin (only allow if already admin)
            if role_enum == UserRole.ADMIN:
                session_info = c.session_store.get_current()
                if session_info:
                    current = c.user_repository.get_by_id(session_info[0])
                    if not (current and current.is_admin):
                        print_error("Only admins can register other admins")
                        raise typer.Exit(1)

            user = c.auth_service.register(dto)
            print_success(
                f"{_t('tenant_created' if role_enum == UserRole.TENANT else 'success')} — "
                f"ID: [cyan]{user.id}[/cyan], Username: [bold]{user.username}[/bold]"
            )
    except UserAlreadyExistsError as e:
        print_error(str(e))
        raise typer.Exit(1)
    except Exception as e:
        print_error(f"Registration failed: {e}")
        raise typer.Exit(1)


@app.command("whoami")
def whoami() -> None:
    """Show current logged-in user | عرض المستخدم الحالي"""
    with Container() as c:
        user = c.get_current_user()
        if not user:
            print_info(_t("not_logged_in"))
            return

        t = get_translator()
        table = Table(title=f"[bold cyan]{_t('whoami')}[/bold cyan]", show_header=False,
                      box=None, padding=(0, 2))
        table.add_column("Field", style="bold cyan", width=20)
        table.add_column("Value", style="white")

        table.add_row(_t("username"), user.username)
        table.add_row(_t("full_name"), user.display_name)
        table.add_row("Role", user.role.label_ar if t.is_arabic() else user.role.label_en)
        table.add_row(_t("email"), user.email or "—")
        table.add_row(_t("phone"), user.phone or "—")
        table.add_row("Language", user.preferred_language)
        table.add_row(_t("created_at"), str(user.created_at.date()))

        console.print()
        console.print(table)
        console.print()


@app.command("users")
def list_users(
    role: str = typer.Option("", "--role", "-r", help="Filter by role"),
) -> None:
    """List all users (admin only) | قائمة المستخدمين"""
    with Container() as c:
        current = c.get_current_user()
        if not current or not current.is_admin:
            print_error(_t("permission_denied"))
            raise typer.Exit(1)

        users = c.auth_service.list_users(role=role or None)

        table = Table(title="[bold]Users[/bold]", box=None, header_style="bold cyan")
        table.add_column(_t("id"), width=5, justify="right")
        table.add_column(_t("username"), width=20)
        table.add_column(_t("full_name"), width=25)
        table.add_column("Role", width=15)
        table.add_column("Status", width=12)
        table.add_column(_t("email"), width=30)

        for u in users:
            t = get_translator()
            role_label = u.role.label_ar if t.is_arabic() else u.role.label_en
            status_color = "green" if u.status.value == "active" else "red"
            table.add_row(
                str(u.id), u.username, u.display_name, role_label,
                f"[{status_color}]{u.status.value}[/{status_color}]",
                u.email,
            )
        console.print(table)
