import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  RefreshControl,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { getTransactions, Transaction } from '@/lib/api';
import { colors, radius, spacing, categoryStyle } from '@/lib/theme';

const CATEGORIES = ['all', 'food', 'transport', 'shopping', 'utilities', 'entertainment', 'health', 'transfer', 'other'];
const TYPES = ['all', 'debit', 'credit'];

function fmtFull(n: number) {
  return `₹${n.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
}

// Render pills in a plain wrapping View — no ScrollView, no height-collapse bugs
function PillGroup({
  items,
  active,
  onSelect,
}: {
  items: string[];
  active: string;
  onSelect: (v: string) => void;
}) {
  return (
    <View style={styles.pillGroup}>
      {items.map(item => (
        <Pressable
          key={item}
          style={[styles.pill, active === item && styles.pillActive]}
          onPress={() => onSelect(item)}
        >
          <Text style={[styles.pillText, active === item && styles.pillTextActive]}>
            {item.charAt(0).toUpperCase() + item.slice(1)}
          </Text>
        </Pressable>
      ))}
    </View>
  );
}

function TxnRow({ txn }: { txn: Transaction }) {
  const isDebit = txn.type === 'debit';
  const catKey = txn.category?.toLowerCase() || (isDebit ? 'other' : 'income');
  const cat = categoryStyle(catKey);
  const catLabel = txn.category
    ? txn.category.charAt(0).toUpperCase() + txn.category.slice(1)
    : '';

  return (
    <View style={styles.row}>
      <View style={[styles.ico, { backgroundColor: cat.bg }]}>
        <Text style={styles.icoText}>{cat.emoji}</Text>
      </View>

      {/* Body: merchant + pill on one line, date below */}
      <View style={styles.rowBody}>
        <View style={styles.nameRow}>
          {/* merchant takes remaining space, shrinks if needed */}
          <Text style={styles.merchant} numberOfLines={1} ellipsizeMode="tail">
            {txn.merchant || txn.description || '—'}
          </Text>
          {catLabel ? (
            <View style={[styles.catPill, { backgroundColor: cat.bg }]}>
              <Text style={[styles.catPillText, { color: cat.color }]}>{catLabel}</Text>
            </View>
          ) : null}
          {txn.is_flagged && (
            <View style={styles.flagPill}>
              <Text style={styles.flagText}>flagged</Text>
            </View>
          )}
        </View>
        <Text style={styles.meta}>{txn.date}</Text>
      </View>

      <Text style={[styles.amount, { color: isDebit ? colors.accent : colors.teal }]}>
        {isDebit ? '−' : '+'}{fmtFull(txn.amount)}
      </Text>
    </View>
  );
}

export default function TransactionsScreen() {
  const [txns, setTxns] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [type, setType] = useState('all');
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const { transactions } = await getTransactions({
        category: category !== 'all' ? category : undefined,
        type: type !== 'all' ? type : undefined,
        limit: 200,
      });
      setTxns(transactions);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Failed to load');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [category, type]);

  useEffect(() => { load(); }, [load]);
  const onRefresh = useCallback(() => { setRefreshing(true); load(); }, [load]);

  const filtered = search
    ? txns.filter(t =>
        t.merchant?.toLowerCase().includes(search.toLowerCase()) ||
        t.description?.toLowerCase().includes(search.toLowerCase()) ||
        t.category?.toLowerCase().includes(search.toLowerCase())
      )
    : txns;

  const net = filtered.reduce((s, t) => s + (t.type === 'debit' ? -t.amount : t.amount), 0);

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      {/* Header */}
      <View style={styles.topbar}>
        <View>
          <Text style={styles.pageTitle}>Transactions</Text>
          <Text style={styles.pageSub}>{filtered.length} records</Text>
        </View>
        <Text style={[styles.netAmt, { color: net >= 0 ? colors.teal : colors.accent }]}>
          {net >= 0 ? '+' : '−'}{fmtFull(Math.abs(net))}
        </Text>
      </View>

      {/* Search */}
      <TextInput
        style={styles.search}
        value={search}
        onChangeText={setSearch}
        placeholder="Search merchant, category…"
        placeholderTextColor={colors.ink3}
        clearButtonMode="while-editing"
      />

      {/* Filters: plain wrapping Views, no ScrollView */}
      <PillGroup items={TYPES} active={type} onSelect={setType} />
      <PillGroup items={CATEGORIES} active={category} onSelect={setCategory} />

      {/* List */}
      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator color={colors.accent} size="large" />
        </View>
      ) : (
        <FlatList
          data={filtered}
          keyExtractor={t => t.id}
          renderItem={({ item }) => <TxnRow txn={item} />}
          ItemSeparatorComponent={() => <View style={styles.sep} />}
          contentContainerStyle={styles.list}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.accent} />}
          showsVerticalScrollIndicator={false}
          ListEmptyComponent={
            <View style={styles.emptyBox}>
              <Text style={styles.emptyText}>
                {error ?? (search ? 'No matches' : 'No transactions found')}
              </Text>
            </View>
          }
        />
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.paper },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },

  topbar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    paddingHorizontal: spacing.md,
    paddingTop: spacing.md,
    paddingBottom: spacing.sm,
  },
  pageTitle: { fontFamily: 'DMSerifDisplay_400Regular', fontSize: 22, color: colors.ink },
  pageSub: { fontSize: 12, color: colors.ink3, marginTop: 3 },
  netAmt: { fontFamily: 'DMMono_500Medium', fontSize: 15, marginTop: 4 },

  search: {
    marginHorizontal: spacing.md,
    marginBottom: 10,
    backgroundColor: colors.paper,
    borderRadius: radius.sm,
    paddingHorizontal: 12,
    paddingVertical: 9,
    color: colors.ink,
    fontSize: 13,
    borderWidth: 1,
    borderColor: colors.paper3,
  },

  // Plain row of pills — flexWrap so they reflow; no ScrollView height issues
  pillGroup: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    paddingHorizontal: spacing.md,
    marginBottom: 8,
    gap: 6,
  },
  pill: {
    height: 30,
    paddingHorizontal: 12,
    borderRadius: 7,
    backgroundColor: colors.paper2,
    borderWidth: 1,
    borderColor: colors.paper3,
    justifyContent: 'center',
    alignItems: 'center',
  },
  pillActive: { backgroundColor: colors.accent, borderColor: colors.accent },
  pillText: { fontSize: 12, fontWeight: '500', color: colors.ink2 },
  pillTextActive: { color: '#fff', fontWeight: '600' },

  list: { paddingHorizontal: spacing.md, paddingBottom: 32 },

  // Transaction row
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, gap: 10 },
  ico: { width: 34, height: 34, borderRadius: 9, alignItems: 'center', justifyContent: 'center', flexShrink: 0 },
  icoText: { fontSize: 15 },

  rowBody: { flex: 1, minWidth: 0 },

  // merchant + pill in one line: merchant flex:1 shrinks, pill is fixed
  nameRow: { flexDirection: 'row', alignItems: 'center', overflow: 'hidden' },
  merchant: { flex: 1, fontSize: 12, fontWeight: '500', color: colors.ink },
  catPill: { borderRadius: 4, paddingHorizontal: 5, paddingVertical: 2, marginLeft: 5, flexShrink: 0 },
  catPillText: { fontSize: 10, fontWeight: '500' },
  flagPill: { backgroundColor: '#fef0eb', borderRadius: 4, paddingHorizontal: 5, paddingVertical: 2, marginLeft: 4, flexShrink: 0 },
  flagText: { fontSize: 10, color: colors.accent, fontWeight: '500' },

  meta: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  amount: { fontFamily: 'DMMono_500Medium', fontSize: 13, flexShrink: 0, marginLeft: 4 },

  sep: { height: 1, backgroundColor: colors.paper2 },
  emptyBox: { paddingVertical: 60, alignItems: 'center' },
  emptyText: { color: colors.ink3, fontSize: 13 },
});
