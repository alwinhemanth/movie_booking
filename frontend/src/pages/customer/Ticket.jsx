import { Link, useLocation, useParams } from 'react-router-dom'
import { useApi } from '../../api.js'
import { Alert, Loader } from '../../components/common.jsx'
import { formatDate, formatTime, rupees } from '../../format.js'

/** The e-ticket (was paymentreceipt.php). Every detail now comes from the booking itself. */
export default function Ticket() {
  const { bookId } = useParams()
  const location = useLocation()
  const booking = useApi(`/api/bookings/${bookId}`, { portal: 'customer' })

  return (
    <section>
      <Alert kind="success">{location.state?.flash}</Alert>
      <Loader state={booking}>
        {(b) => (
          <>
            <div className={`ticket ${b.status === 'cancelled' ? 'ticket-cancelled' : ''}`}>
              <div className="ticket-main">
                <div className="small muted">{b.theatre_name}, {b.theatre_place}</div>
                <h2>{b.movie_name}</h2>
                <div className="ticket-facts">
                  <div><span>Date</span><strong>{formatDate(b.ticket_date)}</strong></div>
                  <div><span>Time</span><strong>{formatTime(b.start_time)}</strong></div>
                  <div><span>Screen</span><strong>{b.screen_name}</strong></div>
                  <div><span>Show</span><strong>{b.show_name}</strong></div>
                  <div><span>Amount</span><strong>{rupees(b.amount)}</strong></div>
                  <div><span>Booked on</span><strong>{formatDate(b.booked_on)}</strong></div>
                </div>
              </div>
              <div className="ticket-stub">
                <span>{b.seats} {b.seats === 1 ? 'Seat' : 'Seats'}</span>
                <strong className={b.seat_labels.length ? 'ticket-seat-labels' : 'ticket-seats'}>
                  {b.seat_labels.length ? b.seat_labels.join(', ') : b.seats}
                </strong>
                <span>Booking ID</span>
                <strong>{b.ticket_id}</strong>
                {b.status === 'cancelled' && <span className="badge badge-cancelled">Cancelled</span>}
              </div>
            </div>
            <div className="row no-print">
              <Link to="/bookings" className="button button-ghost">My bookings</Link>
              <button type="button" className="button" onClick={() => window.print()}>Print ticket</button>
            </div>
          </>
        )}
      </Loader>
    </section>
  )
}
