/**
 * web-ui-shadcn/src/pages/AIAssistant.tsx
 * AI Copilot chat — sessions sidebar + chat window.
 * Wired to /ai-platform/api/* JSON endpoints (backend: infrastructure/ai_platform).
 */
import { useEffect, useRef, useState } from 'react';
import { Bot, Send, Plus, Loader2, User } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { api } from '@/lib/api';
import { useQuery, useQueryClient } from '@tanstack/react-query';

interface Session { id: number; session_type: string; title: string; created_at: string | null }
interface Msg { role: 'user' | 'assistant' | string; content: string; created_at: string | null }

const SESSION_TYPES = [
  { value: 'general', label: 'استشارة عامة' },
  { value: 'financial', label: 'تحليل مالي' },
  { value: 'maintenance', label: 'الصيانة' },
  { value: 'legal', label: 'استفسار قانوني' },
];

async function fetchSessions(): Promise<Session[]> {
  const r = await api.get('/ai-platform/api/sessions');
  return r.data;
}
async function fetchMessages(sessionId: number): Promise<Msg[]> {
  const r = await api.get(`/ai-platform/api/sessions/${sessionId}/messages`);
  return r.data;
}
async function createSession(session_type: string): Promise<Session> {
  const r = await api.post('/ai-platform/api/sessions/new', { session_type });
  return r.data;
}
async function sendChat(sessionId: number, message: string) {
  const r = await api.post(`/ai-platform/copilot/${sessionId}/chat`, { message });
  return r.data as { content?: string; error?: string };
}

export default function AIAssistant() {
  const qc = useQueryClient();
  const { data: sessions, isLoading: loadingSessions } = useQuery({
    queryKey: ['ai-sessions'], queryFn: fetchSessions,
  });
  const [activeId, setActiveId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [creating, setCreating] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (sessions && sessions.length && activeId === null) setActiveId(sessions[0].id);
  }, [sessions, activeId]);

  useEffect(() => {
    if (activeId == null) { setMessages([]); return; }
    fetchMessages(activeId).then(setMessages).catch(() => setMessages([]));
  }, [activeId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const handleNewSession = async (type: string) => {
    setCreating(true);
    try {
      const s = await createSession(type);
      await qc.invalidateQueries({ queryKey: ['ai-sessions'] });
      setActiveId(s.id);
    } finally {
      setCreating(false);
    }
  };

  const handleSend = async () => {
    if (!input.trim() || activeId == null || sending) return;
    const text = input.trim();
    setInput('');
    setMessages(prev => [...prev, { role: 'user', content: text, created_at: null }]);
    setSending(true);
    try {
      const res = await sendChat(activeId, text);
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: res.content ?? res.error ?? 'حدث خطأ في معالجة الطلب.',
        created_at: null,
      }]);
    } catch {
      setMessages(prev => [...prev, { role: 'assistant', content: 'تعذّر الاتصال بخدمة الذكاء الاصطناعي.', created_at: null }]);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="flex h-[calc(100vh-4rem)]" dir="rtl">
      {/* Sessions sidebar */}
      <div className="w-64 border-l flex flex-col shrink-0">
        <div className="p-3 border-b">
          <div className="flex items-center gap-2 mb-2">
            <Bot className="h-4 w-4 text-primary" />
            <span className="text-sm font-semibold">المساعد الذكي</span>
          </div>
          <div className="grid grid-cols-2 gap-1">
            {SESSION_TYPES.map(t => (
              <button
                key={t.value}
                disabled={creating}
                onClick={() => handleNewSession(t.value)}
                className="text-[11px] px-2 py-1.5 rounded-md border hover:bg-muted transition-colors flex items-center justify-center gap-1 disabled:opacity-50"
              >
                <Plus className="h-3 w-3" /> {t.label}
              </button>
            ))}
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {loadingSessions ? (
            Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-10 w-full" />)
          ) : !sessions?.length ? (
            <p className="text-xs text-muted-foreground text-center py-6">لا توجد محادثات سابقة</p>
          ) : (
            sessions.map(s => (
              <button
                key={s.id}
                onClick={() => setActiveId(s.id)}
                className={`w-full text-right px-3 py-2 rounded-lg text-sm transition-colors
                  ${activeId === s.id ? 'bg-primary text-primary-foreground' : 'hover:bg-muted text-muted-foreground'}`}
              >
                <div className="truncate font-medium">{s.title || s.session_type}</div>
                {s.created_at && (
                  <div className="text-[10px] opacity-70">{new Date(s.created_at).toLocaleDateString('ar-QA')}</div>
                )}
              </button>
            ))
          )}
        </div>
      </div>

      {/* Chat window */}
      <div className="flex-1 flex flex-col min-w-0">
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {activeId == null ? (
            <div className="h-full flex flex-col items-center justify-center text-muted-foreground gap-3">
              <Bot className="h-10 w-10 opacity-40" />
              <p className="text-sm">ابدأ محادثة جديدة مع المساعد الذكي</p>
            </div>
          ) : !messages.length ? (
            <div className="h-full flex flex-col items-center justify-center text-muted-foreground gap-2">
              <Bot className="h-8 w-8 opacity-40" />
              <p className="text-sm">اسأل عن أي شيء يخص عقاراتك، عقودك، أو تحليلاتك المالية</p>
            </div>
          ) : (
            messages.map((m, i) => (
              <div key={i} className={`flex gap-3 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                {m.role !== 'user' && (
                  <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center shrink-0">
                    <Bot className="h-4 w-4 text-primary" />
                  </div>
                )}
                <Card className={`max-w-[70%] p-3 text-sm whitespace-pre-wrap ${m.role === 'user' ? 'bg-primary text-primary-foreground' : ''}`}>
                  {m.content}
                </Card>
                {m.role === 'user' && (
                  <div className="w-8 h-8 rounded-full bg-muted flex items-center justify-center shrink-0">
                    <User className="h-4 w-4" />
                  </div>
                )}
              </div>
            ))
          )}
          {sending && (
            <div className="flex gap-3 justify-start">
              <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center shrink-0">
                <Bot className="h-4 w-4 text-primary" />
              </div>
              <Card className="p-3 text-sm flex items-center gap-2 text-muted-foreground">
                <Loader2 className="h-3.5 w-3.5 animate-spin" /> يكتب...
              </Card>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <div className="border-t p-4 flex gap-2">
          <input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend(); } }}
            disabled={activeId == null}
            placeholder={activeId == null ? 'ابدأ محادثة جديدة أولاً' : 'اكتب رسالتك...'}
            className="flex-1 rounded-lg border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50"
          />
          <Button onClick={handleSend} disabled={activeId == null || sending || !input.trim()}>
            <Send className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  );
}
