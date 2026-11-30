import { useState } from 'react'
import { api, useApi } from '../../api.js'
import { Alert, Loader, Poster } from '../../components/common.jsx'
import { formatDate } from '../../format.js'

export default function AdminMovies() {
  const movies = useApi('/api/admin/movies', { portal: 'admin' })
  const [status, setStatus] = useState({})
  const [uploading, setUploading] = useState(null)

  const remove = async (m) => {
    if (!window.confirm(`Remove "${m.movie_name}"? Its shows will stop; existing bookings are kept.`)) return
    try {
      await api(`/api/admin/movies/${m.movie_id}`, { portal: 'admin', method: 'DELETE' })
      setStatus({ ok: 'Movie removed successfully' })
      movies.reload()
    } catch (err) {
      setStatus({ error: err.message })
    }
  }

  const changePoster = async (m, file) => {
    if (!file) return
    const form = new FormData()
    form.append('image', file)
    setUploading(m.movie_id)
    try {
      await api(`/api/admin/movies/${m.movie_id}/poster`, { portal: 'admin', method: 'PUT', form })
      setStatus({ ok: `Poster updated for “${m.movie_name}”` })
      movies.reload()
    } catch (err) {
      setStatus({ error: err.message })
    } finally {
      setUploading(null)
    }
  }

  return (
    <section>
      <h2>Movies</h2>
      <Alert kind="success" onClose={() => setStatus({})}>{status.ok}</Alert>
      <Alert onClose={() => setStatus({})}>{status.error}</Alert>
      <Loader state={movies}>
        {(items) => items.length === 0 ? <p className="empty">No movies.</p> : (
          <ul className="row-list">
            {items.map((m) => (
              <li key={m.movie_id}>
                <Poster movie={m} className="thumb" />
                <div className="grow">
                  <strong>{m.movie_name}</strong>
                  <div className="small muted">{m.cast} · {formatDate(m.release_date)}</div>
                </div>
                <label className="button button-small button-ghost file-button">
                  {uploading === m.movie_id ? 'Uploading…' : 'Change poster'}
                  <input type="file" accept="image/jpeg,image/png,image/gif,image/webp" hidden
                    disabled={uploading !== null}
                    onChange={(e) => { changePoster(m, e.target.files[0]); e.target.value = '' }} />
                </label>
                <button type="button" className="button button-small button-danger" onClick={() => remove(m)}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </Loader>
    </section>
  )
}
