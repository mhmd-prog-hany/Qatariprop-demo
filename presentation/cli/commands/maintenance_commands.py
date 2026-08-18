"""
presentation/cli/commands/maintenance_commands.py
"""
from __future__ import annotations

from datetime import date

import typer
from rich.prompt import Prompt

from application.dto import MaintenanceAssignDTO, MaintenanceCreateDTO, MaintenanceUpdateDTO
from domain.models.enums import MaintenanceCategory, MaintenancePriority, MaintenanceStatus
from infrastructure.container import Container
from infrastructure.i18n import get_translator
from presentation.cli.formatters import (
    console,
    format_maintenance_table,
    print_error,
    print_info,
    print_success,
)

app = typer.Typer(help="Maintenance requests | طلبات الصيانة")


def _t(key: str) -> str:
    return get_translator()(key)


def _require_login(c):
    user = c.get_current_user()
    if not user:
        print_error(_t("not_logged_in"))
        raise typer.Exit(1)
    return user


@app.command("list")
def list_maintenance(
    property_id: int | None = typer.Option(None, "--property"),
    status: str | None = typer.Option(None, "--status", "-s"),
    priority: str | None = typer.Option(None, "--priority", "-p"),
    page: int = typer.Option(1, "--page"),
) -> None:
    """List maintenance requests | قائمة طلبات الصيانة"""
    with Container() as c:
        user = _require_login(c)
        requests, total = c.maintenance_service.list_requests(
            current_user=user, property_id=property_id,
            status=status, priority=priority, page=page,
        )
        if not requests:
            print_info(_t("no_maintenance"))
            return
        format_maintenance_table(requests, total)


@app.command("request")
def new_request() -> None:
    """Submit a new maintenance request | تقديم طلب صيانة"""
    with Container() as c:
        user = _require_login(c)
        console.print(f"\n[bold cyan] {_t('new_request')}[/bold cyan]\n")
        property_id = int(Prompt.ask("Property ID"))

        console.print(f"\n[bold]{_t('category')}:[/bold]")
        for i, cat in enumerate(MaintenanceCategory, 1):
            console.print(f"  {i}. {cat.label_en} / {cat.label_ar}")
        cat_idx = int(Prompt.ask("Select", default="1")) - 1
        category = list(MaintenanceCategory)[cat_idx]

        console.print(f"\n[bold]{_t('priority')}:[/bold]")
        for i, pri in enumerate(MaintenancePriority, 1):
            console.print(f"  {i}. {pri.label_en} / {pri.label_ar}")
        pri_idx = int(Prompt.ask("Select", default="2")) - 1
        priority = list(MaintenancePriority)[pri_idx]

        title = Prompt.ask("[cyan]Title (English)[/cyan]")
        title_ar = Prompt.ask("[cyan]Title (Arabic)[/cyan]", default="")
        description = Prompt.ask(f"[cyan]{_t('description')}[/cyan]", default="")
        location = Prompt.ask("Location in unit", default="")

        try:
            dto = MaintenanceCreateDTO(
                property_id=property_id, category=category, priority=priority,
                title=title, title_ar=title_ar, description=description,
                location_in_unit=location,
                tenant_id=user.id if user.is_tenant else None,
                estimated_cost=None,
            )
            req = c.maintenance_service.create_request(dto, user)
            print_success(f"{_t('request_created')}: [bold]{req.reference_number}[/bold]")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("assign")
def assign_request(request_id: int = typer.Argument(...)) -> None:
    """Assign maintenance request | إسناد طلب صيانة"""
    with Container() as c:
        user = _require_login(c)
        technician_id = int(Prompt.ask("Technician User ID"))
        technician_name = Prompt.ask("Technician Name")
        sched_str = Prompt.ask(f"{_t('scheduled_date')} (YYYY-MM-DD, optional)", default="")
        try:
            dto = MaintenanceAssignDTO(
                assigned_to_user_id=technician_id, assigned_to_name=technician_name,
                scheduled_date=date.fromisoformat(sched_str) if sched_str else None,
            )
            req = c.maintenance_service.assign_request(request_id, dto, user)
            print_success(f"{_t('request_assigned')}: {req.reference_number} → {technician_name}")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("update")
def update_request(request_id: int = typer.Argument(...)) -> None:
    """Update maintenance status | تحديث حالة الطلب"""
    with Container() as c:
        user = _require_login(c)
        console.print(f"\n[bold]{_t('contract_status')}:[/bold]")
        for i, s in enumerate(MaintenanceStatus, 1):
            console.print(f"  {i}. {s.label_en} / {s.label_ar}")
        idx = int(Prompt.ask("Select", default="3")) - 1
        status = list(MaintenanceStatus)[idx]
        message = Prompt.ask("Message / Note", default="")
        try:
            dto = MaintenanceUpdateDTO(status=status, message=message)
            req = c.maintenance_service.update_status(request_id, dto, user)
            print_success(f"{_t('request_updated')}: {req.reference_number} → {status.label_en}")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("close")
def close_request(request_id: int = typer.Argument(...)) -> None:
    """Close a maintenance request | إغلاق طلب صيانة"""
    with Container() as c:
        user = _require_login(c)
        try:
            req = c.maintenance_service.close_request(request_id, user)
            print_success(f"{_t('request_closed')}: {req.reference_number}")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)
