import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { getInsights, markInsightRead, Insight } from '@/lib/api';
import { colors, radius, spacing } from '@/lib/theme';

function timeSince(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

// Static agent schedule (backend runs these; we show their status)
const AGENTS = [
  { name: 'Anomaly detective', status: 'Monitoring new transactions', dot: 'live', time: 'live' },
  { name: 'Weekly digest', status: 'Next run: Sunday 9am IST', dot: 'sched', time: '2d ago' },
  { name: 'Monthly review', status: 'Next run: 1st of month', dot: 'sched', time: '5d ago' },
];

function AgentRow({ agent }: { agent: typeof AGENTS[0] }) {
  const dotColor =
    agent.dot === 'live' ? '#2ecc71' :
    agent.dot === 'sched' ? colors.gold :
    colors.paper3;

  const dotShadow = agent.dot === 'live'
    ? { shadowColor: '#2ecc71', shadowOpacity: 0.4, shadowRadius: 4, elevation: 2 }
    : {};

  return (
    <View style={styles.agentRow}>
      <View style={[styles.agDot, { backgroundColor: dotColor }, dotShadow]} />
      <View style={styles.agBody}>
        <Text style={styles.agName}>{agent.name}</Text>
        <Text style={styles.agStatus}>{agent.status}</Text>
      </View>
      <Text style={styles.agTime}>{agent.time}</Text>
    </View>
  );
}

function InsightCard({ insight, onRead }: { insight: Insight; onRead: (id: string) => void }) {
  const isWarn = insight.type === 'anomaly';
  const date = new Date(insight.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });

  return (
    <Pressable
      style={[styles.insightCard, isWarn ? styles.insightWarn : styles.insightGood, !insight.is_read && styles.insightUnread]}
      onPress={() => !insight.is_read && onRead(insight.id)}
    >
      <View style={styles.insightHdr}>
        <Text style={[styles.insightLabel, { color: isWarn ? colors.gold : colors.teal }]}>
          {insight.type === 'anomaly' ? 'Anomaly' :
           insight.type === 'weekly_digest' ? 'Weekly Digest' :
           insight.type === 'monthly_review' ? 'Monthly Review' : insight.type}
        </Text>
        <Text style={styles.insightDate}>{date}</Text>
      </View>
      <Text style={styles.insightTitle}>{insight.title}</Text>
      <Text style={styles.insightBody}>{insight.body}</Text>
      {!insight.is_read && (
        <Text style={styles.tapHint}>Tap to mark as read</Text>
      )}
    </Pressable>
  );
}

