import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { getSummary, getTrends, getTransactions, getInsights, MonthlySummary, Transaction, Insight } from '@/lib/api';
import { colors, radius, spacing, categoryStyle } from '@/lib/theme';

function fmtINR(n: number) {
  const abs = Math.abs(n);
  if (abs >= 100000) return `₹${(abs / 100000).toFixed(1)}L`;
  if (abs >= 1000) return `₹${(abs / 1000).toFixed(1)}k`;
  return `₹${abs.toFixed(0)}`;
}

function fmtFull(n: number) {
  return `₹${Math.abs(n).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
}

// ── Metric card ───────────────────────────────────────────────────────────────
function MetricCard({
  label,
  value,
  delta,
  deltaGood,
  accent,
}: {
  label: string;
  value: string;
  delta?: string;
  deltaGood?: boolean;
  accent?: boolean;
}) {
  return (
    <View style={[styles.metric, accent && styles.metricAccent]}>
      <Text style={[styles.metricLabel, accent && styles.metricLabelAccent]}>{label}</Text>
      <Text style={[styles.metricValue, accent && styles.metricValueAccent]}>{value}</Text>
      {delta ? (
        <Text
          style={[
            styles.metricDelta,
            accent && styles.metricDeltaAccent,
            !accent && deltaGood ? styles.deltaGood : undefined,
            !accent && deltaGood === false ? styles.deltaWarn : undefined,
          ]}
        >
          {delta}
        </Text>
      ) : null}
    </View>
  );
}

// ── Weekly bar chart ──────────────────────────────────────────────────────────
function BarChart({ trends }: { trends: Array<{ month: string; total: number }> }) {
  const max = Math.max(...trends.map(t => t.total), 1);
  return (
    <View style={styles.barChart}>
      {trends.map((t, i) => {
        const pct = (t.total / max) * 100;
        const isMax = t.total === max;
        return (
          <View key={t.month} style={styles.barCol}>
            <Text style={styles.barVal}>{fmtINR(t.total)}</Text>
            <View style={[styles.bar, { height: `${Math.max(pct, 8)}%` as unknown as number, backgroundColor: isMax ? colors.accent : colors.paper3 }]} />
            <Text style={styles.barLbl}>{t.month.slice(5)}</Text>
          </View>
        );
      })}
    </View>
  );
}

// ── Transaction row ───────────────────────────────────────────────────────────
function TxnRow({ txn }: { txn: Transaction }) {
  const isDebit = txn.type === 'debit';
  const cat = categoryStyle(isDebit ? txn.category : 'income');
  const catLabel = txn.category
    ? txn.category.charAt(0).toUpperCase() + txn.category.slice(1)
    : '';

  return (
    <View style={styles.txnRow}>
      <View style={[styles.txnIco, { backgroundColor: cat.bg }]}>
        <Text style={{ fontSize: 16 }}>{cat.emoji}</Text>
      </View>
      <View style={styles.txnBody}>
        <View style={styles.txnNameRow}>
          <Text style={styles.txnName} numberOfLines={1}>{txn.merchant || '—'}</Text>
          {catLabel ? (
            <View style={[styles.txnPill, { backgroundColor: cat.bg }]}>
              <Text style={[styles.txnPillText, { color: cat.color }]}>{catLabel}</Text>
            </View>
          ) : null}
        </View>
        <Text style={styles.txnMeta}>{txn.date}</Text>
      </View>
      <Text style={[styles.txnAmt, { color: isDebit ? colors.accent : colors.teal }]}>
        {isDebit ? '−' : '+'}{fmtFull(txn.amount)}
      </Text>
    </View>
  );
}

// ── Insight card ──────────────────────────────────────────────────────────────
function InsightCard({ insight }: { insight: Insight }) {
  const isWarn = insight.type === 'anomaly';
  return (
    <View style={[styles.insightCard, isWarn ? styles.insightWarn : styles.insightGood]}>
      <Text style={[styles.insightLabel, { color: isWarn ? colors.gold : colors.teal }]}>
        {insight.title}
      </Text>
      <Text style={styles.insightBody} numberOfLines={3}>{insight.body}</Text>
    </View>
  );
}

// ── Screen ────────────────────────────────────────────────────────────────────
export default function DashboardScreen() {
  const [summary, setSummary] = useState<MonthlySummary | null>(null);
  const [trends, setTrends] = useState<Array<{ month: string; total: number }>>([]);
  const [recent, setRecent] = useState<Transaction[]>([]);
  const [insights, setInsights] = useState<Insight[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const [s, t, txns, ins] = await Promise.all([
        getSummary(),
        getTrends(4),
        getTransactions({ limit: 5 }),
        getInsights(),
      ]);
      setSummary(s);
      setTrends(t.trends);
      setRecent(txns.transactions);
      setInsights(ins.insights.slice(0, 2));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Failed to load');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  const onRefresh = useCallback(() => { setRefreshing(true); load(); }, [load]);

  const now = new Date();
  const greeting = now.getHours() < 12 ? 'Good morning' : now.getHours() < 17 ? 'Good afternoon' : 'Good evening';
  const daysLeft = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate() - now.getDate();
  const monthLabel = now.toLocaleString('default', { month: 'long', year: 'numeric' });

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.accent} />}
        showsVerticalScrollIndicator={false}
      >
        {/* Header */}
        <View style={styles.topbar}>
          <Text style={styles.pageTitle}>{greeting}</Text>
          <Text style={styles.pageSub}>{monthLabel} · {daysLeft} days remaining</Text>
        </View>

        {loading && (
          <View style={styles.loadingCard}>
            <ActivityIndicator color={colors.accent} />
            <Text style={styles.loadingText}>Loading your data…</Text>
          </View>
        )}

        {error && !loading && (
          <View style={styles.errorBanner}>
            <Text style={styles.errorText}>{error}</Text>
            <Text style={styles.errorHint}>Make sure the backend is running on {process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000'}</Text>
          </View>
        )}

        {/* Metric cards 2×2 */}
        {summary && (
          <View style={styles.metricsGrid}>
            <MetricCard
              label="Total spent"
              value={fmtFull(summary.total_spent)}
              delta={`${summary.transaction_count} transactions`}
              accent
            />
            <MetricCard
              label="Income"
              value={fmtFull(summary.total_credited)}
              deltaGood
            />
            <MetricCard
              label="Net saved"
              value={fmtFull(Math.abs(summary.net))}
              delta={summary.net >= 0 ? 'You\'re ahead' : 'Overspent'}
              deltaGood={summary.net >= 0}
            />
            <MetricCard
              label="Top category"
              value={summary.top_category ?? '—'}
            />
          </View>
        )}

        {/* Spending trend bars */}
        {trends.length > 0 && (
          <View style={styles.card}>
            <View style={styles.cardHdr}>
              <Text style={styles.cardTitle}>Monthly spending</Text>
            </View>
            <BarChart trends={trends} />
          </View>
        )}

        {/* Recent transactions */}
        {recent.length > 0 && (
          <View style={styles.card}>
            <View style={styles.cardHdr}>
              <Text style={styles.cardTitle}>Recent transactions</Text>
            </View>
            {recent.map((t, i) => (
              <React.Fragment key={t.id}>
                {i > 0 && <View style={styles.sep} />}
                <TxnRow txn={t} />
              </React.Fragment>
            ))}
          </View>
        )}

        {/* Agent insights */}
        {insights.length > 0 && (
          <View style={styles.card}>
            <View style={styles.cardHdr}>
              <Text style={styles.cardTitle}>Agent insights</Text>
            </View>
            {insights.map(ins => <InsightCard key={ins.id} insight={ins} />)}
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.paper },
  loadingCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: '#fff',
    borderRadius: radius.md,
    padding: spacing.md,
    marginBottom: spacing.md,
    borderWidth: 1,
    borderColor: colors.paper3,
  },
  loadingText: { fontSize: 13, color: colors.ink3 },

  content: { paddingBottom: 32 },

  topbar: { paddingHorizontal: spacing.md, paddingTop: spacing.md, paddingBottom: spacing.md },
  pageTitle: { fontFamily: 'DMSerifDisplay_400Regular', fontSize: 24, color: colors.ink, lineHeight: 30 },
  pageSub: { fontSize: 12, color: colors.ink3, marginTop: 3 },

  errorBanner: {
    marginHorizontal: spacing.md,
    backgroundColor: '#fef0eb',
    borderRadius: radius.md,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.accent2,
    marginBottom: spacing.sm,
  },
  errorText: { fontSize: 13, color: colors.accent, fontWeight: '600', marginBottom: 4 },
  errorHint: { fontSize: 12, color: colors.ink3 },

  // Metric grid
  metricsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    paddingHorizontal: spacing.md,
    gap: 10,
    marginBottom: 14,
  },
  metric: {
    width: '47.5%',
    backgroundColor: colors.paper,
    borderWidth: 1,
    borderColor: colors.paper3,
    borderRadius: radius.lg,
    padding: 14,
  },
  metricAccent: {
    backgroundColor: colors.accent,
    borderColor: colors.accent,
  },
  metricLabel: { fontSize: 11, color: colors.ink3, fontWeight: '500', marginBottom: 8 },
  metricLabelAccent: { color: 'rgba(255,255,255,0.65)' },
  metricValue: { fontFamily: 'DMSerifDisplay_400Regular', fontSize: 20, color: colors.ink, lineHeight: 24 },
  metricValueAccent: { color: '#fff' },
  metricDelta: { fontSize: 11, color: colors.ink3, marginTop: 6 },
  metricDeltaAccent: { color: 'rgba(255,255,255,0.7)' },
  deltaGood: { color: colors.teal },
  deltaWarn: { color: colors.accent },

  // Card
  card: {
    marginHorizontal: spacing.md,
    marginBottom: 14,
    backgroundColor: colors.paper,
    borderWidth: 1,
    borderColor: colors.paper3,
    borderRadius: radius.lg,
    padding: 16,
  },
  cardHdr: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 },
  cardTitle: { fontSize: 13, fontWeight: '600', color: colors.ink },

  // Bar chart
  barChart: { flexDirection: 'row', alignItems: 'flex-end', height: 88, gap: 8 },
  barCol: { flex: 1, alignItems: 'center', gap: 5, height: '100%', justifyContent: 'flex-end' },
  bar: { width: '100%', borderRadius: 4, minHeight: 4 },
  barLbl: { fontFamily: 'DMMono_400Regular', fontSize: 9, color: colors.ink3 },
  barVal: { fontFamily: 'DMMono_400Regular', fontSize: 9, color: colors.ink3 },

  // Transaction row
  txnRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9 },
  txnIco: { width: 32, height: 32, borderRadius: 9, alignItems: 'center', justifyContent: 'center', flexShrink: 0 },
  txnBody: { flex: 1, minWidth: 0 },
  txnNameRow: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  txnName: { fontSize: 12, fontWeight: '500', color: colors.ink, flexShrink: 1 },
  txnPill: { borderRadius: 4, paddingHorizontal: 5, paddingVertical: 1 },
  txnPillText: { fontSize: 9, fontWeight: '500' },
  txnMeta: { fontSize: 10, color: colors.ink3, marginTop: 1 },
  txnAmt: { fontFamily: 'DMMono_500Medium', fontSize: 12, fontWeight: '500', flexShrink: 0 },

  sep: { height: 1, backgroundColor: colors.paper2 },

  // Insight cards
  insightCard: { borderRadius: 9, padding: 12, marginBottom: 8 },
  insightWarn: { backgroundColor: colors.gold2, borderWidth: 1, borderColor: '#e8d5a0' },
  insightGood: { backgroundColor: colors.teal2, borderWidth: 1, borderColor: '#b8d8d3' },
  insightLabel: { fontSize: 10, fontWeight: '600', letterSpacing: 0.5, textTransform: 'uppercase', marginBottom: 4 },
  insightBody: { fontSize: 12, color: colors.ink2, lineHeight: 18 },
});
