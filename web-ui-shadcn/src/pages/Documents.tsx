/**
 * web-ui-shadcn/src/pages/Documents.tsx
 * Document vault — grid browser, category filter, search, drag/drop upload.
 * Wired to /documents/api/list (GET, JSON) and /documents/upload (POST, multipart).
 */
import { useEffect, useRef, useState } from 'react';
import { FileText, Upload, Search, Download, Trash2, File as FileIcon } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Skeleton } from '@/components/ui/skeleton';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { api } from '@/lib/api';
import { useToast } from '@/hooks/use-toast';

interface Doc {
  id: number; file_name: string; category: string; category_label: string;
  entity_type?: string; entity_id?: number; file_size: number; mime_type: string; created_at: string | null;
}

function formatSize(bytes: number) {
  if (!bytes) return '—';
  const units = ['B', 'KB', 'MB', 'GB'];
  let i = 0, v = bytes;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(1)} ${units[i]}`;
}

export default function Documents() {
  const { toast } = useToast();
  const [docs, setDocs] = useState<Doc[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [categoryLabels, setCategoryLabels] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState<string>('all');
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (search) params.search = search;
      if (category !== 'all') params.category = category;
      const r = await api.get('/documents/api/list', { params });
      setDocs(r.data.items || []);
      setCategories(r.data.categories || []);
      setCategoryLabels(r.data.category_labels || {});
    } catch {
      toast({ title: 'تعذّر تحميل المستندات', variant: 'destructive' as any });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, [category]);

  const handleUpload = async (files: FileList | null) => {
    if (!files || !files.length) return;
    setUploading(true);
    try {
      for (const file of Array.from(files)) {
        const fd = new FormData();
        fd.append('file', file);
        fd.append('category', category !== 'all' ? category : 'general');
        await api.post('/documents/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      }
      toast({ title: 'تم رفع المستندات بنجاح' });
      load();
    } catch {
      toast({ title: 'فشل رفع المستند', variant: 'destructive' as any });
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.post(`/documents/${id}/delete`);
      setDocs(prev => prev.filter(d => d.id !== id));
      toast({ title: 'تم حذف المستند' });
    } catch {
      toast({ title: 'فشل حذف المستند', variant: 'destructive' as any });
    }
  };

  return (
    <div className="p-6 space-y-4" dir="rtl">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <FileText className="h-5 w-5" />
          <h1 className="text-xl font-bold">المستندات</h1>
          <Badge variant="secondary">{docs.length}</Badge>
        </div>
        <div className="flex items-center gap-2">
          <input ref={fileRef} type="file" multiple className="hidden" onChange={e => handleUpload(e.target.files)} />
          <Button onClick={() => fileRef.current?.click()} disabled={uploading}>
            <Upload className="h-4 w-4 ml-1" /> {uploading ? 'جاري الرفع...' : 'رفع مستند'}
          </Button>
        </div>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute right-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            value={search} onChange={e => setSearch(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && load()}
            placeholder="بحث عن مستند..." className="pr-9"
          />
        </div>
        <Select value={category} onValueChange={setCategory}>
          <SelectTrigger className="w-48"><SelectValue placeholder="التصنيف" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">كل التصنيفات</SelectItem>
            {categories.map(c => (
              <SelectItem key={c} value={c}>{categoryLabels[c] || c}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button variant="outline" onClick={load}>تحديث</Button>
      </div>

      {loading ? (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-32 w-full" />)}
        </div>
      ) : !docs.length ? (
        <Card><CardContent className="p-10 text-center text-muted-foreground">لا توجد مستندات مطابقة</CardContent></Card>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {docs.map(d => (
            <Card key={d.id} className="group relative">
              <CardContent className="p-4 flex flex-col items-center gap-2 text-center">
                <FileIcon className="h-9 w-9 text-primary/70" />
                <p className="text-xs font-medium truncate w-full" title={d.file_name}>{d.file_name}</p>
                <Badge variant="outline" className="text-[10px]">{d.category_label}</Badge>
                <span className="text-[10px] text-muted-foreground">{formatSize(d.file_size)}</span>
                <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                  <a href={`/documents/${d.id}/download`} target="_blank" rel="noreferrer">
                    <Button size="sm" variant="ghost" className="h-7 w-7 p-0"><Download className="h-3.5 w-3.5" /></Button>
                  </a>
                  <Button size="sm" variant="ghost" className="h-7 w-7 p-0 text-destructive" onClick={() => handleDelete(d.id)}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
