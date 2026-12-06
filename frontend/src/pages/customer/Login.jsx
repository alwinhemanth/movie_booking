import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../../api.js'
import { useAuth } from '../../auth.jsx'
import { Alert, Field } from '../../components/common.jsx'
import SignInOptions from '../../components/SignInOptions.jsx'

export default function Login() {
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ username: '', password: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const session = await api('/api/auth/login', { method: 'POST', body: { ...form, portal: 'customer' } })
      signIn('customer', session)
      navigate(location.state?.from || '/', { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-box card">
      <h3>Login</h3>
      <p className="muted">Sign in to book tickets.</p>
      <Alert>{error}</Alert>
      <form onSubmit={submit}>
        <Field label="Email">
          <input type="email" autoComplete="email" required value={form.username}
            onChange={(e) => setForm({ ...form, username: e.target.value })} />
        </Field>
        <Field label="Password">
          <input type="password" autoComplete="current-password" required value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </Field>
        <button className="button button-wide" disabled={busy}>{busy ? 'Signing in…' : 'Login'}</button>
      </form>
      <SignInOptions next={location.state?.from || '/'} email={form.username} />
      <p className="small">New here? <Link to="/register" state={location.state}>Register</Link></p>
    </div>
  )
}
