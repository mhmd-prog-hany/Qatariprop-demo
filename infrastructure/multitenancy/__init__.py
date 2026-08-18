"""
infrastructure/multitenancy/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Multi-Tenancy isolation layer for QatariProp V3.

Architecture: Row-Level Security (RLS) via owner_id on every data table.


Every database query MUST run inside a live TenantContext.  The context
carries the resolved owner_id and an admin-bypass flag.  Repositories
read the context and inject WHERE owner_id = :oid automatically through
the guards module.


                     Request lifecycle                               
                                                                     
  HTTP Request                                                       
                                                                    
                                                                    
  SessionMiddleware          (adds request.session)                  
                                                                    
                                                                    
  TenantContextMiddleware    (seeds ctx from session — fast path)    
                                                                    
                                                                    
  Route Handler                                                      
                                                                    
       Depends(get_current_user)                                  
                                                                   
              DB lookup (validates user still exists)            
              set_tenant_context(TenantContext(...))   
                               authoritative set                    
                                                                    
       Service → Repository                                       
                                                                    
               require_tenant_context()   (hard assert)           
               apply_owner_filter(stmt)   (WHERE injection)       
                                                                     
  Response → TenantContextMiddleware calls clear_tenant_context()    


Isolation guarantees:
  - OWNER  → sees ONLY their own properties/tenants/contracts/payments/docs
  - ADMIN  → sees ALL records (can_bypass_tenant_filter == True)
  - STAFF  → future: owner_id set to master-owner's id in get_current_user

Thread-safety:
  TenantContext uses Python contextvars — one independent context per
  async coroutine / thread.  Safe under multi-worker uvicorn deployment.

Document Management (V3 addition):
  DocumentORM follows the same owner_id RLS pattern as all other entities.
  SQLAlchemyDocumentRepository uses apply_owner_filter() / assert_owns()
  identically to PropertyRepository, TenantRepository, etc.
"""
from infrastructure.multitenancy.context import (
    TenantContext,
    clear_tenant_context,
    get_current_tenant_context,
    require_tenant_context,
    set_tenant_context,
    tenant_scope,
)
from infrastructure.multitenancy.guards import (
    apply_owner_filter,
    apply_owner_filter_optional,
    assert_admin,
    assert_owns,
    get_current_owner_id,
    is_admin,
)

__all__ = [
    # Context management
    "TenantContext",
    "get_current_tenant_context",
    "set_tenant_context",
    "clear_tenant_context",
    "require_tenant_context",
    "tenant_scope",
    # Guards
    "apply_owner_filter",
    "apply_owner_filter_optional",
    "assert_owns",
    "assert_admin",
    "get_current_owner_id",
    "is_admin",
]
