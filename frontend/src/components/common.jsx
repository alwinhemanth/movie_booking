import { useState } from 'react'
import { Link } from 'react-router-dom'
import { media } from '../api.js'

/** Splits `items` into pages of `perPage`. Returns the visible slice plus props for <Pagination>. */
export function usePaged(items, perPage) {
  const [page, setPage] = useState(1)
  const pages = Math.max(1, Math.ceil(items.length / perPage))
  const current = Math.min(page, pages) // stays valid if the list gets shorter
  return {
    visible: items.slice((current - 1) * perPage, current * perPage),
    pager: { page: current, pages, onChange: setPage },
  }
}

/** Prev / page numbers / Next. Renders nothing when everything fits on one page. */
export function Pagination({ page, pages, onChange, label }) {
  if (pages <= 1) return null
  return (
    <nav className="pagination" aria-label={label}>
      <button type="button" className="button button-small button-ghost"
        onClick={() => onChange(page - 1)} disabled={page === 1}>‹ Prev</button>
      {Array.from({ length: pages }, (_, i) => i + 1).map((n) => (
        <button key={n} type="button"
          className={`button button-small ${n === page ? '' : 'button-ghost'}`}
          aria-current={n === page ? 'page' : undefined}
          onClick={() => onChange(n)}>{n}</button>
      ))}
      <button type="button" className="button button-small button-ghost"
        onClick={() => onChange(page + 1)} disabled={page === pages}>Next ›</button>
    </nav>
  )
}

export function Alert({ kind = 'error', children, onClose }) {
  if (!children) return null
  return (
    <div className={`alert alert-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      <span>{children}</span>
      {onClose && (
        <button type="button" className="alert-close" onClick={onClose} aria-label="Dismiss">
          ×
        </button>
      )}
    </div>
  )
}

export function Loading({ what = 'Loading' }) {
  return <p className="muted">{what}…</p>
}

/** Shows loading / error states and renders children once data is ready. */
export function Loader({ state, children }) {
  if (state.loading && !state.data) return <Loading />
  if (state.error) return <Alert>{state.error}</Alert>
  if (!state.data) return null
  return children(state.data)
}

export function Poster({ movie, className = '' }) {
  return <img className={`poster ${className}`} src={media(movie.image)} alt={`${movie.movie_name} poster`} />
}

export function MovieCard({ movie }) {
  return (
    <Link to={`/movies/${movie.movie_id}`} className="movie-card">
      <Poster movie={movie} />
      <div className="movie-card-body">
        <h4>{movie.movie_name}</h4>
        <p className="muted small">{movie.cast}</p>
      </div>
    </Link>
  )
}

export function Field({ label, children, hint }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  )
}
