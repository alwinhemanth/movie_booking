import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, useApi } from '../../api.js'
import { useAuth } from '../../auth.jsx'
import { Alert, Field, Loader } from '../../components/common.jsx'

/**
 * /login/code: log in with a one-time code sent by email (backend/app/login_codes.py).
 * Step one asks for the address and emails the code; step two takes the code. The first login
 * for an address makes its account, so this is also a way to sign up.
 */
export default function CodeLogin() {
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const next = location.state?.from || '/'
  const info = useApi('/api/auth/email-code')

  const [email, setEmail] = useState(location.state?.email || '')
  const [sentTo, setSentTo] = useState(null) // the address the newest code went to
  const [code, setCode] = useState('')
  const [wait, setWait] = useState(0) // seconds until another code can be asked for
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (wait <= 0) return undefined
    const timer = setTimeout(() => setWait((s) => s - 1), 1000)
    return () => clearTimeout(timer)
  }, [wait])

  const sendCode = async (e) => {
    e?.preventDefault()
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const address = email.trim().toLowerCase()
      const sent = await api('/api/auth/email-code/start', { method: 'POST', body: { email: address } })
      setSentTo(address)
      setCode('')
      setMessage(sent.message)
      setWait(info.data.resend_seconds)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const logIn = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const { notice, ...session } = await api('/api/auth/email-code/verify', {
        method: 'POST', body: { email: sentTo, code },
      })
      signIn('customer', session)
      navigate(next, { replace: true, state: notice ? { notice } : undefined })
    } catch (err) {
      setError(err.message)
      setCode('')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-box card">
      <h3>Login with email ID</h3>
      <Loader state={info}>
        {(codes) => !codes.enabled ? (
          <p className="muted">Login codes by email are not set up on this site.</p>
        ) : (
          <>
            <Alert onClose={() => setError(null)}>{error}</Alert>
            <Alert kind="success" onClose={() => setMessage(null)}>{message}</Alert>
            {sentTo === null ? (
              <form onSubmit={sendCode}>
                <p className="muted">
                  We’ll email you a {codes.digits}-digit code. No password needed, and if you’re new here it
                  creates your account.
                </p>
                <Field label="Email">
                  <input type="email" autoComplete="email" required autoFocus maxLength={100} value={email}
                    onChange={(e) => setEmail(e.target.value)} />
                </Field>
                <button className="button button-wide" disabled={busy}>{busy ? 'Sending…' : 'Email me a code'}</button>
              </form>
            ) : (
              <form onSubmit={logIn}>
                <p className="muted">
                  Enter the code sent to <strong>{sentTo}</strong>. It works once and expires
                  in {codes.minutes} minutes.
                </p>
                <Field label="Login code">
                  <input className="code-input" required autoFocus inputMode="numeric" autoComplete="one-time-code"
                    pattern={`[0-9]{${codes.digits}}`} maxLength={codes.digits} title={`${codes.digits} digits`}
                    placeholder={'•'.repeat(codes.digits)} value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
                </Field>
                <button className="button button-wide" disabled={busy || code.length !== codes.digits}>
                  {busy ? 'Checking…' : 'Log in'}
                </button>
                <p className="small code-actions">
                  <button type="button" className="link-button" disabled={busy || wait > 0} onClick={() => sendCode()}>
                    {wait > 0 ? `Send a new code in ${wait}s` : 'Send a new code'}
                  </button>
                  <button type="button" className="link-button"
                    onClick={() => { setSentTo(null); setCode(''); setError(null); setMessage(null) }}>
                    Use another email
                  </button>
                </p>
              </form>
            )}
          </>
        )}
      </Loader>
      <p className="small"><Link to="/login" state={{ from: next }}>Log in with a password instead</Link></p>
    </div>
  )
}
