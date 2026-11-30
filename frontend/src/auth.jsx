import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { loadSessions, saveSessions } from './api.js'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [sessions, setSessions] = useState(loadSessions)

  const update = useCallback((change) => {
    setSessions((prev) => {
      const next = change({ ...prev })
      saveSessions(next)
      return next
    })
  }, [])

  const signIn = useCallback((portal, session) => update((s) => ({ ...s, [portal]: session })), [update])
  const signOut = useCallback(
    (portal) =>
      update((s) => {
        delete s[portal]
        return s
      }),
    [update],
  )

  useEffect(() => {
    const onExpired = (e) => signOut(e.detail)
    window.addEventListener('session-expired', onExpired)
    return () => window.removeEventListener('session-expired', onExpired)
  }, [signOut])

  return <AuthContext.Provider value={{ sessions, signIn, signOut }}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)

export const loginPath = (portal) => (portal === 'customer' ? '/login' : `/${portal}/login`)

export function RequireAuth({ portal, children }) {
  const { sessions } = useAuth()
  const location = useLocation()
  if (!sessions[portal]) {
    return <Navigate to={loginPath(portal)} replace state={{ from: location.pathname + location.search }} />
  }
  return children
}
