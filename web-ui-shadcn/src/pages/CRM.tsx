/**
 * web-ui-shadcn/src/pages/CRM.tsx
 * CRM — leads list, create, status pipeline progression.
 * Wired to /crm/api/leads JSON endpoints.
 */
import { useEffect, useState } from 'react';
import { Briefcase, Plus, Search, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { api } from '@/lib/api';
import { useToast } from '@/hooks/use-toast';

interface Lead {
  id: number; full_name: string; company_name: string; primary_phone: string; primary_email: string;
  status: string; source: string; temperature: string | null; intent: string | null; score: number | null;
  created_at: string | null;
}

const STATUS_LABELS: Record<string, string> = {
  new: 'جديد', attempting_contact: 'محاولة تواصل', contacted: 'تم التواصل', qualified: 'مؤهل',
  viewing_scheduled: 'موعد معاينة', viewing_completed: 'تمت المعاينة', proposal_sent: 'عرض مرسل',
  negotiation: 'تفاوض', contract_review: 'مراجعة عقد', won: 'تم الفوز', lost: 'فقدان', dormant: 'خامل', archived: 'مؤرشف',
};
const STATUS_COLOR: Record<string, string> = {
  won: 'bg-emerald-100 text-emerald-700', lost: 'bg-red-100 text-red-700',
  qualified: 'bg-blue-100 text-blue-700', new: 'bg-gray-100 text-gray-600',
};

export default function CRM() {
  const { toast } = useToast();
  const [leads, setLeads] = useState<Lead[]>([]);
  const [statuses, setStatuses] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ full_name: '', primary_phone: '', primary_email: '', company_name: '', source: 'manual', intent: 'rent' });

  const load = async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (search) params.search = search;
      if (statusFilter !== 'all') params.status = statusFilter;
      const r = await api.get('/crm/api/leads', { params });
      setLeads(r.data.items || []);
      setStatuses(r.data.statuses || []);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [statusFilter]);

  const handleCreate = async () => {
    if (!form.full_name.trim()) return;
    setCreating(true);
    try {
      await api.post('/crm/api/leads', form);
      toast({ title: 'تمت إضافة العميل المحتمل' });
      setOpen(false);
      setForm({ full_name: '', primary_phone: '', primary_email: '', company_name: '', source: 'manual', intent: 'rent' });
      load();
    } catch {
      toast({ title: 'فشل إنشاء العميل المحتمل', variant: 'destructive' as any });
    } finally {
      setCreating(false);
    }
  };

  const handleStatusChange = async (leadId: number, status: string) => {
    try {
      await api.post(`/crm/api/leads/${leadId}/status`, { status });
      setLeads(prev => prev.map(l => l.id === leadId ? { ...l, status } : l));
    } catch {
      toast({ title: 'فشل تحديث الحالة', variant: 'destructive' as any });
    }
  };

  return (
    <div className="p-6 space-y-4" dir="rtl">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <Briefcase className="h-5 w-5" />
          <h1 className="text-xl font-bold">العملاء المحتملون (CRM)</h1>
          <Badge variant="secondary">{leads.length}</Badge>
        </div>
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild><Button><Plus className="h-4 w-4 ml-1" /> عميل جديد</Button></DialogTrigger>
          <DialogContent dir="rtl">
            <DialogHeader><DialogTitle>إضافة عميل محتمل</DialogTitle></DialogHeader>
            <div className="space-y-3 py-2">
              <div className="space-y-1.5"><Label>الاسم الكامل</Label>
                <Input value={form.full_name} onChange={e => setForm(f => ({ ...f, full_name: e.target.value }))} /></div>
              <div className="space-y-1.5"><Label>الهاتف</Label>
                <Input value={form.primary_phone} onChange={e => setForm(f => ({ ...f, primary_phone: e.target.value }))} dir="ltr" /></div>
              <div className="space-y-1.5"><Label>البريد الإلكتروني</Label>
                <Input value={form.primary_email} onChange={e => setForm(f => ({ ...f, primary_email: e.target.value }))} dir="ltr" /></div>
              <div className="space-y-1.5"><Label>الشركة (اختياري)</Label>
                <Input value={form.company_name} onChange={e => setForm(f => ({ ...f, company_name: e.target.value }))} /></div>
            </div>
            <DialogFooter>
              <Button onClick={handleCreate} disabled={!form.full_name.trim() || creating} className="w-full">
                {creating && <Loader2 className="h-4 w-4 ml-1 animate-spin" />} إضافة
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute right-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input value={search} onChange={e => setSearch(e.target.value)} onKeyDown={e => e.key === 'Enter' && load()}
            placeholder="بحث عن عميل..." className="pr-9" />
        </div>
        <Select value={statusFilter} onValueChange={setStatusFilter}>
          <SelectTrigger className="w-48"><SelectValue placeholder="الحالة" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">كل الحالات</SelectItem>
            {statuses.map(s => <SelectItem key={s} value={s}>{STATUS_LABELS[s] || s}</SelectItem>)}
          </SelectContent>
        </Select>
        <Button variant="outline" onClick={load}>تحديث</Button>
      </div>

      {loading ? (
        <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-10 w-full" />)}</div>
      ) : !leads.length ? (
        <Card><div className="p-10 text-center text-muted-foreground">لا يوجد عملاء محتملون</div></Card>
      ) : (
        <Card>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="text-right">الاسم</TableHead>
                <TableHead className="text-right">الهاتف</TableHead>
                <TableHead className="text-right">المصدر</TableHead>
                <TableHead className="text-right">الحالة</TableHead>
                <TableHead className="text-right">النقاط</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {leads.map(l => (
                <TableRow key={l.id}>
                  <TableCell className="font-medium text-sm">{l.full_name}<div className="text-xs text-muted-foreground">{l.company_name}</div></TableCell>
                  <TableCell className="text-xs" dir="ltr">{l.primary_phone || '—'}</TableCell>
                  <TableCell className="text-xs">{l.source}</TableCell>
                  <TableCell>
                    <Select value={l.status} onValueChange={v => handleStatusChange(l.id, v)}>
                      <SelectTrigger className="h-7 w-40 text-xs">
                        <Badge className={`${STATUS_COLOR[l.status] || 'bg-muted'} border-0`}>{STATUS_LABELS[l.status] || l.status}</Badge>
                      </SelectTrigger>
                      <SelectContent>
                        {statuses.map(s => <SelectItem key={s} value={s}>{STATUS_LABELS[s] || s}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </TableCell>
                  <TableCell className="text-xs">{l.score ?? '—'}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </div>
  );
}
