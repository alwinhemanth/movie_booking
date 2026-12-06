import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth.jsx'
import { Alert } from './common.jsx'

export default function SiteLayout() {
  const { sessions, signOut } = useAuth()
  const user = sessions.customer
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [query, setQuery] = useState(params.get('q') || '')
  // Something a page wants said on the page it sends the customer to (navigate(..., { state:
  // { notice } })). It stays until it is closed.
  const location = useLocation()
  const [notice, setNotice] = useState(null)

  useEffect(() => setQuery(params.get('q') || ''), [params])
  useEffect(() => {
    if (location.state?.notice) setNotice(location.state.notice)
  }, [location.state])

  const search = (e) => {
    e.preventDefault()
    const q = query.trim()
    if (q) navigate(`/movies?q=${encodeURIComponent(q)}`)
  }

  return (
    <div className="site">
      <header className="site-header">
        <div className="wrap header-row">
          <Link to="/" className="brand">
            🎬 Movie Booking
          </Link>
          <nav className="site-nav">
            <NavLink to="/" end>Home</NavLink>
            <NavLink to="/movies">Movies</NavLink>
            <NavLink to="/contact">Contact</NavLink>
          </nav>
          <div className="header-user">
            {user ? (
              <>
                <NavLink to="/bookings">{user.name} · My bookings</NavLink>
                <button type="button" className="link-button" onClick={() => { signOut('customer'); navigate('/') }}>
                  Logout
                </button>
              </>
            ) : (
              <>
                <NavLink to="/login">Login</NavLink>
                <NavLink to="/register" className="button button-small">Register</NavLink>
              </>
            )}
          </div>
        </div>
        <div className="search-bar">
          <form className="wrap search-form" onSubmit={search} role="search">
            <input
              type="search"
              placeholder="Search movies here…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search movies"
              required
            />
            <button type="submit" className="button">Search</button>
          </form>
        </div>
      </header>
      <main className="wrap site-main">
        <Alert kind="info" onClose={() => setNotice(null)}>{notice}</Alert>
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="wrap footer-row">
          <span>© {new Date().getFullYear()} Movie Booking</span>
          <span>
            <Link to="/theatre/login">Theatre login</Link> · <Link to="/admin/login">Admin login</Link>
          </span>
        </div>
      </footer>
    </div>
  )
}
