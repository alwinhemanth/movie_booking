import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../../auth.jsx'
import { Alert, Loading } from '../../components/common.jsx'
import { finishSignIn } from '../../oauth.js'

/** /login/callback: where the sign-in provider sends the browser back. Finishes the sign-in
 * and moves on to the page the customer was heading for. */
export default function OAuthCallback() {
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState(null)

  useEffect(() => {
    let live = true
    finishSignIn(window.location.search)
      .then(({ session, next }) => {
        if (!live) return
        signIn('customer', session)
        navigate(next, { replace: true }) // also takes the one-time code out of the address bar
      })
      .catch((err) => live && setError(err.message))
    return () => {
      live = false
    }
  }, [signIn, navigate])

  return (
    <div className="auth-box card">
      <h3>Signing in</h3>
      {error ? (
        <>
          <Alert>{error}</Alert>
          <p className="small"><Link to="/login">Back to login</Link></p>
        </>
      ) : (
        <Loading what="Finishing your sign-in" />
      )}
    </div>
  )
}
