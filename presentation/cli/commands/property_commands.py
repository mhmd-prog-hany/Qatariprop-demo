"""
presentation/cli/commands/property_commands.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
CLI commands for property management.
أوامر CLI لإدارة العقارات.
"""

from __future__ import annotations

from decimal import Decimal

import typer
from rich.prompt import Confirm, Prompt

from application.dto import PropertyCreateDTO, PropertyUpdateDTO
from domain.exceptions import AuthorizationError, PropertyNotFoundError
from domain.models.enums import FurnishingStatus, PropertyStatus, PropertyType
from infrastructure.container import Container
from infrastructure.i18n import get_translator
from presentation.cli.formatters import (
    console,
    format_property_detail,
    format_property_table,
    print_error,
    print_info,
    print_success,
)

app = typer.Typer(help="Property management | إدارة العقارات")


def _t(key: str) -> str:
    return get_translator()(key)


def _require_login(c: Container):
    user = c.get_current_user()
    if not user:
        print_error(_t("not_logged_in"))
        raise typer.Exit(1)
    return user


@app.command("list")
def list_properties(
    status: str | None = typer.Option(None, "--status", "-s", help="Filter by status"),
    type_: str | None = typer.Option(None, "--type", "-t", help="Filter by type"),
    city: str | None = typer.Option(None, "--city", "-c", help="Filter by city"),
    page: int = typer.Option(1, "--page", "-p"),
    page_size: int = typer.Option(20, "--size"),
) -> None:
    """List all properties | قائمة العقارات"""
    with Container() as c:
        user = _require_login(c)
        props, total = c.property_service.list_properties(
            current_user=user, status=status, property_type=type_,
            city=city, page=page, page_size=page_size,
        )
        if not props:
            print_info(_t("no_properties"))
            return
        format_property_table(props, total, page)


@app.command("show")
def show_property(
    property_id: int = typer.Argument(..., help="Property ID"),
) -> None:
    """Show property details | عرض تفاصيل العقار"""
    with Container() as c:
        user = _require_login(c)
        try:
            prop = c.property_service.get_property(property_id, user)
            format_property_detail(prop)
        except PropertyNotFoundError:
            print_error(f"{_t('not_found')}: Property #{property_id}")
            raise typer.Exit(1)
        except AuthorizationError as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("add")
def add_property() -> None:
    """Add a new property interactively | إضافة عقار جديد"""
    with Container() as c:
        user = _require_login(c)
        if not (user.is_admin or user.is_owner):
            print_error(_t("permission_denied"))
            raise typer.Exit(1)

        console.print(f"\n[bold cyan] {_t('add_property')}[/bold cyan]\n")

        # Basic info
        name = Prompt.ask(f"[cyan]{_t('property_name')} (English)[/cyan]")
        name_ar = Prompt.ask(f"[cyan]{_t('property_name')} (Arabic)[/cyan]", default="")

        # Type
        console.print(f"\n[bold]{_t('property_type')}:[/bold]")
        for i, pt in enumerate(PropertyType, 1):
            console.print(f"  {i}. {pt.label_en} / {pt.label_ar}")
        type_idx = int(Prompt.ask("Select", default="1")) - 1
        prop_type = list(PropertyType)[type_idx]

        # Owner
        owner_id = user.id if user.is_owner else int(Prompt.ask("Owner User ID", default=str(user.id)))

        # Address
        console.print("\n[bold cyan] Address[/bold cyan]")
        street = Prompt.ask(f"[cyan]{_t('zone')}/Street[/cyan]")
        zone = Prompt.ask(f"[cyan]{_t('zone')}[/cyan]", default="")
        building = Prompt.ask("Building", default="")
        floor = Prompt.ask(f"[cyan]{_t('floor')}[/cyan]", default="")
        unit = Prompt.ask("Unit", default="")
        city = Prompt.ask(f"[cyan]{_t('city')}[/cyan]", default="Doha")

        # Financials
        console.print("\n[bold cyan] Financials[/bold cyan]")
        monthly_rent = Decimal(Prompt.ask(f"[cyan]{_t('monthly_rent')} (QAR)[/cyan]"))
        security_deposit = Decimal(Prompt.ask(f"[cyan]{_t('security_deposit')} (QAR)[/cyan]", default="0"))
        currency = Prompt.ask("Currency", default="QAR")

        # Physical
        console.print("\n[bold cyan] Details[/bold cyan]")
        bedrooms = int(Prompt.ask(f"[cyan]{_t('bedrooms')}[/cyan]", default="0"))
        bathrooms = int(Prompt.ask(f"[cyan]{_t('bathrooms')}[/cyan]", default="0"))
        area_sqm = Decimal(Prompt.ask(f"[cyan]{_t('area_sqm')}[/cyan]", default="0"))
        floor_number_str = Prompt.ask(f"[cyan]{_t('floor')} number[/cyan]", default="")
        floor_number = int(floor_number_str) if floor_number_str else None
        year_built_str = Prompt.ask("[cyan]Year built[/cyan]", default="")
        year_built = int(year_built_str) if year_built_str else None

        # Furnishing
        console.print(f"\n[bold]{_t('furnishing')}:[/bold]")
        for i, fs in enumerate(FurnishingStatus, 1):
            console.print(f"  {i}. {fs.label_en} / {fs.label_ar}")
        furn_idx = int(Prompt.ask("Select", default="1")) - 1
        furnishing = list(FurnishingStatus)[furn_idx]

        # Features
        console.print("\n[bold cyan] Features[/bold cyan]")
        has_pool = Confirm.ask("Has swimming pool?", default=False)
        has_gym = Confirm.ask("Has gym?", default=False)
        has_elevator = Confirm.ask("Has elevator?", default=False)
        has_balcony = Confirm.ask("Has balcony?", default=False)
        has_garden = Confirm.ask("Has garden?", default=False)
        pets_allowed = Confirm.ask("Pets allowed?", default=False)

        description = Prompt.ask(f"[cyan]{_t('description')}[/cyan]", default="")
        notes = Prompt.ask(f"[cyan]{_t('notes')}[/cyan]", default="")

        try:
            dto = PropertyCreateDTO(
                name=name, name_ar=name_ar, property_type=prop_type,
                owner_id=owner_id,
                street=street, zone=zone, building=building,
                floor=floor, unit=unit, city=city,
                monthly_rent=monthly_rent, security_deposit=security_deposit,
                currency=currency, bedrooms=bedrooms, bathrooms=bathrooms,
                area_sqm=area_sqm, floor_number=floor_number,
                year_built=year_built,
                furnishing_status=furnishing,
                has_pool=has_pool, has_gym=has_gym, has_elevator=has_elevator,
                has_balcony=has_balcony, has_garden=has_garden, pets_allowed=pets_allowed,
                description=description, notes=notes,
            )
            prop = c.property_service.create_property(dto, user)
            print_success(
                f"{_t('property_created')}: [bold]{prop.name}[/bold] "
                f"([cyan]{prop.reference_code}[/cyan])"
            )
        except Exception as e:
            print_error(f"{_t('error')}: {e}")
            raise typer.Exit(1)


