/**
 * web-ui-shadcn/src/pages/Dashboard.tsx
 * Full dashboard page wired to the QatariProp backend via React Query.
 */
import { Building2, Users, FileText, Wallet, Wrench, TrendingUp, AlertCircle } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';
import { Skeleton } from '@/components/ui/skeleton';
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from '@/components/ui/table';
import { useDashboardStats, useProperties, usePayments, useMaintenance } from '@/hooks/useQueries';

function KpiCard({ label, value, icon: Icon, color, bg, loading }: any) {
  return (
    <Card>
      <CardContent className="pt-6">
        <div className="flex items-center gap-4">
          <div className={`p-3 rounded-xl ${bg}`}>
            <Icon className={`h-6 w-6 ${color}`} />
          </div>
          <div>
            <p className="text-sm text-muted-foreground">{label}</p>
            {loading ? (
              <Skeleton className="h-7 w-24 mt-1" />
            ) : (
              <p className="text-2xl font-bold">{value}</p>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function statusBadge(status: string) {
  const map: Record<string, string> = {
    occupied: 'bg-emerald-100 text-emerald-700',
    rented:   'bg-emerald-100 text-emerald-700',
    مؤجّر:    'bg-emerald-100 text-emerald-700',
    vacant:   'bg-amber-100 text-amber-700',
    شاغر:     'bg-amber-100 text-amber-700',
    maintenance: 'bg-red-100 text-red-700',
    صيانة:    'bg-red-100 text-red-700',
    paid:     'bg-emerald-100 text-emerald-700',
    overdue:  'bg-red-100 text-red-700',
    pending:  'bg-amber-100 text-amber-700',
    open:     'bg-blue-100 text-blue-700',
    in_progress: 'bg-purple-100 text-purple-700',
    completed: 'bg-emerald-100 text-emerald-700',
    critical: 'bg-red-100 text-red-700',
    high:     'bg-orange-100 text-orange-700',
    medium:   'bg-yellow-100 text-yellow-700',
    low:      'bg-gray-100 text-gray-700',
  };
  return (
    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${map[status] ?? 'bg-gray-100 text-gray-600'}`}>
      {status}
    </span>
  );
}

export default function Dashboard() {
  const { data: stats, isLoading: statsLoading } = useDashboardStats();
  const { data: propertiesData, isLoading: propsLoading } = useProperties(1);
  const { data: paymentsData, isLoading: paymentsLoading } = usePayments(1);
  const { data: maintenanceData, isLoading: maintLoading } = useMaintenance(1);

  const kpis = [
    {
      label: 'إجمالي العقارات',
      value: stats?.total_properties?.toLocaleString('ar-QA') ?? '—',
      icon: Building2, color: 'text-blue-600', bg: 'bg-blue-50',
    },
    {
      label: 'المستأجرون النشطون',
      value: stats?.total_tenants?.toLocaleString('ar-QA') ?? '—',
      icon: Users, color: 'text-indigo-600', bg: 'bg-indigo-50',
    },
    {
      label: 'العقود السارية',
      value: stats?.active_contracts?.toLocaleString('ar-QA') ?? '—',
      icon: FileText, color: 'text-yellow-600', bg: 'bg-yellow-50',
    },
    {
      label: 'الإيراد الشهري',
      value: stats ? `${stats.monthly_revenue?.toLocaleString('ar-QA')} ر.ق` : '—',
      icon: Wallet, color: 'text-emerald-600', bg: 'bg-emerald-50',
    },
    {
      label: 'طلبات الصيانة',
      value: stats?.pending_maintenance?.toLocaleString('ar-QA') ?? '—',
      icon: Wrench, color: 'text-red-600', bg: 'bg-red-50',
    },
    {
      label: 'نسبة الإشغال',
      value: stats ? `${stats.occupancy_rate?.toFixed(1)}%` : '—',
      icon: TrendingUp, color: 'text-teal-600', bg: 'bg-teal-50',
    },
  ];

  return (
    <div className="p-6 space-y-6" dir="rtl">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">لوحة التحكم</h1>
          <p className="text-muted-foreground text-sm">نظرة عامة على المحفظة العقارية</p>
        </div>
        {stats?.overdue_payments ? (
          <div className="flex items-center gap-2 px-3 py-2 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
            <AlertCircle className="h-4 w-4" />
            <span>{stats.overdue_payments} دفعة متأخرة</span>
          </div>
        ) : null}
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        {kpis.map(kpi => (
          <KpiCard key={kpi.label} {...kpi} loading={statsLoading} />
        ))}
      </div>

      {/* Occupancy bar */}
      {stats && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium">نسبة الإشغال</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-3">
              <Progress value={stats.occupancy_rate} className="flex-1 h-3" />
              <span className="text-sm font-semibold w-14 text-left">
                {stats.occupancy_rate?.toFixed(1)}%
              </span>
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {stats.occupied_properties} مشغول من {stats.total_properties} عقار
            </p>
          </CardContent>
        </Card>
      )}

      {/* Tables row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-6">

        {/* Recent Properties */}
        <Card className="xl:col-span-1">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-base">آخر العقارات</CardTitle>
            <Button variant="ghost" size="sm" asChild>
              <a href="/properties">عرض الكل</a>
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>العقار</TableHead>
                  <TableHead>الحالة</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {propsLoading
                  ? Array.from({ length: 4 }).map((_, i) => (
                    <TableRow key={i}>
                      <TableCell><Skeleton className="h-4 w-32" /></TableCell>
                      <TableCell><Skeleton className="h-4 w-16" /></TableCell>
                    </TableRow>
                  ))
                  : propertiesData?.items.slice(0, 5).map(p => (
                    <TableRow key={p.id}>
                      <TableCell className="font-medium text-sm">{p.name}</TableCell>
                      <TableCell>{statusBadge(p.status)}</TableCell>
                    </TableRow>
                  ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        {/* Recent Payments */}
        <Card className="xl:col-span-1">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-base">آخر المدفوعات</CardTitle>
            <Button variant="ghost" size="sm" asChild>
              <a href="/payments">عرض الكل</a>
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>المبلغ</TableHead>
                  <TableHead>الحالة</TableHead>
                  <TableHead>تاريخ الاستحقاق</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {paymentsLoading
                  ? Array.from({ length: 4 }).map((_, i) => (
                    <TableRow key={i}>
                      <TableCell><Skeleton className="h-4 w-20" /></TableCell>
                      <TableCell><Skeleton className="h-4 w-16" /></TableCell>
                      <TableCell><Skeleton className="h-4 w-20" /></TableCell>
                    </TableRow>
                  ))
                  : paymentsData?.items.slice(0, 5).map(p => (
                    <TableRow key={p.id}>
                      <TableCell className="font-medium text-sm">
                        {p.amount?.toLocaleString('ar-QA')} ر.ق
                      </TableCell>
                      <TableCell>{statusBadge(p.status)}</TableCell>
                      <TableCell className="text-sm text-muted-foreground">
                        {p.due_date ? new Date(p.due_date).toLocaleDateString('ar-QA') : '—'}
                      </TableCell>
                    </TableRow>
                  ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        {/* Maintenance */}
        <Card className="xl:col-span-1">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-base">طلبات الصيانة</CardTitle>
            <Button variant="ghost" size="sm" asChild>
              <a href="/maintenance">عرض الكل</a>
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>الطلب</TableHead>
                  <TableHead>الأولوية</TableHead>
                  <TableHead>الحالة</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {maintLoading
                  ? Array.from({ length: 4 }).map((_, i) => (
                    <TableRow key={i}>
                      <TableCell><Skeleton className="h-4 w-28" /></TableCell>
                      <TableCell><Skeleton className="h-4 w-16" /></TableCell>
                      <TableCell><Skeleton className="h-4 w-16" /></TableCell>
                    </TableRow>
                  ))
                  : maintenanceData?.items.slice(0, 5).map(m => (
                    <TableRow key={m.id}>
                      <TableCell className="font-medium text-sm max-w-[120px] truncate">
                        {m.title}
                      </TableCell>
                      <TableCell>{statusBadge(m.priority)}</TableCell>
                      <TableCell>{statusBadge(m.status)}</TableCell>
                    </TableRow>
                  ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

      </div>
    </div>
  );
}
