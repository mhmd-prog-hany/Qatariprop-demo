/**
 * web-ui-shadcn/src/pages/Audit.tsx
 * Audit log viewer — filters by category/severity/status, search, CSV export link.
 * Wired to /audit/api/list (JSON) and /audit/export (CSV, existing).
 */
import { useEffect, useState } from 'react';
import { ShieldCheck, Search, Download, AlertTriangle } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { api } from '@/lib/api';

interface Rec {
  id: number; action: string; action_category: string; severity: string; status: string;
  module: string | null; resource_type: string | null; description: string | null;
  actor_name: string | null; ip_address: string | null; created_at: string | null;
}

const SEVERITY_BADGE: Record<string, string> = {
  INFO: 'bg-blue-100 text-blue-700', WARNING: 'bg-amber-100 text-amber-700', CRITICAL: 'bg-red-100 text-red-700',
};
const STATUS_BADGE: Record<string, string> = {
  SUCCESS: 'bg-emerald-100 text-emerald-700', FAILURE: 'bg-red-100 text-red-700', PARTIAL: 'bg-amber-100 text-amber-700',
};

export default function Audit() {
  const [items, setItems] = useState<Rec[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [severities, setSeverities] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [severity, setSeverity] = useState('all');
  const [total, setTotal] = useState(0);

  const load = async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (search) params.search = search;
      if (category !== 'all') params.action_category = category;
      if (severity !== 'all') params.severity = severity;
      const r = await api.get('/audit/api/list', { params });
      setItems(r.data.items || []);
      setCategories(r.data.action_categories || []);
      setSeverities(r.data.severity_levels || []);
      setTotal(r.data.total || 0);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [category, severity]);

  return (
    <div className="p-6 space-y-4" dir="rtl">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5" />
          <h1 className="text-xl font-bold">سجل التدقيق</h1>
          <Badge variant="secondary">{total}</Badge>
        </div>
        <a href="/audit/export"><Button variant="outline"><Download className="h-4 w-4 ml-1" /> تصدير CSV</Button></a>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute right-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input value={search} onChange={e => setSearch(e.target.value)} onKeyDown={e => e.key === 'Enter' && load()}
            placeholder="بحث في السجل..." className="pr-9" />
        </div>
        <Select value={category} onValueChange={setCategory}>
          <SelectTrigger className="w-44"><SelectValue placeholder="التصنيف" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">كل التصنيفات</SelectItem>
            {categories.map(c => <SelectItem key={c} value={c}>{c}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={severity} onValueChange={setSeverity}>
          <SelectTrigger className="w-40"><SelectValue placeholder="الخطورة" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">كل المستويات</SelectItem>
            {severities.map(s => <SelectItem key={s} value={s}>{s}</SelectItem>)}
          </SelectContent>
        </Select>
        <Button variant="outline" onClick={load}>تحديث</Button>
      </div>

      {loading ? (
        <div className="space-y-2">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-10 w-full" />)}</div>
      ) : !items.length ? (
        <Card><CardContent className="p-10 text-center text-muted-foreground">لا توجد سجلات مطابقة</CardContent></Card>
      ) : (
        <Card>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="text-right">الإجراء</TableHead>
                <TableHead className="text-right">التصنيف</TableHead>
                <TableHead className="text-right">الخطورة</TableHead>
                <TableHead className="text-right">الحالة</TableHead>
                <TableHead className="text-right">المستخدم</TableHead>
                <TableHead className="text-right">التاريخ</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map(r => (
                <TableRow key={r.id}>
                  <TableCell className="font-medium text-sm">
                    {r.severity === 'CRITICAL' && <AlertTriangle className="h-3.5 w-3.5 inline ml-1 text-red-500" />}
                    {r.action}
                  </TableCell>
                  <TableCell className="text-xs">{r.action_category}</TableCell>
                  <TableCell><Badge className={SEVERITY_BADGE[r.severity] || ''}>{r.severity}</Badge></TableCell>
                  <TableCell><Badge className={STATUS_BADGE[r.status] || ''}>{r.status}</Badge></TableCell>
                  <TableCell className="text-xs">{r.actor_name || '—'}</TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {r.created_at ? new Date(r.created_at).toLocaleString('ar-QA') : '—'}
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
