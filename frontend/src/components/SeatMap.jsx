import { rupees } from '../format.js'

// One colour per price category, used where seats of different prices share a row.
const CATEGORY_COLORS = ['#2e9d5b', '#2f6fd0', '#b4690e', '#8a3fc7', '#c2185b', '#00838f', '#6d4c41', '#546e7a']
export const categoryColor = (key) => CATEGORY_COLORS[key % CATEGORY_COLORS.length]

/**
 * Seat layout for one show and date. `sections` are blocks of rows, drawn from the back of the
 * hall to the front, each centred; the screen is drawn below them. Every seat belongs to one of
 * its block's price categories. `selected` is a Map of seat_id -> {label, price}.
 * With `readOnly` the seats are drawn but can't be clicked (layout previews).
 */
export default function SeatMap({ sections, selected, onToggle, maxSeats = Infinity, readOnly = false }) {
  const full = selected.size >= maxSeats
  // Colour-code the categories only when some row mixes them; otherwise the headings say it all.
  const coloured = sections.some((block) =>
    block.rows.some((row) => new Set(row.seats.map((s) => s.category)).size > 1))
  return (
    <div className="seatmap" role="group" aria-label="Seat layout">
      {sections.map((block, i) => (
        <Block key={i} block={block} coloured={coloured} selected={selected} onToggle={onToggle}
          full={full} readOnly={readOnly} />
      ))}
      <div className="screen-marker" aria-hidden="true">
        <div className="screen-curve" />
        <span>Screen this way</span>
      </div>
    </div>
  )
}

function Block({ block, coloured, selected, onToggle, full, readOnly }) {
  const categories = new Map(block.categories.map((c) => [c.key, c]))
  const maxCol = Math.max(...block.rows.flatMap((r) => r.seats.map((s) => s.col)))

  // Lay the rows out one grid row each. A heading goes above each run of rows that share the
  // same price categories, and a skipped row index leaves an empty grid row (a walkway).
  const items = []
  let gridRow = 0
  let lastRun = null
  let lastIndex = null
  for (const row of block.rows) {
    const keys = [...new Set(row.seats.map((s) => s.category))].sort((a, b) => a - b)
    const run = keys.join(',')
    if (run !== lastRun) {
      if (lastRun !== null) gridRow += 1 // breathing space above a new heading
      gridRow += 1
      items.push(
        <h4 key={`title-${row.label}`} className="seat-run-title" style={{ gridRow, gridColumn: '1 / -1' }}>
          {keys.map((key) => (
            <span key={key}>
              {coloured && <i className="category-swatch" style={{ background: categoryColor(key) }} />}
              {rupees(categories.get(key).price)} {categories.get(key).name}
            </span>
          ))}
        </h4>,
      )
      lastRun = run
    } else if (row.index - lastIndex > 1) {
      gridRow += 1
    }
    gridRow += 1
    lastIndex = row.index
    items.push(
      <RowSeats key={row.label} row={row} gridRow={gridRow} categories={categories} coloured={coloured}
        selected={selected} onToggle={onToggle} full={full} readOnly={readOnly} />,
    )
  }

  return (
    <section className="seat-section">
      <div className="seat-grid" style={{ gridTemplateColumns: `var(--row-label) repeat(${maxCol}, var(--seat))` }}>
        {items}
      </div>
    </section>
  )
}

function RowSeats({ row, gridRow, categories, coloured, selected, onToggle, full, readOnly }) {
  return (
    <>
      <span className="row-label" style={{ gridRow, gridColumn: 1 }}>{row.label}</span>
      {row.seats.map((seat) => {
        const label = `${row.label}${seat.number}`
        const category = categories.get(seat.category)
        const style = { gridRow, gridColumn: seat.col + 1 }
        if (coloured) style['--seat-color'] = categoryColor(seat.category)
        if (readOnly) {
          return (
            <span key={seat.seat_id} className="seat" style={style}
              title={`${label} · ${category.name} · ${rupees(category.price)}`}>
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
            style={style}
            disabled={blocked}
            aria-pressed={isSelected}
            aria-label={`Seat ${label}, ${category.name} ${rupees(category.price)}${seat.sold ? ', sold' : ''}`}
            title={seat.sold ? `${label} · sold` : `${label} · ${category.name} · ${rupees(category.price)}`}
            onClick={() => onToggle({ seat_id: seat.seat_id, label, price: category.price })}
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
