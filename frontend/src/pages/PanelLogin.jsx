import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../auth.jsx'
import { Alert, Field } from '../components/common.jsx'

const TITLES = { admin: 'Admin login', theatre: 'Theatre login' }

/** Login for the admin and theatre portals (was admin/index.php and theatre/index.php). */
export default function PanelLogin({ portal }) {
  const { sessions, signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ username: '', password: '' })
  const [error, setError] = useState(null)

  if (sessions[portal]) return <Navigate to={`/${portal}`} replace />

  const submit = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      const session = await api('/api/auth/login', { method: 'POST', body: { ...form, portal } })
      signIn(portal, session)
      navigate(location.state?.from || `/${portal}`, { replace: true })
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="panel-login">
      <div className="auth-box card">
        <h3>🎬 {TITLES[portal]}</h3>
        <Alert>{error}</Alert>
        <form onSubmit={submit}>
          <Field label="Username">
            <input required autoComplete="username" value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })} />
          </Field>
          <Field label="Password">
            <input type="password" required autoComplete="current-password" value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </Field>
          <button className="button button-wide">Sign in</button>
        </form>
        <p className="small"><Link to="/">← Back to the website</Link></p>
      </div>
    </div>
  )
}
