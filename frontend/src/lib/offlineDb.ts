/**
 * IndexedDB offline queue for Remote Terrain Monitoring Mode.
 * Stores offline sessions, GPS route points, and captured hazard records (with JPEG base64)
 * when network connectivity is lost, then syncs idempotently to POST /api/v1/sync/batch.
 */

import { apiFetch } from './api';

const DB_NAME = 'roadguard_offline_db';
const DB_VERSION = 1;

export interface OfflineRecord {
  offline_client_id: string;
  store: 'sessions' | 'route_points' | 'hazards';
  payload: any;
  created_at: string;
}

function openOfflineDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains('sessions')) {
        db.createObjectStore('sessions', { keyPath: 'offline_client_id' });
      }
      if (!db.objectStoreNames.contains('route_points')) {
        db.createObjectStore('route_points', { keyPath: 'id', autoIncrement: true });
      }
      if (!db.objectStoreNames.contains('hazards')) {
        db.createObjectStore('hazards', { keyPath: 'offline_client_id' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function queueOfflineSession(session: {
  offline_client_id: string;
  name: string;
  mode: string;
  vehicle_profile: string;
  detection_source: string;
  region_label?: string;
  started_at?: string;
  notes?: string;
}): Promise<void> {
  const db = await openOfflineDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction('sessions', 'readwrite');
    tx.objectStore('sessions').put(session);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function queueOfflineRoutePoint(point: {
  session_offline_id?: string | null;
  session_id?: number | null;
  latitude: number;
  longitude: number;
  accuracy_m?: number | null;
  speed_kmh?: number | null;
  recorded_at: string;
}): Promise<void> {
  const db = await openOfflineDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction('route_points', 'readwrite');
    tx.objectStore('route_points').add(point);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function queueOfflineHazard(hazard: {
  offline_client_id: string;
  session_offline_id?: string | null;
  session_id?: number | null;
  class_id: number;
  class_name: string;
  display_name?: string;
  confidence: number;
  bbox: number[];
  image_width: number;
  image_height: number;
  latitude?: number | null;
  longitude?: number | null;
  gps_accuracy_m?: number | null;
  speed_kmh?: number | null;
  vehicle_profile?: string;
  detection_source?: string;
  captured_at: string;
  notes?: string;
  image_base64?: string | null;
}): Promise<void> {
  const db = await openOfflineDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction('hazards', 'readwrite');
    tx.objectStore('hazards').put(hazard);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

function getAll<T = any>(db: IDBDatabase, store: string): Promise<T[]> {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(store, 'readonly');
    const req = tx.objectStore(store).getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });
}

export async function getOfflinePendingCounts(): Promise<{
  sessions: number;
  route_points: number;
  hazards: number;
  total: number;
}> {
  const db = await openOfflineDb();
  const [s, p, h] = await Promise.all([
    getAll(db, 'sessions'),
    getAll(db, 'route_points'),
    getAll(db, 'hazards'),
  ]);
  return {
    sessions: s.length,
    route_points: p.length,
    hazards: h.length,
    total: s.length + p.length + h.length,
  };
}

export async function syncOfflineQueue(): Promise<{
  synced_sessions: number;
  synced_route_points: number;
  synced_hazards: number;
  skipped_duplicates: number;
}> {
  const db = await openOfflineDb();
  const [sessions, route_points, hazards] = await Promise.all([
    getAll(db, 'sessions'),
    getAll(db, 'route_points'),
    getAll(db, 'hazards'),
  ]);
  if (sessions.length === 0 && route_points.length === 0 && hazards.length === 0) {
    return { synced_sessions: 0, synced_route_points: 0, synced_hazards: 0, skipped_duplicates: 0 };
  }
  const result = await apiFetch('/api/v1/sync/batch', {
    method: 'POST',
    body: JSON.stringify({ sessions, route_points, hazards }),
  });

  await Promise.all([
    new Promise<void>((resolve, reject) => {
      const tx = db.transaction(['sessions', 'route_points', 'hazards'], 'readwrite');
      tx.objectStore('sessions').clear();
      tx.objectStore('route_points').clear();
      tx.objectStore('hazards').clear();
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    }),
  ]);
  return result;
}
