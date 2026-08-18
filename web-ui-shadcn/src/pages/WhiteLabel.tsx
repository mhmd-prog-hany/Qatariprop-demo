/**
 * web-ui-shadcn/src/pages/WhiteLabel.tsx
 * White-label branding manager — colors, logos, typography, custom domains.
 * Wired to /enterprise/white-label/{company_id}/* JSON endpoints.
 */
import { useEffect, useState } from 'react';
import { Palette, Globe, Save, Plus, CheckCircle2, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Skeleton } from '@/components/ui/skeleton';
import { api } from '@/lib/api';
import { useToast } from '@/hooks/use-toast';

const COMPANY_ID = 1; // single-tenant default; multi-company selection can be added later

interface Brand {
  brand_name?: string; brand_name_ar?: string; tagline?: string; tagline_ar?: string;
  logo_light_url?: string; logo_dark_url?: string; favicon_url?: string;
  color_primary?: string; color_secondary?: string; color_accent?: string;
  color_background?: string; color_surface?: string; color_text_primary?: string;
  color_error?: string; color_success?: string; color_warning?: string;
  font_heading?: string; font_body?: string; font_arabic?: string;
  company_legal_name?: string; company_legal_name_ar?: string;
  footer_text?: string; copyright_text?: string;
  [k: string]: any;
}

interface Domain { id: number; domain: string; domain_type: string; is_primary: boolean; is_verified: boolean }

const COLOR_FIELDS: [keyof Brand, string][] = [
  ['color_primary', 'اللون الأساسي'], ['color_secondary', 'اللون الثانوي'],
  ['color_accent', 'لون التمييز'], ['color_background', 'الخلفية'],
  ['color_surface', 'السطح'], ['color_text_primary', 'النص الأساسي'],
  ['color_success', 'النجاح'], ['color_warning', 'التحذير'], ['color_error', 'الخطأ'],
];

