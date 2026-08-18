/**
 * web-ui-shadcn/src/pages/WhatsApp.tsx
 * WhatsApp Business integration — message history, manual send.
 * Wired to /whatsapp/api/* JSON endpoints.
 */
import { useEffect, useState } from 'react';
import { MessageCircle, Send, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { api } from '@/lib/api';
import { useToast } from '@/hooks/use-toast';

interface Msg {
  id: number; recipient_phone: string; recipient_name: string | null;
  message_type: string; message_body: string | null; status: string; created_at: string | null;
}

const STATUS_BADGE: Record<string, string> = {
  SENT: 'bg-blue-100 text-blue-700', DELIVERED: 'bg-emerald-100 text-emerald-700',
  READ: 'bg-emerald-100 text-emerald-700', FAILED: 'bg-red-100 text-red-700', PENDING: 'bg-amber-100 text-amber-700',
};

export default function WhatsApp() {
  const { toast } = useToast();
  const [items, setItems] = useState<Msg[]>([]);
  const [types, setTypes] = useState<string[]>([]);
  const [typeLabels, setTypeLabels] = useState<Record<string, string>>({});
  const [configured, setConfigured] = useState(true);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [form, setForm] = useState({ recipient_phone: '', recipient_name: '', message_type: 'custom', message_body: '' });

  const load = async () => {
    setLoading(true);
    try {
      const r = await api.get('/whatsapp/api/list');
      setItems(r.data.items || []);
      setTypes(r.data.message_types || []);
      setTypeLabels(r.data.message_type_labels || {});
      setConfigured(r.data.is_configured ?? true);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, []);

  const handleSend = async () => {
    if (!form.recipient_phone.trim() || !form.message_body.trim()) return;
    setSending(true);
    try {
      await api.post('/whatsapp/api/send', form);
      toast({ title: 'تم إرسال الرسالة' });
      setForm({ recipient_phone: '', recipient_name: '', message_type: 'custom', message_body: '' });
      load();
    } catch {
      toast({ title: 'فشل إرسال الرسالة', variant: 'destructive' as any });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="p-6 space-y-4" dir="rtl">
      <div className="flex items-center gap-2">
        <MessageCircle className="h-5 w-5" />
        <h1 className="text-xl font-bold">واتساب للأعمال</h1>
        {!configured && <Badge variant="outline" className="text-amber-600">يحتاج إعداد API</Badge>}
      </div>

      <div className="grid md:grid-cols-3 gap-4">
        <Card className="md:col-span-1">
          <CardHeader><CardTitle className="text-sm">إرسال رسالة يدوي</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <Input placeholder="رقم الهاتف" value={form.recipient_phone}
              onChange={e => setForm(f => ({ ...f, recipient_phone: e.target.value }))} dir="ltr" />
            <Input placeholder="اسم المستلم (اختياري)" value={form.recipient_name}
              onChange={e => setForm(f => ({ ...f, recipient_name: e.target.value }))} />
            <Select value={form.message_type} onValueChange={v => setForm(f => ({ ...f, message_type: v }))}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                {types.map(t => <SelectItem key={t} value={t}>{typeLabels[t] || t}</SelectItem>)}
                {!types.length && <SelectItem value="custom">رسالة مخصصة</SelectItem>}
              </SelectContent>
            </Select>
            <textarea placeholder="نص الرسالة" rows={4} value={form.message_body}
              onChange={e => setForm(f => ({ ...f, message_body: e.target.value }))}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary resize-none" />
            <Button onClick={handleSend} disabled={sending || !form.recipient_phone || !form.message_body} className="w-full">
              {sending ? <Loader2 className="h-4 w-4 ml-1 animate-spin" /> : <Send className="h-4 w-4 ml-1" />} إرسال
            </Button>
          </CardContent>
        </Card>

        <Card className="md:col-span-2">
          <CardHeader><CardTitle className="text-sm">سجل الرسائل</CardTitle></CardHeader>
          <CardContent>
            {loading ? (
              <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-10 w-full" />)}</div>
            ) : !items.length ? (
              <p className="text-sm text-muted-foreground text-center py-8">لا توجد رسائل بعد</p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="text-right">المستلم</TableHead>
                    <TableHead className="text-right">النوع</TableHead>
                    <TableHead className="text-right">الحالة</TableHead>
                    <TableHead className="text-right">التاريخ</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map(m => (
                    <TableRow key={m.id}>
                      <TableCell className="text-sm">{m.recipient_name || m.recipient_phone}<div className="text-xs text-muted-foreground" dir="ltr">{m.recipient_phone}</div></TableCell>
                      <TableCell className="text-xs">{typeLabels[m.message_type] || m.message_type}</TableCell>
                      <TableCell><Badge className={STATUS_BADGE[m.status] || ''}>{m.status}</Badge></TableCell>
                      <TableCell className="text-xs text-muted-foreground">{m.created_at ? new Date(m.created_at).toLocaleString('ar-QA') : '—'}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
