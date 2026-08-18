/**
 * web-ui-shadcn/src/pages/TenantPortal.tsx
 * Tenant Portal (staff view) — monitor tenant self-service accounts,
 * outstanding balances, and lease expirations without logging in as the tenant.
 * Wired to /tenant-portal/api/staff-overview JSON endpoint.
 */
import { useEffect, useState } from 'react';
import { Users, CheckCircle2, XCircle } from 'lucide-react';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Skeleton } from '@/components/ui/skeleton';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { api } from '@/lib/api';

interface Row {
  id: number; full_name: string | null; phone: string | null; has_portal_account: boolean;
  lease_end_date: string | null; pending_payments_count: number; pending_payments_total: number;
}

function formatQAR(n: number) {
  return new Intl.NumberFormat('ar-QA').format(Math.round(n || 0)) + ' ر.ق';
}

export default function TenantPortal() {
  const [rows, setRows] = useState<Row[]>([]);
  const [activeAccounts, setActiveAccounts] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get('/tenant-portal/api/staff-overview').then(r => {
      setRows(r.data.items || []);
      setActiveAccounts(r.data.active_portal_accounts || 0);
    }).finally(() => setLoading(false));
  }, []);

  return (
    <div className="p-6 space-y-4" dir="rtl">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <Users className="h-5 w-5" />
          <h1 className="text-xl font-bold">بوابة المستأجرين</h1>
          <Badge variant="secondary">{rows.length}</Badge>
        </div>
        <Badge variant="outline">{activeAccounts} حساب نشط على البوابة الذاتية</Badge>
      </div>

      {loading ? (
        <div className="space-y-2">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-10 w-full" />)}</div>
      ) : !rows.length ? (
        <Card><CardContent className="p-10 text-center text-muted-foreground">لا يوجد مستأجرون</CardContent></Card>
      ) : (
        <Card>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="text-right">المستأجر</TableHead>
                <TableHead className="text-right">حساب البوابة</TableHead>
                <TableHead className="text-right">انتهاء العقد</TableHead>
                <TableHead className="text-right">دفعات معلّقة</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map(r => (
                <TableRow key={r.id}>
                  <TableCell className="text-sm">{r.full_name || '—'}<div className="text-xs text-muted-foreground" dir="ltr">{r.phone}</div></TableCell>
                  <TableCell>
                    {r.has_portal_account
                      ? <span className="flex items-center gap-1 text-emerald-600 text-xs"><CheckCircle2 className="h-3.5 w-3.5" /> مفعّل</span>
                      : <span className="flex items-center gap-1 text-muted-foreground text-xs"><XCircle className="h-3.5 w-3.5" /> غير مفعّل</span>}
                  </TableCell>
                  <TableCell className="text-xs">{r.lease_end_date ? new Date(r.lease_end_date).toLocaleDateString('ar-QA') : '—'}</TableCell>
                  <TableCell className="text-xs">
                    {r.pending_payments_count > 0
                      ? <span className="text-amber-600 font-medium">{r.pending_payments_count} ({formatQAR(r.pending_payments_total)})</span>
                      : <span className="text-muted-foreground">لا يوجد</span>}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </div>
  );
}
