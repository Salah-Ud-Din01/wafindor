import { Grid, Line, OrbitControls } from '@react-three/drei'
import { Canvas } from '@react-three/fiber'
import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import * as THREE from 'three'
import { api, type TrajectoryPoint } from '../lib/api'
import { fmtDistance, fmtDuration } from '../lib/format'
import { useAsync } from '../lib/useAsync'
import { useLive } from '../lib/useLive'

type ColorMode = 'speed' | 'time'

// blue -> teal -> yellow -> red
const STOPS = ['#3b6fd8', '#3ec7a2', '#f2b950', '#f06c6c'].map((c) => new THREE.Color(c))

function ramp(v: number): THREE.Color {
  const t = Math.min(Math.max(v, 0), 1) * (STOPS.length - 1)
  const i = Math.min(Math.floor(t), STOPS.length - 2)
  return STOPS[i].clone().lerp(STOPS[i + 1], t - i)
}

/**
 * PDR coordinates: x = east, y = north, z = up.
 * three.js: y is up and the camera looks down -z, so north -> -z.
 * With "time as height" the path rises with time, which makes loops over the
 * same spot readable.
 */
function toScene(p: TrajectoryPoint, heightScale: number): [number, number, number] {
  return [p.x, p.z + p.t * heightScale, -p.y]
}

function Path({ points, mode, heightScale, size }: { points: TrajectoryPoint[]; mode: ColorMode; heightScale: number; size: number }) {
  const { verts, colors } = useMemo(() => {
    // skip the first point, its speed is always 0
    const speeds = points.slice(1).map((p) => p.speed)
    const minS = Math.min(...speeds)
    const rangeS = Math.max(Math.max(...speeds) - minS, 0.05)
    const maxT = Math.max(points[points.length - 1]?.t ?? 1, 1)
    return {
      verts: points.map((p) => toScene(p, heightScale)),
      colors: points.map((p) => ramp(mode === 'speed' ? (p.speed - minS) / rangeS : p.t / maxT)),
    }
  }, [points, mode, heightScale])

  if (verts.length < 2) return null
  const start = verts[0]
  const end = verts[verts.length - 1]
  return (
    <>
      <Line points={verts} vertexColors={colors} lineWidth={3} />
      <mesh position={start}>
        <sphereGeometry args={[size, 16, 16]} />
        <meshStandardMaterial color="#5aa9f0" />
      </mesh>
      <mesh position={end}>
        <sphereGeometry args={[size * 1.2, 16, 16]} />
        <meshStandardMaterial color="#f2b950" emissive="#f2b950" emissiveIntensity={0.4} />
      </mesh>
    </>
  )
}

export default function Viewer3D() {
  const params = useParams()
  const navigate = useNavigate()
  const selected = params.id ? Number(params.id) : undefined
  const sessions = useAsync(() => api.sessions({ limit: 200 }))
  const traj = useAsync(() => (selected ? api.trajectory(selected) : Promise.resolve(null)), [selected])
  const [mode, setMode] = useState<ColorMode>('speed')
  const [timeHeight, setTimeHeight] = useState(false)

  // new positions of the selected session -> refetch, so speed/time are
  // computed the same way as for stored data
  useLive((e) => {
    if (e.type === 'positions' && e.session_id === selected) traj.reload()
  }, selected)

  const points = useMemo(() => traj.data?.points ?? [], [traj.data])
  const duration = points.length ? points[points.length - 1].t : 0
  const extent = useMemo(() => {
    if (!points.length) return 10
    const b = traj.data!.bounds
    return Math.max(b.max_x - b.min_x, b.max_y - b.min_y, 10)
  }, [points, traj.data])
  // stack the whole walk into roughly half its footprint
  const heightScale = timeHeight && duration ? (extent * 0.5) / duration : 0
  const center = useMemo(() => {
    if (!points.length) return new THREE.Vector3()
    const b = traj.data!.bounds
    return new THREE.Vector3((b.min_x + b.max_x) / 2, 0, -(b.min_y + b.max_y) / 2)
  }, [points, traj.data])

  const current = sessions.data?.items.find((s) => s.id === selected)

  return (
    <>
      <div className="page-head">
        <div>
          <h1>3D Viewer</h1>
          <p className="subtitle">
            {current
              ? `${fmtDistance(traj.data?.distance_m ?? 0)} · ${fmtDuration(duration)} · ${points.length} points`
              : 'Pick a session'}
          </p>
        </div>
        <select value={selected ?? ''} onChange={(e) => navigate(e.target.value ? `/3d/${e.target.value}` : '/3d')}>
          <option value="">Select session…</option>
          {sessions.data?.items.map((s) => (
            <option key={s.id} value={s.id}>
              #{s.id} {s.name ?? ''} · {s.step_count} steps {s.status === 'active' ? '(live)' : ''}
            </option>
          ))}
        </select>
      </div>

      <div className="panel viewer">
        <div className="viewer-overlay">
          <div className="toggle">
            <button className={mode === 'speed' ? 'on' : ''} onClick={() => setMode('speed')}>Speed</button>
            <button className={mode === 'time' ? 'on' : ''} onClick={() => setMode('time')}>Time</button>
          </div>
          <div className="toggle">
            <button className={!timeHeight ? 'on' : ''} onClick={() => setTimeHeight(false)}>Flat</button>
            <button className={timeHeight ? 'on' : ''} onClick={() => setTimeHeight(true)}>Time as height</button>
          </div>
          <div className="legend">
            {mode === 'speed' ? 'slow' : 'start'}
            <span className="bar" />
            {mode === 'speed' ? 'fast' : 'end'}
          </div>
        </div>
        {!selected && <div className="empty" style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center' }}>Select a session to see its path</div>}
        {selected && !traj.loading && points.length < 2 && (
          <div className="empty" style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', zIndex: 1 }}>
            No positions in this session yet
          </div>
        )}
        <Canvas camera={{ position: [extent * 0.9, extent * 1.1, extent * 0.9], fov: 50 }} key={`${selected ?? 'none'}-${points.length > 1}`}>
          <color attach="background" args={['#0b0f14']} />
          <ambientLight intensity={0.6} />
          <directionalLight position={[10, 20, 10]} intensity={0.8} />
          <group position={center.clone().negate()}>
            <Path points={points} mode={mode} heightScale={heightScale} size={Math.max(extent / 120, 0.2)} />
          </group>
          <Grid
            args={[200, 200]}
            cellSize={1}
            sectionSize={10}
            cellColor="#1a232d"
            sectionColor="#2a3644"
            fadeDistance={extent * 4}
            infiniteGrid
          />
          <OrbitControls makeDefault enableDamping />
        </Canvas>
      </div>
    </>
  )
}
