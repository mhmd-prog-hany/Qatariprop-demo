/**
 * web-ui-shadcn/src/pages/Visitors.tsx
 * Visitor Management — register visitors, approve/reject, check-in/check-out.
 * Wired to /visitors/api/* JSON endpoints.
 */
import { useEffect, useState } from 'react';
import { UserCheck, Plus, LogIn, LogOut, Check, X, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter } from '@/components/ui/dialog';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { api } from '@/lib/api';
import { useToast } from '@/hooks/use-toast';

interface Visitor {
  id: number; full_name: string; visitor_type: string; phone: string | null;
  company_name: string | null; purpose_of_visit: string | null; approval_status: string | null;
  checked_in_at: string | null; checked_out_at: string | null; property_id: number | null;
}
interface PropOpt { id: number; name: string }

const STATUS_BADGE: Record<string, string> = {
  approved: 'bg-emerald-100 text-emerald-700', pending: 'bg-amber-100 text-amber-700',
  rejected: 'bg-red-100 text-red-700',
};

export default function Visitors() {
  const { toast } = useToast();
  const [items, setItems] = useState<Visitor[]>([]);
  const [props, setProps] = useState<PropOpt[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('all');
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ full_name: '', phone: '', visitor_type: 'visitor', property_id: '', purpose_of_visit: '' });

  const load = async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (statusFilter !== 'all') params.approval_status = statusFilter;
      const r = await api.get('/visitors/api/list', { params });
      setItems(r.data.items || []);
      setProps(r.data.properties || []);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [statusFilter]);

  const act = async (id: number, action: string) => {
    try {
      await api.post(`/visitors/api/${id}/${action}`);
      toast({ title: 'تم تنفيذ الإجراء بنجاح' });
      load();
    } catch {
      toast({ title: 'فشل تنفيذ الإجراء', variant: 'destructive' as any });
    }
  };

  const handleCreate = async () => {
    if (!form.full_name.trim()) return;
    setCreating(true);
    try {
      await api.post('/visitors/api/register', { ...form, property_id: form.property_id ? Number(form.property_id) : null });
      toast({ title: 'تم تسجيل الزائر' });
      setOpen(false);
      setForm({ full_name: '', phone: '', visitor_type: 'visitor', property_id: '', purpose_of_visit: '' });
      load();
    } catch {
      toast({ title: 'فشل تسجيل الزائر', variant: 'destructive' as any });
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="p-6 space-y-4" dir="rtl">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <UserCheck className="h-5 w-5" />
          <h1 className="text-xl font-bold">إدارة الزوار</h1>
          <Badge variant="secondary">{items.length}</Badge>
        </div>
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild><Button><Plus className="h-4 w-4 ml-1" /> تسجيل زائر</Button></DialogTrigger>
          <DialogContent dir="rtl">
            <DialogHeader><DialogTitle>تسجيل زائر جديد</DialogTitle></DialogHeader>
            <div className="space-y-3 py-2">
              <div className="space-y-1.5"><Label>الاسم</Label>
                <Input value={form.full_name} onChange={e => setForm(f => ({ ...f, full_name: e.target.value }))} /></div>
              <div className="space-y-1.5"><Label>الهاتف</Label>
                <Input value={form.phone} onChange={e => setForm(f => ({ ...f, phone: e.target.value }))} dir="ltr" /></div>
              <div className="space-y-1.5"><Label>العقار</Label>
                <Select value={form.property_id} onValueChange={v => setForm(f => ({ ...f, property_id: v }))}>
                  <SelectTrigger><SelectValue placeholder="اختر العقار" /></SelectTrigger>
                  <SelectContent>{props.map(p => <SelectItem key={p.id} value={String(p.id)}>{p.name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5"><Label>الغرض من الزيارة</Label>
                <Input value={form.purpose_of_visit} onChange={e => setForm(f => ({ ...f, purpose_of_visit: e.target.value }))} /></div>
            </div>
            <DialogFooter>
              <Button onClick={handleCreate} disabled={!form.full_name.trim() || creating} className="w-full">
                {creating && <Loader2 className="h-4 w-4 ml-1 animate-spin" />} تسجيل
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      <div className="flex items-center gap-2">
        <Select value={statusFilter} onValueChange={setStatusFilter}>
          <SelectTrigger className="w-44"><SelectValue placeholder="الحالة" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">كل الحالات</SelectItem>
            <SelectItem value="pending">قيد الانتظار</SelectItem>
            <SelectItem value="approved">موافق عليه</SelectItem>
            <SelectItem value="rejected">مرفوض</SelectItem>
          </SelectContent>
        </Select>
        <Button variant="outline" onClick={load}>تحديث</Button>
      </div>

      {loading ? (
        <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-10 w-full" />)}</div>
      ) : !items.length ? (
        <Card><div className="p-10 text-center text-muted-foreground">لا يوجد زوار مطابقون</div></Card>
      ) : (
        <Card>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="text-right">الاسم</TableHead>
                <TableHead className="text-right">النوع</TableHead>
                <TableHead className="text-right">الغرض</TableHead>
                <TableHead className="text-right">الحالة</TableHead>
                <TableHead className="text-right">الإجراءات</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map(v => (
                <TableRow key={v.id}>
                  <TableCell className="text-sm font-medium">{v.full_name}<div className="text-xs text-muted-foreground" dir="ltr">{v.phone}</div></TableCell>
                  <TableCell className="text-xs">{v.visitor_type}</TableCell>
                  <TableCell className="text-xs">{v.purpose_of_visit || '—'}</TableCell>
                  <TableCell><Badge className={STATUS_BADGE[v.approval_status || ''] || ''}>{v.approval_status || 'pending'}</Badge></TableCell>
                  <TableCell>
                    <div className="flex gap-1">
                      {v.approval_status === 'pending' && (
                        <>
                          <Button size="sm" variant="ghost" className="h-7 px-2 text-emerald-600" onClick={() => act(v.id, 'approve')}><Check className="h-3.5 w-3.5" /></Button>
                          <Button size="sm" variant="ghost" className="h-7 px-2 text-red-600" onClick={() => act(v.id, 'reject')}><X className="h-3.5 w-3.5" /></Button>
                        </>
                      )}
                      {v.approval_status === 'approved' && !v.checked_in_at && (
                        <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => act(v.id, 'checkin')}><LogIn className="h-3.5 w-3.5 ml-1" /> دخول</Button>
                      )}
                      {v.checked_in_at && !v.checked_out_at && (
                        <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => act(v.id, 'checkout')}><LogOut className="h-3.5 w-3.5 ml-1" /> خروج</Button>
                      )}
                    </div>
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
