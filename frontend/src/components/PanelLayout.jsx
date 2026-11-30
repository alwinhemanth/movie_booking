import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { loginPath, useAuth } from '../auth.jsx'

const NAV = {
  admin: {
    title: 'Admin',
    links: [
      ['/admin', 'Movies'],
      ['/admin/theatres', 'Theatres', true],
      ['/admin/theatres/new', 'Add theatre'],
      ['/admin/news', 'Upcoming movies'],
      ['/admin/messages', 'Messages'],
    ],
  },
  theatre: {
    title: 'Theatre',
    links: [
      ['/theatre', 'Running shows'],
      ['/theatre/shows', 'All shows'],
      ['/theatre/shows/new', 'Add show'],
      ['/theatre/movies/new', 'Add movie'],
      ['/theatre/screens', 'Screens & times'],
      ['/theatre/tickets', 'Tickets'],
    ],
  },
}

export default function PanelLayout({ portal }) {
  const { sessions, signOut } = useAuth()
  const navigate = useNavigate()
  const { title, links } = NAV[portal]

  return (
    <div className="panel">
      <aside className="panel-sidebar">
        <div className="panel-brand">🎬 {title}</div>
        <nav>
          {links.map(([to, label, matchChildren]) => (
            <NavLink key={to} to={to} end={!matchChildren}>
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="panel-main">
        <header className="panel-topbar">
          <span>{sessions[portal]?.name}</span>
          <button
            type="button"
            className="button button-small button-ghost"
            onClick={() => {
              signOut(portal)
              navigate(loginPath(portal))
            }}
          >
            Logout
          </button>
        </header>
        <div className="panel-content">
          <Outlet />
        </div>
      </div>
    </div>
  )
}
