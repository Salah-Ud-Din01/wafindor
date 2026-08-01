import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import PathPreview from '../components/PathPreview'
import StatCard from '../components/StatCard'
import StatusBadge from '../components/StatusBadge'
import { api } from '../lib/api'
import { fmtDate, fmtDistance, fmtDuration, fmtNumber } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { useLive } from '../lib/useLive'

export default function SessionDetail() {
  const id = Number(useParams().id)
  const navigate = useNavigate()
  const session = useAsync(() => api.session(id), [id])
  const traj = useAsync(() => api.trajectory(id), [id])
  const steps = useAsync(() => api.steps(id), [id])
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)

  useLive((e) => {
    if (e.type === 'positions') {
      traj.reload()
      session.reload()
    } else if (e.type === 'steps') {
      steps.reload()
      session.reload()
    } else if (e.type === 'session_stopped') session.reload()
  }, id)

  const act = async (fn: () => Promise<unknown>, done?: string) => {
    setBusy(true)
    try {
      await fn()
      if (done) setMsg(done)
      session.reload()
      traj.reload()
      steps.reload()
    } catch (e) {
      setMsg((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    if (!confirm(`Delete session #${id} and all its data?`)) return
    await api.deleteSession(id)
    navigate('/sessions')
  }

  if (session.error) return <p className="error">{session.error}</p>
  const s = session.data
  if (!s) return <div className="empty">Loading…</div>

  const avgStep = s.step_count ? s.distance_m / s.step_count : 0
  const cadence = s.duration_s ? (s.step_count / s.duration_s) * 60 : 0

  return (
    <>
      <div className="page-head">
        <div>
          <p className="subtitle"><Link to="/sessions">← Sessions</Link></p>
          <h1>
            {s.name ?? `Session #${s.id}`} <StatusBadge status={s.status} />
          </h1>
          <p className="subtitle">
            {s.device_name} · started {fmtDate(s.started_at)}
            {s.stopped_at && ` · stopped ${fmtDate(s.stopped_at)}`}
          </p>
        </div>
        <div className="row">
          {s.status === 'active' && (
            <button disabled={busy} onClick={() => act(() => api.stopSession(id))}>Stop session</button>
          )}
          <button
            disabled={busy || !s.reading_count}
            title="Run PDR again on the raw readings stored on the server"
            onClick={() => act(async () => {
              const r = await api.process(id)
              setMsg(`Reprocessed: ${r.steps} steps, ${fmtDistance(r.distance_m)}`)
            })}
          >
            Reprocess
          </button>
          <button className="primary" onClick={() => navigate(`/3d/${id}`)}>Open 3D view</button>
          <button className="danger" onClick={remove}>Delete</button>
        </div>
      </div>
      {msg && <p className="subtitle" style={{ marginBottom: 12 }}>{msg}</p>}

      <div className="grid cards">
        <StatCard label="Steps" value={fmtNumber(s.step_count)} hint={cadence ? `${cadence.toFixed(0)} steps/min` : undefined} />
        <StatCard label="Distance" value={fmtDistance(s.distance_m)} hint={avgStep ? `${avgStep.toFixed(2)} m per step` : undefined} />
        <StatCard label="Duration" value={fmtDuration(s.duration_s)} />
        <StatCard label="Readings" value={fmtNumber(s.reading_count)} hint={`${fmtNumber(s.position_count)} positions`} />
      </div>

      <div className="grid cols-2" style={{ marginTop: 16 }}>
        <div className="panel">
          <h2>Path (top view, north up)</h2>
          <PathPreview points={traj.data?.points ?? []} />
        </div>
        <div className="panel">
          <h2>Step length</h2>
          {steps.data?.length ? (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={steps.data} margin={{ top: 4, right: 8, bottom: 0, left: -18 }}>
                <CartesianGrid stroke="#1d2630" vertical={false} />
                <XAxis dataKey="index" tick={{ fill: '#8593a3', fontSize: 11 }} />
                <YAxis tick={{ fill: '#8593a3', fontSize: 11 }} domain={[0, 'auto']} width={50} />
                <Tooltip
                  contentStyle={{ background: '#121820', border: '1px solid #222c38', borderRadius: 8, fontSize: 12 }}
                  formatter={(v) => `${Number(v).toFixed(2)} m`}
                  labelFormatter={(v) => `step ${v}`}
                />
                <Bar dataKey="length_m" fill="#3ec7a2" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="empty">No steps</div>
          )}
        </div>
      </div>
    </>
  )
}
