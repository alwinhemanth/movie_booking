import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, useApi } from '../../api.js'
import { useAuth } from '../../auth.jsx'
import { Alert, Field, Loader } from '../../components/common.jsx'

// What differs between logging in with an email address (/login/code) and with a phone
// number (/login/phone). Everything else on the page is shared.
const KINDS = {
  email: {
    title: 'Login with email ID',
    api: '/api/auth/email-code', // backend/app/login_codes.py
    field: 'email',
    off: 'Login codes by email are not set up on this site.',
    intro: (c) => `We’ll email you a ${c.digits}-digit code. No password needed, and if you’re new here it creates your account.`,
    send: 'Email me a code',
    enter: 'Enter the code sent to',
    codeLabel: 'Login code',
    resend: 'Send a new code',
    other: 'Use another email',
    clean: (typed) => typed.trim().toLowerCase(),
  },
  phone: {
    title: 'Login with phone number',
    api: '/api/auth/phone-code', // backend/app/phone_login.py
    field: 'phone',
    off: 'Logging in with a phone number is not set up on this site.',
    intro: (c) => `We’ll text a ${c.digits}-digit OTP to your mobile number. No password needed, and if you’re new here it creates your account.`,
    send: 'Send OTP',
    enter: 'Enter the OTP sent to',
    codeLabel: 'OTP',
    resend: 'Resend OTP',
    other: 'Use another number',
    clean: (typed) => typed,
  },
}

/** Ten digits from whatever was typed or pasted: "+91 98765 43210" and "098765 43210" both work. */
function mobileDigits(typed) {
  let digits = typed.replace(/\D/g, '')
  if (digits.length > 10 && digits.startsWith('91')) digits = digits.slice(2)
  else if (digits.length > 10 && digits.startsWith('0')) digits = digits.slice(1)
  return digits.slice(0, 10)
}

/**
 * Log in with a one-time code: step one asks where to send it (an email address, or a mobile
 * number for an OTP by text), step two takes the code. The first login for an address or a
 * number makes its account, so this is also a way to sign up.
 */
export default function CodeLogin({ kind = 'email' }) {
  const words = KINDS[kind]
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const next = location.state?.from || '/'
  const info = useApi(words.api)

  const [typed, setTyped] = useState((kind === 'email' && location.state?.email) || '')
  const [sentTo, setSentTo] = useState(null) // where the newest code went: { value, shown }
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
      const value = words.clean(typed)
      const sent = await api(`${words.api}/start`, { method: 'POST', body: { [words.field]: value } })
      setSentTo({ value, shown: sent.phone || value })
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
      const { notice, ...session } = await api(`${words.api}/verify`, {
        method: 'POST', body: { [words.field]: sentTo.value, code },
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
      <h3>{words.title}</h3>
      <Loader state={info}>
        {(codes) => !codes.enabled ? (
          <p className="muted">{words.off}</p>
        ) : (
          <>
            <Alert onClose={() => setError(null)}>{error}</Alert>
            <Alert kind="success" onClose={() => setMessage(null)}>{message}</Alert>
            {sentTo === null ? (
              <form onSubmit={sendCode}>
                <p className="muted">{words.intro(codes)}</p>
                {kind === 'phone' ? (
                  <Field label="Mobile number">
                    <span className="phone-input">
                      <span className="phone-prefix" aria-hidden="true">{codes.country_code}</span>
                      <input type="tel" inputMode="numeric" autoComplete="tel-national" required autoFocus
                        pattern="[6-9][0-9]{9}" title="A 10-digit mobile number, starting with 6, 7, 8 or 9" placeholder="98765 43210"
                        aria-label={`Mobile number, without ${codes.country_code}`}
                        value={typed} onChange={(e) => setTyped(mobileDigits(e.target.value))} />
                    </span>
                  </Field>
                ) : (
                  <Field label="Email">
                    <input type="email" autoComplete="email" required autoFocus maxLength={100} value={typed}
                      onChange={(e) => setTyped(e.target.value)} />
                  </Field>
                )}
                <button className="button button-wide" disabled={busy}>{busy ? 'Sending…' : words.send}</button>
              </form>
            ) : (
              <form onSubmit={logIn}>
                <p className="muted">
                  {words.enter} <strong>{sentTo.shown}</strong>. It works once and expires
                  in {codes.minutes} minutes.
                </p>
                <Field label={words.codeLabel}>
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
                    {wait > 0 ? `${words.resend} in ${wait}s` : words.resend}
                  </button>
                  <button type="button" className="link-button"
                    onClick={() => { setSentTo(null); setCode(''); setError(null); setMessage(null) }}>
                    {words.other}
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
