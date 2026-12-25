/** Shared TypeScript interfaces and API client for ROADGUARD AI. */

export type NavSection =
  | 'overview'
  | 'live'
  | 'image'
  | 'video'
  | 'terrain'
  | 'vehicle-risk'
  | 'routes'
  | 'hazards'
  | 'map'
  | 'reports'
  | 'settings';

export type Severity = 'Low' | 'Moderate' | 'High' | 'Critical';

export interface User {
  id: number;
  username: string;
  email: string;
  full_name: string;
  role: 'admin' | 'operator' | 'analyst' | 'viewer';
}

export interface Hazard {
  id: number;
  hazard_code: string;
  session_id: number | null;
  class_id: number;
  class_name: string;
  display_name: string;
  severity: Severity;
  confidence: number;
  bbox: number[];
  image_width: number;
  image_height: number;
  est_width_cm: number | null;
  est_length_cm: number | null;
  est_area_cm2: number | null;
  measurement_method: string;
  measurement_confidence: number;
  is_calibrated: boolean;
  latitude: number | null;
  longitude: number | null;
  gps_accuracy_m: number | null;
  location_status: 'available' | 'unavailable' | 'exif';
  road_name: string;
  nearest_location: string;
  speed_kmh: number | null;
  detection_source: string;
  captured_at: string;
  original_image_url: string | null;
  annotated_image_url: string | null;
  track_id: number | null;
  is_duplicate: boolean;
  duplicate_of_id: number | null;
  vehicle_damage_risk: VehicleRiskResult | null;
  visibility_score: number | null;
  notes: string;
  verified: boolean;
}

export interface MonitoringSession {
  id: number;
  session_code: string;
  name: string;
  mode: 'standard' | 'mountain' | 'remote';
  vehicle_profile: string;
  detection_source: string;
  region_label: string;
  started_at: string;
  ended_at: string | null;
  status: 'active' | 'paused' | 'completed';
  distance_m: number;
  distance_km: number;
  total_detections: number;
  unique_hazards: number;
  pothole_count: number;
  critical_count: number;
  avg_risk_score: number | null;
  notes: string;
}

export interface RoutePoint {
  id: number;
  session_id: number;
  latitude: number;
  longitude: number;
  accuracy_m: number | null;
  speed_kmh: number | null;
  recorded_at: string;
}

export interface VehicleProfile {
  id: string;
  label: string;
  ground_clearance_mm: number;
  wheel_diameter_in: number;
  suspension_factor: number;
  vulnerability: string;
}

export interface VehicleRiskResult {
  risk_score: number;
  risk_classification: 'Low Risk' | 'Moderate Risk' | 'High Risk' | 'Critical Risk';
  is_probability: boolean;
  method: string;
  disclaimer: string;
  vehicle_profile: VehicleProfile;
  affected_components: { name: string; impact: string; reason: string }[];
  explanation: string[];
}

export interface TerrainSummary {
  mode: string;
  road_condition_score: number;
  route_risk_classification: string;
  hazard_density_per_km: number | null;
  distance_km: number | null;
  total_unique_hazards: number;
  pothole_count: number;
  crack_count: number;
  obstruction_count: number;
  road_edge_issues: number;
  critical_count: number;
  high_count: number;
  avg_visibility_score: number | null;
  warnings: string[];
}

const TOKEN_KEY = 'roadguard_auth_token';

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export async function apiFetch<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (init.body && typeof init.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const res = await fetch(path, { ...init, headers });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      message = err.detail || err.message || message;
    } catch {
      // ignore
    }
    throw new Error(message);
  }
  return res.json();
}

export const SEVERITY_COLORS: Record<string, string> = {
  Low: '#10B981',
  Moderate: '#EAB308',
  High: '#F97316',
  Critical: '#EF4444',
};

export function severityBadgeClass(sev: string): string {
  switch (sev) {
    case 'Critical':
      return 'bg-red-500/15 text-red-300 border border-red-500/35';
    case 'High':
      return 'bg-orange-500/15 text-orange-300 border border-orange-500/35';
    case 'Moderate':
      return 'bg-yellow-500/15 text-yellow-200 border border-yellow-500/35';
    default:
      return 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/35';
  }
}

export function formatCoords(lat: number | null, lon: number | null): string {
  if (lat === null || lon === null || Number.isNaN(lat) || Number.isNaN(lon)) {
    return 'Unavailable';
  }
  return `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
}
