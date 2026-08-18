/**
 * Payments.tsx – Payments management page
 */
import { useState } from 'react'
import { Wallet, Plus, Search, AlertTriangle, CheckCircle, Clock } from 'lucide-react'
import { Card, CardContent, CardHeader } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { usePayments } from '@/hooks/useQueries'

const STATUS_MAP: Record<string, { label: string; cls: string }> = {
  paid:     { label: 'مدفوع',   cls: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-400' },
  overdue:  { label: 'متأخر',   cls: 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400' },
  pending:  { label: 'معلق',    cls: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400' },
  partial:  { label: 'جزئي',    cls: 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-400' },
}

function StatusBadge({ status }: { status: string }) {
  const s = STATUS_MAP[status] ?? { label: status, cls: 'bg-muted text-muted-foreground' }
  return <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${s.cls}`}>{s.label}</span>
}

export default function Payments() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const { data, isLoading } = usePayments(page)

  const filtered = data?.items.filter(p => {
    const matchStatus = statusFilter === 'all' || p.status === statusFilter
    return matchStatus
  }) ?? []

  const totalAmount = data?.items.reduce((sum, p) => sum + (p.amount ?? 0), 0) ?? 0
  const paidAmount = data?.items.filter(p => p.status === 'paid').reduce((sum, p) => sum + (p.amount ?? 0), 0) ?? 0
  const overdueCount = data?.items.filter(p => p.status === 'overdue').length ?? 0

  return (
    <div className="p-6 space-y-6" dir="rtl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">المدفوعات</h1>
          <p className="text-muted-foreground text-sm">تتبع وإدارة المدفوعات</p>
        </div>
        <Button className="gap-2">
          <Plus className="h-4 w-4" />
          تسجيل دفعة
        </Button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'إجمالي المدفوعات', value: `${totalAmount.toLocaleString('ar-QA')} ر.ق`, icon: Wallet, color: 'text-blue-600', bg: 'bg-blue-50 dark:bg-blue-900/20' },
          { label: 'المحصّل', value: `${paidAmount.toLocaleString('ar-QA')} ر.ق`, icon: CheckCircle, color: 'text-emerald-600', bg: 'bg-emerald-50 dark:bg-emerald-900/20' },
          { label: 'متأخرة', value: overdueCount, icon: AlertTriangle, color: 'text-red-600', bg: 'bg-red-50 dark:bg-red-900/20' },
          { label: 'معلقة', value: data?.items.filter(p => p.status === 'pending').length ?? '—', icon: Clock, color: 'text-amber-600', bg: 'bg-amber-50 dark:bg-amber-900/20' },
        ].map(kpi => (
          <Card key={kpi.label}>
            <CardContent className="pt-5 pb-4">
              <div className="flex items-center gap-3">
                <div className={`p-2.5 rounded-xl ${kpi.bg}`}>
                  <kpi.icon className={`h-5 w-5 ${kpi.color}`} />
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">{kpi.label}</p>
                  <p className="text-lg font-bold">{isLoading ? '...' : kpi.value}</p>
                </div>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader className="pb-3">
          <div className="flex items-center gap-3">
            <div className="relative flex-1 max-w-sm">
              <Search className="absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              <Input placeholder="بحث..." value={search} onChange={e => setSearch(e.target.value)} className="pr-9" />
            </div>
            <Select value={statusFilter} onValueChange={setStatusFilter}>
              <SelectTrigger className="w-36">
                <SelectValue placeholder="الحالة" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">الكل</SelectItem>
                <SelectItem value="paid">مدفوع</SelectItem>
                <SelectItem value="pending">معلق</SelectItem>
                <SelectItem value="overdue">متأخر</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>المبلغ</TableHead>
                <TableHead>نوع الدفع</TableHead>
                <TableHead>تاريخ الاستحقاق</TableHead>
                <TableHead>تاريخ الدفع</TableHead>
                <TableHead>الحالة</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading
                ? Array.from({ length: 8 }).map((_, i) => (
                  <TableRow key={i}>
                    {Array.from({ length: 5 }).map((_, j) => (
                      <TableCell key={j}><Skeleton className="h-4 w-full" /></TableCell>
                    ))}
                  </TableRow>
                ))
                : filtered.map(p => (
                  <TableRow key={p.id} className={`cursor-pointer hover:bg-muted/50 ${p.status === 'overdue' ? 'bg-red-50/30 dark:bg-red-900/10' : ''}`}>
                    <TableCell className="font-bold text-base">
                      {p.amount?.toLocaleString('ar-QA')} ر.ق
                    </TableCell>
                    <TableCell className="text-muted-foreground">{p.payment_type}</TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {p.due_date ? new Date(p.due_date).toLocaleDateString('ar-QA') : '—'}
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {p.paid_date ? new Date(p.paid_date).toLocaleDateString('ar-QA') : '—'}
                    </TableCell>
                    <TableCell><StatusBadge status={p.status} /></TableCell>
                  </TableRow>
                ))
              }
            </TableBody>
          </Table>
          {data && data.total > 20 && (
            <div className="flex items-center justify-between p-4 border-t">
              <p className="text-sm text-muted-foreground">{data.total} دفعة إجمالاً</p>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1}>السابق</Button>
                <Button variant="outline" size="sm" onClick={() => setPage(p => p + 1)} disabled={page * 20 >= data.total}>التالي</Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
