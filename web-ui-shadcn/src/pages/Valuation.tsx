/**
 * web-ui-shadcn/src/pages/Valuation.tsx
 * Property valuation — request AI/statistical valuations, view estimated value & range.
 * Wired to /valuation/api/* JSON endpoints.
 */
import { useEffect, useState } from 'react';
import { Calculator, Plus, Loader2, TrendingUp } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Skeleton } from '@/components/ui/skeleton';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter } from '@/components/ui/dialog';
import { api } from '@/lib/api';
import { useToast } from '@/hooks/use-toast';

interface Valuation {
  id: number; property_id: number | null; valuation_purpose: string; status: string;
  estimated_value_qar: number; value_low_qar: number; value_high_qar: number;
  confidence_score: number; method: string | null; created_at: string | null;
}
interface PropOpt { id: number; name: string }

const PURPOSE_LABELS: Record<string, string> = {
  market: 'تقييم سوقي', sale: 'تقييم للبيع', mortgage: 'تقييم رهن', insurance: 'تقييم تأمين',
};
const STATUS_BADGE: Record<string, string> = {
  completed: 'bg-emerald-100 text-emerald-700', pending: 'bg-amber-100 text-amber-700',
  failed: 'bg-red-100 text-red-700', processing: 'bg-blue-100 text-blue-700',
};

function formatQAR(n: number) {
  return new Intl.NumberFormat('ar-QA').format(Math.round(n || 0)) + ' ر.ق';
}

export default function Valuation() {
  const { toast } = useToast();
  const [items, setItems] = useState<Valuation[]>([]);
  const [props, setProps] = useState<PropOpt[]>([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [propertyId, setPropertyId] = useState<string>('');
  const [purpose, setPurpose] = useState('market');
  const [creating, setCreating] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const r = await api.get('/valuation/api/list');
      setItems(r.data.items || []);
      setProps(r.data.properties || []);
    } catch {
      toast({ title: 'تعذّر تحميل التقييمات', variant: 'destructive' as any });
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, []);

  const handleCreate = async () => {
    setCreating(true);
    try {
      await api.post('/valuation/api/new', {
        property_id: propertyId ? Number(propertyId) : null, valuation_purpose: purpose,
      });
      toast({ title: 'تم إجراء التقييم بنجاح' });
      setOpen(false);
      load();
    } catch {
      toast({ title: 'فشل إجراء التقييم', variant: 'destructive' as any });
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="p-6 space-y-4" dir="rtl">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Calculator className="h-5 w-5" />
          <h1 className="text-xl font-bold">تقييم العقارات</h1>
          <Badge variant="secondary">{items.length}</Badge>
        </div>
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button><Plus className="h-4 w-4 ml-1" /> تقييم جديد</Button>
          </DialogTrigger>
          <DialogContent dir="rtl">
            <DialogHeader><DialogTitle>طلب تقييم عقار جديد</DialogTitle></DialogHeader>
            <div className="space-y-3 py-2">
              <div className="space-y-1.5">
                <label className="text-sm font-medium">العقار</label>
                <Select value={propertyId} onValueChange={setPropertyId}>
                  <SelectTrigger><SelectValue placeholder="اختر العقار" /></SelectTrigger>
                  <SelectContent>
                    {props.map(p => <SelectItem key={p.id} value={String(p.id)}>{p.name}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <label className="text-sm font-medium">الغرض من التقييم</label>
                <Select value={purpose} onValueChange={setPurpose}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {Object.entries(PURPOSE_LABELS).map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <DialogFooter>
              <Button onClick={handleCreate} disabled={!propertyId || creating} className="w-full">
                {creating ? <Loader2 className="h-4 w-4 ml-1 animate-spin" /> : null}
                {creating ? 'جاري التقييم بالذكاء الاصطناعي...' : 'بدء التقييم'}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      {loading ? (
        <div className="grid md:grid-cols-2 gap-4">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-32 w-full" />)}
        </div>
      ) : !items.length ? (
        <Card><CardContent className="p-10 text-center text-muted-foreground">لا توجد تقييمات بعد. ابدأ بطلب تقييم جديد.</CardContent></Card>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {items.map(v => (
            <Card key={v.id}>
              <CardContent className="p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium">{PURPOSE_LABELS[v.valuation_purpose] || v.valuation_purpose}</span>
                  <Badge className={STATUS_BADGE[v.status] || ''}>{v.status}</Badge>
                </div>
                {v.status === 'completed' && (
                  <>
                    <div className="flex items-center gap-2">
                      <TrendingUp className="h-5 w-5 text-primary" />
                      <span className="text-xl font-bold">{formatQAR(v.estimated_value_qar)}</span>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      المدى المتوقع: {formatQAR(v.value_low_qar)} – {formatQAR(v.value_high_qar)}
                    </p>
                    <div className="w-full bg-muted rounded-full h-1.5">
                      <div className="bg-primary h-1.5 rounded-full" style={{ width: `${Math.min(100, (v.confidence_score || 0) * 100)}%` }} />
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      ثقة التقييم: {Math.round((v.confidence_score || 0) * 100)}% · الطريقة: {v.method || 'إحصائي'}
                    </p>
                  </>
                )}
                {v.created_at && (
                  <p className="text-[10px] text-muted-foreground">{new Date(v.created_at).toLocaleDateString('ar-QA')}</p>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
