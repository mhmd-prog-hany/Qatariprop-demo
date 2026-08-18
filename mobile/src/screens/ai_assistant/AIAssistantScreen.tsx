/**
 * المساعد الذكي — AI Assistant Screen
 */
import React, { useState, useRef, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  TextInput, KeyboardAvoidingView, Platform, ActivityIndicator,
} from 'react-native';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import api from '../../services/api';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
}

const SUGGESTIONS = [
  'كم عقار شاغر الآن؟',
  'ما إجمالي الإيرادات هذا الشهر؟',
  'من المستأجرون المتأخرون في الدفع؟',
  'عقود تنتهي خلال 30 يوم',
  'ملخص طلبات الصيانة المفتوحة',
];

export default function AIAssistantScreen() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: '0', role: 'assistant', timestamp: new Date().toISOString(),
      content: 'مرحباً! أنا مساعدك الذكي لإدارة العقارات. يمكنني مساعدتك في الاستفسار عن العقارات والمستأجرين والمدفوعات والتقارير.',
    },
  ]);
  const [input, setInput]       = useState('');
  const [loading, setLoading]   = useState(false);
  const listRef                 = useRef<FlatList>(null);

  const send = useCallback(async (text?: string) => {
    const msg = (text ?? input).trim();
    if (!msg || loading) return;
    setInput('');

    const userMsg: Message = {
      id: Date.now().toString(), role: 'user',
      content: msg, timestamp: new Date().toISOString(),
    };
    setMessages(prev => [...prev, userMsg]);
    setLoading(true);

    setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 100);

    try {
      const history = messages.slice(-10).map(m => ({
        role: m.role, content: m.content,
      }));
      const res = await api.post('/ai/chat', {
        message: msg, history,
      });
      const reply: Message = {
        id: (Date.now() + 1).toString(), role: 'assistant',
        content: res.data?.response ?? res.data?.content ?? 'تم استلام طلبك.',
        timestamp: new Date().toISOString(),
      };
      setMessages(prev => [...prev, reply]);
    } catch {
      setMessages(prev => [...prev, {
        id: (Date.now() + 1).toString(), role: 'assistant',
        content: 'عذراً، حدث خطأ. يرجى المحاولة مرة أخرى.',
        timestamp: new Date().toISOString(),
      }]);
    } finally {
      setLoading(false);
      setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 100);
    }
  }, [input, messages, loading]);

  const fmt = (iso: string) =>
    new Date(iso).toLocaleTimeString('ar-QA', { hour: '2-digit', minute: '2-digit' });

  return (
    <KeyboardAvoidingView
      style={styles.root}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
      keyboardVerticalOffset={90}
    >
      {/* Header */}
      <View style={styles.header}>
        <View style={styles.aiAvatar}><Text style={styles.aiAvatarText}></Text></View>
        <View>
          <Text style={styles.headerTitle}>المساعد الذكي</Text>
          <Text style={styles.headerSub}>مدعوم بالذكاء الاصطناعي</Text>
        </View>
        <View style={styles.onlineDot} />
      </View>

      {/* Messages */}
      <FlatList
        ref={listRef}
        data={messages}
        keyExtractor={m => m.id}
        contentContainerStyle={styles.msgList}
        onContentSizeChange={() => listRef.current?.scrollToEnd({ animated: false })}
        renderItem={({ item: m }) => (
          <View style={[styles.msgRow, m.role === 'user' && styles.msgRowUser]}>
            {m.role === 'assistant' && (
              <View style={styles.botIcon}><Text></Text></View>
            )}
            <View style={[styles.bubble,
              m.role === 'user' ? styles.bubbleUser : styles.bubbleBot]}>
              <Text style={[styles.bubbleText,
                m.role === 'user' ? styles.bubbleTextUser : styles.bubbleTextBot]}>
                {m.content}
              </Text>
              <Text style={styles.bubbleTime}>{fmt(m.timestamp)}</Text>
            </View>
          </View>
        )}
        ListFooterComponent={loading ? (
          <View style={styles.typingRow}>
            <View style={styles.botIcon}><Text></Text></View>
            <View style={[styles.bubble, styles.bubbleBot, styles.typingBubble]}>
              <ActivityIndicator size="small" color={Colors.primary} />
              <Text style={styles.typingText}>يكتب...</Text>
            </View>
          </View>
        ) : null}
      />

      {/* Suggestions */}
      {messages.length <= 1 && (
        <View style={styles.suggestions}>
          <Text style={styles.suggestTitle}>اقتراحات:</Text>
          <View style={styles.suggestRow}>
            {SUGGESTIONS.map(s => (
              <TouchableOpacity key={s} style={styles.suggestChip} onPress={() => send(s)}>
                <Text style={styles.suggestText}>{s}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>
      )}

      {/* Input */}
      <View style={styles.inputBar}>
        <TouchableOpacity style={styles.sendBtn} onPress={() => send()} disabled={!input.trim() || loading}>
          <Text style={styles.sendIcon}></Text>
        </TouchableOpacity>
        <TextInput
          style={styles.input}
          value={input}
          onChangeText={setInput}
          placeholder="اسألني عن أي شيء..."
          placeholderTextColor={Colors.textMuted}
          textAlign="right"
          multiline
          maxLength={500}
          onSubmitEditing={() => send()}
          blurOnSubmit={false}
        />
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  root:           { flex: 1, backgroundColor: Colors.bg },
  header:         {
    flexDirection: 'row', alignItems: 'center', gap: Spacing.sm,
    backgroundColor: Colors.white, padding: Spacing.md,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
    ...Shadow.sm,
  },
  aiAvatar:       {
    width: 44, height: 44, borderRadius: 22,
    backgroundColor: Colors.primary + '20', alignItems: 'center', justifyContent: 'center',
  },
  aiAvatarText:   { fontSize: 22 },
  headerTitle:    { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  headerSub:      { fontSize: FontSize.xs, color: Colors.textMuted },
  onlineDot:      {
    marginLeft: 'auto', width: 10, height: 10,
    borderRadius: 5, backgroundColor: Colors.success,
  },
  msgList:        { padding: Spacing.md, gap: Spacing.sm, paddingBottom: Spacing.lg },
  msgRow:         { flexDirection: 'row', alignItems: 'flex-end', gap: Spacing.xs },
  msgRowUser:     { flexDirection: 'row-reverse' },
  botIcon:        {
    width: 32, height: 32, borderRadius: 16,
    backgroundColor: Colors.primary + '15', alignItems: 'center', justifyContent: 'center',
  },
  bubble:         { maxWidth: '75%', borderRadius: Radius.md, padding: Spacing.sm, gap: 4 },
  bubbleBot:      { backgroundColor: Colors.white, borderTopLeftRadius: 4, ...Shadow.sm },
  bubbleUser:     { backgroundColor: Colors.primary, borderTopRightRadius: 4 },
  bubbleText:     { fontSize: FontSize.sm, lineHeight: 22 },
  bubbleTextBot:  { color: Colors.textPrimary },
  bubbleTextUser: { color: Colors.white },
  bubbleTime:     { fontSize: 10, color: Colors.textMuted, alignSelf: 'flex-end' },
  typingRow:      { flexDirection: 'row', alignItems: 'flex-end', gap: Spacing.xs, marginTop: Spacing.xs },
  typingBubble:   { flexDirection: 'row', alignItems: 'center', gap: Spacing.xs },
  typingText:     { fontSize: FontSize.sm, color: Colors.textMuted },
  suggestions:    { paddingHorizontal: Spacing.md, paddingBottom: Spacing.sm },
  suggestTitle:   { fontSize: FontSize.xs, color: Colors.textMuted, marginBottom: 6 },
  suggestRow:     { flexDirection: 'row', flexWrap: 'wrap', gap: Spacing.xs },
  suggestChip:    {
    paddingHorizontal: Spacing.sm, paddingVertical: 6,
    backgroundColor: Colors.primary + '12', borderRadius: Radius.full,
    borderWidth: 1, borderColor: Colors.primary + '30',
  },
  suggestText:    { fontSize: FontSize.xs, color: Colors.primary },
  inputBar:       {
    flexDirection: 'row', alignItems: 'flex-end',
    paddingHorizontal: Spacing.md, paddingVertical: Spacing.sm,
    backgroundColor: Colors.white, borderTopWidth: 1, borderTopColor: Colors.border,
    gap: Spacing.sm,
  },
  input:          {
    flex: 1, maxHeight: 100, fontSize: FontSize.md,
    color: Colors.textPrimary, paddingVertical: 8,
    paddingHorizontal: Spacing.sm, backgroundColor: Colors.bg,
    borderRadius: Radius.md, borderWidth: 1, borderColor: Colors.border,
  },
  sendBtn:        {
    width: 44, height: 44, borderRadius: 22,
    backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center',
  },
  sendIcon:       { color: Colors.white, fontSize: 18 },
});
