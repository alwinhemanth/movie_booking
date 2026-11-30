import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { api, useApi } from '../../api.js'
import { Alert, Loader } from '../../components/common.jsx'
import { formatDate, formatTime, rupees } from '../../format.js'

export default function MyBookings() {
  const location = useLocation()
  const bookings = useApi('/api/bookings', { portal: 'customer' })
  const [message, setMessage] = useState(location.state?.flash || null)
  const [error, setError] = useState(null)

  const cancel = async (b) => {
    if (!window.confirm(`Cancel booking ${b.ticket_id} for ${b.movie_name}?`)) return
    setError(null)
    try {
      await api(`/api/bookings/${b.book_id}/cancel`, { portal: 'customer', method: 'POST' })
      setMessage('Booking cancelled successfully')
      bookings.reload()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section>
      <h3 className="section-title">My bookings</h3>
      <Alert kind="success" onClose={() => setMessage(null)}>{message}</Alert>
      <Alert onClose={() => setError(null)}>{error}</Alert>
      <Loader state={bookings}>
        {(items) =>
          items.length === 0 ? (
            <div className="empty">
              <p>No previous bookings.</p>
              <Link to="/movies" className="button">Browse movies</Link>
            </div>
          ) : (
            <div className="table-scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th>Booking ID</th><th>Movie</th><th>Theatre</th><th>Screen</th><th>Show</th>
                    <th>Date</th><th>Seats</th><th>Amount</th><th>Status</th><th />
                  </tr>
                </thead>
                <tbody>
                  {items.map((b) => (
                    <tr key={b.book_id} className={b.status === 'cancelled' ? 'dimmed' : ''}>
                      <td>{b.ticket_id}</td>
                      <td>{b.movie_name}</td>
                      <td>{b.theatre_name}</td>
                      <td>{b.screen_name}</td>
                      <td>{formatTime(b.start_time)} ({b.show_name})</td>
                      <td>{formatDate(b.ticket_date)}</td>
                      <td>{b.seat_labels.length ? b.seat_labels.join(', ') : b.seats}</td>
                      <td>{rupees(b.amount)}</td>
                      <td><span className={`badge badge-${b.status}`}>{b.status}</span></td>
                      <td className="actions">
                        <Link to={`/bookings/${b.book_id}`}>View ticket</Link>
                        {b.can_cancel && (
                          <button type="button" className="link-button danger" onClick={() => cancel(b)}>Cancel</button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        }
      </Loader>
    </section>
  )
}
