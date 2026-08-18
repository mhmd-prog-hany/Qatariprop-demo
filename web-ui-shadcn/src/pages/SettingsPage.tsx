/**
 * SettingsPage.tsx
 * 
 * Settings page — fully connected to the backend API via React Query.
 *
 * Tabs:
 *   • General      — dark mode + language/region (local prefs, no API needed)
 *   • Notifications — per-user notification channel prefs  (GET/PUT /api/v1/auth/notification-prefs)
 *   • Company       — company settings                     (GET/PUT /enterprise/companies/:id/settings)
 *   • Security      — change password                      (POST   /api/v1/auth/change-password)
 *
 * Pattern: optimistic UI with React Query mutations.
 *   1. Mutation fires → button shows spinner.
 *   2. On success  → toast "تم الحفظ" + invalidate query.
 *   3. On error    → toast "حدث خطأ" + restore previous value.
 */
import { useState } from 'react'
import {
  Settings, Moon, Sun, Bell, Globe, Shield, Building2,
  Loader2, CheckCircle2, AlertCircle, RefreshCw,
} from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { Separator } from '@/components/ui/separator'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useTheme } from '@/context/ThemeContext'
import {
  useNotificationPrefs,
  useUpdateNotificationPrefs,
  useCompanySettings,
  useUpdateCompanySettings,
  useChangePassword,
} from '@/hooks/useQueries'

//  Tiny in-page toast 
type ToastState = { type: 'success' | 'error'; msg: string } | null

function InlineToast({ toast }: { toast: ToastState }) {
  if (!toast) return null
  return (
    <div
      className={`flex items-center gap-2 rounded-md px-4 py-2 text-sm font-medium ${
        toast.type === 'success'
          ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
          : 'bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300'
      }`}
    >
      {toast.type === 'success'
        ? <CheckCircle2 className="h-4 w-4 shrink-0" />
        : <AlertCircle  className="h-4 w-4 shrink-0" />}
      {toast.msg}
    </div>
  )
}

//  Helper: read company_id from the session cookie payload 
// The FastAPI backend embeds company_id in the session. We parse the JWT
// stored in localStorage by the mobile API (if present) or fall back to 1
// (the default first company created during provisioning).
function useCompanyId(): number {
  try {
    const raw = localStorage.getItem('qp_access_token')
    if (raw) {
      const payload = JSON.parse(atob(raw.split('.')[1]))
      return Number(payload.company_id ?? payload.owner_id ?? 1)
    }
  } catch { /* ignore */ }
  return 1
}

