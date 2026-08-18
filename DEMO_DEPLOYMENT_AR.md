# QatariProp — دليل تشغيل الديمو والـ Deployment

## 🐞 الإصلاحات اللي اتعملت في الكود (قبل التسليم)
المشروع كان فيه شوية bugs حقيقية بتمنع تشغيل بيانات الديمو وبعض الصفحات. اتصلحوا كلها:

1. `Tenant` model: تضارب اسم حقل (`contact`) + حقلين ناقصين (`is_active`, `owner_id`)
2. `Contract` model: حقلين ناقصين (`payment_day`, `special_conditions`) — في الـ domain model والـ database model
3. `Payment` repository: خطأ في اسم حقل (`late_fee` بدل `late_fee_amount`)
4. `/owner-portal/financials`: كانت بتنادي method مش موجودة + متغير `today` ناقص من الـ template context
5. `/whatsapp/settings`: template فيه Jinja syntax خطأ (تصحيح شرط الـ checkbox)
6. مستخدم تجريبي للمستأجر (`tenant_ahmed`) اتضاف وربط بسجل مستأجر حقيقي، عشان تقدر تجرب الـ Tenant Portal كمان

تم اختبار **أكتر من 60 صفحة** عبر كل الموديولات (Dashboard, Properties, Tenants, Contracts, Payments, Maintenance, Owner Portal, Tenant Portal, CRM, Billing, AI Platform, Valuation, Visitors, WhatsApp, Audit, Settings, Documents, Smart Property, Analytics...) وكلها بترجع 200 OK وفيها بيانات ديمو حقيقية.

---

## 🔑 حسابات الديمو الجاهزة

| الدور | Username | Password |
|---|---|---|
| Admin | `admin` | `Admin@1234` |
| Owner | `owner_khalid` | `Owner@1234` |
| Owner | `owner_fatima` | `Owner@1234` |
| Tenant (Tenant Portal على `/tenant-portal/login`) | `tenant_ahmed` | `Tenant@1234` |

البيانات المزروعة: 5 عقارات، 5 مستأجرين، 4 عقود نشطة، 12 دفعة (بعضها معلّق عشان يبان overdue)، 3 طلبات صيانة.

---

## 🚀 التشغيل محليًا (أسرع طريقة تجرب بيها دلوقتي)

```bash
# 1) لخّص المفاتيح (توليد secrets تلقائي)
python3 scripts/generate_secrets.py

# 2) شغّل بـ Docker Compose (فيه Postgres + Redis + التطبيق جاهزين)
docker compose up -d --build

# 3) زرع بيانات الديمو (مرة واحدة بعد ما التطبيق يشتغل)
docker compose exec app python scripts/seed_data.py

# التطبيق هيشتغل على:
http://localhost:8000  (أو المنفذ اللي محدد في WEB_PORT بملف .env)
```

> ملحوظة: `scripts/generate_secrets.py` بيكتب مفاتيح آمنة تلقائيًا في `.env`. لازم تظبط بعدها بس `DATABASE_URL` لو مش شغال جوه Docker.

---

## ☁️ الـ Deployment (لسه مش متأكد فين؟ الأسهل)

### الخيار الأسهل: Railway / Render (منصة سحابية جاهزة)
1. ارفع المشروع على GitHub (تأكد إن `.env` **مش** مرفوع — استخدم `.env.example` بس)
2. في Railway/Render: أنشئ مشروع جديد من الريبو، وأضف خدمة **PostgreSQL** جاهزة من نفس المنصة
3. حط الـ Environment Variables دي (زي اللي في `.env.example`):
   - `DATABASE_URL` (المنصة بتديهولك تلقائي لو ضفت Postgres addon)
   - `JWT_SECRET_KEY`, `SESSION_SECRET_KEY`, `ENCRYPTION_KEY` (نتاج `generate_secrets.py`)
   - `APP_ENV=production`, `APP_DEBUG=false`
4. أول تشغيل: نفّذ من الـ console بتاع المنصة: `python scripts/seed_data.py`

### الخيار الثاني: VPS عادي (DigitalOcean / Hetzner) بـ Docker
```bash
git clone <repo-url> && cd qatariprop
python3 scripts/generate_secrets.py
# عدّل .env: خلي APP_ENV=production, APP_DEBUG=false
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose exec app python scripts/seed_data.py
```
بعدها حط Nginx/Caddy قدام كـ reverse proxy مع SSL (Let's Encrypt) لو عايز دومين حقيقي.

---

## ⚠️ ملاحظات مهمة قبل ما تبعت الديمو لحد
- الداتا دي **تجريبية فقط** — القاعدة بتتصفر لو شغلت `seed_data.py --clear`
- متبعتش `.env` الحالي (اللي فيه المفاتيح المولدة محليًا) — ولّد مفاتيح جديدة على السيرفر بتاع الـ deployment
- `ADMIN_BYPASS_TENANT_FILTER` لازم يفضل `false` في أي بيئة حقيقية (اتفعّل مؤقتًا هنا بس عشان زرع بيانات ديمو عبر أكتر من مالك)
