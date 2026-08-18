/**
 * web-ui-shadcn/src/pages/IoT.tsx
 * Smart Property / IoT — device fleet health, remote unlock, alerts.
 * Wired to /smart-property/api/* JSON endpoints.
 */
import { useEffect, useState } from 'react';
import { Cpu, Unlock, Battery, Signal, Plus, AlertTriangle, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter } from '@/components/ui/dialog';
import { api } from '@/lib/api';
import { useToast } from '@/hooks/use-toast';

interface Device {
  id: number; device_name: string; device_type: string; device_type_label: string;
  status: string | null; battery_level: number | null; signal_strength: number | null;
  health_score: number | null; installation_location: string | null;
}
interface Alert { id: number; title: string; severity: string | null }
interface PropOpt { id: number; name: string }

const STATUS_BADGE: Record<string, string> = {
  online: 'bg-emerald-100 text-emerald-700', offline: 'bg-gray-100 text-gray-600',
  warning: 'bg-amber-100 text-amber-700', error: 'bg-red-100 text-red-700',
};

export default function IoT() {
  const { toast } = useToast();
  const [devices, setDevices] = useState<Device[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [, setHealth] = useState<Record<string, any>>({});
  const [deviceTypes, setDeviceTypes] = useState<Record<string, string>>({});
  const [props, setProps] = useState<PropOpt[]>([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [unlockingId, setUnlockingId] = useState<number | null>(null);
  const [form, setForm] = useState({ device_name: '', device_type: 'smart_lock', property_id: '', installation_location: '' });

  const load = async () => {
    setLoading(true);
    try {
      const r = await api.get('/smart-property/api/dashboard');
      setDevices(r.data.devices || []);
      setAlerts(r.data.alerts || []);
      setHealth(r.data.health || {});
      setDeviceTypes(r.data.device_types || {});
      setProps(r.data.properties || []);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, []);

  const handleUnlock = async (deviceId: number) => {
    setUnlockingId(deviceId);
    try {
      const r = await api.post(`/smart-property/devices/${deviceId}/remote-unlock`);
      toast({ title: r.data.message || 'تم فتح القفل عن بُعد' });
    } catch {
      toast({ title: 'فشل فتح القفل', variant: 'destructive' as any });
    } finally {
      setUnlockingId(null);
    }
  };

  const handleCreate = async () => {
    if (!form.device_name.trim()) return;
    setCreating(true);
    try {
      await api.post('/smart-property/api/devices/new', { ...form, property_id: form.property_id ? Number(form.property_id) : null });
      toast({ title: 'تمت إضافة الجهاز' });
      setOpen(false);
      setForm({ device_name: '', device_type: 'smart_lock', property_id: '', installation_location: '' });
      load();
    } catch {
      toast({ title: 'فشل إضافة الجهاز', variant: 'destructive' as any });
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="p-6 space-y-4" dir="rtl">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <Cpu className="h-5 w-5" />
          <h1 className="text-xl font-bold">إنترنت الأشياء (IoT)</h1>
          <Badge variant="secondary">{devices.length} جهاز</Badge>
        </div>
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild><Button><Plus className="h-4 w-4 ml-1" /> إضافة جهاز</Button></DialogTrigger>
          <DialogContent dir="rtl">
            <DialogHeader><DialogTitle>إضافة جهاز ذكي جديد</DialogTitle></DialogHeader>
            <div className="space-y-3 py-2">
              <div className="space-y-1.5"><Label>اسم الجهاز</Label>
                <Input value={form.device_name} onChange={e => setForm(f => ({ ...f, device_name: e.target.value }))} /></div>
              <div className="space-y-1.5"><Label>نوع الجهاز</Label>
                <Select value={form.device_type} onValueChange={v => setForm(f => ({ ...f, device_type: v }))}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {Object.entries(deviceTypes).length ? Object.entries(deviceTypes).map(([k, v]) => (
                      <SelectItem key={k} value={k}>{v}</SelectItem>
                    )) : <SelectItem value="smart_lock">قفل ذكي</SelectItem>}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5"><Label>العقار</Label>
                <Select value={form.property_id} onValueChange={v => setForm(f => ({ ...f, property_id: v }))}>
                  <SelectTrigger><SelectValue placeholder="اختر العقار" /></SelectTrigger>
                  <SelectContent>{props.map(p => <SelectItem key={p.id} value={String(p.id)}>{p.name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5"><Label>موقع التثبيت</Label>
                <Input value={form.installation_location} onChange={e => setForm(f => ({ ...f, installation_location: e.target.value }))} /></div>
            </div>
            <DialogFooter>
              <Button onClick={handleCreate} disabled={!form.device_name.trim() || creating} className="w-full">
                {creating && <Loader2 className="h-4 w-4 ml-1 animate-spin" />} إضافة
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      {alerts.length > 0 && (
        <Card className="border-amber-300 bg-amber-50/50">
          <CardContent className="p-3 space-y-1.5">
            {alerts.slice(0, 3).map(a => (
              <div key={a.id} className="flex items-center gap-2 text-sm text-amber-800">
                <AlertTriangle className="h-3.5 w-3.5" /> {a.title}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {loading ? (
        <div className="grid md:grid-cols-3 gap-4">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-36 w-full" />)}</div>
      ) : !devices.length ? (
        <Card><CardContent className="p-10 text-center text-muted-foreground">لا توجد أجهزة مسجّلة بعد</CardContent></Card>
      ) : (
        <div className="grid md:grid-cols-3 gap-4">
          {devices.map(d => (
            <Card key={d.id}>
              <CardContent className="p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold">{d.device_name}</span>
                  <Badge className={STATUS_BADGE[d.status || ''] || ''}>{d.status || 'unknown'}</Badge>
                </div>
                <p className="text-xs text-muted-foreground">{d.device_type_label} · {d.installation_location || '—'}</p>
                <div className="flex items-center gap-3 text-xs text-muted-foreground">
                  {d.battery_level != null && <span className="flex items-center gap-1"><Battery className="h-3.5 w-3.5" /> {d.battery_level}%</span>}
                  {d.signal_strength != null && <span className="flex items-center gap-1"><Signal className="h-3.5 w-3.5" /> {d.signal_strength}%</span>}
                </div>
                {d.device_type === 'smart_lock' && (
                  <Button
                    size="sm" variant="outline" className="w-full mt-1"
                    disabled={unlockingId === d.id}
                    onClick={() => handleUnlock(d.id)}
                  >
                    {unlockingId === d.id ? <Loader2 className="h-3.5 w-3.5 ml-1 animate-spin" /> : <Unlock className="h-3.5 w-3.5 ml-1" />}
                    فتح عن بُعد
                  </Button>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
