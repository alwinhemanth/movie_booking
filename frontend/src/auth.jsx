import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { loadSessions, saveSessions } from './api.js'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [sessions, setSessions] = useState(loadSessions)

  // Start from what is saved, not from this tab's copy: another tab may have logged into a
  // different portal since this tab loaded, and saving a stale copy would log that portal out.
  const update = useCallback((change) => {
    const next = change({ ...loadSessions() })
    saveSessions(next)
    setSessions(next)
  }, [])

  // Follow logins and logouts made in other tabs.
  useEffect(() => {
    const onStorage = () => setSessions(loadSessions())
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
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
