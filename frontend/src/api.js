import { useCallback, useEffect, useState } from 'react'

// One saved session per portal ("customer", "admin", "theatre"), so logging into one
// portal never logs you into another.
const SESSIONS_KEY = 'booking.sessions'

export function loadSessions() {
  try {
    return JSON.parse(localStorage.getItem(SESSIONS_KEY)) || {}
  } catch {
    return {}
  }
}

export function saveSessions(sessions) {
  localStorage.setItem(SESSIONS_KEY, JSON.stringify(sessions))
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

function errorMessage(data) {
  const detail = data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((e) => `${e.loc?.[e.loc.length - 1] ?? 'field'}: ${e.msg}`).join('; ')
  }
  return null
}

/**
 * Call the backend. `portal` picks which saved login to send; `body` is sent as JSON,
 * `form` (a FormData) as multipart.
 */
export async function api(path, { portal, method = 'GET', body, form } = {}) {
  const headers = {}
  const token = portal ? loadSessions()[portal]?.token : null
  if (token) headers.Authorization = `Bearer ${token}`

  let payload
  if (form) {
    payload = form
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }

  const res = await fetch(path, { method, headers, body: payload })
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    // Also when no token was saved: the page thinks it is logged in but is not, so send it to login.
    if (res.status === 401 && portal) {
      window.dispatchEvent(new CustomEvent('session-expired', { detail: portal }))
    }
    throw new ApiError(res.status, errorMessage(data) || `Request failed (${res.status})`)
  }
  return data
}

/** Load `path` on mount and whenever it changes. Pass a null path to skip. */
export function useApi(path, { portal } = {}) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(Boolean(path))
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (!path) {
      setLoading(false)
      return undefined
    }
    let live = true
    setLoading(true)
    setError(null)
    api(path, { portal })
      .then((d) => live && setData(d))
      .catch((e) => live && setError(e.message))
      .finally(() => live && setLoading(false))
    return () => {
      live = false
    }
  }, [path, portal, version])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  return { data, error, loading, reload, setData }
}

export const media = (path) => (path ? `/media/${path}` : '')
