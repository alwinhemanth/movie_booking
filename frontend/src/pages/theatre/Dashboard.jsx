import { Link } from 'react-router-dom'
import { useApi } from '../../api.js'
import { Loader } from '../../components/common.jsx'
import { formatTime } from '../../format.js'

/** Shows currently marked as running (was theatre/pages/index.php and todays_shows.php). */
export default function Dashboard() {
  const shows = useApi('/api/theatre/shows?running=true', { portal: 'theatre' })
  return (
    <section>
      <h2>Running shows</h2>
      <Loader state={shows}>
        {(items) => items.length === 0 ? (
          <p className="empty">No shows are running. Start one from <Link to="/theatre/shows">All shows</Link>.</p>
        ) : (
          <table className="table">
            <thead><tr><th>#</th><th>Screen</th><th>Show time</th><th>Movie</th></tr></thead>
            <tbody>
              {items.map((s, i) => (
                <tr key={s.show_id}>
                  <td>{i + 1}</td>
                  <td><span className="chip">{s.screen_name}</span></td>
                  <td>{formatTime(s.start_time)} ({s.show_name})</td>
                  <td>{s.movie_name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Loader>
    </section>
  )
}
