"""
infrastructure/error_handling/htmx_errors.py
=============================================
HTMX-Aware Error Handling — Fix #4
=====================================

الوضع الحالي
-------------
بعض الـ API routes بترجع RedirectResponse لو المستخدم مش authenticated.
الـ HTMX مبيعرفش يتعامل معاها صح — بيعمل partial redirect جوه الـ div
بدل ما يعمل full-page redirect، فالـ UX بتتكسر.

الحل
-----
1. HTMXErrorMiddleware
   يعترض كل exception response ويحوّل:
   • 401 Unauthorized   → HX-Redirect: /login
   • 402 Payment Required → HX-Redirect: /billing/subscribe
   • 403 Forbidden       → HTMX-friendly error partial
   • 422 Validation      → inline error HTML للـ form fields
   • 5xx Server Error    → toast notification بدل صفحة بيضا

2. htmx_redirect()
   Helper بديل لـ RedirectResponse يستخدمه الكود الموجود
   بدل ما يحتاج يتعدّل كتير.

3. session_expired_response()
   رد جاهز لما الـ session تخلص وفي HTMX request شغّال.

Integration
-----------
web_main.py — أضف الـ middleware:

    from infrastructure.error_handling.htmx_errors import HTMXErrorMiddleware
    app.add_middleware(HTMXErrorMiddleware)

deps.py — بدّل RedirectResponse بـ htmx_redirect:

    from infrastructure.error_handling.htmx_errors import htmx_redirect

    def get_current_user(request: Request, ...):
        if not session_user:
            return htmx_redirect(request, "/login")
        ...

ADDITIVE — لا يتعدّل أي ملف موجود.
"""
from __future__ import annotations

import json
import logging
from typing import Callable

from fastapi import Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

logger = logging.getLogger(__name__)

# 
# HTML snippets للـ HTMX error partials
# 

def _toast_html(message: str, kind: str = "error") -> str:
    """
    Returns a small HTML snippet that renders a toast notification.
    يفترض إن في #toast-container في الـ base.html.
    """
    color = {
        "error":   "#ef4444",
        "warning": "#f59e0b",
        "info":    "#3b82f6",
    }.get(kind, "#ef4444")
    return f"""
<div id="toast-container"
     hx-swap-oob="beforeend"
     style="position:fixed;top:1rem;left:1rem;z-index:9999">
  <div style="background:{color};color:#fff;padding:.75rem 1.25rem;
              border-radius:.5rem;margin-bottom:.5rem;
              box-shadow:0 4px 12px rgba(0,0,0,.15);
              animation:fadeIn .3s ease">
    {message}
  </div>
</div>
"""


def _login_modal_html(redirect_to: str = "/") -> str:
    """
    Inline partial: انتهت الجلسة — زر لإعادة تسجيل الدخول.
    """
    return f"""
<div id="session-expired-modal"
     hx-swap-oob="true"
     style="position:fixed;inset:0;background:rgba(0,0,0,.5);
            display:flex;align-items:center;justify-content:center;z-index:10000">
  <div style="background:#fff;border-radius:1rem;padding:2rem;max-width:24rem;
              text-align:center;box-shadow:0 20px 60px rgba(0,0,0,.3)">
    <h3 style="margin:0 0 .5rem;font-size:1.1rem">انتهت جلستك</h3>
    <p style="color:#6b7280;margin:0 0 1.5rem;font-size:.9rem">
      لأسباب أمنية، يرجى تسجيل الدخول من جديد للمتابعة.
    </p>
    <a href="/login?next={redirect_to}"
       style="display:inline-block;background:#1d4ed8;color:#fff;
              padding:.6rem 1.5rem;border-radius:.5rem;text-decoration:none;
              font-weight:600">
      تسجيل الدخول
    </a>
  </div>
</div>
"""


# 
# Middleware
# 

