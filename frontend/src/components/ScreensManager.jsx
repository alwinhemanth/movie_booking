import { useMemo, useState } from 'react'
import { formatTime, rupees } from '../format.js'
import { Alert, Field } from './common.jsx'
import SeatMap from './SeatMap.jsx'

const ROW_LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
const NEW_SECTION = { name: '', price: '', rows: '', seats_per_row: '', aisles: '' }
const EMPTY_SCREEN = { screen_name: '', sections: [{ ...NEW_SECTION, name: 'Standard' }] }

const parseAisles = (text) =>
  text.split(/[\s,]+/).filter(Boolean).map(Number).filter((n) => Number.isInteger(n) && n > 0)

/** Same layout rules as the backend (app/seating.py), for the live preview. */
function previewLayout(sections) {
  const valid = sections.filter((s) => s.name && Number(s.rows) > 0 && Number(s.seats_per_row) > 0)
  const totalRows = valid.reduce((n, s) => n + Number(s.rows), 0)
  if (!valid.length || totalRows > ROW_LETTERS.length) return null
  let rowIndex = 0
  return valid.map((s) => {
    const aisles = new Set(parseAisles(s.aisles))
    const rows = Array.from({ length: Number(s.rows) }, () => {
      const label = ROW_LETTERS[totalRows - 1 - rowIndex++]
      let col = 0
      const seats = Array.from({ length: Number(s.seats_per_row) }, (_, i) => {
        col += 1
        const seat = { seat_id: `${label}${i + 1}`, number: i + 1, col, sold: false }
        if (aisles.has(i + 1)) col += 1
        return seat
      })
      return { label, seats }
    })
    return { name: s.name, price: Number(s.price) || 0, rows }
  })
}

/**
 * Screens of one theatre with their seat layouts and show times, plus forms to add both
 * (was add_theatre_2.php + get_screen_dtls.php + the save_* AJAX calls).
 * `onAddScreen(body)` and `onAddShowTime(screenId, body)` return promises.
 */
