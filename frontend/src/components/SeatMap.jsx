import { rupees } from '../format.js'

/**
 * Seat layout for one show and date. Sections run from the back of the hall to the front;
 * the screen is drawn below them. `selected` is a Map of seat_id -> {label, price}.
 * With `readOnly` the seats are drawn but can't be clicked (layout previews).
 */
export default function SeatMap({ sections, selected, onToggle, maxSeats = Infinity, readOnly = false }) {
  const full = selected.size >= maxSeats
  return (
    <div className="seatmap" role="group" aria-label="Seat layout">
      {sections.map((section) => {
        const maxCol = Math.max(...section.rows.flatMap((r) => r.seats.map((s) => s.col)))
        return (
          <section key={section.name} className="seat-section">
            <h4 className="seat-section-title">{rupees(section.price)} {section.name}</h4>
            <div className="seat-grid" style={{ gridTemplateColumns: `var(--row-label) repeat(${maxCol}, var(--seat))` }}>
              {section.rows.map((row, r) => (
                <RowSeats key={row.label} row={row} gridRow={r + 1} section={section}
                  selected={selected} onToggle={onToggle} full={full} readOnly={readOnly} />
              ))}
            </div>
          </section>
        )
      })}
      <div className="screen-marker" aria-hidden="true">
        <div className="screen-curve" />
        <span>Screen this way</span>
      </div>
    </div>
  )
}

function RowSeats({ row, gridRow, section, selected, onToggle, full, readOnly }) {
  return (
    <>
      <span className="row-label" style={{ gridRow, gridColumn: 1 }}>{row.label}</span>
      {row.seats.map((seat) => {
        const label = `${row.label}${seat.number}`
        if (readOnly) {
          return (
            <span key={seat.seat_id} className="seat" style={{ gridRow, gridColumn: seat.col + 1 }} title={label}>
              {seat.number}
            </span>
          )
        }
        const isSelected = selected.has(seat.seat_id)
        const blocked = seat.sold || (full && !isSelected)
        return (
          <button
            key={seat.seat_id}
            type="button"
            className={`seat ${seat.sold ? 'seat-sold' : ''} ${isSelected ? 'seat-selected' : ''}`}
            style={{ gridRow, gridColumn: seat.col + 1 }}
            disabled={blocked}
            aria-pressed={isSelected}
            aria-label={`Seat ${label}, ${section.name} ${rupees(section.price)}${seat.sold ? ', sold' : ''}`}
            title={seat.sold ? `${label} · sold` : `${label} · ${section.name} · ${rupees(section.price)}`}
            onClick={() => onToggle({ seat_id: seat.seat_id, label, price: section.price })}
          >
            {seat.number}
          </button>
        )
      })}
    </>
  )
}

export function SeatLegend() {
  return (
    <div className="seat-legend">
      <span><i className="seat seat-demo" /> Available</span>
      <span><i className="seat seat-demo seat-selected" /> Selected</span>
      <span><i className="seat seat-demo seat-sold" /> Sold</span>
    </div>
  )
}
