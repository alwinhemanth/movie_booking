import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, useApi } from '../../api.js'
import { Alert, Loader } from '../../components/common.jsx'
import { formatDate, formatTime } from '../../format.js'

/** All shows, with start/stop running and remove (was view_shows.php, change_running.php, stop_running.php). */
export default function Shows() {
  const shows = useApi('/api/theatre/shows', { portal: 'theatre' })
  const [status, setStatus] = useState({})

  const act = async (request, message) => {
    try {
      await request()
      setStatus({ ok: message })
      shows.reload()
    } catch (err) {
      setStatus({ error: err.message })
    }
  }

  const toggle = (s) => act(
    () => api(`/api/theatre/shows/${s.show_id}`, { portal: 'theatre', method: 'PATCH', body: { running: !s.running } }),
    'Running status updated',
  )
  const remove = (s) => {
    if (!window.confirm(`Remove the ${formatTime(s.start_time)} show of ${s.movie_name}?`)) return
    act(() => api(`/api/theatre/shows/${s.show_id}`, { portal: 'theatre', method: 'DELETE' }), 'Show removed')
  }

  return (
    <section>
      <div className="heading-row">
        <h2>All shows</h2>
        <Link to="/theatre/shows/new" className="button">Add show</Link>
      </div>
      <Alert kind="success" onClose={() => setStatus({})}>{status.ok}</Alert>
      <Alert onClose={() => setStatus({})}>{status.error}</Alert>
      <Loader state={shows}>
        {(items) => items.length === 0 ? <p className="empty">No shows added.</p> : (
          <table className="table">
            <thead><tr><th>Screen</th><th>Show time</th><th>Movie</th><th>From</th><th>Status</th><th /></tr></thead>
            <tbody>
              {items.map((s) => (
                <tr key={s.show_id}>
                  <td>{s.screen_name}</td>
                  <td>{formatTime(s.start_time)} ({s.show_name})</td>
                  <td>{s.movie_name}</td>
                  <td>{formatDate(s.start_date)}</td>
                  <td><span className={`badge ${s.running ? 'badge-confirmed' : ''}`}>{s.running ? 'Running' : 'Not running'}</span></td>
                  <td className="actions">
                    <button type="button" className={`button button-small ${s.running ? 'button-ghost' : ''}`} onClick={() => toggle(s)}>
                      {s.running ? 'Stop running' : 'Start running'}
                    </button>
                    <button type="button" className="button button-small button-danger" onClick={() => remove(s)}>Remove</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Loader>
    </section>
  )
}
