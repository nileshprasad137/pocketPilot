import React, { useCallback, useRef, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Line, Polyline } from 'react-native-svg';
import { sendChat } from '@/lib/api';
import { colors, radius, spacing } from '@/lib/theme';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
}

const STARTERS = [
  'How much did I spend this month?',
  'What are my top spending categories?',
  'Show me unusual transactions',
  'How does this month compare to last?',
];

export default function ChatScreen() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: '0',
      role: 'assistant',
      content: "Hi! I'm your PocketPilot AI. Ask me anything about your finances — spending trends, top merchants, or anything else.",
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const listRef = useRef<FlatList>(null);

  const send = useCallback(async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;
    setInput('');

    const userMsg: Message = { id: Date.now().toString(), role: 'user', content: trimmed };
    setMessages(prev => [...prev, userMsg]);

    setLoading(true);
    try {
      const history = messages
        .filter(m => m.id !== '0')
        .map(m => ({ role: m.role, content: m.content }));
      const { reply } = await sendChat(trimmed, history);
      setMessages(prev => [
        ...prev,
        { id: Date.now().toString() + 'r', role: 'assistant', content: reply },
      ]);
    } catch {
      setMessages(prev => [
        ...prev,
        { id: Date.now().toString() + 'e', role: 'assistant', content: "Sorry, I couldn't process that. Please try again." },
      ]);
    } finally {
      setLoading(false);
      setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 100);
    }
  }, [messages, loading]);

  const renderItem = useCallback(({ item }: { item: Message }) => {
    const isUser = item.role === 'user';
    return (
      <View style={[styles.msg, isUser ? styles.msgUser : styles.msgBot]}>
        <View style={[styles.bubble, isUser ? styles.bubbleUser : styles.bubbleBot]}>
          <Text style={[styles.bubbleText, isUser ? styles.bubbleTextUser : styles.bubbleTextBot]}>
            {item.content}
          </Text>
        </View>
      </View>
    );
  }, []);

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      {/* Cream top bar */}
      <View style={styles.topbar}>
        <Text style={styles.pageTitle}>Ask PocketPilot</Text>
        <Text style={styles.pageSub}>AI-powered financial assistant</Text>
      </View>

      {/* Dark chat panel */}
      <KeyboardAvoidingView
        style={styles.panel}
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        keyboardVerticalOffset={Platform.OS === 'ios' ? 0 : 20}
      >
        <FlatList
          ref={listRef}
          data={messages}
          keyExtractor={m => m.id}
          renderItem={renderItem}
          contentContainerStyle={styles.msgList}
          onContentSizeChange={() => listRef.current?.scrollToEnd({ animated: false })}
          showsVerticalScrollIndicator={false}
          ListFooterComponent={
            loading ? (
              <View style={styles.typingRow}>
                <ActivityIndicator color="#555" size="small" />
                <Text style={styles.typingText}>thinking…</Text>
              </View>
            ) : null
          }
        />

        {/* Starter prompts shown below first message */}
        {messages.length === 1 && (
          <View style={styles.starters}>
            {STARTERS.map(s => (
              <Pressable key={s} style={styles.starterBtn} onPress={() => send(s)}>
                <Text style={styles.starterText}>{s}</Text>
              </Pressable>
            ))}
          </View>
        )}

        {/* Input row */}
        <View style={styles.inputRow}>
          <TextInput
            style={styles.input}
            value={input}
            onChangeText={setInput}
            placeholder="Ask anything about your money…"
            placeholderTextColor="#444"
            multiline
            onSubmitEditing={() => send(input)}
            returnKeyType="send"
          />
          <Pressable
            style={[styles.sendBtn, (!input.trim() || loading) && styles.sendBtnOff]}
            onPress={() => send(input)}
            disabled={!input.trim() || loading}
          >
            <Svg width={13} height={13} viewBox="0 0 16 16" fill="none">
              <Line x1="2" y1="8" x2="14" y2="8" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
              <Polyline points="9,3 14,8 9,13" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </Svg>
          </Pressable>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.paper },

  topbar: {
    paddingHorizontal: spacing.md,
    paddingTop: spacing.sm,
    paddingBottom: spacing.md,
    backgroundColor: colors.paper,
  },
  pageTitle: { fontFamily: 'DMSerifDisplay_400Regular', fontSize: 22, color: colors.ink },
  pageSub: { fontSize: 12, color: colors.ink3, marginTop: 3 },

  // Dark panel — matches Finch chat
  panel: {
    flex: 1,
    backgroundColor: colors.ink_bg,
    borderTopLeftRadius: radius.lg,
    borderTopRightRadius: radius.lg,
    overflow: 'hidden',
  },

  msgList: { padding: 14, paddingBottom: 8 },

  msg: { maxWidth: '88%', marginBottom: 10 },
  msgBot: { alignSelf: 'flex-start' },
  msgUser: { alignSelf: 'flex-end' },

  bubble: { borderRadius: 10, paddingHorizontal: 11, paddingVertical: 8 },
  bubbleBot: {
    backgroundColor: 'rgba(255,255,255,0.08)',
    borderTopLeftRadius: 3,
  },
  bubbleUser: {
    backgroundColor: colors.accent,
    borderTopRightRadius: 3,
  },
  bubbleText: { fontSize: 13, lineHeight: 20 },
  bubbleTextBot: { color: '#d0d0d0' },
  bubbleTextUser: { color: '#fff' },

  typingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 14,
    paddingBottom: 8,
  },
  typingText: { fontSize: 12, color: '#555' },

  starters: { paddingHorizontal: 14, paddingBottom: 8, gap: 7 },
  starterBtn: {
    backgroundColor: 'rgba(255,255,255,0.06)',
    borderRadius: radius.sm,
    padding: 8,
    borderWidth: 1,
    borderColor: 'rgba(255,255,255,0.07)',
  },
  starterText: { color: '#888', fontSize: 12 },

  inputRow: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: 7,
    padding: 9,
    paddingHorizontal: 12,
    borderTopWidth: 1,
    borderTopColor: 'rgba(255,255,255,0.07)',
  },
  input: {
    flex: 1,
    backgroundColor: 'rgba(255,255,255,0.07)',
    borderRadius: 7,
    paddingHorizontal: 10,
    paddingVertical: 7,
    color: '#ccc',
    fontSize: 12,
    maxHeight: 100,
  },
  sendBtn: {
    width: 28,
    height: 28,
    borderRadius: 7,
    backgroundColor: colors.accent,
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  sendBtnOff: { opacity: 0.4 },
});
