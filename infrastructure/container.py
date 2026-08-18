"""
infrastructure/container.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Dependency injection container for QatariProp.
Wires all layers together: repositories → services → CLI commands.

حاوية حقن التبعيات — تربط جميع الطبقات معاً.
"""

from __future__ import annotations

from functools import cached_property

from sqlalchemy.orm import Session

from application.services import (
    AuthService,
    ContractService,
    MaintenanceService,
    PaymentService,
    PropertyService,
    ReportService,
    TenantService,
)
from application.services.document_service import DocumentService
from infrastructure.audit import AuditService, get_audit_service
from infrastructure.config.settings import Settings, get_settings
from infrastructure.whatsapp import WhatsAppAutomationEngine, WhatsAppService
from infrastructure.payments import PaymentGatewayService
from infrastructure.database.base import SessionFactory
from infrastructure.database.repositories import (
    SQLAlchemyContractRepository,
    SQLAlchemyDocumentRepository,
    SQLAlchemyMaintenanceRepository,
    SQLAlchemyPaymentRepository,
    SQLAlchemyPropertyRepository,
    SQLAlchemyTenantRepository,
    SQLAlchemyUserRepository,
)
from infrastructure.notifications import NotificationService
from application.services.analytics_service import AnalyticsService
from application.services.expense_service import ExpenseService
from application.services.commission_service import CommissionService
from infrastructure.importexport import BulkImportService, BulkExportService

from infrastructure.security import BcryptPasswordHasher, FileSessionStore


