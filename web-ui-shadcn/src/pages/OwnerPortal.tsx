/**
 * web-ui-shadcn/src/pages/OwnerPortal.tsx
 * Owner Portal — dedicated property-owner KPI dashboard.
 * Wired to /owner-portal/api/dashboard JSON endpoint.
 */
import { useEffect, useState } from 'react';
import { Crown, Building2, TrendingUp, AlertTriangle, Wrench, FileWarning } from 'lucide-react';
import { Card, CardContent } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Badge } from '@/components/ui/badge';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip } from 'recharts';
import { api } from '@/lib/api';

interface Stats {
  total_properties: number; occupied: number; occupancy_rate: number;
  annual_revenue: number; expiring_contracts: number; overdue_payments: number; open_maintenance: number;
}
interface RevPoint { month: string; amount: number }
interface PropRow { id: number; name: string; status: string | null; monthly_rent: number | null }

function formatQAR(n: number) {
  return new Intl.NumberFormat('ar-QA').format(Math.round(n || 0)) + ' ر.ق';
}

export default function OwnerPortal() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [revenue, setRevenue] = useState<RevPoint[]>([]);
  const [properties, setProperties] = useState<PropRow[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get('/owner-portal/api/dashboard').then(r => {
      setStats(r.data.stats);
      setRevenue(r.data.revenue_chart || []);
      setProperties(r.data.properties || []);
    }).finally(() => setLoading(false));
  }, []);

  if (loading || !stats) {
    return <div className="p-6 space-y-4" dir="rtl">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24 w-full" />)}</div>;
  }

  const cards = [
    { label: 'إجمالي العقارات', value: stats.total_properties, icon: Building2, color: 'text-blue-600' },
    { label: 'نسبة الإشغال', value: `${stats.occupancy_rate}%`, icon: TrendingUp, color: 'text-emerald-600' },
    { label: 'الإيراد السنوي', value: formatQAR(stats.annual_revenue), icon: TrendingUp, color: 'text-primary' },
    { label: 'عقود تنتهي قريبًا', value: stats.expiring_contracts, icon: FileWarning, color: 'text-amber-600' },
    { label: 'دفعات متأخرة', value: stats.overdue_payments, icon: AlertTriangle, color: 'text-red-600' },
    { label: 'طلبات صيانة مفتوحة', value: stats.open_maintenance, icon: Wrench, color: 'text-orange-600' },
  ];

  return (
    <div className="p-6 space-y-5" dir="rtl">
      <div className="flex items-center gap-2">
        <Crown className="h-5 w-5" />
        <h1 className="text-xl font-bold">بوابة المالك</h1>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {cards.map((c, i) => (
          <Card key={i}>
            <CardContent className="p-4 flex items-center gap-3">
              <c.icon className={`h-6 w-6 ${c.color}`} />
              <div>
                <p className="text-lg font-bold">{c.value}</p>
                <p className="text-xs text-muted-foreground">{c.label}</p>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {revenue.length > 0 && (
        <Card>
          <CardContent className="p-4">
            <p className="text-sm font-semibold mb-2">الإيراد الشهري (آخر 6 أشهر)</p>
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={revenue}>
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v: number) => formatQAR(v)} />
                <Line type="monotone" dataKey="amount" stroke="hsl(var(--primary))" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardContent className="p-4">
          <p className="text-sm font-semibold mb-3">العقارات</p>
          <div className="space-y-2">
            {properties.map(p => (
              <div key={p.id} className="flex items-center justify-between p-2.5 rounded-lg border">
                <span className="text-sm">{p.name}</span>
                <div className="flex items-center gap-2">
                  {p.monthly_rent != null && <span className="text-xs text-muted-foreground">{formatQAR(p.monthly_rent)}/شهر</span>}
                  <Badge variant="outline">{p.status || '—'}</Badge>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
