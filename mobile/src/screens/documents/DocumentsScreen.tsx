/**
 * المستندات — Documents Screen
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  Alert, Linking, RefreshControl, TextInput,
} from 'react-native';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, SectionHeader, Badge, Loader, EmptyState } from '../../components/ui';
import api, { BASE_URL } from '../../services/api';

interface Document {
  id: number;
  title: string;
  doc_type: string;
  file_size?: number;
  created_at: string;
  related_entity?: string;
  download_url: string;
}

const DOC_TYPE_ICONS: Record<string, string> = {
  contract: '', payment: '', identity: '',
  maintenance: '', report: '', other: '',
};

const DOC_TYPE_LABELS: Record<string, string> = {
  contract: 'عقد', payment: 'إيصال', identity: 'هوية',
  maintenance: 'صيانة', report: 'تقرير', other: 'أخرى',
};

export default function DocumentsScreen() {
  const [docs, setDocs]           = useState<Document[]>([]);
  const [loading, setLoading]     = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [query, setQuery]         = useState('');
  const [filterType, setFilterType] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get('/documents', {
        params: { q: query || undefined, doc_type: filterType || undefined },
      });
      setDocs(res.data?.items ?? res.data ?? []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [query, filterType]);

  useEffect(() => { load(); }, [load]);

  const openDocument = (doc: Document) => {
    const url = `${BASE_URL}${doc.download_url}`;
    Linking.openURL(url).catch(() =>
      Alert.alert('خطأ', 'لا يمكن فتح الملف'));
  };

  const fmtSize = (bytes?: number) => {
    if (!bytes) return '';
    return bytes > 1024 * 1024
      ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
      : `${(bytes / 1024).toFixed(0)} KB`;
  };

  const types = Array.from(new Set(docs.map(d => d.doc_type)));

  if (loading) return <Loader />;

  return (
    <View style={styles.root}>
      {/* Search */}
      <View style={styles.searchBar}>
        <TextInput
          style={styles.searchInput}
          value={query}
          onChangeText={setQuery}
          placeholder="ابحث في المستندات..."
          placeholderTextColor={Colors.textMuted}
          textAlign="right"
          returnKeyType="search"
          onSubmitEditing={() => load()}
        />
        <Text style={styles.searchIcon}></Text>
      </View>

      {/* Type Filter */}
      {types.length > 0 && (
        <FlatList
          horizontal
          data={[null, ...types]}
          keyExtractor={t => t ?? 'all'}
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.filterRow}
          renderItem={({ item: t }) => (
            <TouchableOpacity
              style={[styles.filterChip, filterType === t && styles.filterChipActive]}
              onPress={() => setFilterType(t)}
            >
              <Text style={[styles.filterText, filterType === t && styles.filterTextActive]}>
                {t ? (DOC_TYPE_LABELS[t] ?? t) : 'الكل'}
              </Text>
            </TouchableOpacity>
          )}
        />
      )}

      {/* List */}
      <FlatList
        data={docs}
        keyExtractor={d => String(d.id)}
        refreshControl={
          <RefreshControl refreshing={refreshing}
            onRefresh={() => { setRefreshing(true); load(); }}
            colors={[Colors.primary]} tintColor={Colors.primary} />
        }
        ListEmptyComponent={<EmptyState icon="" title="لا توجد مستندات" />}
        contentContainerStyle={styles.list}
        renderItem={({ item: doc }) => (
          <TouchableOpacity onPress={() => openDocument(doc)} activeOpacity={0.8}>
            <Card style={styles.docCard}>
              <Text style={styles.docIcon}>
                {DOC_TYPE_ICONS[doc.doc_type] ?? ''}
              </Text>
              <View style={styles.docInfo}>
                <Text style={styles.docTitle} numberOfLines={1}>{doc.title}</Text>
                <View style={styles.docMeta}>
                  <Badge
                    label={DOC_TYPE_LABELS[doc.doc_type] ?? doc.doc_type}
                    color={Colors.primary}
                  />
                  {doc.file_size ? (
                    <Text style={styles.docSize}>{fmtSize(doc.file_size)}</Text>
                  ) : null}
                </View>
                <Text style={styles.docDate}>{doc.created_at?.slice(0, 10)}</Text>
              </View>
              <Text style={styles.downloadIcon}></Text>
            </Card>
          </TouchableOpacity>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  root:             { flex: 1, backgroundColor: Colors.bg },
  searchBar:        {
    flexDirection: 'row', alignItems: 'center',
    margin: Spacing.md, backgroundColor: Colors.white,
    borderRadius: Radius.md, borderWidth: 1, borderColor: Colors.border,
    paddingHorizontal: Spacing.sm,
    ...Shadow.sm,
  },
  searchInput:      { flex: 1, fontSize: FontSize.md, color: Colors.textPrimary, paddingVertical: 10 },
  searchIcon:       { fontSize: 18 },
  filterRow:        { paddingHorizontal: Spacing.md, paddingBottom: Spacing.sm, gap: Spacing.xs },
  filterChip:       {
    paddingHorizontal: Spacing.md, paddingVertical: 6,
    borderRadius: Radius.full, backgroundColor: Colors.white,
    borderWidth: 1, borderColor: Colors.border,
  },
  filterChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  filterText:       { fontSize: FontSize.sm, color: Colors.textSecondary },
  filterTextActive: { color: Colors.white, fontWeight: '600' },
  list:             { padding: Spacing.md, gap: Spacing.sm },
  docCard:          { flexDirection: 'row', alignItems: 'center', gap: Spacing.sm },
  docIcon:          { fontSize: 28 },
  docInfo:          { flex: 1, gap: 4 },
  docTitle:         { fontSize: FontSize.md, fontWeight: '600', color: Colors.textPrimary },
  docMeta:          { flexDirection: 'row', alignItems: 'center', gap: Spacing.xs },
  docSize:          { fontSize: FontSize.xs, color: Colors.textMuted },
  docDate:          { fontSize: FontSize.xs, color: Colors.textMuted },
  downloadIcon:     { fontSize: 20 },
});
