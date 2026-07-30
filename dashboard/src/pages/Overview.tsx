import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import PathPreview from '../components/PathPreview'
import SensorChart, { type SamplePoint } from '../components/SensorChart'
import StatCard from '../components/StatCard'
import { api } from '../lib/api'
import { fmtDistance, fmtNumber } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { useLive, type LiveEvent } from '../lib/useLive'

const BUFFER = 300 // points per chart, ~1 minute at the live feed rate

type Sensor = 'acc' | 'gyro' | 'mag'
type FeedItem = { id: number; text: string; time: string }

export default function Overview() {
  const stats = useAsync(() => api.overview())
  const [series, setSeries] = useState<Record<Sensor, SamplePoint[]>>({ acc: [], gyro: [], mag: [] })
  const [liveSession, setLiveSession] = useState<number | null>(null)
  const [path, setPath] = useState<{ x: number; y: number }[]>([])
  const [feed, setFeed] = useState<FeedItem[]>([])
  const [liveTotals, setLiveTotals] = useState<Record<number, { step_count: number; distance_m: number }>>({})
  const feedId = useRef(0)

  // the counters are cheap, refresh them every few seconds
  const { reload } = stats
  useEffect(() => {
    const t = window.setInterval(reload, 5000)
    return () => window.clearInterval(t)
  }, [reload])

  const log = (text: string) =>
    setFeed((f) => [{ id: ++feedId.current, text, time: new Date().toLocaleTimeString() }, ...f].slice(0, 50))

  const status = useLive((e: LiveEvent) => {
    switch (e.type) {
      case 'readings':
        setLiveSession(e.session_id)
        setSeries((prev) => {
          const next = { ...prev }
          for (const sensor of ['acc', 'gyro', 'mag'] as Sensor[]) {
            const rows = e.data[sensor]
            if (!rows?.length) continue
            const pts = rows.map(([ts, x, y, z]) => ({ ts, x, y, z }))
            next[sensor] = [...prev[sensor], ...pts].slice(-BUFFER)
          }
          return next
        })
        break
      case 'positions':
        if (liveSession === e.session_id) {
          setPath((p) => [...p, ...e.data].slice(-5000))
        } else {
          // first event of a session we haven't seen: load what's already stored
          setLiveSession(e.session_id)
          api.trajectory(e.session_id).then((t) => setPath(t.points))
        }
        break
      case 'session_started':
        setPath([])
        setSeries({ acc: [], gyro: [], mag: [] })
        log(`Session #${e.session_id} started`)
        reload()
        break
      case 'session_stopped':
        setLiveTotals((t) => {
          const rest = { ...t }
          delete rest[e.session_id]
          return rest
        })
        log(`Session #${e.session_id} stopped`)
        reload()
        break
      case 'steps':
        setLiveTotals((t) => ({ ...t, [e.session_id]: e.data }))
        break
    }
  })

  const s = stats.data
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Overview</h1>
          <p className="subtitle">Live data from all devices</p>
        </div>
        <span className={`badge ${status === 'open' ? 'active' : ''}`}>
          <span className="dot" />
          {status === 'open' ? 'live' : status}
        </span>
      </div>

      {stats.error && <p className="error">{stats.error}</p>}
      <div className="grid cards">
        <StatCard label="Devices" value={s ? fmtNumber(s.devices) : '–'} />
        <StatCard label="Sessions" value={s ? fmtNumber(s.sessions) : '–'} hint={s ? `${s.active_sessions} recording` : undefined} />
        <StatCard label="Steps" value={s ? fmtNumber(s.steps) : '–'} />
        <StatCard label="Distance walked" value={s ? fmtDistance(s.distance_m) : '–'} />
        <StatCard label="Readings" value={s ? fmtNumber(s.readings) : '–'} hint={s ? `${fmtNumber(s.readings_last_minute)} last minute` : undefined} />
      </div>

      <div className="grid cols-2" style={{ marginTop: 16 }}>
        <SensorChart title="Accelerometer" unit="m/s²" data={series.acc} />
        <SensorChart title="Gyroscope" unit="rad/s" data={series.gyro} />
        <SensorChart title="Magnetometer" unit="µT" data={series.mag} />
        <div className="panel">
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <h2>Live path {liveSession && <span className="stat-hint">session #{liveSession}</span>}</h2>
            {liveSession && <Link to={`/3d/${liveSession}`}>Open in 3D →</Link>}
          </div>
          <PathPreview points={path} height={180} />
        </div>
      </div>

      <div className="panel" style={{ marginTop: 16 }}>
        <h2>Activity</h2>
        {Object.entries(liveTotals).map(([sid, t]) => (
          <p key={sid} className="subtitle" style={{ marginBottom: 8 }}>
            <Link to={`/sessions/${sid}`}>Session #{sid}</Link> recording: {t.step_count} steps,{' '}
            {fmtDistance(t.distance_m)}
          </p>
        ))}
        {feed.length === 0 && !Object.keys(liveTotals).length ? (
          <div className="empty">Start a recording in the app and events show up here.</div>
        ) : (
          <ul className="feed">
            {feed.map((f) => (
              <li key={f.id}>
                <span>{f.text}</span>
                <span className="stat-hint">{f.time}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  )
}