// 
// Sub-section: General (theme + locale — purely local)
// 
function GeneralTab() {
  const { theme, toggleTheme } = useTheme()
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle className="text-base">المظهر</CardTitle>
          <CardDescription>تخصيص مظهر التطبيق</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              {theme === 'dark'
                ? <Moon className="h-5 w-5 text-blue-400" />
                : <Sun  className="h-5 w-5 text-amber-500" />}
              <div>
                <p className="text-sm font-medium">الوضع الداكن</p>
                <p className="text-xs text-muted-foreground">
                  {theme === 'dark' ? 'الوضع الداكن مفعّل حالياً' : 'الوضع الفاتح مفعّل حالياً'}
                </p>
              </div>
            </div>
            <Switch checked={theme === 'dark'} onCheckedChange={toggleTheme} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="text-base">اللغة والمنطقة</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Globe className="h-5 w-5 text-muted-foreground" />
              <div>
                <p className="text-sm font-medium">اللغة</p>
                <p className="text-xs text-muted-foreground">العربية (قطر)</p>
              </div>
            </div>
            <span className="text-sm px-2 py-1 bg-muted rounded-md">ar-QA</span>
          </div>
          <Separator />
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium">العملة</p>
              <p className="text-xs text-muted-foreground">الريال القطري</p>
            </div>
            <span className="text-sm px-2 py-1 bg-muted rounded-md">QAR (ر.ق)</span>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

// 
// Sub-section: Notifications — GET/PUT /api/v1/auth/notification-prefs
// 
const NOTIF_CHANNELS = [
  { key: 'email_enabled'    as const, label: 'البريد الإلكتروني', desc: 'إشعارات عبر البريد الإلكتروني' },
  { key: 'whatsapp_enabled' as const, label: 'واتساب',            desc: 'رسائل واتساب للتنبيهات الهامة' },
  { key: 'browser_enabled'  as const, label: 'المتصفح',           desc: 'إشعارات المتصفح الفورية' },
] as const

const NOTIF_EVENTS = [
  { key: 'maintenance_alerts'         as const, label: 'تنبيهات الصيانة',     desc: 'عند إنشاء أو تحديث طلب صيانة' },
  { key: 'payment_reminders'          as const, label: 'تذكيرات الدفع',       desc: 'قبل موعد استحقاق الإيجار' },
  { key: 'contract_expiry'            as const, label: 'انتهاء العقود',       desc: 'عند اقتراب موعد انتهاء عقد' },
] as const

function NotificationsTab() {
  const { data, isLoading, isError, refetch } = useNotificationPrefs()
  const mutation = useUpdateNotificationPrefs()
  const [toast, setToast] = useState<ToastState>(null)

  const toggle = (key: string, value: boolean) => {
    mutation.mutate(
      { [key]: value },
      {
        onSuccess: () => {
          setToast({ type: 'success', msg: 'تم حفظ تفضيلات الإشعارات' })
          setTimeout(() => setToast(null), 3000)
        },
        onError: () => {
          setToast({ type: 'error', msg: 'تعذّر حفظ التفضيلات، يرجى المحاولة مجدداً' })
          setTimeout(() => setToast(null), 4000)
        },
      }
    )
  }

  if (isLoading) return (
    <div className="flex items-center justify-center h-40">
      <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
    </div>
  )

  if (isError) return (
    <div className="flex flex-col items-center gap-3 h-40 justify-center text-muted-foreground">
      <AlertCircle className="h-6 w-6" />
      <p className="text-sm">تعذّر تحميل تفضيلات الإشعارات</p>
      <Button variant="outline" size="sm" onClick={() => refetch()}>
        <RefreshCw className="h-4 w-4 ml-1" /> إعادة المحاولة
      </Button>
    </div>
  )

  return (
    <div className="space-y-4">
      <InlineToast toast={toast} />

      <Card>
        <CardHeader>
          <CardTitle className="text-base">قنوات الإشعارات</CardTitle>
          <CardDescription>اختر كيفية تلقّي الإشعارات</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {NOTIF_CHANNELS.map((item, i) => (
            <div key={item.key}>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium">{item.label}</p>
                  <p className="text-xs text-muted-foreground">{item.desc}</p>
                </div>
                <Switch
                  checked={data?.[item.key] ?? false}
                  disabled={mutation.isPending}
                  onCheckedChange={v => toggle(item.key, v)}
                />
              </div>
              {i < NOTIF_CHANNELS.length - 1 && <Separator className="mt-4" />}
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">أنواع الإشعارات</CardTitle>
          <CardDescription>حدّد الأحداث التي تريد الإشعار بها</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {NOTIF_EVENTS.map((item, i) => (
            <div key={item.key}>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium">{item.label}</p>
                  <p className="text-xs text-muted-foreground">{item.desc}</p>
                </div>
                <Switch
                  checked={data?.[item.key] ?? false}
                  disabled={mutation.isPending}
                  onCheckedChange={v => toggle(item.key, v)}
                />
              </div>
              {i < NOTIF_EVENTS.length - 1 && <Separator className="mt-4" />}
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  )
}

// 
// Sub-section: Company — GET/PUT /enterprise/companies/:id/settings
// 
const COMPANY_FIELDS = [
  { id: 'name',    label: 'اسم الشركة (إنجليزي)', placeholder: 'QatariProp Real Estate' },
  { id: 'name_ar', label: 'اسم الشركة (عربي)',     placeholder: 'قطاري بروب للعقارات' },
  { id: 'email',   label: 'البريد الإلكتروني',     placeholder: 'info@qatariprop.qa' },
  { id: 'phone',   label: 'رقم الهاتف',            placeholder: '+974 4000 0000' },
  { id: 'address', label: 'العنوان',               placeholder: 'الدوحة، قطر' },
] as const

function CompanyTab({ companyId }: { companyId: number }) {
  const { data, isLoading, isError, refetch } = useCompanySettings(companyId)
  const mutation = useUpdateCompanySettings(companyId)
  const [form, setForm]   = useState<Record<string, string>>({})
  const [toast, setToast] = useState<ToastState>(null)

  // Sync server data → local form (only when data first arrives)
  const getValue = (key: string) =>
    key in form ? form[key] : ((data as any)?.[key] ?? '')

  const handleSave = () => {
    const payload = Object.fromEntries(
      Object.entries(form).filter(([, v]) => v !== '')
    )
    mutation.mutate(payload as any, {
      onSuccess: () => {
        setForm({})
        setToast({ type: 'success', msg: 'تم حفظ بيانات الشركة بنجاح' })
        setTimeout(() => setToast(null), 3000)
      },
      onError: () => {
        setToast({ type: 'error', msg: 'تعذّر الحفظ، يرجى المحاولة مجدداً' })
        setTimeout(() => setToast(null), 4000)
      },
    })
  }

  if (isLoading) return (
    <div className="flex items-center justify-center h-40">
      <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
    </div>
  )

  if (isError) return (
    <div className="flex flex-col items-center gap-3 h-40 justify-center text-muted-foreground">
      <AlertCircle className="h-6 w-6" />
      <p className="text-sm">تعذّر تحميل بيانات الشركة</p>
      <Button variant="outline" size="sm" onClick={() => refetch()}>
        <RefreshCw className="h-4 w-4 ml-1" /> إعادة المحاولة
      </Button>
    </div>
  )

  const isDirty = Object.keys(form).length > 0

  return (
    <div className="space-y-4">
      <InlineToast toast={toast} />
      <Card>
        <CardHeader><CardTitle className="text-base">بيانات الشركة</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          {COMPANY_FIELDS.map(f => (
            <div key={f.id} className="space-y-1.5">
              <Label htmlFor={f.id}>{f.label}</Label>
              <Input
                id={f.id}
                placeholder={f.placeholder}
                value={getValue(f.id)}
                onChange={e => setForm(prev => ({ ...prev, [f.id]: e.target.value }))}
              />
            </div>
          ))}
        </CardContent>
      </Card>

      <div className="flex items-center gap-3">
        <Button onClick={handleSave} disabled={!isDirty || mutation.isPending}>
          {mutation.isPending
            ? <><Loader2 className="h-4 w-4 animate-spin ml-1" />جارٍ الحفظ…</>
            : 'حفظ التغييرات'}
        </Button>
        {isDirty && (
          <Button variant="outline" onClick={() => setForm({})}>إلغاء</Button>
        )}
      </div>
    </div>
  )
}

// 
// Sub-section: Security — POST /api/v1/auth/change-password
// 
function SecurityTab() {
  const mutation = useChangePassword()
  const [form, setForm]   = useState({ current: '', newPwd: '', confirm: '' })
  const [toast, setToast] = useState<ToastState>(null)

  const isValid =
    form.current.length >= 8 &&
    form.newPwd.length  >= 8 &&
    form.newPwd === form.confirm

  const handleChange = () => {
    mutation.mutate(
      { current_password: form.current, new_password: form.newPwd },
      {
        onSuccess: () => {
          setForm({ current: '', newPwd: '', confirm: '' })
          setToast({ type: 'success', msg: 'تم تغيير كلمة المرور بنجاح' })
          setTimeout(() => setToast(null), 3000)
        },
        onError: (err: any) => {
          const detail = err?.response?.data?.detail ?? 'كلمة المرور الحالية غير صحيحة'
          setToast({ type: 'error', msg: detail })
          setTimeout(() => setToast(null), 5000)
        },
      }
    )
  }

  const fields = [
    { id: 'current', label: 'كلمة المرور الحالية',  key: 'current' as const },
    { id: 'new',     label: 'كلمة المرور الجديدة',  key: 'newPwd'  as const },
    { id: 'confirm', label: 'تأكيد كلمة المرور',    key: 'confirm' as const },
  ]

  return (
    <div className="space-y-4">
      <InlineToast toast={toast} />
      <Card>
        <CardHeader>
          <CardTitle className="text-base">تغيير كلمة المرور</CardTitle>
          <CardDescription>يجب أن تكون كلمة المرور الجديدة 8 أحرف على الأقل</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {fields.map(f => (
            <div key={f.id} className="space-y-1.5">
              <Label htmlFor={f.id}>{f.label}</Label>
              <Input
                id={f.id}
                type="password"
                placeholder="••••••••"
                value={form[f.key]}
                onChange={e => setForm(prev => ({ ...prev, [f.key]: e.target.value }))}
              />
            </div>
          ))}
          {form.confirm && form.newPwd !== form.confirm && (
            <p className="text-xs text-red-500">كلمتا المرور غير متطابقتين</p>
          )}
        </CardContent>
      </Card>

      <Button onClick={handleChange} disabled={!isValid || mutation.isPending}>
        {mutation.isPending
          ? <><Loader2 className="h-4 w-4 animate-spin ml-1" />جارٍ التغيير…</>
          : 'تغيير كلمة المرور'}
      </Button>
    </div>
  )
}

// 
// Root export
// 
export default function SettingsPage() {
  const companyId = useCompanyId()

  return (
    <div className="p-6 space-y-6 max-w-3xl" dir="rtl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">الإعدادات</h1>
        <p className="text-muted-foreground text-sm">تخصيص النظام وإدارة التفضيلات</p>
      </div>

      <Tabs defaultValue="general">
        <TabsList>
          <TabsTrigger value="general"       className="gap-2">
            <Settings   className="h-4 w-4" />عام
          </TabsTrigger>
          <TabsTrigger value="notifications" className="gap-2">
            <Bell       className="h-4 w-4" />الإشعارات
          </TabsTrigger>
          <TabsTrigger value="company"       className="gap-2">
            <Building2  className="h-4 w-4" />الشركة
          </TabsTrigger>
          <TabsTrigger value="security"      className="gap-2">
            <Shield     className="h-4 w-4" />الأمان
          </TabsTrigger>
        </TabsList>

        <TabsContent value="general"       className="mt-4"><GeneralTab /></TabsContent>
        <TabsContent value="notifications" className="mt-4"><NotificationsTab /></TabsContent>
        <TabsContent value="company"       className="mt-4"><CompanyTab companyId={companyId} /></TabsContent>
        <TabsContent value="security"      className="mt-4"><SecurityTab /></TabsContent>
      </Tabs>
    </div>
  )
}
