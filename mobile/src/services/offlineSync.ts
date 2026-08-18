/**
 * mobile/src/services/offlineSync.ts
 * Lightweight offline queue + cache for the Expo mobile app.
 * Persists pending mutations to expo-secure-store, replays on reconnect.
 */
import * as SecureStore from 'expo-secure-store';
import NetInfo from '@react-native-community/netinfo';
import api from './api';

const QUEUE_KEY = 'qp_offline_queue';
const CACHE_PREFIX = 'qp_cache_';

export interface PendingMutation {
  id: string;
  method: 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  url: string;
  data?: unknown;
  timestamp: number;
}

//  Queue management 

async function loadQueue(): Promise<PendingMutation[]> {
  try {
    const raw = await SecureStore.getItemAsync(QUEUE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch { return []; }
}

async function saveQueue(q: PendingMutation[]): Promise<void> {
  await SecureStore.setItemAsync(QUEUE_KEY, JSON.stringify(q));
}

export async function enqueue(mutation: Omit<PendingMutation, 'id' | 'timestamp'>): Promise<void> {
  const q = await loadQueue();
  q.push({ ...mutation, id: `${Date.now()}_${Math.random().toString(36).slice(2)}`, timestamp: Date.now() });
  await saveQueue(q);
}

export async function replayQueue(): Promise<{ succeeded: number; failed: number }> {
  const q = await loadQueue();
  if (!q.length) return { succeeded: 0, failed: 0 };

  let succeeded = 0;
  const failed: PendingMutation[] = [];

  for (const mut of q) {
    try {
      await (api as any)[mut.method.toLowerCase()](mut.url, mut.data);
      succeeded++;
    } catch (err: any) {
      // If 4xx → drop (bad request, won't succeed on retry)
      if (err?.response?.status >= 400 && err?.response?.status < 500) {
        succeeded++; // treat as consumed
      } else {
        failed.push(mut);
      }
    }
  }

  await saveQueue(failed);
  return { succeeded, failed: failed.length };
}

//  Cache 

export async function cacheSet(key: string, data: unknown, ttlSeconds = 3600): Promise<void> {
  const payload = { data, expires: Date.now() + ttlSeconds * 1000 };
  await SecureStore.setItemAsync(`${CACHE_PREFIX}${key}`, JSON.stringify(payload));
}

export async function cacheGet<T>(key: string): Promise<T | null> {
  try {
    const raw = await SecureStore.getItemAsync(`${CACHE_PREFIX}${key}`);
    if (!raw) return null;
    const { data, expires } = JSON.parse(raw);
    if (Date.now() > expires) return null;
    return data as T;
  } catch { return null; }
}

export async function cacheClear(key: string): Promise<void> {
  await SecureStore.deleteItemAsync(`${CACHE_PREFIX}${key}`);
}

//  Auto-replay on reconnect 

let _unsubscribe: (() => void) | null = null;

export function startOfflineSyncListener(onSync?: (result: { succeeded: number; failed: number }) => void) {
  if (_unsubscribe) return; // already running
  _unsubscribe = NetInfo.addEventListener(state => {
    if (state.isConnected && state.isInternetReachable) {
      replayQueue().then(result => {
        if (result.succeeded > 0) {
          console.log(`[OfflineSync] Replayed ${result.succeeded} mutations`);
          onSync?.(result);
        }
      });
    }
  });
}

export function stopOfflineSyncListener() {
  _unsubscribe?.();
  _unsubscribe = null;
}

//  isOnline helper 

export async function isOnline(): Promise<boolean> {
  const state = await NetInfo.fetch();
  return !!(state.isConnected && state.isInternetReachable);
}
