import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import * as DocumentPicker from 'expo-document-picker';
import { getGmailAuthUrl, getGmailStatus, syncGmail, uploadStatement, GmailAccount, USER_ID } from '@/lib/api';
import { colors, radius, spacing } from '@/lib/theme';

function timeSince(iso: string | null): string {
  if (!iso) return 'Never synced';
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'Just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

function AccountCard({ account, onSync, syncing }: { account: GmailAccount; onSync: () => void; syncing: boolean }) {
  return (
    <View style={styles.accountCard}>
      <View style={[styles.avatar, { backgroundColor: colors.accent + '22' }]}>
        <Text style={[styles.avatarText, { color: colors.accent }]}>
          {account.email.charAt(0).toUpperCase()}
        </Text>
      </View>
      <View style={styles.accountInfo}>
        <Text style={styles.accountEmail} numberOfLines={1}>{account.email}</Text>
        <Text style={styles.accountSync}>{timeSince(account.last_sync)}</Text>
      </View>
      <Pressable
        style={[styles.syncBtn, syncing && styles.syncBtnDisabled]}
        onPress={onSync}
        disabled={syncing}
      >
        {syncing
          ? <ActivityIndicator color={colors.accent} size="small" />
          : <Text style={styles.syncBtnText}>Sync</Text>
        }
      </Pressable>
    </View>
  );
}

export default function SettingsScreen() {
  const [accounts, setAccounts] = useState<GmailAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [syncResult, setSyncResult] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState<string | null>(null);
  const [bankName, setBankName] = useState('');

  const load = useCallback(async () => {
    try {
      setError(null);
      const status = await getGmailStatus();
      setAccounts(status.accounts ?? []);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Failed to load');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  const onRefresh = useCallback(() => { setRefreshing(true); load(); }, [load]);

  const handleAddAccount = useCallback(async () => {
    const url = await getGmailAuthUrl();
    const supported = await Linking.canOpenURL(url);
    if (supported) {
      await Linking.openURL(url);
    } else {
      Alert.alert('Open this URL in your browser:', url);
    }
  }, []);

  const handleSync = useCallback(async (force = false) => {
    setSyncing(true);
    setSyncResult(null);
    try {
      const result = await syncGmail(force);
      const n = (result as { synced?: number }).synced ?? 0;
      setSyncResult(`Synced ${n} new transaction${n !== 1 ? 's' : ''}`);
      await load();
    } catch (e: unknown) {
      setSyncResult(e instanceof Error ? e.message : 'Sync failed');
    } finally {
      setSyncing(false);
    }
  }, [load]);

  const handleUploadStatement = useCallback(async () => {
    const result = await DocumentPicker.getDocumentAsync({
      type: 'application/pdf',
      copyToCacheDirectory: true,
    });
    if (result.canceled || !result.assets?.[0]) return;
    const { uri } = result.assets[0];

    setUploading(true);
    setUploadResult(null);
    try {
      const res = await uploadStatement(uri, bankName.trim());
      setUploadResult(
        `Imported ${res.imported} transaction${res.imported !== 1 ? 's' : ''}` +
        (res.duplicates > 0 ? ` · ${res.duplicates} duplicate${res.duplicates !== 1 ? 's' : ''} skipped` : '')
      );
    } catch (e: unknown) {
      setUploadResult(e instanceof Error ? e.message : 'Upload failed');
    } finally {
      setUploading(false);
    }
  }, [bankName]);

  const handleForceSyncPrompt = useCallback(() => {
    Alert.alert(
      'Force Sync',
      'Re-process the last 30 days of emails?',
      [
        { text: 'Cancel', style: 'cancel' },
        { text: 'Force Sync', style: 'destructive', onPress: () => handleSync(true) },
      ]
    );
  }, [handleSync]);

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView
        showsVerticalScrollIndicator={false}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.accent} />}
        contentContainerStyle={styles.content}
      >
        <Text style={styles.pageTitle}>Settings</Text>

        {/* Gmail section */}
        <View style={styles.section}>
          <View style={styles.sectionHdr}>
            <Text style={styles.sectionLabel}>Gmail accounts</Text>
            <Pressable style={styles.addBtn} onPress={handleAddAccount}>
              <Text style={styles.addBtnText}>+ Add account</Text>
            </Pressable>
          </View>
          <Text style={styles.sectionSub}>
            PocketPilot reads bank alert emails to import transactions automatically.
          </Text>

          {loading ? (
            <View style={styles.loaderBox}>
              <ActivityIndicator color={colors.accent} />
            </View>
          ) : error ? (
            <View style={styles.errorCard}>
              <Text style={styles.errorText}>{error}</Text>
            </View>
          ) : accounts.length === 0 ? (
            <View style={styles.emptyCard}>
              <Text style={styles.emptyEmoji}>✉</Text>
              <Text style={styles.emptyTitle}>No Gmail accounts connected</Text>
              <Text style={styles.emptySub}>
                Connect a Gmail account to import bank email alerts automatically.
              </Text>
              <Pressable style={styles.connectBtn} onPress={handleAddAccount}>
                <Text style={styles.connectBtnText}>Connect Gmail</Text>
              </Pressable>
            </View>
          ) : (
            <View style={styles.accountList}>
              {accounts.map((a, i) => (
                <React.Fragment key={a.email}>
                  {i > 0 && <View style={styles.accountSep} />}
                  <AccountCard account={a} onSync={() => handleSync(false)} syncing={syncing} />
                </React.Fragment>
              ))}
            </View>
          )}
        </View>

        {/* Sync actions */}
        {accounts.length > 0 && (
          <View style={styles.section}>
            <Text style={styles.sectionLabel}>Sync</Text>
            <Text style={styles.sectionSub}>
              Normal sync pulls emails since the last sync. Force sync re-processes the last 30 days.
            </Text>

            {syncResult && (
              <View style={[styles.resultBanner, syncResult.includes('failed') ? styles.resultError : styles.resultOk]}>
                <Text style={[styles.resultText, syncResult.includes('failed') ? { color: colors.accent } : { color: colors.teal }]}>
                  {syncResult}
                </Text>
              </View>
            )}

            <Pressable
              style={[styles.primaryBtn, syncing && styles.btnDisabled]}
              onPress={() => handleSync(false)}
              disabled={syncing}
            >
              {syncing
                ? <ActivityIndicator color="#fff" size="small" />
                : <Text style={styles.primaryBtnText}>Sync All Accounts</Text>
              }
            </Pressable>

            <Pressable
              style={[styles.outlineBtn, syncing && styles.btnDisabled]}
              onPress={handleForceSyncPrompt}
              disabled={syncing}
            >
              <Text style={styles.outlineBtnText}>Force Sync (last 30 days)</Text>
            </Pressable>
          </View>
        )}

        {/* Statement import */}
        <View style={styles.section}>
          <Text style={styles.sectionLabel}>Import statement (PDF)</Text>
          <Text style={styles.sectionSub}>
            For banks that don't send email alerts (HSBC, some credit cards). Duplicates are skipped automatically.
          </Text>
          <TextInput
            style={styles.bankInput}
            placeholder="Bank name (e.g. HSBC, Citi)"
            placeholderTextColor={colors.ink3}
            value={bankName}
            onChangeText={setBankName}
          />
          {uploadResult && (
            <View style={[styles.resultBanner, uploadResult.includes('failed') || uploadResult.includes('failed') ? styles.resultError : styles.resultOk]}>
              <Text style={[styles.resultText, uploadResult.toLowerCase().includes('fail') ? { color: colors.accent } : { color: colors.teal }]}>
                {uploadResult}
              </Text>
            </View>
          )}
          <Pressable
            style={[styles.primaryBtn, uploading && styles.btnDisabled]}
            onPress={handleUploadStatement}
            disabled={uploading}
          >
            {uploading
              ? <ActivityIndicator color="#fff" size="small" />
              : <Text style={styles.primaryBtnText}>Upload PDF Statement</Text>
            }
          </Pressable>
        </View>

        {/* About */}
        <View style={styles.section}>
          <Text style={styles.sectionLabel}>About</Text>
          <View style={styles.infoCard}>
            <InfoRow label="App" value="PocketPilot v1.0" />
            <View style={styles.infoSep} />
            <InfoRow label="User ID" value={USER_ID.slice(0, 8) + '…'} />
            <View style={styles.infoSep} />
            <InfoRow label="Backend" value="localhost:8000" />
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.infoRow}>
      <Text style={styles.infoLabel}>{label}</Text>
      <Text style={styles.infoValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.paper },
  content: { paddingBottom: 48 },

  pageTitle: {
    fontFamily: 'DMSerifDisplay_400Regular',
    fontSize: 24,
    color: colors.ink,
    paddingHorizontal: spacing.md,
    paddingTop: spacing.md,
    paddingBottom: spacing.lg,
  },

  section: { paddingHorizontal: spacing.md, marginBottom: spacing.lg },

  sectionHdr: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 },
  sectionLabel: {
    fontSize: 10,
    fontWeight: '600',
    color: colors.ink3,
    textTransform: 'uppercase',
    letterSpacing: 0.8,
  },
  sectionSub: { fontSize: 12, color: colors.ink3, lineHeight: 17, marginBottom: spacing.sm },

  bankInput: {
    backgroundColor: '#fff',
    borderWidth: 1,
    borderColor: colors.paper3,
    borderRadius: radius.sm,
    paddingHorizontal: 12,
    paddingVertical: 9,
    fontSize: 13,
    color: colors.ink,
    marginBottom: spacing.sm,
  },

  addBtn: {
    backgroundColor: colors.accent,
    borderRadius: radius.sm,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  addBtnText: { color: '#fff', fontSize: 12, fontWeight: '600' },

  loaderBox: { paddingVertical: 32, alignItems: 'center' },

  errorCard: {
    backgroundColor: '#fef0eb',
    borderRadius: radius.md,
    padding: spacing.sm,
    borderWidth: 1,
    borderColor: colors.accent2,
  },
  errorText: { color: colors.accent, fontSize: 13 },

  emptyCard: {
    backgroundColor: colors.paper,
    borderWidth: 1,
    borderColor: colors.paper3,
    borderRadius: radius.lg,
    padding: spacing.lg,
    alignItems: 'center',
  },
  emptyEmoji: { fontSize: 36, marginBottom: spacing.sm },
  emptyTitle: { fontSize: 15, fontWeight: '600', color: colors.ink, marginBottom: 4 },
  emptySub: { fontSize: 12, color: colors.ink3, textAlign: 'center', lineHeight: 17, marginBottom: spacing.md },
  connectBtn: {
    backgroundColor: colors.accent,
    borderRadius: radius.md,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
  },
  connectBtnText: { color: '#fff', fontSize: 13, fontWeight: '600' },

  accountList: {
    backgroundColor: colors.paper,
    borderWidth: 1,
    borderColor: colors.paper3,
    borderRadius: radius.lg,
    overflow: 'hidden',
  },
  accountCard: { flexDirection: 'row', alignItems: 'center', padding: 14, gap: 10 },
  accountSep: { height: 1, backgroundColor: colors.paper2 },
  avatar: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center', flexShrink: 0 },
  avatarText: { fontSize: 15, fontWeight: '700' },
  accountInfo: { flex: 1 },
  accountEmail: { fontSize: 13, fontWeight: '500', color: colors.ink },
  accountSync: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  syncBtn: {
    borderWidth: 1,
    borderColor: colors.paper3,
    borderRadius: 7,
    paddingHorizontal: 12,
    paddingVertical: 5,
    minWidth: 52,
    alignItems: 'center',
    backgroundColor: colors.paper2,
  },
  syncBtnDisabled: { opacity: 0.5 },
  syncBtnText: { fontSize: 12, fontWeight: '600', color: colors.accent },

  resultBanner: {
    borderRadius: radius.sm,
    padding: spacing.sm,
    marginBottom: spacing.sm,
    borderWidth: 1,
  },
  resultOk: { backgroundColor: colors.teal2, borderColor: '#b8d8d3' },
  resultError: { backgroundColor: '#fef0eb', borderColor: colors.accent2 },
  resultText: { fontSize: 13 },

  primaryBtn: {
    backgroundColor: colors.accent,
    borderRadius: radius.md,
    padding: 14,
    alignItems: 'center',
    marginBottom: 8,
    minHeight: 46,
    justifyContent: 'center',
  },
  primaryBtnText: { color: '#fff', fontSize: 14, fontWeight: '600' },
  outlineBtn: {
    borderWidth: 1,
    borderColor: colors.paper3,
    borderRadius: radius.md,
    padding: 14,
    alignItems: 'center',
    minHeight: 46,
    justifyContent: 'center',
  },
  outlineBtnText: { fontSize: 13, color: colors.ink2 },
  btnDisabled: { opacity: 0.5 },

  infoCard: {
    backgroundColor: colors.paper,
    borderWidth: 1,
    borderColor: colors.paper3,
    borderRadius: radius.lg,
    padding: spacing.md,
  },
  infoRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6 },
  infoLabel: { fontSize: 13, color: colors.ink3 },
  infoValue: { fontSize: 13, fontWeight: '500', color: colors.ink },
  infoSep: { height: 1, backgroundColor: colors.paper2 },
});
