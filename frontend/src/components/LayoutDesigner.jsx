import { useEffect, useMemo, useRef, useState } from 'react'
import { rupees } from '../format.js'
import { Alert, Field } from './common.jsx'
import { categoryColor } from './SeatMap.jsx'

// The same limits as the backend (app/schemas.py: LayoutIn).
const MAX_ROWS = 40
const MAX_COLS = 60
const MAX_CATEGORIES = 8
const MAX_SEATS = 1500
const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'

const emptyRow = (cols) => ({ label: '', cells: Array(cols).fill(null) })
const blankDesign = () => ({
  name: '',
  categories: [{ name: 'Standard', price: '' }],
  rows: Array.from({ length: 8 }, () => emptyRow(16)), // rows[0] is the back of the hall
})

/** A, B, ... Z, then AA, AB, ... for the n-th row from the front (0-based). */
const autoLabel = (n) => (n < 26 ? LETTERS[n] : LETTERS[Math.floor(n / 26) - 1] + LETTERS[n % 26])

/** The label of every row: its own if one was typed, else lettered from the front. Rows
 * without seats (walkways) get none. */
function rowLabels(rows) {
  const labels = Array(rows.length).fill('')
  let n = 0
  for (let r = rows.length - 1; r >= 0; r--) {
    if (!rows[r].cells.some((c) => c !== null)) continue
    labels[r] = rows[r].label.trim().toUpperCase() || autoLabel(n)
    n += 1
  }
  return labels
}

/** A saved screen (its `layout` blocks) as a design. Blocks narrower than the widest one are
 * centred, the way the seat map draws them. */
function designFromScreen(screen) {
  const categories = []
  for (const block of screen.layout) {
    for (const c of block.categories) categories[c.key] = { name: c.name, price: String(c.price) }
  }
  const width = (block) => Math.max(...block.rows.flatMap((r) => r.seats.map((s) => s.col)))
  const cols = Math.max(...screen.layout.map(width))
  const count = Math.max(...screen.layout.flatMap((b) => b.rows.map((r) => r.index))) + 1
  const rows = Array.from({ length: count }, () => emptyRow(cols))
  const saved = Array(count).fill('')
  for (const block of screen.layout) {
    const shift = Math.floor((cols - width(block)) / 2)
    for (const row of block.rows) {
      saved[row.index] = row.label
      for (const seat of row.seats) rows[row.index].cells[seat.col - 1 + shift] = seat.category
    }
  }
  // Keep a label as "typed" only where it differs from the automatic lettering.
  const auto = rowLabels(rows)
  rows.forEach((row, r) => { if (saved[r] !== auto[r]) row.label = saved[r] })
  return { name: screen.screen_name, categories, rows }
}

/** The request body for the backend, or a message saying what is wrong with the design. */
function toRequest(design) {
  const labels = rowLabels(design.rows)
  const used = design.rows.flatMap((row) => row.cells.flatMap((c, i) => (c === null ? [] : [i])))
  if (used.length === 0) return { problem: 'Add at least one seat to the grid.' }
  if (used.length > MAX_SEATS) return { problem: `A screen can have at most ${MAX_SEATS} seats.` }
  const firstCol = Math.min(...used)
  const firstRow = design.rows.findIndex((row) => row.cells.some((c) => c !== null))

  const rows = []
  design.rows.forEach((row, r) => {
    const seats = row.cells.flatMap((c, i) => (c === null ? [] : [{ col: i - firstCol + 1, category: c }]))
      .map((seat, n) => ({ number: n + 1, ...seat }))
    if (seats.length) rows.push({ label: labels[r], index: r - firstRow, seats })
  })
  const bad = rows.find((row) => !/^[A-Z0-9]{1,2}$/.test(row.label))
  if (bad) return { problem: `Row label “${bad.label}” must be one or two letters or digits.` }
  const repeated = rows.find((row, i) => rows.findIndex((other) => other.label === row.label) !== i)
  if (repeated) return { problem: `Two rows are labelled ${repeated.label}. Give each row a different label.` }

  return {
    body: {
      screen_name: design.name,
      layout: { categories: design.categories.map((c) => ({ name: c.name, price: Number(c.price) })), rows },
    },
  }
}

/**
 * Draw a screen's seats on a grid: pick a price category, then click or drag to place its seats.
 * Empty cells are aisles and gaps. `screen` is the saved screen being edited, or null for a new
 * one. `onSave(body)` returns a promise; `onCancel` closes an edit.
 */
