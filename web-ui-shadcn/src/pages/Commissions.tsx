/**
 * Commissions.tsx – Commissions tracking page
 */
import { useState } from 'react'
import { Plus, Search, TrendingUp, CheckCircle, Clock } from 'lucide-react'
import { Card, CardContent, CardHeader } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useCommissions } from '@/hooks/useQueries'

const STATUS_MAP: Record<string, { label: string; cls: string }> = {
  paid:    { label: 'مدفوعة',  cls: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-400' },
  pending: { label: 'معلقة',   cls: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400' },
  overdue: { label: 'متأخرة',  cls: 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400' },
}

export default function Commissions() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const { data, isLoading } = useCommissions(page)

  const filtered = data?.items.filter(c =>
    !search ||
    c.agent_name?.toLowerCase().includes(search.toLowerCase()) ||
    c.property_name?.toLowerCase().includes(search.toLowerCase())
  ) ?? []

  const totalAmount = data?.items.reduce((s, c) => s + c.amount, 0) ?? 0
  const paidAmount = data?.items.filter(c => c.status === 'paid').reduce((s, c) => s + c.amount, 0) ?? 0

  return (
    <div className="p-6 space-y-6" dir="rtl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">العمولات</h1>
          <p className="text-muted-foreground text-sm">تتبع عمولات الوسطاء والوكلاء</p>
        </div>
        <Button className="gap-2">
          <Plus className="h-4 w-4" />
          إضافة عمولة
        </Button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {[
          { label: 'إجمالي العمولات', value: `${totalAmount.toLocaleString('ar-QA')} ر.ق`, icon: TrendingUp, color: 'text-blue-600', bg: 'bg-blue-50 dark:bg-blue-900/20' },
          { label: 'المدفوعة', value: `${paidAmount.toLocaleString('ar-QA')} ر.ق`, icon: CheckCircle, color: 'text-emerald-600', bg: 'bg-emerald-50 dark:bg-emerald-900/20' },
          { label: 'معلقة', value: data?.items.filter(c => c.status === 'pending').length ?? '—', icon: Clock, color: 'text-amber-600', bg: 'bg-amber-50 dark:bg-amber-900/20' },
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
          <div className="relative max-w-sm">
            <Search className="absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input placeholder="بحث بالوكيل أو العقار..." value={search} onChange={e => setSearch(e.target.value)} className="pr-9" />
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>الوكيل</TableHead>
                <TableHead>العقار</TableHead>
                <TableHead>المبلغ</TableHead>
                <TableHead>النسبة</TableHead>
                <TableHead>تاريخ الإنشاء</TableHead>
                <TableHead>الحالة</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading
                ? Array.from({ length: 8 }).map((_, i) => (
                  <TableRow key={i}>
                    {Array.from({ length: 6 }).map((_, j) => (
                      <TableCell key={j}><Skeleton className="h-4 w-full" /></TableCell>
                    ))}
                  </TableRow>
                ))
                : filtered.map(c => (
                  <TableRow key={c.id} className="cursor-pointer hover:bg-muted/50">
                    <TableCell className="font-medium">{c.agent_name ?? '—'}</TableCell>
                    <TableCell className="text-muted-foreground">{c.property_name ?? '—'}</TableCell>
                    <TableCell className="font-bold">{c.amount.toLocaleString('ar-QA')} ر.ق</TableCell>
                    <TableCell className="text-muted-foreground">{c.rate}%</TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {new Date(c.created_at).toLocaleDateString('ar-QA')}
                    </TableCell>
                    <TableCell>
                      {(() => {
                        const s = STATUS_MAP[c.status] ?? { label: c.status, cls: 'bg-muted text-muted-foreground' }
                        return <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${s.cls}`}>{s.label}</span>
                      })()}
                    </TableCell>
                  </TableRow>
                ))
              }
            </TableBody>
          </Table>
          {data && data.total > 20 && (
            <div className="flex items-center justify-between p-4 border-t">
              <p className="text-sm text-muted-foreground">{data.total} عمولة إجمالاً</p>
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
