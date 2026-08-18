/**
 * web-ui-shadcn/src/pages/ImportExport.tsx
 * Bulk Import/Export — upload & validate, execute, templates, exports.
 * Wired to /import-export/* endpoints (existing validate/execute/template/export + new /api/jobs).
 */
import { useEffect, useRef, useState } from 'react';
import { ArrowDownToLine, ArrowUpFromLine, Upload, Loader2, CheckCircle2, XCircle } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { api } from '@/lib/api';
import { useToast } from '@/hooks/use-toast';

interface Job {
  id: number; entity_type: string; entity_label: string; status: string;
  file_name: string | null; total_rows: number | null; success_count: number | null;
  error_count: number | null; created_at: string | null;
}

const STATUS_BADGE: Record<string, string> = {
  completed: 'bg-emerald-100 text-emerald-700', failed: 'bg-red-100 text-red-700',
  validating: 'bg-amber-100 text-amber-700', pending: 'bg-gray-100 text-gray-600',
};

export default function ImportExport() {
  const { toast } = useToast();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [entityType, setEntityType] = useState('properties');
  const [validating, setValidating] = useState(false);
  const [validationResult, setValidationResult] = useState<any>(null);
  const [executing, setExecuting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = async () => {
    setLoading(true);
    try {
      const r = await api.get('/import-export/api/jobs');
      setJobs(r.data.items || []);
      setLabels(r.data.entity_labels || {});
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, []);

  const handleValidate = async (file: File) => {
    setValidating(true);
    setValidationResult(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('entity_type', entityType);
      const r = await api.post('/import-export/import/validate', fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      setValidationResult(r.data);
      toast({ title: 'تم تحليل الملف بنجاح' });
    } catch {
      toast({ title: 'فشل تحليل الملف', variant: 'destructive' as any });
    } finally {
      setValidating(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const handleExecute = async () => {
    if (!validationResult?.job_id) return;
    setExecuting(true);
    try {
      await api.post(`/import-export/import/execute/${validationResult.job_id}`);
      toast({ title: 'تم تنفيذ الاستيراد بنجاح' });
      setValidationResult(null);
      load();
    } catch {
      toast({ title: 'فشل تنفيذ الاستيراد', variant: 'destructive' as any });
    } finally {
      setExecuting(false);
    }
  };

  return (
    <div className="p-6 space-y-4" dir="rtl">
      <div className="flex items-center gap-2">
        <ArrowUpFromLine className="h-5 w-5" />
        <h1 className="text-xl font-bold">استيراد وتصدير البيانات</h1>
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        <Card>
          <CardHeader><CardTitle className="text-sm">استيراد بيانات</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <Select value={entityType} onValueChange={setEntityType}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                {Object.entries(labels).length ? Object.entries(labels).map(([k, v]) => (
                  <SelectItem key={k} value={k}>{v}</SelectItem>
                )) : (
                  <>
                    <SelectItem value="properties">عقارات</SelectItem>
                    <SelectItem value="tenants">مستأجرين</SelectItem>
                    <SelectItem value="expenses">مصروفات</SelectItem>
                  </>
                )}
              </SelectContent>
            </Select>
            <div className="flex gap-2">
              <a href={`/import-export/template/${entityType}`}>
                <Button variant="outline" size="sm"><ArrowDownToLine className="h-3.5 w-3.5 ml-1" /> تنزيل القالب</Button>
              </a>
              <input ref={fileRef} type="file" accept=".xlsx,.xls,.csv" className="hidden"
                onChange={e => e.target.files?.[0] && handleValidate(e.target.files[0])} />
              <Button size="sm" onClick={() => fileRef.current?.click()} disabled={validating}>
                {validating ? <Loader2 className="h-3.5 w-3.5 ml-1 animate-spin" /> : <Upload className="h-3.5 w-3.5 ml-1" />} رفع ملف
              </Button>
            </div>

            {validationResult && (
              <div className="border rounded-lg p-3 space-y-2 bg-muted/30">
                <div className="flex items-center gap-2 text-sm">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  صفوف صالحة: {validationResult.valid_count ?? validationResult.valid_rows ?? '—'}
                </div>
                {(validationResult.error_count ?? validationResult.errors?.length ?? 0) > 0 && (
                  <div className="flex items-center gap-2 text-sm text-red-600">
                    <XCircle className="h-4 w-4" /> صفوف بها أخطاء: {validationResult.error_count ?? validationResult.errors?.length}
                  </div>
                )}
                <Button size="sm" onClick={handleExecute} disabled={executing} className="w-full">
                  {executing && <Loader2 className="h-3.5 w-3.5 ml-1 animate-spin" />} تنفيذ الاستيراد
                </Button>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-sm">تصدير بيانات</CardTitle></CardHeader>
          <CardContent className="flex flex-col gap-2">
            <a href="/import-export/export/properties"><Button variant="outline" className="w-full justify-start"><ArrowDownToLine className="h-4 w-4 ml-2" /> تصدير العقارات</Button></a>
            <a href="/import-export/export/tenants"><Button variant="outline" className="w-full justify-start"><ArrowDownToLine className="h-4 w-4 ml-2" /> تصدير المستأجرين</Button></a>
            <a href="/import-export/export/payments"><Button variant="outline" className="w-full justify-start"><ArrowDownToLine className="h-4 w-4 ml-2" /> تصدير الدفعات</Button></a>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle className="text-sm">سجل عمليات الاستيراد</CardTitle></CardHeader>
        <CardContent>
          {loading ? (
            <div className="space-y-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-10 w-full" />)}</div>
          ) : !jobs.length ? (
            <p className="text-sm text-muted-foreground text-center py-6">لا توجد عمليات استيراد سابقة</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="text-right">الملف</TableHead>
                  <TableHead className="text-right">النوع</TableHead>
                  <TableHead className="text-right">الحالة</TableHead>
                  <TableHead className="text-right">النتائج</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {jobs.map(j => (
                  <TableRow key={j.id}>
                    <TableCell className="text-sm">{j.file_name || `#${j.id}`}</TableCell>
                    <TableCell className="text-xs">{j.entity_label}</TableCell>
                    <TableCell><Badge className={STATUS_BADGE[j.status] || ''}>{j.status}</Badge></TableCell>
                    <TableCell className="text-xs">
                      {j.success_count != null ? `${j.success_count} ناجح / ${j.error_count ?? 0} فشل` : '—'}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
