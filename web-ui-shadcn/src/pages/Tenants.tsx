/**
 * Tenants.tsx – Full tenants list page
 */
import { useState } from 'react'
import { Users, Plus, Search, UserCheck, UserX, Phone, Mail } from 'lucide-react'
import { Card, CardContent, CardHeader } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useTenants } from '@/hooks/useQueries'

export default function Tenants() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const { data, isLoading } = useTenants(page)

  const filtered = data?.items.filter(t =>
    !search ||
    t.full_name.toLowerCase().includes(search.toLowerCase()) ||
    t.phone?.includes(search) ||
    t.email?.toLowerCase().includes(search.toLowerCase())
  ) ?? []

  const active = data?.items.filter(t => t.is_active).length ?? 0
  const blacklisted = data?.items.filter(t => t.is_blacklisted).length ?? 0

  return (
    <div className="p-6 space-y-6" dir="rtl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">المستأجرون</h1>
          <p className="text-muted-foreground text-sm">إدارة بيانات المستأجرين</p>
        </div>
        <Button className="gap-2">
          <Plus className="h-4 w-4" />
          إضافة مستأجر
        </Button>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {[
          { label: 'إجمالي المستأجرين', value: data?.total ?? '—', icon: Users, color: 'text-blue-600', bg: 'bg-blue-50 dark:bg-blue-900/20' },
          { label: 'نشطون', value: active, icon: UserCheck, color: 'text-emerald-600', bg: 'bg-emerald-50 dark:bg-emerald-900/20' },
          { label: 'قائمة سوداء', value: blacklisted, icon: UserX, color: 'text-red-600', bg: 'bg-red-50 dark:bg-red-900/20' },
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

      {/* Table */}
      <Card>
        <CardHeader className="pb-3">
          <div className="relative max-w-sm">
            <Search className="absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="بحث بالاسم أو الهاتف أو البريد..."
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
                <TableHead>الاسم</TableHead>
                <TableHead>الهاتف</TableHead>
                <TableHead>البريد الإلكتروني</TableHead>
                <TableHead>الحالة</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading
                ? Array.from({ length: 8 }).map((_, i) => (
                  <TableRow key={i}>
                    {Array.from({ length: 4 }).map((_, j) => (
                      <TableCell key={j}><Skeleton className="h-4 w-full" /></TableCell>
                    ))}
                  </TableRow>
                ))
                : filtered.map(t => (
                  <TableRow key={t.id} className="cursor-pointer hover:bg-muted/50">
                    <TableCell className="font-medium">{t.full_name}</TableCell>
                    <TableCell>
                      {t.phone
                        ? <a href={`tel:${t.phone}`} className="flex items-center gap-1.5 text-blue-600 hover:underline text-sm"><Phone className="h-3.5 w-3.5" />{t.phone}</a>
                        : <span className="text-muted-foreground">—</span>
                      }
                    </TableCell>
                    <TableCell>
                      {t.email
                        ? <a href={`mailto:${t.email}`} className="flex items-center gap-1.5 text-blue-600 hover:underline text-sm"><Mail className="h-3.5 w-3.5" />{t.email}</a>
                        : <span className="text-muted-foreground">—</span>
                      }
                    </TableCell>
                    <TableCell>
                      {t.is_blacklisted
                        ? <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400">قائمة سوداء</span>
                        : t.is_active
                          ? <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-400">نشط</span>
                          : <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400">غير نشط</span>
                      }
                    </TableCell>
                  </TableRow>
                ))
              }
            </TableBody>
          </Table>
          {data && data.total > 20 && (
            <div className="flex items-center justify-between p-4 border-t">
              <p className="text-sm text-muted-foreground">{data.total} مستأجر إجمالاً</p>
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
