/**
 * Expenses.tsx – Expenses tracking page
 */
import { useState } from 'react'
import { DollarSign, Plus, Search, TrendingDown } from 'lucide-react'
import { Card, CardContent, CardHeader } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useExpenses } from '@/hooks/useQueries'

export default function Expenses() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const { data, isLoading } = useExpenses(page)

  const filtered = data?.items.filter(e =>
    !search ||
    e.title.toLowerCase().includes(search.toLowerCase()) ||
    e.category.toLowerCase().includes(search.toLowerCase())
  ) ?? []

  const totalAmount = data?.items.reduce((s, e) => s + e.amount, 0) ?? 0

  return (
    <div className="p-6 space-y-6" dir="rtl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">المصروفات</h1>
          <p className="text-muted-foreground text-sm">تتبع وإدارة مصروفات العقارات</p>
        </div>
        <Button className="gap-2">
          <Plus className="h-4 w-4" />
          إضافة مصروف
        </Button>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <Card>
          <CardContent className="pt-5 pb-4">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-red-50 dark:bg-red-900/20">
                <TrendingDown className="h-5 w-5 text-red-600" />
              </div>
              <div>
                <p className="text-xs text-muted-foreground">إجمالي المصروفات</p>
                <p className="text-xl font-bold">{isLoading ? '...' : `${totalAmount.toLocaleString('ar-QA')} ر.ق`}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5 pb-4">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-blue-50 dark:bg-blue-900/20">
                <DollarSign className="h-5 w-5 text-blue-600" />
              </div>
              <div>
                <p className="text-xs text-muted-foreground">عدد الإدخالات</p>
                <p className="text-xl font-bold">{isLoading ? '...' : data?.total ?? '—'}</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <div className="relative max-w-sm">
            <Search className="absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input placeholder="بحث في المصروفات..." value={search} onChange={e => setSearch(e.target.value)} className="pr-9" />
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>البيان</TableHead>
                <TableHead>الفئة</TableHead>
                <TableHead>المبلغ</TableHead>
                <TableHead>التاريخ</TableHead>
                <TableHead>العقار</TableHead>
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
                : filtered.map(e => (
                  <TableRow key={e.id} className="cursor-pointer hover:bg-muted/50">
                    <TableCell className="font-medium">{e.title}</TableCell>
                    <TableCell>
                      <span className="px-2 py-0.5 rounded-full text-xs bg-muted text-muted-foreground">{e.category}</span>
                    </TableCell>
                    <TableCell className="font-bold text-red-600 dark:text-red-400">
                      -{e.amount.toLocaleString('ar-QA')} ر.ق
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {new Date(e.date).toLocaleDateString('ar-QA')}
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">{e.property_name ?? '—'}</TableCell>
                  </TableRow>
                ))
              }
            </TableBody>
          </Table>
          {data && data.total > 20 && (
            <div className="flex items-center justify-between p-4 border-t">
              <p className="text-sm text-muted-foreground">{data.total} مصروف إجمالاً</p>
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
