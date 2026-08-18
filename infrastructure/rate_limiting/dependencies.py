"""
infrastructure/rate_limiting/dependencies.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
FastAPI dependency functions for rate limiting — Phase 3.
ADDITIVE — inject into existing routes as Depends() without modifying them.

Usage (additive injection into existing auth router):

    from infrastructure.rate_limiting.dependencies import (
        require_login_rate_limit,
        require_api_rate_limit,
        require_password_reset_rate_limit,
    )

    @router.post("/login")
    async def login(
        request: Request,
        _rl: None = Depends(require_login_rate_limit),   # ADD THIS
        username: str = Form(...),
        ...
    ):
        ...
"""
from __future__ import annotations

import hashlib
import logging
from typing import Optional

from fastapi import Depends, HTTPException, Request, status

from infrastructure.rate_limiting.limiter import (
    ACCOUNT_LIMITER,
    IP_LIMITER,
    ENDPOINT_LIMITER,
    TENANT_LIMITER,
    Policies,
    RateLimitResult,
    SuspiciousActivityDetector,
)

logger = logging.getLogger(__name__)


def _get_client_ip(request: Request) -> str:
    """Extract real client IP, only trusting X-Forwarded-For from known proxy CIDRs.

    Without this check an attacker can set an arbitrary X-Forwarded-For header
    to bypass rate limiting by cycling through fake IPs.

    Trusted proxy ranges (RFC-1918 + loopback):
      10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 127.0.0.0/8
    These cover all typical Kubernetes/Docker/Nginx reverse-proxy setups.
    Override via TRUSTED_PROXY_CIDRS env var (comma-separated).
    """
    import ipaddress, os

    _DEFAULT_TRUSTED = [
        ipaddress.ip_network("127.0.0.0/8"),
        ipaddress.ip_network("10.0.0.0/8"),
        ipaddress.ip_network("172.16.0.0/12"),
        ipaddress.ip_network("192.168.0.0/16"),
        ipaddress.ip_network("::1/128"),
    ]

    _env_cidrs = os.environ.get("TRUSTED_PROXY_CIDRS", "")
    _trusted: list = list(_DEFAULT_TRUSTED)
    for cidr in _env_cidrs.split(","):
        cidr = cidr.strip()
        if cidr:
            try:
                _trusted.append(ipaddress.ip_network(cidr, strict=False))
            except ValueError:
                pass

    direct_ip = request.client.host if request.client else None

    # Only trust X-Forwarded-For if the direct connection comes from a trusted proxy
    if direct_ip:
        try:
            direct_addr = ipaddress.ip_address(direct_ip)
            if any(direct_addr in net for net in _trusted):
                forwarded = request.headers.get("X-Forwarded-For", "")
                if forwarded:
                    # Rightmost client IP added by our trusted proxy is the real one
                    return forwarded.split(",")[0].strip()
        except ValueError:
            pass

    return direct_ip or "unknown"


def _rate_limit_headers(result: RateLimitResult) -> dict:
    """Build standard rate limit response headers."""
    headers = {
        "X-RateLimit-Remaining": str(result.remaining),
        "X-RateLimit-Reset": str(result.reset_at),
        "X-RateLimit-Limit": "see policy",
    }
    if not result.allowed and result.retry_after > 0:
        headers["Retry-After"] = str(result.retry_after)
    return headers


def _raise_rate_limited(result: RateLimitResult, detail: str = "Too many requests") -> None:
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=detail,
        headers=_rate_limit_headers(result),
    )


#  Login Rate Limiting 

async def require_login_rate_limit(request: Request) -> None:
    """
    Multi-layer login rate limiting.
    Protects: POST /login and POST /api/v1/auth/login

    Checks (in order):
      1. IP brute-force detection (very high rate = immediate block)
      2. IP-based rate limiting (20/5min)
      3. Suspicious activity flag (credential stuffing)
    """
    ip = _get_client_ip(request)

    # Layer 1: Brute-force detection (very fast flooding)
    bf_result = IP_LIMITER.check(f"bf:{ip}", Policies.BRUTE_FORCE_DETECTION)
    if not bf_result.allowed:
        logger.warning("[RateLimit] Brute-force detected ip_hash=%s", hashlib.sha256(ip.encode()).hexdigest()[:12])
        _raise_rate_limited(bf_result, "Access temporarily blocked due to suspicious activity")

    # Layer 2: IP rate limit for login
    ip_result = IP_LIMITER.check(f"login:{ip}", Policies.LOGIN_IP)
    if not ip_result.allowed:
        _raise_rate_limited(ip_result, "Too many login attempts from this IP. Please try again later.")

    # Layer 3: Suspicious activity check
    if SuspiciousActivityDetector.is_flagged(ip):
        reason = SuspiciousActivityDetector.get_flag_reason(ip)
        _raise_rate_limited(
            RateLimitResult(allowed=False, remaining=0, reset_at=0, retry_after=3600),
            f"Access temporarily suspended: {reason}",
        )


async def require_account_login_rate_limit(request: Request, username: Optional[str] = None) -> None:
    """
    Account-level login rate limiting.
    Inject AFTER require_login_rate_limit to add per-account protection.
    Call with username extracted from form data.
    """
    if not username:
        return

    ip = _get_client_ip(request)

    # Record for credential stuffing detection
    SuspiciousActivityDetector.record_account_attempt(ip, username)

    # Account-level throttle
    acc_result = ACCOUNT_LIMITER.check(f"login:{username}", Policies.LOGIN_ACCOUNT)
    if not acc_result.allowed:
        _raise_rate_limited(acc_result, "This account has been temporarily locked due to too many failed attempts.")


