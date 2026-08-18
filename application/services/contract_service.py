"""
application/services/contract_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Rental contract lifecycle management service.
خدمة إدارة دورة حياة عقود الإيجار.
"""

from __future__ import annotations

import logging

from application.dto import (
    ContractCreateDTO,
    ContractRenewDTO,
    ContractResponseDTO,
    ContractTerminateDTO,
)
from application.interfaces import IContractRepository, IPropertyRepository, ITenantRepository
from domain.exceptions import (
    AuthorizationError,
    ContractNotFoundError,
    ContractOverlapError,
    PropertyNotAvailableError,
    PropertyNotFoundError,
    TenantNotFoundError,
)
from domain.models.contract import Contract
from domain.models.user import User
from domain.value_objects.money import Money

logger = logging.getLogger(__name__)


class ContractService:
    """
    Rental contract service.

    Manages the full lease lifecycle: creation, activation,
    signing, renewal, and termination.
    """

    def __init__(
        self,
        contract_repository: IContractRepository,
        property_repository: IPropertyRepository,
        tenant_repository: ITenantRepository,
    ) -> None:
        self._contracts = contract_repository
        self._properties = property_repository
        self._tenants = tenant_repository

    def create_contract(self, dto: ContractCreateDTO, current_user: User) -> Contract:
        """Create a new rental contract (initially as DRAFT)."""
        if not (current_user.is_admin or current_user.is_owner):
            raise AuthorizationError("Only admins and owners can create contracts")

        # Validate property exists and is available
        prop = self._properties.get_by_id(dto.property_id)
        if not prop:
            raise PropertyNotFoundError(dto.property_id)
        if not prop.is_leasable():
            raise PropertyNotAvailableError(dto.property_id, prop.status.value)

        # Validate tenant exists
        tenant = self._tenants.get_by_id(dto.tenant_id)
        if not tenant:
            raise TenantNotFoundError(dto.tenant_id)
        if tenant.is_blacklisted:
            from domain.exceptions import BusinessRuleViolationError
            raise BusinessRuleViolationError(
                f"Tenant {tenant.full_name} is blacklisted and cannot lease properties"
            )

        # Check for overlapping contracts on this property
        if self._contracts.has_overlapping_contract(
            dto.property_id, dto.start_date, dto.end_date
        ):
            raise ContractOverlapError(
                dto.property_id, str(dto.start_date), str(dto.end_date)
            )

        contract_number = self._contracts.get_next_contract_number()
        monthly_rent = Money.of(dto.monthly_rent, dto.currency)
        security_deposit = Money.of(dto.security_deposit, dto.currency)

        contract = Contract(
            id=None,
            contract_number=contract_number,
            property_id=dto.property_id,
            tenant_id=dto.tenant_id,
            owner_id=dto.owner_id,
            start_date=dto.start_date,
            end_date=dto.end_date,
            monthly_rent=monthly_rent,
            security_deposit=security_deposit,
            payment_frequency=dto.payment_frequency,
            grace_period_days=dto.grace_period_days,
            late_fee_percentage=dto.late_fee_percentage,
            auto_renew=dto.auto_renew,
            renewal_notice_days=dto.renewal_notice_days,
            notes=dto.notes,
        )

        saved = self._contracts.save(contract)
        logger.info("Contract created: %s (property=%d, tenant=%d)",
                    saved.contract_number, saved.property_id, saved.tenant_id)
        return saved

    def activate_contract(self, contract_id: int, current_user: User) -> Contract:
        """Activate a contract (admin action, skips signature)."""
        contract = self._get_contract_authorized(contract_id, current_user)
        contract.activate()

        # Update property status
        prop = self._properties.get_by_id(contract.property_id)
        if prop:
            prop.mark_occupied()
            self._properties.save(prop)

        saved = self._contracts.save(contract)
        logger.info("Contract activated: %s", saved.contract_number)
        return saved

    def sign_contract(self, contract_id: int, party: str,
                      current_user: User) -> Contract:
        """
        Record a signature on the contract.

        Args:
            contract_id: Contract to sign.
            party: 'tenant' or 'owner'.
            current_user: The signing party.
        """
        contract = self._get_contract_authorized(contract_id, current_user)

        if party == "tenant":
            contract.sign_by_tenant()
        elif party == "owner":
            contract.sign_by_owner()
        else:
            raise ValueError("party must be 'tenant' or 'owner'")

        # If fully signed, update property
        if contract.is_active:
            prop = self._properties.get_by_id(contract.property_id)
            if prop:
                prop.mark_occupied()
                self._properties.save(prop)

        saved = self._contracts.save(contract)
        logger.info("Contract signed by %s: %s", party, saved.contract_number)
        return saved

    def terminate_contract(
        self, contract_id: int, dto: ContractTerminateDTO, current_user: User
    ) -> Contract:
        """Terminate an active contract."""
        contract = self._get_contract_authorized(contract_id, current_user)

        contract.terminate(
            reason=dto.reason,
            notes=dto.notes,
            effective_date=dto.effective_date,
        )

        # Free up the property
        prop = self._properties.get_by_id(contract.property_id)
        if prop:
            prop.mark_available()
            self._properties.save(prop)

        saved = self._contracts.save(contract)
        logger.info("Contract terminated: %s (reason=%s)",
                    saved.contract_number, dto.reason.value)
        return saved

    def renew_contract(
        self, contract_id: int, dto: ContractRenewDTO, current_user: User
    ) -> tuple[Contract, Contract]:
        """
        Renew a contract by creating a new one and marking old as renewed.

        Returns:
            Tuple of (old_contract, new_contract).
        """
        old_contract = self._get_contract_authorized(contract_id, current_user)

        # Check for overlaps on new period
        if self._contracts.has_overlapping_contract(
            old_contract.property_id, dto.new_start_date, dto.new_end_date,
            exclude_contract_id=contract_id,
        ):
            raise ContractOverlapError(
                old_contract.property_id,
                str(dto.new_start_date),
                str(dto.new_end_date),
            )

        new_rent = (
            Money.of(dto.new_monthly_rent, old_contract.monthly_rent.currency)
            if dto.new_monthly_rent
            else old_contract.monthly_rent
        )
        new_deposit = (
            Money.of(dto.new_security_deposit, old_contract.security_deposit.currency)
            if dto.new_security_deposit
            else old_contract.security_deposit
        )

        new_contract_number = self._contracts.get_next_contract_number()
        new_contract = Contract(
            id=None,
            contract_number=new_contract_number,
            property_id=old_contract.property_id,
            tenant_id=old_contract.tenant_id,
            owner_id=old_contract.owner_id,
            start_date=dto.new_start_date,
            end_date=dto.new_end_date,
            monthly_rent=new_rent,
            security_deposit=new_deposit,
            payment_frequency=old_contract.payment_frequency,
            grace_period_days=old_contract.grace_period_days,
            late_fee_percentage=old_contract.late_fee_percentage,
            auto_renew=old_contract.auto_renew,
            renewal_notice_days=old_contract.renewal_notice_days,
            parent_contract_id=old_contract.id,
            notes=dto.notes,
        )
        new_contract.activate()

        saved_new = self._contracts.save(new_contract)
        old_contract.renew(saved_new.id)  # type: ignore[arg-type]
        saved_old = self._contracts.save(old_contract)

        logger.info("Contract renewed: %s → %s",
                    old_contract.contract_number, new_contract_number)
        return saved_old, saved_new

    def get_expiring_soon(self, days: int = 30) -> list[Contract]:
        """Return contracts expiring within `days` days."""
        return self._contracts.get_expiring_soon(days=days)

    def get_contract(self, contract_id: int, current_user: User) -> Contract:
        """Get a contract by ID with authorization check."""
        return self._get_contract_authorized(contract_id, current_user)

    def list_contracts(
        self,
        current_user: User,
        property_id: int | None = None,
        tenant_id: int | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Contract], int]:
        """List contracts with filters."""
        owner_id = current_user.id if current_user.is_owner else None
        return self._contracts.get_all(
            owner_id=owner_id,
            property_id=property_id,
            tenant_id=tenant_id,
            status=status,
            page=page,
            page_size=page_size,
        )

    def _get_contract_authorized(self, contract_id: int, current_user: User) -> Contract:
        """Fetch contract and verify access rights."""
        contract = self._contracts.get_by_id(contract_id)
        if not contract:
            raise ContractNotFoundError(contract_id)
        if current_user.is_owner and contract.owner_id != current_user.id:
            raise AuthorizationError("Access denied to this contract")
        if current_user.is_tenant and contract.tenant_id != current_user.id:
            raise AuthorizationError("Access denied to this contract")
        return contract

    def to_response_dto(self, contract: Contract) -> ContractResponseDTO:
        """Convert Contract entity to response DTO."""
        return ContractResponseDTO(
            id=contract.id,  # type: ignore[arg-type]
            contract_number=contract.contract_number,
            property_id=contract.property_id,
            tenant_id=contract.tenant_id,
            owner_id=contract.owner_id,
            status=contract.status,
            start_date=contract.start_date,
            end_date=contract.end_date,
            monthly_rent_amount=contract.monthly_rent.amount,
            monthly_rent_currency=contract.monthly_rent.currency,
            security_deposit_amount=contract.security_deposit.amount,
            payment_frequency=contract.payment_frequency,
            days_remaining=contract.days_remaining,
            is_fully_signed=contract.is_fully_signed,
            created_at=contract.created_at,
        )