class Container:
    """
    Application service container.

    Lazily instantiates and caches all application services and their
    dependencies. A new database session is created per container instance.

    حاوية خدمات التطبيق. تُنشئ وتخزن مؤقتاً جميع الخدمات وتبعياتها.
    يتم إنشاء جلسة قاعدة بيانات جديدة لكل نسخة من الحاوية.

    Usage:
        with Container() as c:
            service = c.property_service
            props, total = service.list_properties(current_user)
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._session: Session | None = None

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    def __enter__(self) -> Container:
        self._session = SessionFactory()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._session:
            if exc_type is None:
                try:
                    self._session.commit()
                except Exception:
                    self._session.rollback()
                    raise
            else:
                self._session.rollback()
            self._session.close()
            self._session = None

    @property
    def session(self) -> Session:
        if self._session is None:
            self._session = SessionFactory()
        return self._session

    # ------------------------------------------------------------------
    # Infrastructure
    # ------------------------------------------------------------------

    @cached_property
    def password_hasher(self) -> BcryptPasswordHasher:
        return BcryptPasswordHasher()

    @cached_property
    def session_store(self) -> FileSessionStore:
        return FileSessionStore(self._settings.SESSION_FILE)

    @cached_property
    def notification_service(self) -> NotificationService:
        return NotificationService()

    # ------------------------------------------------------------------
    # Repositories
    # ------------------------------------------------------------------

    @property
    def user_repository(self) -> SQLAlchemyUserRepository:
        return SQLAlchemyUserRepository(self.session)

    @property
    def property_repository(self) -> SQLAlchemyPropertyRepository:
        return SQLAlchemyPropertyRepository(self.session)

    @property
    def tenant_repository(self) -> SQLAlchemyTenantRepository:
        return SQLAlchemyTenantRepository(self.session)

    @property
    def contract_repository(self) -> SQLAlchemyContractRepository:
        return SQLAlchemyContractRepository(self.session)

    @property
    def payment_repository(self) -> SQLAlchemyPaymentRepository:
        return SQLAlchemyPaymentRepository(self.session)

    @property
    def maintenance_repository(self) -> SQLAlchemyMaintenanceRepository:
        return SQLAlchemyMaintenanceRepository(self.session)

    @property
    def document_repository(self) -> SQLAlchemyDocumentRepository:
        return SQLAlchemyDocumentRepository(self.session)

    # ------------------------------------------------------------------
    # Application services
    # ------------------------------------------------------------------

    @property
    def auth_service(self) -> AuthService:
        return AuthService(
            user_repository=self.user_repository,
            password_hasher=self.password_hasher,
            session_store=self.session_store,
        )

    @property
    def property_service(self) -> PropertyService:
        return PropertyService(property_repository=self.property_repository)

    @property
    def tenant_service(self) -> TenantService:
        return TenantService(
            tenant_repository=self.tenant_repository,
            contract_repository=self.contract_repository,
        )

    @property
    def contract_service(self) -> ContractService:
        return ContractService(
            contract_repository=self.contract_repository,
            property_repository=self.property_repository,
            tenant_repository=self.tenant_repository,
        )

    @property
    def payment_service(self) -> PaymentService:
        return PaymentService(
            payment_repository=self.payment_repository,
            contract_repository=self.contract_repository,
        )

    @property
    def maintenance_service(self) -> MaintenanceService:
        return MaintenanceService(
            maintenance_repository=self.maintenance_repository,
        )

    @property
    def report_service(self) -> ReportService:
        return ReportService(
            payment_repository=self.payment_repository,
            property_repository=self.property_repository,
            contract_repository=self.contract_repository,
            maintenance_repository=self.maintenance_repository,
        )

    @property
    def document_service(self) -> DocumentService:
        return DocumentService(repository=self.document_repository)

    # ------------------------------------------------------------------
    # Helper: get current user from session
    # ------------------------------------------------------------------

    def get_current_user(self):
        """Return the currently logged-in User, or None."""
        session_info = self.session_store.get_current()
        if not session_info:
            return None
        user_id, _token = session_info
        return self.user_repository.get_by_id(user_id)


    # ------------------------------------------------------------------
    # Audit Log System
    # ------------------------------------------------------------------

    @cached_property
    def audit_service(self) -> "AuditService":
        """Process-level singleton audit service (background writer thread)."""
        return get_audit_service()

    # ------------------------------------------------------------------
    # WhatsApp Business API
    # ------------------------------------------------------------------

    @property
    def whatsapp_service(self) -> "WhatsAppService":
        return WhatsAppService(session=self.session)

    @property
    def whatsapp_automation(self) -> "WhatsAppAutomationEngine":
        return WhatsAppAutomationEngine(self.whatsapp_service)

    @property
    def gateway_service(self) -> "PaymentGatewayService":
        """Payment gateway service — initiates/verifies online payments."""
        return PaymentGatewayService(self.session)


#  V6 Enterprise Extension 



    #  V6 Enterprise Services 

    @property
    def analytics_service(self) -> "AnalyticsService":
        """Premium analytics & reporting engine."""
        return AnalyticsService(session=self.session)

    @property
    def expense_service(self) -> "ExpenseService":
        """Enterprise expense management."""
        return ExpenseService(session=self.session)

    @property
    def commission_service(self) -> "CommissionService":
        """Commission calculation engine."""
        return CommissionService(session=self.session)

    @property
    def bulk_import_service(self) -> "BulkImportService":
        """Bulk import engine."""
        return BulkImportService(session=self.session)

    @property
    def bulk_export_service(self) -> "BulkExportService":
        """Bulk export engine."""
        return BulkExportService(session=self.session)

    # NOTE: V6 services appended below — existing cached_property entries preserved above.

    #  Enterprise Premium Expansion Services 

    @property
    def ai_platform_service(self):
        """Enterprise AI Intelligence Platform."""
        from infrastructure.ai_platform.services.ai_service import AIPlatformService
        return AIPlatformService(session=self.session)

    @property
    def valuation_service(self):
        """Property Valuation Intelligence Suite."""
        from infrastructure.valuation.valuation_service import ValuationService
        return ValuationService(session=self.session)

    @property
    def maintenance_ops_service(self):
        """Maintenance Operations Center."""
        from infrastructure.maintenance_ops.maintenance_ops_service import MaintenanceOpsService
        return MaintenanceOpsService(session=self.session)

    @property
    def visitor_service(self):
        """Visitor Management Platform."""
        from infrastructure.visitor_management.visitor_service import VisitorManagementService
        return VisitorManagementService(session=self.session)

    @property
    def smart_property_service(self):
        """Smart Property & IoT Platform."""
        from infrastructure.smart_property.smart_property_service import SmartPropertyService
        return SmartPropertyService(session=self.session)
