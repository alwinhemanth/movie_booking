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

  const saveTrailer = async (m, e) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    try {
      await api(`/api/admin/movies/${m.movie_id}/trailer`, { portal: 'admin', method: 'PUT', form })
      setStatus({ ok: form.get('video_url').trim()
        ? `Trailer link saved for “${m.movie_name}”`
        : `Trailer link cleared for “${m.movie_name}”; the site will search YouTube instead` })
      movies.reload()
    } catch (err) {
      setStatus({ error: err.message })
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
                  {/* key: the field resets to the saved value after each reload */}
                  <form key={m.video_url} className="trailer-form" onSubmit={(e) => saveTrailer(m, e)}>
                    <input name="video_url" type="url" maxLength={200} defaultValue={m.video_url}
                      aria-label={`Trailer link for ${m.movie_name}`}
                      placeholder="Trailer link, e.g. https://www.youtube.com/watch?v=… (empty = YouTube search)" />
                    <button type="submit" className="button button-small button-ghost">Save link</button>
                  </form>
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
