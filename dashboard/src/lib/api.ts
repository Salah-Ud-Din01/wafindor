// Thin fetch wrapper + the types the backend returns.

export const API_BASE = import.meta.env.VITE_API_BASE ?? '/api'
const KEY_STORAGE = 'wafindor.adminKey'

export function getKey(): string | null {
  return localStorage.getItem(KEY_STORAGE)
}
export function setKey(key: string | null) {
  if (key) localStorage.setItem(KEY_STORAGE, key)
  else localStorage.removeItem(KEY_STORAGE)
}

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

async function request<T>(method: string, path: string, body?: unknown, key = getKey()): Promise<T> {
  const res = await fetch(API_BASE + path, {
    method,
    headers: {
      ...(key ? { 'X-API-Key': key } : {}),
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const err = data?.error
    throw new ApiError(res.status, err?.code ?? 'error', err?.message ?? res.statusText)
  }
  return data as T
}

export interface Device {
  id: number
  name: string
  model: string | null
  api_key_prefix: string
  created_at: string
  last_seen_at: string | null
}
export interface DeviceCreated extends Device {
  api_key: string
}
export interface DeviceStats {
  device_id: number
  sessions: number
  readings: number
  steps: number
  distance_m: number
  last_session_at: string | null
}
export interface Session {
  id: number
  device_id: number
  name: string | null
  status: 'active' | 'stopped'
  started_at: string
  stopped_at: string | null
  step_count: number
  distance_m: number
}
export interface SessionDetail extends Session {
  device_name: string
  reading_count: number
  position_count: number
  duration_s: number
}
export interface Step {
  index: number
  ts: number
  length_m: number
  heading_rad: number
}
export interface TrajectoryPoint {
  ts: number
  t: number
  x: number
  y: number
  z: number
  heading_rad: number
  speed: number
}
export interface Trajectory {
  session_id: number
  points: TrajectoryPoint[]
  distance_m: number
  bounds: Record<string, number>
}
export interface Overview {
  devices: number
  sessions: number
  active_sessions: number
  readings: number
  steps: number
  distance_m: number
  readings_last_minute: number
}

export const api = {
  checkKey: (key: string) => request<Overview>('GET', '/stats/overview', undefined, key),
  overview: () => request<Overview>('GET', '/stats/overview'),
  devices: () => request<Device[]>('GET', '/devices'),
  deviceStats: (id: number) => request<DeviceStats>('GET', `/stats/devices/${id}`),
  registerDevice: (name: string, model?: string) =>
    request<DeviceCreated>('POST', '/devices', { name, model: model || null }),
  rotateKey: (id: number) => request<DeviceCreated>('POST', `/devices/${id}/rotate-key`),
  deleteDevice: (id: number) => request<void>('DELETE', `/devices/${id}`),
  sessions: (params: { status?: string; device_id?: number; limit?: number } = {}) => {
    const q = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => v !== undefined && v !== '' && q.set(k, String(v)))
    return request<{ items: Session[]; total: number }>('GET', `/sessions?${q}`)
  },
  session: (id: number) => request<SessionDetail>('GET', `/sessions/${id}`),
  stopSession: (id: number) => request<Session>('PATCH', `/sessions/${id}/stop`),
  deleteSession: (id: number) => request<void>('DELETE', `/sessions/${id}`),
  steps: (id: number) => request<Step[]>('GET', `/sessions/${id}/steps`),
  trajectory: (id: number) => request<Trajectory>('GET', `/sessions/${id}/trajectory`),
  process: (id: number) =>
    request<{ steps: number; distance_m: number }>('POST', `/sessions/${id}/process`),
}

export function wsUrl(sessionId?: number): string {
  const base = import.meta.env.VITE_WS_BASE ?? `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}`
  const q = new URLSearchParams({ token: getKey() ?? '' })
  if (sessionId !== undefined) q.set('session_id', String(sessionId))
  return `${base}/ws/live?${q}`
}
