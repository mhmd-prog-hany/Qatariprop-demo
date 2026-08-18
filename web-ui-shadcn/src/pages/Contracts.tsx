/**
 * Contracts.tsx – Contracts management page
 */
import { useState } from 'react'
import { FileText, Plus, Search, CalendarDays, Clock } from 'lucide-react'
import { Card, CardContent, CardHeader } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useContracts } from '@/hooks/useQueries'

const STATUS_MAP: Record<string, { label: string; cls: string }> = {
  active:    { label: 'سارٍ',    cls: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-400' },
  expired:   { label: 'منتهي',   cls: 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400' },
  pending:   { label: 'معلق',    cls: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400' },
  cancelled: { label: 'ملغى',    cls: 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400' },
  expiring:  { label: 'ينتهي قريباً', cls: 'bg-orange-100 text-orange-700 dark:bg-orange-900/40 dark:text-orange-400' },
}

function StatusBadge({ status }: { status: string }) {
  const s = STATUS_MAP[status] ?? { label: status, cls: 'bg-muted text-muted-foreground' }
  return <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${s.cls}`}>{s.label}</span>
}

function daysUntil(dateStr: string) {
  const diff = new Date(dateStr).getTime() - Date.now()
  return Math.ceil(diff / 86_400_000)
}

export default function Contracts() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const { data, isLoading } = useContracts(page)

  const filtered = data?.items.filter(c =>
    !search ||
    c.tenant_name?.toLowerCase().includes(search.toLowerCase()) ||
    c.property_name?.toLowerCase().includes(search.toLowerCase())
  ) ?? []

  const active = data?.items.filter(c => c.status === 'active').length ?? 0
  const expiringSoon = data?.items.filter(c => {
    const days = daysUntil(c.end_date)
    return days > 0 && days <= 30
  }).length ?? 0

  return (
    <div className="p-6 space-y-6" dir="rtl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">العقود</h1>
          <p className="text-muted-foreground text-sm">إدارة عقود الإيجار</p>
        </div>
        <Button className="gap-2">
          <Plus className="h-4 w-4" />
          عقد جديد
        </Button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'إجمالي العقود', value: data?.total ?? '—', icon: FileText, color: 'text-blue-600', bg: 'bg-blue-50 dark:bg-blue-900/20' },
          { label: 'سارية', value: active, icon: CalendarDays, color: 'text-emerald-600', bg: 'bg-emerald-50 dark:bg-emerald-900/20' },
          { label: 'تنتهي خلال 30 يوم', value: expiringSoon, icon: Clock, color: 'text-orange-600', bg: 'bg-orange-50 dark:bg-orange-900/20' },
        ].map(kpi => (
          <Card key={kpi.label}>
            <CardContent className="pt-5 pb-4">
              <div className="flex items-center gap-3">
                <div className={`p-2.5 rounded-xl ${kpi.bg}`}>
                  <kpi.icon className={`h-5 w-5 ${kpi.color}`} />
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">{kpi.label}</p>
                  <p className="text-xl font-bold">{isLoading ? '...' : kpi.value}</p>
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
            <Input
              placeholder="بحث بالمستأجر أو العقار..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="pr-9"
            />
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>المستأجر</TableHead>
                <TableHead>العقار</TableHead>
                <TableHead>تاريخ البدء</TableHead>
                <TableHead>تاريخ الانتهاء</TableHead>
                <TableHead>الإيجار الشهري</TableHead>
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
                : filtered.map(c => {
                  const days = daysUntil(c.end_date)
                  const isExpiringSoon = days > 0 && days <= 30
                  return (
                    <TableRow key={c.id} className="cursor-pointer hover:bg-muted/50">
                      <TableCell className="font-medium">{c.tenant_name ?? '—'}</TableCell>
                      <TableCell className="text-muted-foreground">{c.property_name ?? '—'}</TableCell>
                      <TableCell className="text-sm text-muted-foreground">
                        {new Date(c.start_date).toLocaleDateString('ar-QA')}
                      </TableCell>
                      <TableCell className={`text-sm ${isExpiringSoon ? 'text-orange-600 font-medium' : 'text-muted-foreground'}`}>
                        {new Date(c.end_date).toLocaleDateString('ar-QA')}
                        {isExpiringSoon && <span className="block text-xs">({days} يوم)</span>}
                      </TableCell>
                      <TableCell className="font-medium">
                        {c.monthly_rent?.toLocaleString('ar-QA')} ر.ق
                      </TableCell>
                      <TableCell>
                        <StatusBadge status={isExpiringSoon && c.status === 'active' ? 'expiring' : c.status} />
                      </TableCell>
                    </TableRow>
                  )
                })
              }
            </TableBody>
          </Table>
          {data && data.total > 20 && (
            <div className="flex items-center justify-between p-4 border-t">
              <p className="text-sm text-muted-foreground">{data.total} عقد إجمالاً</p>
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
