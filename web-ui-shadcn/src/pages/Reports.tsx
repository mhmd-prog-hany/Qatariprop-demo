/**
 * web-ui-shadcn/src/pages/Reports.tsx
 * Unified reporting dashboard with charts via recharts.
 * Fetches from /api/v1/analytics/* endpoints.
 */
import { useQuery } from '@tanstack/react-query';
import {
  BarChart, Bar, LineChart, Line, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts';
import { api } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';

const COLORS = ['#0052cc', '#36b37e', '#ff5630', '#ff991f', '#6554c0', '#00b8d9'];

function ChartSkeleton() {
  return <Skeleton className="h-64 w-full mt-2" />;
}

function useAnalytics() {
  return useQuery({
    queryKey: ['analytics'],
    queryFn: () => api.get('/api/v1/analytics/summary').then(r => r.data),
    staleTime: 5 * 60 * 1000,
  });
}

function useRevenueTrend() {
  return useQuery({
    queryKey: ['analytics-revenue'],
    queryFn: () => api.get('/api/v1/analytics/revenue-trend').then(r => r.data),
    staleTime: 5 * 60 * 1000,
  });
}

function useOccupancyByType() {
  return useQuery({
    queryKey: ['analytics-occupancy'],
    queryFn: () => api.get('/api/v1/analytics/occupancy-by-type').then(r => r.data),
    staleTime: 5 * 60 * 1000,
  });
}

function usePaymentStatus() {
  return useQuery({
    queryKey: ['analytics-payments'],
    queryFn: () => api.get('/api/v1/analytics/payment-status').then(r => r.data),
    staleTime: 5 * 60 * 1000,
  });
}

export default function Reports() {
  const { data: summary, isLoading: summaryLoading } = useAnalytics();
  const { data: revenueTrend, isLoading: revLoading } = useRevenueTrend();
  const { data: occupancy, isLoading: occLoading } = useOccupancyByType();
  const { data: payments, isLoading: payLoading } = usePaymentStatus();
  void summary; void summaryLoading; void revenueTrend; void revLoading;
  void occupancy; void occLoading; void payments; void payLoading;

  return (
    <div className="p-6 space-y-6" dir="rtl">
      <div>
        <h1 className="text-2xl font-bold">التقارير والتحليلات</h1>
        <p className="text-muted-foreground text-sm">نظرة شاملة على أداء المحفظة العقارية</p>
      </div>

      <Tabs defaultValue="revenue">
        <TabsList className="mb-4">
          <TabsTrigger value="revenue">الإيرادات</TabsTrigger>
          <TabsTrigger value="occupancy">الإشغال</TabsTrigger>
          <TabsTrigger value="payments">المدفوعات</TabsTrigger>
        </TabsList>

        {/* Revenue Trend */}
        <TabsContent value="revenue">
          <Card>
            <CardHeader>
              <CardTitle>اتجاه الإيرادات الشهرية (ر.ق)</CardTitle>
            </CardHeader>
            <CardContent>
              {revLoading ? <ChartSkeleton /> : (
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={revenueTrend ?? []}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="month" reversed />
                    <YAxis tickFormatter={v => `${(v / 1000).toFixed(0)}k`} />
                    <Tooltip formatter={(v: number) => `${v.toLocaleString('ar-QA')} ر.ق`} />
                    <Legend />
                    <Line type="monotone" dataKey="revenue" name="الإيراد" stroke="#0052cc" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="collected" name="المحصّل" stroke="#36b37e" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Occupancy by Type */}
        <TabsContent value="occupancy">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <Card>
              <CardHeader><CardTitle>الإشغال حسب نوع العقار</CardTitle></CardHeader>
              <CardContent>
                {occLoading ? <ChartSkeleton /> : (
                  <ResponsiveContainer width="100%" height={280}>
                    <BarChart data={occupancy ?? []}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="type" />
                      <YAxis unit="%" />
                      <Tooltip formatter={(v: number) => `${v.toFixed(1)}%`} />
                      <Bar dataKey="occupancy_rate" name="نسبة الإشغال" fill="#0052cc" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>توزيع العقارات</CardTitle></CardHeader>
              <CardContent>
                {occLoading ? <ChartSkeleton /> : (
                  <ResponsiveContainer width="100%" height={280}>
                    <PieChart>
                      <Pie
                        data={occupancy ?? []}
                        dataKey="count"
                        nameKey="type"
                        cx="50%" cy="50%"
                        outerRadius={100}
                        label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}
                      >
                        {(occupancy ?? []).map((_: any, i: number) => (
                          <Cell key={i} fill={COLORS[i % COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* Payment Status */}
        <TabsContent value="payments">
          <Card>
            <CardHeader><CardTitle>توزيع حالة المدفوعات</CardTitle></CardHeader>
            <CardContent>
              {payLoading ? <ChartSkeleton /> : (
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={payments ?? []}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="month" reversed />
                    <YAxis tickFormatter={v => `${(v / 1000).toFixed(0)}k`} />
                    <Tooltip formatter={(v: number) => `${v.toLocaleString('ar-QA')} ر.ق`} />
                    <Legend />
                    <Bar dataKey="paid" name="مدفوع" fill="#36b37e" stackId="a" />
                    <Bar dataKey="overdue" name="متأخر" fill="#ff5630" stackId="a" />
                    <Bar dataKey="pending" name="معلق" fill="#ff991f" stackId="a" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
