import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../../api.js'
import { useAuth } from '../../auth.jsx'
import { Alert, Field } from '../../components/common.jsx'
import SignInOptions from '../../components/SignInOptions.jsx'

const EMPTY = { name: '', age: '', gender: '', phone: '', email: '', password: '', confirm: '' }

export default function Register() {
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    if (form.password !== form.confirm) {
      setError('Passwords do not match')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const { confirm: _confirm, ...body } = form
      const session = await api('/api/auth/register', { method: 'POST', body: { ...body, age: Number(body.age) } })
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
      <h3>Register</h3>
      <Alert>{error}</Alert>
      <form onSubmit={submit}>
        <Field label="Name">
          <input required maxLength={50} pattern="[A-Za-z .]+" title="Letters and spaces only"
            value={form.name} onChange={set('name')} autoComplete="name" />
        </Field>
        <div className="row">
          <Field label="Age">
            <input type="number" min="1" max="120" required value={form.age} onChange={set('age')} />
          </Field>
          <Field label="Gender">
            <select required value={form.gender} onChange={set('gender')}>
              <option value="">Select</option>
              <option>Male</option>
              <option>Female</option>
              <option>Other</option>
            </select>
          </Field>
        </div>
        <Field label="Mobile number">
          <input required inputMode="numeric" pattern="[0-9]{10,12}" title="10 to 12 digits"
            value={form.phone} onChange={set('phone')} autoComplete="tel" />
        </Field>
        <Field label="Email">
          <input type="email" required value={form.email} onChange={set('email')} autoComplete="email" />
        </Field>
        <Field label="Password" hint="At least 7 characters">
          <input type="password" required minLength={7} value={form.password} onChange={set('password')}
            autoComplete="new-password" />
        </Field>
        <Field label="Confirm password">
          <input type="password" required minLength={7} value={form.confirm} onChange={set('confirm')}
            autoComplete="new-password" />
        </Field>
        <button className="button button-wide" disabled={busy}>{busy ? 'Creating account…' : 'Register'}</button>
      </form>
      <SignInOptions next={location.state?.from || '/'} email={form.email} />
      <p className="small">Already registered? <Link to="/login" state={location.state}>Login</Link></p>
    </div>
  )
}