export default function AgentsScreen() {
  const [insights, setInsights] = useState<Insight[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState<'all' | 'unread'>('all');
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const { insights: data } = await getInsights(filter === 'unread');
      setInsights(data);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Failed to load');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [filter]);

  useEffect(() => { load(); }, [load]);
  const onRefresh = useCallback(() => { setRefreshing(true); load(); }, [load]);

  const handleRead = useCallback(async (id: string) => {
    try {
      await markInsightRead(id);
      setInsights(prev => prev.map(i => i.id === id ? { ...i, is_read: true } : i));
    } catch { /* silent */ }
  }, []);

  const unread = insights.filter(i => !i.is_read).length;

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView
        showsVerticalScrollIndicator={false}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.accent} />}
      >
        {/* Header */}
        <View style={styles.topbar}>
          <View>
            <Text style={styles.pageTitle}>Agents</Text>
            <Text style={styles.pageSub}>AI agents monitoring your finances</Text>
          </View>
          {unread > 0 && (
            <View style={styles.badge}>
              <Text style={styles.badgeText}>{unread} unread</Text>
            </View>
          )}
        </View>

        {/* Active agents card */}
        <View style={[styles.card, styles.cardRow]}>
          <View style={styles.cardHdr}>
            <Text style={styles.cardTitle}>Active agents</Text>
          </View>
          {AGENTS.map(agent => (
            <React.Fragment key={agent.name}>
              <View style={styles.rowSep} />
              <AgentRow agent={agent} />
            </React.Fragment>
          ))}
        </View>

        {/* Insights filter + list */}
        <View style={styles.insightsSection}>
          <View style={styles.insightsHdr}>
            <Text style={styles.cardTitle}>Agent insights</Text>
            <View style={styles.filterRow}>
              {(['all', 'unread'] as const).map(f => (
                <Pressable
                  key={f}
                  style={[styles.filterBtn, filter === f && styles.filterBtnActive]}
                  onPress={() => setFilter(f)}
                >
                  <Text style={[styles.filterText, filter === f && styles.filterTextActive]}>
                    {f === 'all' ? 'All' : 'Unread'}
                  </Text>
                </Pressable>
              ))}
            </View>
          </View>

          {loading ? (
            <View style={styles.loaderBox}>
              <ActivityIndicator color={colors.accent} />
            </View>
          ) : error ? (
            <View style={styles.errorCard}>
              <Text style={styles.errorText}>{error}</Text>
            </View>
          ) : insights.length === 0 ? (
            <View style={styles.emptyBox}>
              <Text style={styles.emptyTitle}>No insights yet</Text>
              <Text style={styles.emptyBody}>
                Agents run automatically — daily for anomalies, Sunday for weekly digest, 1st of month for reviews.
              </Text>
            </View>
          ) : (
            insights.map(ins => (
              <InsightCard key={ins.id} insight={ins} onRead={handleRead} />
            ))
          )}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.paper },

  topbar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    paddingHorizontal: spacing.md,
    paddingTop: spacing.md,
    paddingBottom: spacing.md,
  },
  pageTitle: { fontFamily: 'DMSerifDisplay_400Regular', fontSize: 22, color: colors.ink },
  pageSub: { fontSize: 12, color: colors.ink3, marginTop: 3 },
  badge: {
    backgroundColor: colors.accent,
    borderRadius: 12,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  badgeText: { color: '#fff', fontSize: 11, fontWeight: '600' },

  card: {
    marginHorizontal: spacing.md,
    marginBottom: 14,
    backgroundColor: colors.paper,
    borderWidth: 1,
    borderColor: colors.paper3,
    borderRadius: radius.lg,
    padding: 16,
  },
  cardRow: {},
  cardHdr: { marginBottom: 4 },
  cardTitle: { fontSize: 13, fontWeight: '600', color: colors.ink },

  rowSep: { height: 1, backgroundColor: colors.paper2, marginVertical: 2 },

  agentRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 8 },
  agDot: { width: 7, height: 7, borderRadius: 4, flexShrink: 0 },
  agBody: { flex: 1 },
  agName: { fontSize: 12, fontWeight: '500', color: colors.ink },
  agStatus: { fontSize: 10, color: colors.ink3, marginTop: 1 },
  agTime: { fontFamily: 'DMMono_400Regular', fontSize: 10, color: colors.ink3, flexShrink: 0 },

  insightsSection: { paddingHorizontal: spacing.md, paddingBottom: 32 },
  insightsHdr: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: spacing.sm,
  },
  filterRow: { flexDirection: 'row', gap: 4 },
  filterBtn: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: colors.paper3,
    backgroundColor: colors.paper2,
  },
  filterBtnActive: { backgroundColor: colors.accent, borderColor: colors.accent },
  filterText: { fontSize: 11, fontWeight: '500', color: colors.ink3 },
  filterTextActive: { color: '#fff' },

  insightCard: { borderRadius: 9, padding: 12, marginBottom: 8 },
  insightWarn: { backgroundColor: colors.gold2, borderWidth: 1, borderColor: '#e8d5a0' },
  insightGood: { backgroundColor: colors.teal2, borderWidth: 1, borderColor: '#b8d8d3' },
  insightUnread: { borderLeftWidth: 3, borderLeftColor: colors.accent },
  insightHdr: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 4 },
  insightLabel: { fontSize: 10, fontWeight: '600', letterSpacing: 0.5, textTransform: 'uppercase' },
  insightDate: { fontSize: 10, color: colors.ink3 },
  insightTitle: { fontSize: 13, fontWeight: '600', color: colors.ink, marginBottom: 4 },
  insightBody: { fontSize: 12, color: colors.ink2, lineHeight: 18 },
  tapHint: { fontSize: 10, color: colors.accent, marginTop: 6 },

  loaderBox: { paddingVertical: spacing.xl, alignItems: 'center' },
  errorCard: {
    backgroundColor: '#fef0eb',
    borderRadius: radius.md,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.accent2,
  },
  errorText: { color: colors.accent, fontSize: 13 },
  emptyBox: { paddingVertical: spacing.xl, alignItems: 'center' },
  emptyTitle: { fontSize: 15, fontWeight: '600', color: colors.ink, marginBottom: 6 },
  emptyBody: { fontSize: 13, color: colors.ink3, textAlign: 'center', lineHeight: 18 },
});
