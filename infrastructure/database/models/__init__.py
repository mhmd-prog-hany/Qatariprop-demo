"""infrastructure/database/models/__init__.py"""
from . import enterprise_expansion_models  # noqa: F401 — registers ORM models
from . import (
    audit_model,
    commission_model,
    contract_model,
    document_model,
    enterprise_models,
    expense_model,
    gateway_transaction_model,
    import_model,
    maintenance_model,
    payment_model,
    portal_session_model,
    property_model,
    tenant_model,
    user_model,
    whatsapp_model,
)
from .audit_model import AuditLogORM
from .commission_model import AgentORM, CommissionORM, CommissionRuleORM
from .contract_model import ContractORM
from .document_model import DocumentORM
from .expense_model import ExpenseCategoryORM, ExpenseORM, VendorORM
from .gateway_transaction_model import GatewayTransactionORM
from .import_model import ImportJobORM
from .maintenance_model import MaintenanceORM
from .payment_model import PaymentORM
from .portal_session_model import PortalSessionORM
from .property_model import PropertyORM
from .tenant_model import TenantORM
from .user_model import UserORM
from .whatsapp_model import WhatsAppMessageORM, WhatsAppSettingsORM, WhatsAppTemplateORM
from .enterprise_models import (
    # Feature 1: Multi-Tenant 2.0
    CompanyTenantORM,
    CompanySettingsORM,
    CompanyFeatureFlagORM,
    CompanyUsageMetricORM,
    CompanySubscriptionORM,
    # Feature 2: Enterprise Security
    User2FASettingsORM,
    UserTrustedDeviceORM,
    SSOConfigurationORM,
    SSOSessionORM,
    # Feature 3: White Label
    WhiteLabelBrandORM,
    WhiteLabelDomainORM,
    WhiteLabelThemeORM,
    # Feature 4: API Platform
    APIKeyORM,
    APIRateLimitORM,
    WebhookEndpointORM,
    WebhookDeliveryORM,
    # Feature 5: Notification Center
    NotificationMessageORM,
    NotificationTemplateORM,
    NotificationPreferenceORM,
    NotificationPolicyORM,
    # Feature 6: Workflow Engine
    WorkflowDefinitionORM,
    WorkflowStepORM,
    WorkflowInstanceORM,
    WorkflowTaskORM,
    WorkflowEscalationORM,
    WorkflowAuditTrailORM,
)
from .enterprise_expansion_models import (
    # AI Intelligence Platform
    AIProviderConfigORM,
    AIRentalAnalysisORM,
    AIVacancyForecastORM,
    AIPortfolioAdvisoryORM,
    AICopilotSessionORM,
    AICopilotMessageORM,
    AIUsageLogORM,
    # Valuation Intelligence
    ValuationRequestORM,
    ValuationComparableORM,
    ValuationHistoryORM,
    # Maintenance Operations
    MaintenanceAssetORM,
    MaintenanceTechnicianORM,
    MaintenanceScheduleORM,
    MaintenanceWorkOrderORM,
    MaintenanceEscalationORM,
    # Visitor Management
    VisitorRegistrationORM,
    VisitorAccessPassORM,
    VisitorCheckLogORM,
    # Smart Property & IoT
    SmartDeviceORM,
    SmartAccessRuleORM,
    SmartAccessEventORM,
    IoTEventStreamORM,
    SmartAlertORM,
)

__all__ = [
    "AgentORM",
    "AuditLogORM",
    "CommissionORM",
    "CommissionRuleORM",
    "ContractORM",
    "DocumentORM",
    "ExpenseCategoryORM",
    "ExpenseORM",
    "GatewayTransactionORM",
    "ImportJobORM",
    "MaintenanceORM",
    "PaymentORM",
    "PortalSessionORM",
    "PropertyORM",
    "TenantORM",
    "UserORM",
    "VendorORM",
    "WhatsAppMessageORM",
    "WhatsAppSettingsORM",
    "WhatsAppTemplateORM",
    # module refs
    "audit_model", "commission_model", "contract_model", "document_model",
    "enterprise_models", "expense_model", "gateway_transaction_model",
    "import_model", "maintenance_model", "payment_model", "portal_session_model",
    "property_model", "tenant_model", "user_model", "whatsapp_model",
    # Feature 1
    "CompanyTenantORM", "CompanySettingsORM", "CompanyFeatureFlagORM",
    "CompanyUsageMetricORM", "CompanySubscriptionORM",
    # Feature 2
    "User2FASettingsORM", "UserTrustedDeviceORM", "SSOConfigurationORM", "SSOSessionORM",
    # Feature 3
    "WhiteLabelBrandORM", "WhiteLabelDomainORM", "WhiteLabelThemeORM",
    # Feature 4
    "APIKeyORM", "APIRateLimitORM", "WebhookEndpointORM", "WebhookDeliveryORM",
    # Feature 5
    "NotificationMessageORM", "NotificationTemplateORM",
    "NotificationPreferenceORM", "NotificationPolicyORM",
    # Feature 6
    "WorkflowDefinitionORM", "WorkflowStepORM", "WorkflowInstanceORM",
    "WorkflowTaskORM", "WorkflowEscalationORM", "WorkflowAuditTrailORM",
]

#  Phase 16: CRM & Revenue Operations Platform (ADDITIVE) 
from . import crm_models  # noqa: F401 — registers all 18 CRM ORM tables
from .crm_models import (
    # 16A Lead Intelligence
    LeadORM,
    LeadContactORM,
    # 16C Prospect & Journey
    ProspectORM,
    ViewingORM,
    NegotiationORM,
    # 16D Pipeline
    PipelineORM,
    PipelineStageORM,
    PipelineCardORM,
    PipelineCardStageHistoryORM,
    # 16E Forecasting
    RevenueForecastORM,
    # 16F Tasks
    CRMTaskORM,
    # 16G Timeline
    LeadActivityORM,
    # 16H Scoring
    LeadScoreEventORM,
    # 16B Source Attribution
    LeadSourceMetricORM,
    AgentPerformanceMetricORM,
    # 16J Analytics
    CRMAnalyticsSnapshotORM,
    # 16L Audit
    CRMAuditLogORM,
    # 16M AI Extensions
    CRMAIExtensionORM,
)
