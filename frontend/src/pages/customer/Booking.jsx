import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, useApi } from '../../api.js'
import { Alert, Field, Loader } from '../../components/common.jsx'
import SeatMap, { SeatLegend } from '../../components/SeatMap.jsx'
import { formatDate, formatDay, formatTime, rupees } from '../../format.js'

const DEMO_OTP_HINT = 'Demo payment: enter 123456'

export default function Booking() {
  const { showId } = useParams()
  const [params, setParams] = useSearchParams()
  const show = useApi(`/api/shows/${showId}`)

  return (
    <Loader state={show}>
      {(s) => {
        const requested = params.get('date')
        const date = s.dates.some((d) => d.date === requested) ? requested
          : (s.dates.find((d) => d.seats_left > 0) || s.dates[0])?.date
        return (
          <BookingFlow
            key={`${showId}-${date}`}
            show={s}
            date={date}
            onDate={(d) => setParams({ date: d }, { replace: true })}
            reloadShow={show.reload}
          />
        )
      }}
    </Loader>
  )
}

function BookingFlow({ show, date, onDate, reloadShow }) {
  const navigate = useNavigate()
  const seats = useApi(date ? `/api/shows/${show.show_id}/seats?on=${date}` : null)
  const [selected, setSelected] = useState(() => new Map())
  const [step, setStep] = useState('seats') // seats -> card -> otp
  const [card, setCard] = useState({ name: '', number: '', expiry: '', cvv: '' })
  const [otp, setOtp] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const chosen = useMemo(() => [...selected.values()], [selected])
  const amount = chosen.reduce((sum, seat) => sum + seat.price, 0)
  const labels = chosen.map((seat) => seat.label).join(', ')

  // Drop selections that became sold when the map reloads (e.g. after a clash).
  useEffect(() => {
    if (!seats.data) return
    const sold = new Set(seats.data.sections.flatMap((sec) => sec.rows.flatMap((r) => r.seats))
      .filter((seat) => seat.sold).map((seat) => seat.seat_id))
    setSelected((prev) => {
      const next = new Map([...prev].filter(([id]) => !sold.has(id)))
      return next.size === prev.size ? prev : next
    })
  }, [seats.data])

  const toggle = (seat) => {
    setError(null)
    setSelected((prev) => {
      const next = new Map(prev)
      if (next.has(seat.seat_id)) next.delete(seat.seat_id)
      else if (next.size < show.max_seats) next.set(seat.seat_id, seat)
      return next
    })
  }

  const confirm = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      // Card details stay in the browser: this is a payment simulation.
      const booking = await api('/api/bookings', {
        portal: 'customer',
        method: 'POST',
        body: { show_id: show.show_id, ticket_date: date, seat_ids: [...selected.keys()], otp },
      })
      navigate(`/bookings/${booking.book_id}`, { state: { flash: 'Booking successfully completed' } })
    } catch (err) {
      setError(err.message)
      if (err.status === 409) {
        setStep('seats')
        seats.reload()
        reloadShow()
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="booking">
      <header className="booking-head">
        <div>
          <h2>{show.movie.movie_name}</h2>
          <p className="muted">
            {show.theatre.name}, {show.theatre.place} · {show.screen.screen_name}
            {date && <> · {formatDate(date)}</>} · {formatTime(show.show_time.start_time)}
          </p>
        </div>
        <Link to={`/movies/${show.movie.movie_id}`} className="button button-ghost button-small">Change theatre</Link>
      </header>

      <Alert onClose={() => setError(null)}>{error}</Alert>

      {step === 'seats' && (
        <>
          <div className="chip-bar" aria-label="Show times">
            {show.other_shows.map((o) => (
              <Link key={o.show_id} to={`/book/${o.show_id}${date ? `?date=${date}` : ''}`}
                className={`time-chip ${o.show_id === show.show_id ? 'active' : ''}`}
                aria-current={o.show_id === show.show_id ? 'true' : undefined}>
                {formatTime(o.start_time)}
                <span>{o.name}</span>
              </Link>
            ))}
          </div>

          {show.dates.length === 0 ? (
            <p className="empty">Booking is closed for this show.</p>
          ) : (
            <>
              <div className="date-picker" role="radiogroup" aria-label="Date">
                {show.dates.map((d) => (
                  <button key={d.date} type="button" role="radio" aria-checked={d.date === date}
                    className={`date-chip ${d.date === date ? 'active' : ''}`}
                    disabled={d.seats_left === 0} onClick={() => onDate(d.date)}>
                    <span>{formatDay(d.date)}</span>
                    <span className="small">{d.seats_left === 0 ? 'House full' : `${d.seats_left} left`}</span>
                  </button>
                ))}
              </div>

              <Loader state={seats}>
                {(map) => (
                  <>
                    <SeatMap sections={map.sections} selected={selected} onToggle={toggle} maxSeats={show.max_seats} />
                    <SeatLegend />
                  </>
                )}
              </Loader>

              <div className={`pay-bar ${chosen.length ? 'visible' : ''}`}>
                <div>
                  <strong>{chosen.length} {chosen.length === 1 ? 'ticket' : 'tickets'}</strong>
                  <span className="muted"> · {labels || 'Pick your seats'}</span>
                  {chosen.length >= show.max_seats && (
                    <div className="small muted">You can book up to {show.max_seats} seats at a time.</div>
                  )}
                </div>
                <button type="button" className="button" disabled={!chosen.length} onClick={() => setStep('card')}>
                  Pay {rupees(amount)}
                </button>
              </div>
            </>
          )}
        </>
      )}

      {step !== 'seats' && (
        <div className="booking-grid">
          <table className="table summary">
            <tbody>
              <tr><th>Theatre</th><td>{show.theatre.name}, {show.theatre.place}</td></tr>
              <tr><th>Screen</th><td>{show.screen.screen_name}</td></tr>
              <tr><th>Show</th><td>{formatDate(date)}, {formatTime(show.show_time.start_time)} ({show.show_time.name})</td></tr>
              <tr><th>Seats</th><td>{labels}</td></tr>
              {chosen.map((seat) => (
                <tr key={seat.seat_id} className="small"><th>Seat {seat.label}</th><td>{rupees(seat.price)}</td></tr>
              ))}
              <tr className="total"><th>Amount</th><td>{rupees(amount)}</td></tr>
            </tbody>
          </table>

          <div className="card">
            {step === 'card' && (
              <form onSubmit={(e) => { e.preventDefault(); setStep('otp') }}>
                <h3>Payment</h3>
                <p className="notice">Demo payment. Card details are not sent or stored, and no money is charged.</p>
                <Field label="Name on card">
                  <input value={card.name} required pattern="[A-Za-z ]+" title="Letters and spaces only"
                    onChange={(e) => setCard({ ...card, name: e.target.value })} />
                </Field>
                <Field label="Card number">
                  <input value={card.number} required inputMode="numeric" pattern="[0-9]{16}"
                    title="16 digit card number" autoComplete="off"
                    onChange={(e) => setCard({ ...card, number: e.target.value.replace(/\s/g, '') })} />
                </Field>
                <div className="row">
                  <Field label="Expiry">
                    <input type="month" value={card.expiry} required min={new Date().toISOString().slice(0, 7)}
                      onChange={(e) => setCard({ ...card, expiry: e.target.value })} />
                  </Field>
                  <Field label="CVV">
                    <input value={card.cvv} required inputMode="numeric" pattern="[0-9]{3}" title="3 digits"
                      autoComplete="off" type="password"
                      onChange={(e) => setCard({ ...card, cvv: e.target.value })} />
                  </Field>
                </div>
                <div className="row">
                  <button type="button" className="button button-ghost" onClick={() => setStep('seats')}>Change seats</button>
                  <button className="button">Make payment</button>
                </div>
              </form>
            )}

            {step === 'otp' && (
              <form onSubmit={confirm}>
                <h3>Authenticate payment</h3>
                <p>Paying {rupees(amount)} with card ending {card.number.slice(-4)}.</p>
                <Field label="One-time password (OTP)" hint={DEMO_OTP_HINT}>
                  <input value={otp} required inputMode="numeric" pattern="[0-9]{6}" maxLength={6}
                    autoComplete="one-time-code" title="6 digit OTP" onChange={(e) => setOtp(e.target.value)} />
                </Field>
                <div className="row">
                  <button type="button" className="button button-ghost" onClick={() => setStep('card')}>Back</button>
                  <button className="button" disabled={busy}>{busy ? 'Processing…' : 'Confirm booking'}</button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
