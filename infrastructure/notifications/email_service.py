"""
infrastructure/notifications/email_service.py
==============================================
SaaS Email Lifecycle Service — Fix #5
=======================================

يوفّر نظام إيميل كامل لدورة حياة المستخدم في الـ SaaS:

  1. تأكيد الحساب          (Email Verification)
  2. نسيان كلمة المرور     (Password Reset)
  3. إشعار انتهاء التقرير  (Valuation/Report Ready)
  4. فاتورة الدفع          (Invoice / Billing Receipt)
  5. تحذير نفاد الـ AI    (AI Budget Warning)
  6. تجديد الاشتراك        (Subscription Renewal)
  7. ترحيب بالعضو الجديد  (Team Member Invite)

Architecture
------------
  EmailService          — واجهة موحدة لإرسال الإيميلات
  SMTPEmailBackend      — Backend حقيقي عبر SMTP (SendGrid / SES / أي SMTP)
  ConsoleEmailBackend   — Development backend (يطبع في الـ logs)
  get_email_service()   — FastAPI dependency / factory

الإعداد في .env
---------------
  EMAIL_BACKEND=smtp          # أو "console" للـ dev
  SMTP_HOST=smtp.sendgrid.net
  SMTP_PORT=587
  SMTP_USERNAME=apikey
  SMTP_PASSWORD=SG.xxxx
  SMTP_FROM_ADDRESS=noreply@qatariprop.com
  SMTP_FROM_NAME=QatariProp
  FRONTEND_BASE_URL=https://qatariprop.com

الاستخدام
----------
  from infrastructure.notifications.email_service import get_email_service

  # في auth router (تأكيد الحساب):
  email_svc = get_email_service()
  await email_svc.send_verification_email(
      to=user.email,
      username=user.full_name,
      token=verification_token,
  )

  # كـ FastAPI dependency:
  @router.post("/register")
  async def register(
      ...
      email_svc: EmailService = Depends(get_email_service),
  ):
      await email_svc.send_verification_email(...)

ADDITIVE — لا يتعدّل أي ملف موجود.
"""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
from abc import ABC, abstractmethod
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

logger = logging.getLogger(__name__)


# 
# HTML Email Templates (Arabic)
# 

def _base_template(title: str, body_html: str, cta_url: str = "", cta_text: str = "") -> str:
    cta_block = ""
    if cta_url and cta_text:
        cta_block = f"""
        <div style="text-align:center;margin:2rem 0">
          <a href="{cta_url}"
             style="display:inline-block;background:#1d4ed8;color:#fff;
                    padding:.75rem 2rem;border-radius:.5rem;text-decoration:none;
                    font-size:1rem;font-weight:700;letter-spacing:.02em">
            {cta_text}
          </a>
        </div>"""
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{title}</title>
</head>
<body style="margin:0;padding:0;background:#f3f4f6;font-family:'Segoe UI',Tahoma,Arial,sans-serif;direction:rtl">
  <table width="100%" cellpadding="0" cellspacing="0"
         style="background:#f3f4f6;padding:2rem 1rem">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0"
             style="max-width:600px;background:#fff;border-radius:1rem;
                    box-shadow:0 4px 24px rgba(0,0,0,.08);overflow:hidden">
        <!-- Header -->
        <tr>
          <td style="background:#1d4ed8;padding:1.5rem 2rem;text-align:center">
            <h1 style="color:#fff;margin:0;font-size:1.5rem;font-weight:700">
              QatariProp 
            </h1>
          </td>
        </tr>
        <!-- Body -->
        <tr>
          <td style="padding:2rem">
            <h2 style="color:#1e293b;margin:0 0 1rem;font-size:1.25rem">{title}</h2>
            {body_html}
            {cta_block}
          </td>
        </tr>
        <!-- Footer -->
        <tr>
          <td style="padding:1rem 2rem;background:#f8fafc;text-align:center;
                     color:#94a3b8;font-size:.8rem;border-top:1px solid #e2e8f0">
            © 2025 QatariProp. جميع الحقوق محفوظة.<br>
            <a href="{{{{unsubscribe_url}}}}" style="color:#94a3b8">إلغاء الاشتراك في الإيميلات</a>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