export default function ScreensManager({ screens, onAddScreen, onAddShowTime }) {
  const [screenForm, setScreenForm] = useState(EMPTY_SCREEN)
  const [timeForms, setTimeForms] = useState({})
  const [error, setError] = useState(null)
  const [openLayouts, setOpenLayouts] = useState(() => new Set())  // screens whose seat layout is shown
  const toggleLayout = (id) => setOpenLayouts((open) => {
    const next = new Set(open)
    if (!next.delete(id)) next.add(id)
    return next
  })
  const preview =useMemo(() => previewLayout(screenForm.sections), [screenForm.sections])
  const previewSeats = preview?.reduce((n, s) => n + s.rows.reduce((m, r) => m + r.seats.length, 0), 0) ?? 0

  const run = async (action) => {
    setError(null)
    try {
      await action()
      return true
    } catch (err) {
      setError(err.message)
      return false
    }
  }

  const setSection = (index, key) => (e) => setScreenForm((f) => ({
    ...f,
    sections: f.sections.map((s, i) => (i === index ? { ...s, [key]: e.target.value } : s)),
  }))
  const moveSection = (index, delta) => setScreenForm((f) => {
    const sections = [...f.sections]
    const [item] = sections.splice(index, 1)
    sections.splice(index + delta, 0, item)
    return { ...f, sections }
  })

  const addScreen = async (e) => {
    e.preventDefault()
    const body = {
      screen_name: screenForm.screen_name,
      sections: screenForm.sections.map((s) => ({
        name: s.name, price: Number(s.price), rows: Number(s.rows), seats_per_row: Number(s.seats_per_row),
        aisles: parseAisles(s.aisles),
      })),
    }
    if (await run(() => onAddScreen(body))) setScreenForm(EMPTY_SCREEN)
  }

  const addTime = async (e, screenId) => {
    e.preventDefault()
    if (await run(() => onAddShowTime(screenId, timeForm(screenId)))) {
      setTimeForms({ ...timeForms, [screenId]: { name: '', start_time: '' } })
    }
  }

  const timeForm = (id) => timeForms[id] || { name: '', start_time: '' }
  const setTime = (id, key) => (e) => setTimeForms({ ...timeForms, [id]: { ...timeForm(id), [key]: e.target.value } })

  return (
    <div>
      <Alert onClose={() => setError(null)}>{error}</Alert>
      {screens.length === 0 && <p className="muted">No screens yet. Add the first one below.</p>}
      {screens.map((s) => (
        <div key={s.screen_id} className="card screen-card">
          <div className="screen-head">
            <strong>{s.screen_name}</strong>
            <span className="muted">{s.seats} seats</span>
          </div>
          <div className="chips">
            {s.sections.map((sec) => (
              <span key={sec.name} className="chip chip-price">
                {sec.name} · {rupees(sec.price)} · {sec.rows} {sec.rows === 1 ? 'row' : 'rows'}, {sec.seats} seats
              </span>
            ))}
          </div>
          <div className="chips">
            {s.show_times.length === 0
              ? <span className="muted small">No show times added</span>
              : s.show_times.map((t) => (
                <span key={t.st_id} className="chip">{formatTime(t.start_time)} · {t.name}</span>
              ))}
          </div>
          <button type="button" className="button button-small button-ghost"
            aria-expanded={openLayouts.has(s.screen_id)} onClick={() => toggleLayout(s.screen_id)}>
            {openLayouts.has(s.screen_id) ? 'Hide seat layout' : 'View seat layout'}
          </button>
          {openLayouts.has(s.screen_id) && (
            <div className="layout-preview" style={{ marginBottom: 14 }}>
              <SeatMap sections={s.layout} selected={new Map()} readOnly />
            </div>
          )}
          <form className="inline-form" onSubmit={(e) => addTime(e, s.screen_id)}>
            <input placeholder="Show name (e.g. Matinee)" required maxLength={40}
              value={timeForm(s.screen_id).name} onChange={setTime(s.screen_id, 'name')} />
            <input type="time" required aria-label="Start time"
              value={timeForm(s.screen_id).start_time} onChange={setTime(s.screen_id, 'start_time')} />
            <button className="button button-small">Add show time</button>
          </form>
        </div>
      ))}

      <form className="card" onSubmit={addScreen}>
        <h4>Add screen</h4>
        <Field label="Screen name">
          <input required maxLength={110} value={screenForm.screen_name}
            onChange={(e) => setScreenForm({ ...screenForm, screen_name: e.target.value })} />
        </Field>

        <p className="small muted">
          Seat sections, from the back of the hall to the front (the front row becomes row A).
          Aisles: seat numbers followed by a gap, e.g. “3, 10”.
        </p>
        {screenForm.sections.map((sec, i) => (
          <fieldset key={i} className="section-editor">
            <legend>Section {i + 1}</legend>
            <div className="row">
              <Field label="Name"><input required maxLength={30} placeholder="Recliner" value={sec.name} onChange={setSection(i, 'name')} /></Field>
              <Field label="Price (₹)"><input type="number" min="1" required value={sec.price} onChange={setSection(i, 'price')} /></Field>
              <Field label="Rows"><input type="number" min="1" max="26" required value={sec.rows} onChange={setSection(i, 'rows')} /></Field>
              <Field label="Seats per row"><input type="number" min="1" max="40" required value={sec.seats_per_row} onChange={setSection(i, 'seats_per_row')} /></Field>
              <Field label="Aisles after"><input placeholder="e.g. 3, 10" value={sec.aisles} onChange={setSection(i, 'aisles')} /></Field>
            </div>
            <div className="row">
              <button type="button" className="button button-small button-ghost" disabled={i === 0} onClick={() => moveSection(i, -1)}>↑ Move back</button>
              <button type="button" className="button button-small button-ghost" disabled={i === screenForm.sections.length - 1} onClick={() => moveSection(i, 1)}>↓ Move front</button>
              {screenForm.sections.length > 1 && (
                <button type="button" className="button button-small button-danger"
                  onClick={() => setScreenForm((f) => ({ ...f, sections: f.sections.filter((_, j) => j !== i) }))}>
                  Remove section
                </button>
              )}
            </div>
          </fieldset>
        ))}
        <div className="row">
          <button type="button" className="button button-ghost"
            onClick={() => setScreenForm((f) => ({ ...f, sections: [...f.sections, { ...NEW_SECTION }] }))}>
            + Add section
          </button>
          <button className="button">Save screen ({previewSeats} seats)</button>
        </div>

        {preview && (
          <div className="layout-preview">
            <h4>Preview</h4>
            <SeatMap sections={preview} selected={new Map()} readOnly />
          </div>
        )}
      </form>
    </div>
  )
}
