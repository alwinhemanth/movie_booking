import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApi } from '../api.js'
import { startSignIn } from '../oauth.js'
import { Alert } from './common.jsx'

function GoogleMark() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  )
}

/**
 * The other ways to sign in, under the login and register forms: "Login with phone number"
 * (an OTP by text) and "Login with email ID" (a code by email), both on
 * pages/customer/CodeLogin.jsx, and "Continue with Google". Each shows only when the site has
 * it set up (see backend/.env.example); with none, this draws nothing. `next` is the page to
 * open after signing in, and `email` is what the person has already typed, to save them typing
 * it again.
 */
export default function SignInOptions({ next = '/', email = '' }) {
  const providers = useApi('/api/auth/providers')
  const codes = useApi('/api/auth/email-code')
  const texts = useApi('/api/auth/phone-code')
  const [error, setError] = useState(null)
  const [leaving, setLeaving] = useState(false)

  // Coming back with the browser's Back button can bring this page back as it was left.
  useEffect(() => {
    const onShow = (e) => { if (e.persisted) setLeaving(false) }
    window.addEventListener('pageshow', onShow)
    return () => window.removeEventListener('pageshow', onShow)
  }, [])

  const byCode = Boolean(codes.data?.enabled)
  const byText = Boolean(texts.data?.enabled)
  const external = providers.data || []
  if (!byCode && !byText && external.length === 0) return null

  const start = async (provider) => {
    setError(null)
    setLeaving(true)
    try {
      await startSignIn(provider, next)
    } catch (err) {
      setError(err.message)
      setLeaving(false)
    }
  }

  return (
    <div className="oauth">
      <div className="oauth-divider">or</div>
      <Alert onClose={() => setError(null)}>{error}</Alert>
      {byText && (
        <Link to="/login/phone" state={{ from: next }} className="button button-ghost button-wide oauth-button">
          <span aria-hidden="true">📱</span> Login with phone number
        </Link>
      )}
      {byCode && (
        <Link to="/login/code" state={{ from: next, email }} className="button button-ghost button-wide oauth-button">
          <span aria-hidden="true">✉️</span> Login with email ID
        </Link>
      )}
      {external.map((provider) => (
        <button key={provider.issuer} type="button" className="button button-ghost button-wide oauth-button"
          disabled={leaving} onClick={() => start(provider)}>
          {provider.issuer === 'https://accounts.google.com' && <GoogleMark />}
          {leaving ? `Opening ${provider.name}…` : `Continue with ${provider.name}`}
        </button>
      ))}
    </div>
  )
}