@app.command("edit")
def edit_property(
    property_id: int = typer.Argument(...),
) -> None:
    """Edit a property | تعديل عقار"""
    with Container() as c:
        user = _require_login(c)
        try:
            prop = c.property_service.get_property(property_id, user)
        except (PropertyNotFoundError, AuthorizationError) as e:
            print_error(str(e))
            raise typer.Exit(1)

        console.print(f"\n[bold cyan] {_t('edit_property')}: {prop.name}[/bold cyan]")
        console.print("[dim]Press Enter to keep current value[/dim]\n")

        name = Prompt.ask(f"{_t('property_name')}", default=prop.name)
        rent_str = Prompt.ask(f"{_t('monthly_rent')}", default=str(prop.monthly_rent.amount))
        deposit_str = Prompt.ask(f"{_t('security_deposit')}", default=str(prop.security_deposit.amount))
        bedrooms_str = Prompt.ask("Bedrooms / غرف النوم", default=str(prop.bedrooms))
        bathrooms_str = Prompt.ask("Bathrooms / الحمامات", default=str(prop.bathrooms))
        area_str = Prompt.ask("Area sqm / المساحة م²", default=str(prop.area_sqm))

        console.print(f"\n[bold]{_t('property_status')}:[/bold]")
        for i, ps in enumerate(PropertyStatus, 1):
            console.print(f"  {i}. {ps.label_en} / {ps.label_ar}")
        current_idx = list(PropertyStatus).index(prop.status) + 1
        status_idx = int(Prompt.ask("Select", default=str(current_idx))) - 1
        new_status = list(PropertyStatus)[status_idx]

        notes = Prompt.ask(f"{_t('notes')}", default=prop.notes)

        dto = PropertyUpdateDTO(
            name=name,
            monthly_rent=Decimal(rent_str),
            security_deposit=Decimal(deposit_str),
            bedrooms=int(bedrooms_str),
            bathrooms=int(bathrooms_str),
            area_sqm=Decimal(area_str),
            status=new_status,
            notes=notes,
        )

        try:
            updated = c.property_service.update_property(property_id, dto, user)
            print_success(f"{_t('property_updated')}: [bold]{updated.name}[/bold]")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("delete")
def delete_property(
    property_id: int = typer.Argument(...),
    force: bool = typer.Option(False, "--force", "-f"),
) -> None:
    """Delete a property | حذف عقار"""
    with Container() as c:
        user = _require_login(c)
        try:
            prop = c.property_service.get_property(property_id, user)
        except (PropertyNotFoundError, AuthorizationError) as e:
            print_error(str(e))
            raise typer.Exit(1)

        if not force:
            confirmed = Confirm.ask(
                f"[red]{_t('are_you_sure')} Delete '{prop.name}' (#{property_id})?[/red]"
            )
            if not confirmed:
                print_info(_t("operation_cancelled"))
                return

        try:
            c.property_service.delete_property(property_id, user)
            print_success(f"{_t('property_deleted')}: {prop.name}")
        except Exception as e:
            print_error(str(e))
            raise typer.Exit(1)


@app.command("stats")
def property_stats() -> None:
    """Show property statistics | إحصائيات العقارات"""
    with Container() as c:
        user = _require_login(c)
        stats = c.property_service.get_statistics(user)

        from rich import box as rbox
        from rich.table import Table
        table = Table(
            title=f"[bold cyan]{_t('property_stats')}[/bold cyan]",
            box=rbox.ROUNDED, show_header=False,
        )
        table.add_column("Metric", style="bold cyan", width=25)
        table.add_column("Value", justify="right", width=15)

        table.add_row(_t("total_properties"), str(stats["total"]))
        table.add_row(f"[green]{_t('available')}[/green]", str(stats["available"]))
        table.add_row(f"[blue]{_t('occupied')}[/blue]", str(stats["occupied"]))
        table.add_row(f"[yellow]{_t('under_maintenance')}[/yellow]", str(stats["maintenance"]))
        table.add_row(f"[cyan]{_t('reserved')}[/cyan]", str(stats["reserved"]))
        table.add_row(
            f"[bold]{_t('occupancy_rate')}[/bold]",
            f"[bold yellow]{stats['occupancy_rate']}%[/bold yellow]",
        )
        console.print()
        console.print(table)