# 
# Email Backend Abstraction
# 

class EmailBackend(ABC):
    @abstractmethod
    async def send(
        self,
        to: str,
        subject: str,
        html_body: str,
        text_body: str = "",
    ) -> bool:
        ...


class ConsoleEmailBackend(EmailBackend):
    """Development backend — يطبع الإيميل في الـ terminal بدل ما يبعته."""

    async def send(self, to: str, subject: str, html_body: str, text_body: str = "") -> bool:
        logger.info(
            "\n%s\n[DEV EMAIL]\nTo:      %s\nSubject: %s\nPreview: %s\n%s",
            "" * 60, to, subject,
            text_body[:200] if text_body else html_body[:200],
            "" * 60,
        )
        return True


class SMTPEmailBackend(EmailBackend):
    """
    Production SMTP backend.
    يشتغل مع SendGrid, AWS SES, Mailgun, أو أي SMTP server.
    """

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        from_address: str,
        from_name: str,
        use_tls: bool = True,
    ) -> None:
        self.host         = host
        self.port         = port
        self.username     = username
        self.password     = password
        self.from_address = from_address
        self.from_name    = from_name
        self.use_tls      = use_tls

    async def send(self, to: str, subject: str, html_body: str, text_body: str = "") -> bool:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = f"{self.from_name} <{self.from_address}>"
        msg["To"]      = to

        if text_body:
            msg.attach(MIMEText(text_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        try:
            context = ssl.create_default_context()
            with smtplib.SMTP(self.host, self.port, timeout=10) as server:
                if self.use_tls:
                    server.starttls(context=context)
                if self.username:
                    server.login(self.username, self.password)
                server.sendmail(self.from_address, [to], msg.as_bytes())
            logger.info("[Email] Sent '%s' to %s", subject, to)
            return True
        except Exception as exc:
            logger.error("[Email] Failed to send '%s' to %s: %s", subject, to, exc)
            return False


# 
# Email Service — الواجهة الرئيسية
# 

class EmailService:
    """
    خدمة الإيميل الموحدة — تحتوي على كل templates دورة حياة المستخدم.
    """

    def __init__(self, backend: EmailBackend, base_url: str) -> None:
        self._backend  = backend
        self._base_url = base_url.rstrip("/")

    #  1. تأكيد الحساب 

    async def send_verification_email(
        self, to: str, username: str, token: str
    ) -> bool:
        url = f"{self._base_url}/auth/verify-email?token={token}"
        body = f"""
        <p style="color:#475569">مرحباً <strong>{username}</strong>،</p>
        <p style="color:#475569">شكراً لتسجيلك في QatariProp! خطوة واحدة تفصلك عن البدء.</p>
        <p style="color:#475569">اضغط الزر أدناه لتأكيد بريدك الإلكتروني:</p>
        <p style="color:#94a3b8;font-size:.85rem">الرابط صالح لمدة 24 ساعة فقط.</p>
        """
        html = _base_template(
            "تأكيد بريدك الإلكتروني ",
            body,
            cta_url=url,
            cta_text="تأكيد الحساب",
        )
        return await self._backend.send(
            to=to,
            subject="[QatariProp] تأكيد بريدك الإلكتروني",
            html_body=html,
            text_body=f"مرحباً {username}، تأكيد الحساب: {url}",
        )

    #  2. إعادة تعيين كلمة المرور 

    async def send_password_reset_email(
        self, to: str, username: str, token: str
    ) -> bool:
        url = f"{self._base_url}/auth/reset-password?token={token}"
        body = f"""
        <p style="color:#475569">مرحباً <strong>{username}</strong>،</p>
        <p style="color:#475569">
          تلقينا طلباً لإعادة تعيين كلمة مرور حسابك.
          إذا لم تطلب ذلك، تجاهل هذا الإيميل ولن يتغير شيء.
        </p>
        <p style="color:#94a3b8;font-size:.85rem">الرابط صالح لمدة ساعة واحدة فقط.</p>
        """
        html = _base_template(
            "إعادة تعيين كلمة المرور ",
            body,
            cta_url=url,
            cta_text="إعادة تعيين كلمة المرور",
        )
        return await self._backend.send(
            to=to,
            subject="[QatariProp] إعادة تعيين كلمة المرور",
            html_body=html,
            text_body=f"رابط إعادة التعيين (صالح ساعة): {url}",
        )

    #  3. إشعار اكتمال تقرير التقييم 

    async def send_report_ready_email(
        self,
        to: str,
        username: str,
        property_address: str,
        report_id: int,
        estimated_value: Optional[str] = None,
    ) -> bool:
        url = f"{self._base_url}/reports/{report_id}"
        value_line = (
            f'<p style="color:#1d4ed8;font-size:1.4rem;font-weight:700;margin:.5rem 0">'
            f'القيمة التقديرية: {estimated_value}</p>'
            if estimated_value else ""
        )
        body = f"""
        <p style="color:#475569">مرحباً <strong>{username}</strong>،</p>
        <p style="color:#475569">
          اكتمل تقرير التقييم للعقار:<br>
          <strong style="color:#1e293b">{property_address}</strong>
        </p>
        {value_line}
        <p style="color:#475569">اضغط الزر أدناه للاطلاع على التقرير الكامل.</p>
        """
        html = _base_template(
            "تقرير التقييم جاهز ",
            body,
            cta_url=url,
            cta_text="عرض التقرير",
        )
        return await self._backend.send(
            to=to,
            subject=f"[QatariProp] تقرير تقييم {property_address} جاهز",
            html_body=html,
            text_body=f"تقرير التقييم جاهز: {url}",
        )

    #  4. فاتورة الدفع 

    async def send_invoice_email(
        self,
        to: str,
        username: str,
        invoice_number: str,
        amount: str,
        plan_name: str,
        period: str,
        invoice_url: str,
    ) -> bool:
        body = f"""
        <p style="color:#475569">مرحباً <strong>{username}</strong>،</p>
        <p style="color:#475569">تم استلام دفعتك بنجاح. إليك تفاصيل الفاتورة:</p>
        <table style="width:100%;border-collapse:collapse;margin:1rem 0">
          <tr style="background:#f8fafc">
            <td style="padding:.6rem .8rem;color:#64748b;font-size:.9rem">رقم الفاتورة</td>
            <td style="padding:.6rem .8rem;font-weight:600;color:#1e293b">{invoice_number}</td>
          </tr>
          <tr>
            <td style="padding:.6rem .8rem;color:#64748b;font-size:.9rem">الخطة</td>
            <td style="padding:.6rem .8rem;color:#1e293b">{plan_name}</td>
          </tr>
          <tr style="background:#f8fafc">
            <td style="padding:.6rem .8rem;color:#64748b;font-size:.9rem">الفترة</td>
            <td style="padding:.6rem .8rem;color:#1e293b">{period}</td>
          </tr>
          <tr style="border-top:2px solid #e2e8f0">
            <td style="padding:.8rem;color:#1e293b;font-weight:700;font-size:1.05rem">المبلغ</td>
            <td style="padding:.8rem;color:#1d4ed8;font-weight:700;font-size:1.1rem">{amount}</td>
          </tr>
        </table>
        """
        html = _base_template(
            f"فاتورة #{invoice_number} ",
            body,
            cta_url=invoice_url,
            cta_text="تحميل الفاتورة PDF",
        )
        return await self._backend.send(
            to=to,
            subject=f"[QatariProp] فاتورة #{invoice_number} - {amount}",
            html_body=html,
            text_body=f"تم استلام دفعتك {amount} للخطة {plan_name}. الفاتورة: {invoice_url}",
        )

    #  5. تحذير نفاد ميزانية الذكاء الاصطناعي 

    async def send_ai_budget_warning_email(
        self,
        to: str,
        username: str,
        percent_used: int,
        plan_name: str,
        upgrade_url: str,
    ) -> bool:
        body = f"""
        <p style="color:#475569">مرحباً <strong>{username}</strong>،</p>
        <p style="color:#475569">
          استخدمت <strong style="color:#f59e0b">{percent_used}%</strong>
          من حصتك الشهرية من الذكاء الاصطناعي في خطة <strong>{plan_name}</strong>.
        </p>
        <div style="background:#fef9c3;border:1px solid #fde68a;border-radius:.5rem;padding:1rem;margin:1rem 0">
          <p style="margin:0;color:#78350f;font-size:.9rem">
             عند نفاد الحصة، لن تتمكن من استخدام ميزات الذكاء الاصطناعي
            حتى بداية الشهر القادم أو ترقية خطتك.
          </p>
        </div>
        """
        html = _base_template(
            f"تنبيه: {percent_used}% من حصة الذكاء الاصطناعي ",
            body,
            cta_url=upgrade_url,
            cta_text="ترقية الخطة",
        )
        return await self._backend.send(
            to=to,
            subject=f"[QatariProp] تنبيه: استخدمت {percent_used}% من حصة الذكاء الاصطناعي",
            html_body=html,
            text_body=(
                f"استخدمت {percent_used}% من حصتك الشهرية للذكاء الاصطناعي. "
                f"للترقية: {upgrade_url}"
            ),
        )

    #  6. دعوة عضو في الفريق 

    async def send_team_invite_email(
        self,
        to: str,
        inviter_name: str,
        org_name: str,
        role: str,
        token: str,
    ) -> bool:
        url = f"{self._base_url}/auth/accept-invite?token={token}"
        role_ar = {
            "owner":   "مالك",
            "manager": "مدير",
            "agent":   "وكيل",
            "viewer":  "مشاهد",
        }.get(role, role)
        body = f"""
        <p style="color:#475569">
          دعاك <strong>{inviter_name}</strong> للانضمام إلى
          <strong>{org_name}</strong> على QatariProp.
        </p>
        <p style="color:#475569">
          ستنضم بصلاحية: <strong style="color:#1d4ed8">{role_ar}</strong>
        </p>
        <p style="color:#94a3b8;font-size:.85rem">
          الدعوة صالحة لمدة 7 أيام. إذا لم تتوقع هذه الدعوة، تجاهل الإيميل.
        </p>
        """
        html = _base_template(
            f"دعوة للانضمام إلى {org_name} ",
            body,
            cta_url=url,
            cta_text="قبول الدعوة",
        )
        return await self._backend.send(
            to=to,
            subject=f"[QatariProp] دعوة للانضمام إلى {org_name}",
            html_body=html,
            text_body=f"دعاك {inviter_name} للانضمام إلى {org_name}. قبول الدعوة: {url}",
        )


# 
# Factory / FastAPI Dependency
# 

def get_email_service() -> EmailService:
    """
    FastAPI dependency و factory — يُنشئ EmailService بحسب الإعدادات.

    الاستخدام::

        @router.post("/auth/register")
        async def register(
            ...
            email_svc: EmailService = Depends(get_email_service),
        ):
            await email_svc.send_verification_email(...)
    """
    backend_type = os.environ.get("EMAIL_BACKEND", "console").lower()
    base_url     = os.environ.get("FRONTEND_BASE_URL", "http://localhost:8000")

    if backend_type == "smtp":
        backend = SMTPEmailBackend(
            host         = os.environ.get("SMTP_HOST", "smtp.sendgrid.net"),
            port         = int(os.environ.get("SMTP_PORT", "587")),
            username     = os.environ.get("SMTP_USERNAME", ""),
            password     = os.environ.get("SMTP_PASSWORD", ""),
            from_address = os.environ.get("SMTP_FROM_ADDRESS", "noreply@qatariprop.com"),
            from_name    = os.environ.get("SMTP_FROM_NAME", "QatariProp"),
            use_tls      = os.environ.get("SMTP_USE_TLS", "true").lower() == "true",
        )
        logger.info("[Email] SMTP backend → %s:%s", backend.host, backend.port)
    else:
        backend = ConsoleEmailBackend()
        logger.info("[Email] Console backend (dev mode)")

    return EmailService(backend=backend, base_url=base_url)


__all__ = [
    "EmailService",
    "EmailBackend",
    "SMTPEmailBackend",
    "ConsoleEmailBackend",
    "get_email_service",
]
