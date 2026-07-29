import { useState, type FormEvent } from 'react'
import { api, ApiError, setKey } from '../lib/api'

export default function Login({ onLogin }: { onLogin: () => void }) {
  const [key, setValue] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!key.trim()) {
      setError('Enter the admin key')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await api.checkKey(key.trim())
      setKey(key.trim())
      onLogin()
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? 'Wrong key' : 'Could not reach the API')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login">
      <form className="panel" onSubmit={submit}>
        <div className="brand" style={{ padding: 0 }}>
          <img src="/favicon.svg" alt="" width={26} />
          Wafindor
        </div>
        <label>
          Admin API key
          <input
            type="password"
            value={key}
            onChange={(e) => setValue(e.target.value)}
            placeholder="ADMIN_API_KEY from your .env"
            autoFocus
          />
        </label>
        {error && <div className="error">{error}</div>}
        <button className="primary" disabled={busy}>
          {busy ? 'Checking…' : 'Sign in'}
        </button>
      </form>
    </div>
  )
}
