// Small top-down 2D view of a path (x = east, y = north).

export default function PathPreview({ points, height = 260 }: { points: { x: number; y: number }[]; height?: number }) {
  if (points.length < 2) return <div className="empty">No path yet</div>
  const xs = points.map((p) => p.x)
  const ys = points.map((p) => p.y)
  const minX = Math.min(...xs)
  const maxX = Math.max(...xs)
  const minY = Math.min(...ys)
  const maxY = Math.max(...ys)
  const span = Math.max(maxX - minX, maxY - minY, 1)
  const pad = span * 0.08
  // y flipped, north is up
  const d = points.map((p, i) => `${i ? 'L' : 'M'}${(p.x - minX).toFixed(2)},${(maxY - p.y).toFixed(2)}`).join(' ')
  const last = points[points.length - 1]
  return (
    <svg
      viewBox={`${-pad} ${-pad} ${maxX - minX + 2 * pad} ${maxY - minY + 2 * pad}`}
      style={{ width: '100%', height, display: 'block' }}
      preserveAspectRatio="xMidYMid meet"
    >
      <path d={d} fill="none" stroke="#3ec7a2" strokeWidth={span / 120} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={-minX} cy={maxY} r={span / 60} fill="#5aa9f0" />
      <circle cx={last.x - minX} cy={maxY - last.y} r={span / 60} fill="#f2b950" />
    </svg>
  )
}