export default function WhiteLabel() {
  const { toast } = useToast();
  const [brand, setBrand] = useState<Brand | null>(null);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [newDomain, setNewDomain] = useState('');

  useEffect(() => {
    Promise.all([
      api.get(`/enterprise/white-label/${COMPANY_ID}/brand`).then(r => r.data).catch(() => ({})),
      api.get(`/enterprise/white-label/${COMPANY_ID}/domains`).then(r => r.data).catch(() => []),
    ]).then(([b, d]) => { setBrand(b || {}); setDomains(d || []); setLoading(false); });
  }, []);

  const update = (field: keyof Brand, value: string) =>
    setBrand(prev => ({ ...(prev || {}), [field]: value }));

  const handleSave = async () => {
    if (!brand) return;
    setSaving(true);
    try {
      await api.put(`/enterprise/white-label/${COMPANY_ID}/brand`, brand);
      toast({ title: 'تم حفظ هوية العلامة التجارية بنجاح' });
    } catch {
      toast({ title: 'فشل حفظ التغييرات', variant: 'destructive' as any });
    } finally {
      setSaving(false);
    }
  };

  const handleAddDomain = async () => {
    if (!newDomain.trim()) return;
    try {
      const r = await api.post(`/enterprise/white-label/${COMPANY_ID}/domains`, {
        domain: newDomain.trim(), domain_type: 'subdomain', is_primary: domains.length === 0,
      });
      setDomains(prev => [...prev, r.data]);
      setNewDomain('');
      toast({ title: 'تمت إضافة الدومين، يحتاج للتحقق' });
    } catch {
      toast({ title: 'فشل إضافة الدومين', variant: 'destructive' as any });
    }
  };

  const handleVerifyDomain = async (id: number) => {
    try {
      await api.post(`/enterprise/white-label/${COMPANY_ID}/domains/${id}/verify`);
      setDomains(prev => prev.map(d => d.id === id ? { ...d, is_verified: true } : d));
      toast({ title: 'تم التحقق من الدومين' });
    } catch {
      toast({ title: 'تعذّر التحقق من الدومين بعد', variant: 'destructive' as any });
    }
  };

  if (loading || !brand) {
    return (
      <div className="p-6 space-y-4" dir="rtl">
        {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24 w-full" />)}
      </div>
    );
  }

  return (
    <div className="p-6 space-y-5 max-w-4xl" dir="rtl">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Palette className="h-5 w-5" />
          <h1 className="text-xl font-bold">العلامة التجارية (White Label)</h1>
        </div>
        <Button onClick={handleSave} disabled={saving}>
          {saving ? <Loader2 className="h-4 w-4 ml-1 animate-spin" /> : <Save className="h-4 w-4 ml-1" />}
          حفظ التغييرات
        </Button>
      </div>

      <Card>
        <CardHeader><CardTitle className="text-sm">الهوية الأساسية</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <Label>اسم العلامة (EN)</Label>
            <Input value={brand.brand_name || ''} onChange={e => update('brand_name', e.target.value)} dir="ltr" />
          </div>
          <div className="space-y-1.5">
            <Label>اسم العلامة (AR)</Label>
            <Input value={brand.brand_name_ar || ''} onChange={e => update('brand_name_ar', e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label>الشعار النصي (EN)</Label>
            <Input value={brand.tagline || ''} onChange={e => update('tagline', e.target.value)} dir="ltr" />
          </div>
          <div className="space-y-1.5">
            <Label>الشعار النصي (AR)</Label>
            <Input value={brand.tagline_ar || ''} onChange={e => update('tagline_ar', e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label>رابط الشعار (فاتح)</Label>
            <Input value={brand.logo_light_url || ''} onChange={e => update('logo_light_url', e.target.value)} dir="ltr" placeholder="https://..." />
          </div>
          <div className="space-y-1.5">
            <Label>رابط الشعار (داكن)</Label>
            <Input value={brand.logo_dark_url || ''} onChange={e => update('logo_dark_url', e.target.value)} dir="ltr" placeholder="https://..." />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="text-sm">الألوان</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-3 gap-4">
          {COLOR_FIELDS.map(([field, label]) => (
            <div key={field} className="space-y-1.5">
              <Label>{label}</Label>
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  value={(brand[field] as string) || '#000000'}
                  onChange={e => update(field, e.target.value)}
                  className="h-9 w-10 rounded border cursor-pointer bg-transparent"
                />
                <Input
                  value={(brand[field] as string) || ''}
                  onChange={e => update(field, e.target.value)}
                  dir="ltr" className="font-mono text-xs"
                />
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="text-sm">الخطوط</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-3 gap-4">
          <div className="space-y-1.5">
            <Label>خط العناوين</Label>
            <Input value={brand.font_heading || ''} onChange={e => update('font_heading', e.target.value)} dir="ltr" />
          </div>
          <div className="space-y-1.5">
            <Label>خط النصوص</Label>
            <Input value={brand.font_body || ''} onChange={e => update('font_body', e.target.value)} dir="ltr" />
          </div>
          <div className="space-y-1.5">
            <Label>الخط العربي</Label>
            <Input value={brand.font_arabic || ''} onChange={e => update('font_arabic', e.target.value)} dir="ltr" />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm flex items-center gap-2"><Globe className="h-4 w-4" /> النطاقات المخصصة (Domains)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex gap-2">
            <Input
              value={newDomain} onChange={e => setNewDomain(e.target.value)}
              placeholder="company.qatariprop.com" dir="ltr"
            />
            <Button variant="outline" onClick={handleAddDomain}><Plus className="h-4 w-4 ml-1" /> إضافة</Button>
          </div>
          <div className="space-y-2">
            {domains.length === 0 && <p className="text-xs text-muted-foreground">لا توجد نطاقات مخصصة بعد.</p>}
            {domains.map(d => (
              <div key={d.id} className="flex items-center justify-between p-2.5 rounded-lg border">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-mono" dir="ltr">{d.domain}</span>
                  {d.is_primary && <Badge variant="secondary">أساسي</Badge>}
                  {d.is_verified ? (
                    <Badge className="bg-emerald-100 text-emerald-700 gap-1"><CheckCircle2 className="h-3 w-3" /> موثّق</Badge>
                  ) : (
                    <Badge variant="outline">غير موثّق</Badge>
                  )}
                </div>
                {!d.is_verified && (
                  <Button size="sm" variant="ghost" onClick={() => handleVerifyDomain(d.id)}>تحقّق الآن</Button>
                )}
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="text-sm">النصوص القانونية</CardTitle></CardHeader>
        <CardContent className="grid grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <Label>الاسم القانوني للشركة</Label>
            <Input value={brand.company_legal_name_ar || ''} onChange={e => update('company_legal_name_ar', e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label>نص حقوق النشر</Label>
            <Input value={brand.copyright_text || ''} onChange={e => update('copyright_text', e.target.value)} />
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
