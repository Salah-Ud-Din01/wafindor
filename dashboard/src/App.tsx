import { lazy, Suspense, useState } from 'react'
import { Navigate, NavLink, Route, Routes } from 'react-router-dom'
import { getKey, setKey } from './lib/api'
import Login from './pages/Login'
import Overview from './pages/Overview'
import Devices from './pages/Devices'
import Sessions from './pages/Sessions'
import SessionDetail from './pages/SessionDetail'

// three.js is ~600 kB, only load it when someone opens the 3D page
const Viewer3D = lazy(() => import('./pages/Viewer3D'))

export default function App() {
  const [authed, setAuthed] = useState(() => !!getKey())

  if (!authed) return <Login onLogin={() => setAuthed(true)} />

  const logout = () => {
    setKey(null)
    setAuthed(false)
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <img src="/favicon.svg" alt="" />
          Wafindor
        </div>
        <nav className="nav">
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/devices">Devices</NavLink>
          <NavLink to="/sessions">Sessions</NavLink>
          <NavLink to="/3d">3D Viewer</NavLink>
        </nav>
        <div className="sidebar-footer">
          <button className="small" onClick={logout}>Log out</button>
          <span>v0.1.0</span>
        </div>
      </aside>
      <main>
        <Suspense fallback={<div className="empty">Loading…</div>}>
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/devices" element={<Devices />} />
            <Route path="/sessions" element={<Sessions />} />
            <Route path="/sessions/:id" element={<SessionDetail />} />
            <Route path="/3d" element={<Viewer3D />} />
            <Route path="/3d/:id" element={<Viewer3D />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </Suspense>
      </main>
    </div>
  )
}