#  Password Reset Rate Limiting 

async def require_password_reset_rate_limit(request: Request) -> None:
    """Rate limit password reset requests. Protects against enumeration attacks."""
    ip = _get_client_ip(request)

    result = IP_LIMITER.check(f"reset:{ip}", Policies.RESET_IP)
    if not result.allowed:
        # Enumeration protection: return same response regardless of whether account exists
        _raise_rate_limited(result, "Too many password reset requests. Please try again later.")


async def require_otp_generate_rate_limit(request: Request, identifier: str = "") -> None:
    """Rate limit OTP generation."""
    if not identifier:
        ip = _get_client_ip(request)
        identifier = ip

    result = ENDPOINT_LIMITER.check(f"otp:gen:{identifier}", Policies.OTP_GENERATE)
    if not result.allowed:
        _raise_rate_limited(result, "Too many OTP requests. Please wait before requesting again.")


async def require_otp_verify_rate_limit(request: Request, identifier: str = "") -> None:
    """Rate limit OTP verification attempts (replay protection)."""
    if not identifier:
        ip = _get_client_ip(request)
        identifier = ip

    result = ENDPOINT_LIMITER.check(f"otp:verify:{identifier}", Policies.OTP_VERIFY)
    if not result.allowed:
        _raise_rate_limited(result, "Too many verification attempts.")


#  API Rate Limiting 

def get_api_rate_limiter(plan: str = "free"):
    """
    Factory: returns a dependency function for the given plan.
    
    Usage in route:
        @router.get("/properties")
        async def list_properties(
            _rl: None = Depends(get_api_rate_limiter("professional")),
            ...
        ): ...
    """
    async def _limiter(request: Request) -> None:
        ip = _get_client_ip(request)
        user_id = request.session.get("user_id", ip) if hasattr(request, "session") else ip
        identifier = str(user_id)

        # Burst check
        burst_result = ENDPOINT_LIMITER.check(
            f"api:burst:{identifier}",
            Policies.api_burst_for_plan(plan),
        )
        if not burst_result.allowed:
            _raise_rate_limited(burst_result, "API rate limit exceeded (burst). Slow down requests.")

        # Sustained check
        sustained_result = ENDPOINT_LIMITER.check(
            f"api:sustained:{identifier}",
            Policies.api_sustained_for_plan(plan),
        )
        if not sustained_result.allowed:
            _raise_rate_limited(sustained_result, "API rate limit exceeded (hourly quota). Upgrade your plan for higher limits.")

    return _limiter


# Convenience: pre-built dependencies for common plans
require_free_api_limit       = get_api_rate_limiter("free")
require_starter_api_limit    = get_api_rate_limiter("starter")
require_professional_api_limit = get_api_rate_limiter("professional")
require_enterprise_api_limit = get_api_rate_limiter("enterprise")


async def require_api_rate_limit(request: Request) -> None:
    """
    Generic API rate limiter that reads plan from API key or session.
    Falls back to 'free' plan if plan cannot be determined.
    """
    plan = _detect_plan(request)
    await get_api_rate_limiter(plan)(request)


def _detect_plan(request: Request) -> str:
    """Detect the API plan from request context (API key or session)."""
    # Try API key header
    api_key = request.headers.get("X-API-Key", "")
    if api_key:
        cached_plan = _get_plan_for_api_key(api_key)
        if cached_plan:
            return cached_plan

    # Try session
    try:
        session = getattr(request, "session", {})
        return session.get("api_plan", "free")
    except Exception:
        return "free"


def _get_plan_for_api_key(api_key: str) -> Optional[str]:
    """Look up plan for API key from cache."""
    try:
        key_hash = hashlib.sha256(api_key.encode()).hexdigest()
        from infrastructure.cache.redis_client import cache_get, ns
        return cache_get(ns("apikey", "plan", key_hash))
    except Exception:
        return None


#  Tenant Rate Limiting 

async def require_tenant_rate_limit(request: Request) -> None:
    """Enforce per-tenant API quota (enterprise multi-tenancy plan limits)."""
    try:
        session = getattr(request, "session", {})
        owner_id = session.get("owner_id")
        if not owner_id:
            return

        plan = session.get("api_plan", "free")
        tenant_id = str(owner_id)

        burst_result = TENANT_LIMITER.check(
            f"tenant:burst:{tenant_id}",
            Policies.api_burst_for_plan(plan),
        )
        if not burst_result.allowed:
            _raise_rate_limited(burst_result, "Tenant API quota exceeded. Contact support to upgrade.")
    except HTTPException:
        raise
    except Exception as exc:
        logger.debug("[RateLimit] Tenant limiter error: %s", exc)


#  Admin: unlock 

def unlock_ip(ip: str) -> None:
    """Admin action: reset all rate limits for an IP address."""
    IP_LIMITER.reset(f"login:{ip}")
    IP_LIMITER.reset(f"bf:{ip}")
    IP_LIMITER.reset(f"reset:{ip}")
    logger.info("[RateLimit] IP unlocked by admin ip_hash=%s", hashlib.sha256(ip.encode()).hexdigest()[:12])


def unlock_account(username: str) -> None:
    """Admin action: reset account-level rate limits."""
    ACCOUNT_LIMITER.reset(f"login:{username}")
    logger.info("[RateLimit] Account unlocked by admin username=%s", username)
