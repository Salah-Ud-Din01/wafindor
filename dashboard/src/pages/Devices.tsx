import { useState, type FormEvent } from 'react'
import { api, type DeviceCreated, type DeviceStats } from '../lib/api'
import { fmtDate, fmtDistance, fmtNumber, timeAgo } from '../lib/format'
import { useAsync } from '../lib/useAsync'

export default function Devices() {
  const devices = useAsync(() => api.devices())
  const [name, setName] = useState('')
  const [model, setModel] = useState('')
  const [created, setCreated] = useState<DeviceCreated | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [stats, setStats] = useState<Record<number, DeviceStats>>({})

  const register = async (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) {
      setError('Give the device a name')
      return
    }
    try {
      setCreated(await api.registerDevice(name.trim(), model.trim()))
      setName('')
      setModel('')
      setError(null)
      devices.reload()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  const rotate = async (id: number) => {
    if (!confirm('Create a new key? The old one stops working right away.')) return
    setCreated(await api.rotateKey(id))
    devices.reload()
  }

  const remove = async (id: number, deviceName: string) => {
    if (!confirm(`Delete "${deviceName}" and all its sessions? This can't be undone.`)) return
    await api.deleteDevice(id)
    devices.reload()
  }

  const loadStats = async (id: number) => {
    const s = await api.deviceStats(id)
    setStats((prev) => ({ ...prev, [id]: s }))
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Devices</h1>
          <p className="subtitle">Phones that can upload data. Each one has its own API key.</p>
        </div>
      </div>

      <form className="panel row" onSubmit={register} style={{ alignItems: 'flex-end', marginBottom: 16 }}>
        <label>
          Name
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="My phone" />
        </label>
        <label>
          Model (optional)
          <input value={model} onChange={(e) => setModel(e.target.value)} placeholder="Pixel 8" />
        </label>
        <button className="primary">Register device</button>
        {error && <span className="error">{error}</span>}
      </form>

      {created && (
        <div className="panel" style={{ marginBottom: 16, borderColor: 'var(--warn)' }}>
          <h2>API key for “{created.name}”</h2>
          <p className="subtitle" style={{ marginBottom: 10 }}>
            Copy it into the app now, it won't be shown again.
          </p>
          <div className="row">
            <code className="keybox" style={{ flex: 1 }}>{created.api_key}</code>
            <button onClick={() => navigator.clipboard.writeText(created.api_key)}>Copy</button>
            <button onClick={() => setCreated(null)}>Done</button>
          </div>
        </div>
      )}

      <div className="panel table-wrap">
        {devices.loading ? (
          <div className="empty">Loading…</div>
        ) : !devices.data?.length ? (
          <div className="empty">No devices yet. Register one above.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Key</th>
                <th>Registered</th>
                <th>Last seen</th>
                <th>Stats</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {devices.data.map((d) => {
                const st = stats[d.id]
                return (
                  <tr key={d.id}>
                    <td>
                      {d.name}
                      {d.model && <div className="stat-hint">{d.model}</div>}
                    </td>
                    <td className="mono">{d.api_key_prefix}…</td>
                    <td>{fmtDate(d.created_at)}</td>
                    <td>{timeAgo(d.last_seen_at)}</td>
                    <td>
                      {st ? (
                        <span className="stat-hint">
                          {st.sessions} sessions · {fmtNumber(st.steps)} steps · {fmtDistance(st.distance_m)}
                        </span>
                      ) : (
                        <button className="small" onClick={() => loadStats(d.id)}>Show</button>
                      )}
                    </td>
                    <td>
                      <div className="row" style={{ justifyContent: 'flex-end' }}>
                        <button className="small" onClick={() => rotate(d.id)}>New key</button>
                        <button className="small danger" onClick={() => remove(d.id, d.name)}>Delete</button>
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
