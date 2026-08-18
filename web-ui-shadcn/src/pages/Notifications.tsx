/**
 * web-ui-shadcn/src/pages/Notifications.tsx
 * Real-time notification inbox — connects via WebSocket, falls back to SSE,
 * then polling. Uses the existing /enterprise/notifications/* backend endpoints.
 */
import { useEffect, useRef, useState } from 'react';
import { Bell, BellOff, Check, CheckCheck, ExternalLink } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { useNotifications, useMarkRead } from '@/hooks/useQueries';
import { useQueryClient } from '@tanstack/react-query';
import type { Notification } from '@/lib/api';

const ICONS: Record<string, string> = {
  bell: '', warning: '', payment: '', maintenance: '',
  contract: '', tenant: '', property: '', success: '',
  error: '', info: 'ℹ',
};

const PRIORITY_CLASS: Record<string, string> = {
  urgent:   'border-r-4 border-red-500',
  high:     'border-r-4 border-orange-400',
  normal:   '',
  low:      'opacity-80',
};

function NotificationItem({ n, onRead }: { n: Notification; onRead: (id: number) => void }) {
  return (
    <div
      className={`flex gap-3 p-4 rounded-lg border transition-colors
        ${n.is_read ? 'bg-muted/40' : 'bg-background hover:bg-muted/20'}
        ${PRIORITY_CLASS[n.priority] ?? ''}
      `}
    >
      <div className="text-2xl mt-0.5 select-none">{ICONS[n.icon] ?? ''}</div>
      <div className="flex-1 min-w-0">
        <div className="flex items-start justify-between gap-2">
          <p className={`text-sm font-medium leading-snug ${n.is_read ? 'text-muted-foreground' : ''}`}>
            {n.title_ar || n.title}
          </p>
          {!n.is_read && (
            <button
              onClick={() => onRead(n.id)}
              className="shrink-0 text-muted-foreground hover:text-foreground transition-colors"
              title="تحديد كمقروء"
            >
              <Check className="h-4 w-4" />
            </button>
          )}
        </div>
        <p className="text-xs text-muted-foreground mt-0.5 line-clamp-2">
          {n.body_ar || n.body}
        </p>
        <div className="flex items-center gap-2 mt-1.5">
          <span className="text-xs text-muted-foreground">
            {new Date(n.created_at).toLocaleString('ar-QA')}
          </span>
          {n.action_url && (
            <a
              href={n.action_url}
              className="text-xs text-blue-600 hover:underline flex items-center gap-0.5"
            >
              <ExternalLink className="h-3 w-3" /> عرض
            </a>
          )}
        </div>
      </div>
    </div>
  );
}

export default function Notifications() {
  const [page] = useState(1);
  const { data, isLoading } = useNotifications(page);
  const markRead = useMarkRead();
  const qc = useQueryClient();

  const wsRef = useRef<WebSocket | null>(null);
  const [wsStatus, setWsStatus] = useState<'connecting' | 'open' | 'closed' | 'sse'>('connecting');

  //  WebSocket / SSE connection 
  useEffect(() => {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    const wsUrl = `${proto}://${location.host}/enterprise/notifications/ws`;

    let ws: WebSocket;
    let sseSource: EventSource | null = null;
    let pingInterval: ReturnType<typeof setInterval>;

    const connectWs = () => {
      ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        setWsStatus('open');
        pingInterval = setInterval(() => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ type: 'ping' })), 25_000);
      };

      ws.onmessage = (e) => {
        try {
          const payload = JSON.parse(e.data);
          if (payload.type === 'pong') return;
          // Prepend new notification into cache
          qc.setQueryData(['notifications', page], (old: any) => {
            if (!old) return old;
            return {
              ...old,
              items: [payload, ...old.items],
              unread_count: (old.unread_count ?? 0) + 1,
            };
          });
        } catch { /* ignore */ }
      };

      ws.onclose = () => {
        setWsStatus('closed');
        clearInterval(pingInterval);
        // Fall back to SSE
        connectSse();
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    const connectSse = () => {
      sseSource = new EventSource('/enterprise/notifications/sse');
      setWsStatus('sse');
      sseSource.onmessage = (e) => {
        try {
          const payload = JSON.parse(e.data);
          qc.setQueryData(['notifications', page], (old: any) => {
            if (!old) return old;
            return { ...old, items: [payload, ...old.items], unread_count: (old.unread_count ?? 0) + 1 };
          });
        } catch { /* ignore */ }
      };
      sseSource.onerror = () => {
        sseSource?.close();
        // Fall back to polling (React Query refetchInterval handles it)
      };
    };

    connectWs();

    return () => {
      clearInterval(pingInterval);
      wsRef.current?.close();
      sseSource?.close();
    };
  }, []);

  const handleMarkRead = (id: number) => markRead.mutate(id);

  const handleMarkAll = async () => {
    const unread = data?.items.filter(n => !n.is_read) ?? [];
    await Promise.all(unread.map(n => markRead.mutateAsync(n.id)));
  };

  return (
    <div className="p-6 space-y-4 max-w-2xl mx-auto" dir="rtl">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Bell className="h-5 w-5" />
          <h1 className="text-xl font-bold">الإشعارات</h1>
          {data?.unread_count ? (
            <Badge variant="destructive" className="rounded-full px-2">
              {data.unread_count}
            </Badge>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          <span className={`text-xs px-2 py-0.5 rounded-full
            ${wsStatus === 'open'  ? 'bg-emerald-100 text-emerald-700' :
              wsStatus === 'sse'   ? 'bg-blue-100 text-blue-700' :
              wsStatus === 'connecting' ? 'bg-amber-100 text-amber-700' :
              'bg-gray-100 text-gray-600'}`}>
            {wsStatus === 'open'  ? ' مباشر'    :
             wsStatus === 'sse'   ? ' SSE'       :
             wsStatus === 'connecting' ? ' جاري الاتصال' : ' غير متصل'}
          </span>
          {(data?.unread_count ?? 0) > 0 && (
            <Button variant="outline" size="sm" onClick={handleMarkAll}>
              <CheckCheck className="h-4 w-4 ml-1" /> تحديد الكل كمقروء
            </Button>
          )}
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <Card key={i}><CardContent className="p-4"><Skeleton className="h-16 w-full" /></CardContent></Card>
          ))}
        </div>
      ) : !data?.items.length ? (
        <Card>
          <CardContent className="py-12 flex flex-col items-center gap-3 text-muted-foreground">
            <BellOff className="h-10 w-10 opacity-30" />
            <p>لا توجد إشعارات</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-2">
          {data.items.map(n => (
            <NotificationItem key={n.id} n={n} onRead={handleMarkRead} />
          ))}
        </div>
      )}
    </div>
  );
}
