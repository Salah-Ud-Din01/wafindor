import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import StatusBadge from '../components/StatusBadge'
import { api } from '../lib/api'
import { fmtDate, fmtDistance, fmtDuration } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { useLive } from '../lib/useLive'
import { useNow } from '../lib/useNow'

export default function Sessions() {
  const [status, setStatus] = useState('')
  const [deviceId, setDeviceId] = useState('')
  const devices = useAsync(() => api.devices())
  const sessions = useAsync(
    () => api.sessions({ status: status || undefined, device_id: deviceId ? Number(deviceId) : undefined, limit: 200 }),
    [status, deviceId],
  )
  const navigate = useNavigate()
  const now = useNow()

  useLive((e) => {
    if (e.type === 'session_started' || e.type === 'session_stopped' || e.type === 'steps') sessions.reload()
  })

  const names = Object.fromEntries((devices.data ?? []).map((d) => [d.id, d.name]))

  const stop = async (id: number) => {
    await api.stopSession(id)
    sessions.reload()
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Sessions</h1>
          <p className="subtitle">{sessions.data ? `${sessions.data.total} recordings` : ' '}</p>
        </div>
        <div className="row">
          <select value={deviceId} onChange={(e) => setDeviceId(e.target.value)}>
            <option value="">All devices</option>
            {devices.data?.map((d) => (
              <option key={d.id} value={d.id}>{d.name}</option>
            ))}
          </select>
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Any status</option>
            <option value="active">Recording</option>
            <option value="stopped">Stopped</option>
          </select>
        </div>
      </div>

      {sessions.error && <p className="error">{sessions.error}</p>}
      <div className="panel table-wrap">
        {sessions.loading ? (
          <div className="empty">Loading…</div>
        ) : !sessions.data?.items.length ? (
          <div className="empty">No sessions found.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Name</th>
                <th>Device</th>
                <th>Started</th>
                <th>Duration</th>
                <th>Steps</th>
                <th>Distance</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {sessions.data.items.map((s) => {
                const end = s.stopped_at ? new Date(s.stopped_at).getTime() : now
                const dur = (end - new Date(s.started_at).getTime()) / 1000
                return (
                  <tr key={s.id} className="clickable" onClick={() => navigate(`/sessions/${s.id}`)}>
                    <td className="mono">{s.id}</td>
                    <td>{s.name ?? <span className="stat-hint">untitled</span>}</td>
                    <td>{names[s.device_id] ?? s.device_id}</td>
                    <td>{fmtDate(s.started_at)}</td>
                    <td>{fmtDuration(dur)}</td>
                    <td>{s.step_count}</td>
                    <td>{fmtDistance(s.distance_m)}</td>
                    <td><StatusBadge status={s.status} /></td>
                    <td onClick={(e) => e.stopPropagation()}>
                      <div className="row" style={{ justifyContent: 'flex-end' }}>
                        {s.status === 'active' && (
                          <button className="small" onClick={() => stop(s.id)}>Stop</button>
                        )}
                        <button className="small" onClick={() => navigate(`/3d/${s.id}`)}>3D</button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}
