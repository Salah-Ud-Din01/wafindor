import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

export interface SamplePoint {
  ts: number
  x: number
  y: number
  z: number
}

const COLORS = { x: '#f06c6c', y: '#3ec7a2', z: '#5aa9f0' }

export default function SensorChart({ title, unit, data }: { title: string; unit: string; data: SamplePoint[] }) {
  const t0 = data[0]?.ts ?? 0
  const rows = data.map((p) => ({ ...p, t: (p.ts - t0) / 1000 }))
  return (
    <div className="panel">
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <h2>{title}</h2>
        <span className="stat-hint">{unit}</span>
      </div>
      {rows.length === 0 ? (
        <div className="empty">Waiting for data…</div>
      ) : (
        <ResponsiveContainer width="100%" height={180}>
          <LineChart data={rows} margin={{ top: 4, right: 8, bottom: 0, left: -8 }}>
            <CartesianGrid stroke="#1d2630" vertical={false} />
            <XAxis dataKey="t" type="number" domain={['dataMin', 'dataMax']} tick={{ fill: '#8593a3', fontSize: 11 }} tickFormatter={(v) => `${v.toFixed(0)}s`} />
            <YAxis tick={{ fill: '#8593a3', fontSize: 11 }} width={50} tickFormatter={(v) => v.toFixed(1)} />
            <Tooltip
              contentStyle={{ background: '#121820', border: '1px solid #222c38', borderRadius: 8, fontSize: 12 }}
              labelFormatter={(v) => `${Number(v).toFixed(2)} s`}
              formatter={(v) => Number(v).toFixed(3)}
            />
            {(['x', 'y', 'z'] as const).map((k) => (
              <Line key={k} dataKey={k} stroke={COLORS[k]} dot={false} strokeWidth={1.4} isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}