export default function LayoutDesigner({ screen, onSave, onCancel }) {
  const [design, setDesign] = useState(() => (screen ? designFromScreen(screen) : blankDesign()))
  const [active, setActive] = useState(0) // the category being painted
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const stroke = useRef(null) // while the pointer is down: { value being set, last cell r, c }

  useEffect(() => {
    const end = () => { stroke.current = null }
    window.addEventListener('pointerup', end)
    window.addEventListener('pointercancel', end)
    return () => {
      window.removeEventListener('pointerup', end)
      window.removeEventListener('pointercancel', end)
    }
  }, [])

  const { rows, categories } = design
  const cols = rows[0].cells.length
  const labels = useMemo(() => rowLabels(rows), [rows])
  const counts = categories.map((_, k) => rows.reduce((n, row) => n + row.cells.filter((c) => c === k).length, 0))
  const total = counts.reduce((a, b) => a + b, 0)

  /** Set the given [row, column] cells to `value` (a category, or null for empty). */
  const setCells = (cells, value) => setDesign((d) => {
    const next = [...d.rows]
    for (const [r, c] of cells) {
      if (next[r].cells[c] === value) continue
      if (next[r] === d.rows[r]) next[r] = { ...d.rows[r], cells: [...d.rows[r].cells] }
      next[r].cells[c] = value
    }
    return next.some((row, i) => row !== d.rows[i]) ? { ...d, rows: next } : d
  })

  // Pressing on a seat of the active category starts erasing; anywhere else starts painting.
  const startStroke = (e, r, c) => {
    e.preventDefault()
    e.currentTarget.releasePointerCapture?.(e.pointerId) // let the drag reach the other cells
    stroke.current = { value: rows[r].cells[c] === active ? null : active, r, c }
    setCells([[r, c]], stroke.current.value)
  }
  // Fill the straight line from the last cell to this one, so a fast drag leaves no holes.
  const continueStroke = (r, c) => {
    const s = stroke.current
    if (!s || (s.r === r && s.c === c)) return
    const steps = Math.max(Math.abs(r - s.r), Math.abs(c - s.c))
    const line = Array.from({ length: steps }, (_, i) => [
      Math.round(s.r + ((r - s.r) * (i + 1)) / steps), Math.round(s.c + ((c - s.c) * (i + 1)) / steps)])
    setCells(line, s.value)
    stroke.current = { ...s, r, c }
  }
  const keyToggle = (e, r, c) => {
    if (e.key !== 'Enter' && e.key !== ' ') return
    e.preventDefault()
    setCells([[r, c]], rows[r].cells[c] === active ? null : active)
  }

  const resize = (rowCount, colCount) => setDesign((d) => {
    const nRows = Math.min(Math.max(rowCount || 1, 1), MAX_ROWS)
    const nCols = Math.min(Math.max(colCount || 1, 1), MAX_COLS)
    let next = d.rows.map((row) => ({
      ...row,
      cells: nCols <= row.cells.length ? row.cells.slice(0, nCols)
        : [...row.cells, ...Array(nCols - row.cells.length).fill(null)],
    }))
    // Rows are added and removed at the back, so the rows near the screen keep their letters.
    if (nRows > next.length) next = [...Array.from({ length: nRows - next.length }, () => emptyRow(nCols)), ...next]
    else next = next.slice(next.length - nRows)
    return { ...d, rows: next }
  })
  const fill = (value) => setDesign((d) => ({ ...d, rows: d.rows.map((row) => ({ ...row, cells: row.cells.map(() => value) })) }))
  const setLabel = (r, value) => setDesign((d) => ({
    ...d, rows: d.rows.map((row, i) => (i === r ? { ...row, label: value.replace(/[^A-Za-z0-9]/g, '').toUpperCase() } : row)),
  }))

  const setCategory = (k, key, value) => setDesign((d) => ({
    ...d, categories: d.categories.map((c, i) => (i === k ? { ...c, [key]: value } : c)),
  }))
  const addCategory = () => {
    setDesign((d) => ({ ...d, categories: [...d.categories, { name: '', price: '' }] }))
    setActive(categories.length)
  }
  const removeCategory = (k) => {
    if (counts[k] > 0 && !window.confirm(`Remove “${categories[k].name || 'this category'}” and its ${counts[k]} seats?`)) return
    setDesign((d) => ({
      ...d,
      categories: d.categories.filter((_, i) => i !== k),
      rows: d.rows.map((row) => ({ ...row, cells: row.cells.map((c) => (c === null || c === k ? null : c > k ? c - 1 : c)) })),
    }))
    setActive((a) => (a > k ? a - 1 : Math.min(a, categories.length - 2)))
  }

  const save = async (e) => {
    e.preventDefault()
    const { body, problem } = toRequest(design)
    if (problem) return setError(problem)
    setError(null)
    setBusy(true)
    try {
      await onSave(body)
      if (!screen) setDesign(blankDesign()) // an edit is closed by the parent instead
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card designer" onSubmit={save}>
      <h4>{screen ? `Edit ${screen.screen_name}` : 'Add screen'}</h4>
      <Field label="Screen name">
        <input required maxLength={110} value={design.name}
          onChange={(e) => setDesign({ ...design, name: e.target.value })} />
      </Field>

      <h5>Price categories</h5>
      {categories.map((c, k) => (
        <div key={k} className={`designer-category ${k === active ? 'active' : ''}`}>
          <label className="designer-pick" title="Place seats of this category">
            <input type="radio" name="active-category" checked={k === active} onChange={() => setActive(k)} />
            <i className="category-swatch" style={{ background: categoryColor(k) }} />
          </label>
          <input required maxLength={30} placeholder="Name, e.g. Recliner" aria-label={`Category ${k + 1} name`}
            value={c.name} onChange={(e) => setCategory(k, 'name', e.target.value)} onFocus={() => setActive(k)} />
          <input required type="number" min="1" max="100000" placeholder="Price (₹)" aria-label={`Category ${k + 1} price`}
            value={c.price} onChange={(e) => setCategory(k, 'price', e.target.value)} onFocus={() => setActive(k)} />
          <span className="small muted">{counts[k]} seats</span>
          {categories.length > 1 && (
            <button type="button" className="button button-small button-danger" onClick={() => removeCategory(k)}>Remove</button>
          )}
        </div>
      ))}
      {categories.length < MAX_CATEGORIES && (
        <button type="button" className="button button-small button-ghost" onClick={addCategory}>+ Add category</button>
      )}

      <h5>Seats</h5>
      <p className="small muted">
        Choose a category above, then click or drag on the grid to place its seats. Click or drag over
        seats of the chosen category to remove them. Leave cells empty for aisles, and a whole row
        empty for a walkway. Rows are lettered from the screen; type in a row’s box to give it your own label.
        {screen && ' Seats with upcoming bookings can’t be removed or relabelled.'}
      </p>
      <div className="row designer-tools">
        <Field label="Rows">
          <input type="number" min="1" max={MAX_ROWS} value={rows.length}
            onChange={(e) => resize(Number(e.target.value), cols)} />
        </Field>
        <Field label="Columns">
          <input type="number" min="1" max={MAX_COLS} value={cols}
            onChange={(e) => resize(rows.length, Number(e.target.value))} />
        </Field>
        <div className="field">
          <button type="button" className="button button-small button-ghost" onClick={() => fill(active)}>
            Fill grid with {categories[active]?.name || 'this category'}
          </button>
        </div>
        <div className="field">
          <button type="button" className="button button-small button-ghost" onClick={() => fill(null)}>Clear grid</button>
        </div>
      </div>

      <div className="designer-scroll">
        <div className="designer-grid" style={{ gridTemplateColumns: `34px repeat(${cols}, 22px)` }}>
          {rows.map((row, r) => {
            let number = 0
            return (
              <div key={r} className="designer-row">
                <input className="designer-label" maxLength={2} value={row.label} placeholder={labels[r]}
                  aria-label={`Label of row ${r + 1} from the back`} onChange={(e) => setLabel(r, e.target.value)} />
                {row.cells.map((cell, c) => {
                  if (cell !== null) number += 1
                  return (
                    <button key={c} type="button" className={`designer-cell ${cell === null ? '' : 'filled'}`}
                      style={cell === null ? undefined : { '--seat-color': categoryColor(cell) }}
                      aria-label={cell === null ? `Empty, row ${r + 1} column ${c + 1}`
                        : `Seat ${labels[r]}${number}, ${categories[cell].name}`}
                      // pointerover, not pointerenter: browsers can skip the "out" event that React
                      // builds pointerenter from when the cell under the pointer has just changed
                      onPointerDown={(e) => startStroke(e, r, c)} onPointerOver={() => continueStroke(r, c)}
                      onKeyDown={(e) => keyToggle(e, r, c)}>
                      {cell === null ? '' : number}
                    </button>
                  )
                })}
              </div>
            )
          })}
        </div>
        <div className="screen-marker" aria-hidden="true">
          <div className="screen-curve" />
          <span>Screen this way</span>
        </div>
      </div>

      <p className="small">
        <strong>{total} seats</strong>
        {categories.map((c, k) => (counts[k] ? ` · ${c.name || `Category ${k + 1}`}: ${counts[k]}${c.price ? ` at ${rupees(c.price)}` : ''}` : ''))}
      </p>
      <Alert onClose={() => setError(null)}>{error}</Alert>
      <div className="row">
        <button className="button" disabled={busy}>
          {busy ? 'Saving…' : screen ? `Save changes (${total} seats)` : `Save screen (${total} seats)`}
        </button>
        {screen && <button type="button" className="button button-ghost" onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  )
}
