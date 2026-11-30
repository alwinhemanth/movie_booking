import { useState } from 'react'
import { useApi } from '../../api.js'
import { Field, Loader } from '../../components/common.jsx'
import { formatDate, formatTime, todayIso } from '../../format.js'

/** Who booked a show time on a given day (was tickets.php + get_show.php + get_tickets.php). */
export default function Tickets() {
  const theatre = useApi('/api/theatre/me', { portal: 'theatre' })
  const [screenId, setScreenId] = useState('')
  const [showTimeId, setShowTimeId] = useState('')
  const [date, setDate] = useState(todayIso())
  const tickets = useApi(
    showTimeId ? `/api/theatre/tickets?show_time_id=${showTimeId}&on=${date}` : null,
    { portal: 'theatre' },
  )

  const screen = theatre.data?.screens.find((s) => String(s.screen_id) === screenId)
  const totalSeats = tickets.data?.tickets.reduce((sum, t) => sum + t.seats, 0) ?? 0

  return (
    <section>
      <h2>Tickets</h2>
      <Loader state={theatre}>
        {(t) => (
          <div className="card row">
            <Field label="Screen">
              <select value={screenId} onChange={(e) => { setScreenId(e.target.value); setShowTimeId('') }}>
                <option value="">Select screen</option>
                {t.screens.map((s) => <option key={s.screen_id} value={s.screen_id}>{s.screen_name}</option>)}
              </select>
            </Field>
            <Field label="Show">
              <select value={showTimeId} onChange={(e) => setShowTimeId(e.target.value)} disabled={!screen}>
                <option value="">Select show</option>
                {screen?.show_times.map((st) => (
                  <option key={st.st_id} value={st.st_id}>{formatTime(st.start_time)} · {st.name}</option>
                ))}
              </select>
            </Field>
            <Field label="Date">
              <input type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
            </Field>
          </div>
        )}
      </Loader>

      {showTimeId && (
        <Loader state={tickets}>
          {(data) => (
            <>
              <h3>{data.screen_name} · {data.show_name} · {formatDate(data.date)}</h3>
              {data.tickets.length === 0 ? <p className="empty">No bookings for this show.</p> : (
                <table className="table">
                  <thead><tr><th>#</th><th>Ticket ID</th><th>Movie</th><th>Viewer</th><th>Phone</th><th>Seats</th></tr></thead>
                  <tbody>
                    {data.tickets.map((tk, i) => (
                      <tr key={tk.ticket_id}>
                        <td>{i + 1}</td><td>{tk.ticket_id}</td><td>{tk.movie_name}</td>
                        <td>{tk.viewer_name}</td><td>{tk.phone}</td>
                        <td>{tk.seat_labels.length ? `${tk.seat_labels.join(', ')} (${tk.seats})` : tk.seats}</td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot><tr><th colSpan={5}>Total seats</th><th>{totalSeats}</th></tr></tfoot>
                </table>
              )}
            </>
          )}
        </Loader>
      )}
    </section>
  )
}
