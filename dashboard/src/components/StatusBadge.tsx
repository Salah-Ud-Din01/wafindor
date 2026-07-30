export default function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`badge ${status === 'active' ? 'active' : ''}`}>
      <span className="dot" />
      {status === 'active' ? 'recording' : status}
    </span>
  )
}