class HTMXErrorMiddleware(BaseHTTPMiddleware):
    """
    Starlette middleware — يعترض HTTP error responses ويضبطها
    بحيث تشتغل صح مع HTMX partial requests.

    السلوك
    -------
    - لو الطلب HTMX (HX-Request header موجود):
        401 → HX-Redirect header بدل redirect response عادي
        402 → HX-Redirect لصفحة الاشتراك + toast
        403 → toast error بالعربي
        422 → inline error بجانب الـ form field
        5xx → toast "حدث خطأ في الخادم"

    - لو الطلب عادي (مش HTMX):
        كل حاجة بتمشي عادي — الـ middleware ما بيمسّهاش.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)
        is_htmx = bool(request.headers.get("HX-Request"))

        if not is_htmx:
            # A browser form submission must never strand the user on
            # FastAPI's raw JSON error document. Return to the login UI for
            # dependency-level validation/rate-limit failures.
            if (
                request.method == "POST"
                and request.url.path in {"/login", "/register", "/tenant-portal/login"}
                and response.status_code in {
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    status.HTTP_429_TOO_MANY_REQUESTS,
                }
            ):
                return RedirectResponse(url=f"{request.url.path}?error=login_failed", status_code=303)
            return response

        code = response.status_code

        #  401: Not authenticated 
        if code == status.HTTP_401_UNAUTHORIZED:
            next_url = str(request.url.path)
            logger.debug("[HTMX] 401 → HX-Redirect /login for %s", next_url)
            return HTMLResponse(
                content=_login_modal_html(next_url),
                status_code=200,   # HTMX يتجاهل غير 2xx في الـ swap
                headers={
                    "HX-Redirect": f"/login?next={next_url}",
                },
            )

        #  402: Payment Required 
        if code == status.HTTP_402_PAYMENT_REQUIRED:
            logger.debug("[HTMX] 402 → redirect /billing/subscribe")
            return HTMLResponse(
                content=_toast_html("اشتراكك منتهي. جارٍ التحويل لصفحة الدفع…", "warning"),
                status_code=200,
                headers={"HX-Redirect": "/billing/subscribe"},
            )

        #  403: Forbidden 
        if code == status.HTTP_403_FORBIDDEN:
            detail = await self._extract_detail(response, "ليس لديك صلاحية لتنفيذ هذا الإجراء.")
            return HTMLResponse(
                content=_toast_html(detail, "error"),
                status_code=200,
            )

        #  422: Validation Error 
        if code == status.HTTP_422_UNPROCESSABLE_ENTITY:
            detail = await self._extract_detail(response, "تحقق من البيانات المدخلة.")
            return HTMLResponse(
                content=_toast_html(f"بيانات غير صحيحة: {detail}", "error"),
                status_code=200,
            )

        #  429: Rate Limited 
        if code == status.HTTP_429_TOO_MANY_REQUESTS:
            detail = await self._extract_detail(response, "الرجاء الانتظار قبل المحاولة مجدداً.")
            retry = response.headers.get("Retry-After", "60")
            return HTMLResponse(
                content=_toast_html(f"{detail} (انتظر {retry} ثانية)", "warning"),
                status_code=200,
                headers={"Retry-After": retry},
            )

        #  5xx: Server Error 
        if code >= 500:
            logger.error("[HTMX] 5xx response: %d for %s", code, request.url.path)
            return HTMLResponse(
                content=_toast_html(
                    "حدث خطأ في الخادم. يرجى المحاولة مرة أخرى أو التواصل مع الدعم.", "error"
                ),
                status_code=200,
            )

        return response

    @staticmethod
    async def _extract_detail(response: Response, fallback: str) -> str:
        """
        محاولة استخراج رسالة خطأ من JSON response body.
        """
        try:
            body = b""
            async for chunk in response.body_iterator:  # type: ignore[attr-defined]
                body += chunk if isinstance(chunk, bytes) else chunk.encode()
            data = json.loads(body)
            if isinstance(data, dict):
                return (
                    data.get("message")
                    or data.get("detail")
                    or (data["detail"][0]["msg"] if isinstance(data.get("detail"), list) else None)
                    or fallback
                )
        except Exception:
            pass
        return fallback


# 
# Helpers للكود الموجود
# 

def htmx_redirect(request: Request, url: str, status_code: int = 200) -> Response:
    """
    بديل ذكي لـ RedirectResponse يتعرف على HTMX requests.

    لو الطلب HTMX   → Response فارغ مع HX-Redirect header
    لو الطلب عادي  → RedirectResponse عادي (302)

    الاستخدام في deps.py::

        from infrastructure.error_handling.htmx_errors import htmx_redirect

        def get_current_user(request: Request, ...):
            if not session_user:
                return htmx_redirect(request, "/login")
    """
    from fastapi.responses import RedirectResponse

    if request.headers.get("HX-Request"):
        return Response(
            content="",
            status_code=status_code,
            headers={"HX-Redirect": url},
        )
    return RedirectResponse(url=url, status_code=302)


def session_expired_response(request: Request) -> Response:
    """
    رد جاهز لما الـ session تنتهي أثناء عمل HTMX request.
    يعرض modal لإعادة تسجيل الدخول بدون فقدان ما كان المستخدم بيعمله.
    """
    next_url = str(request.url.path)
    if request.headers.get("HX-Request"):
        return HTMLResponse(
            content=_login_modal_html(next_url),
            status_code=200,
            headers={"HX-Redirect": f"/login?next={next_url}"},
        )
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/login?next={next_url}", status_code=302)


__all__ = [
    "HTMXErrorMiddleware",
    "htmx_redirect",
    "session_expired_response",
]
