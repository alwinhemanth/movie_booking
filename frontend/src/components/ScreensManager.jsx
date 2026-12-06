import { useEffect, useRef, useState } from 'react'
import { formatTime, rupees } from '../format.js'
import { Alert } from './common.jsx'
import LayoutDesigner from './LayoutDesigner.jsx'
import SeatMap from './SeatMap.jsx'

/**
 * Screens of one theatre with their seat layouts and show times, plus the layout designer to add
 * a screen or edit a saved one (was add_theatre_2.php + get_screen_dtls.php + the save_* AJAX calls).
 * `onAddScreen(body)`, `onUpdateScreen(screenId, body)` and `onAddShowTime(screenId, body)`
 * return promises.
 */
export default function ScreensManager({ screens, onAddScreen, onUpdateScreen, onAddShowTime }) {
  const [timeForms, setTimeForms] = useState({})
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)
  const [editingId, setEditingId] = useState(null)
  const editing = screens.find((s) => s.screen_id === editingId) || null
  const designerRef = useRef(null)
  const [openLayouts, setOpenLayouts] = useState(() => new Set()) // screens whose seat layout is shown
  const toggleLayout = (id) => setOpenLayouts((open) => {
    const next = new Set(open)
    if (!next.delete(id)) next.add(id)
    return next
  })

  useEffect(() => {
    if (editingId !== null) designerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [editingId])

  const saveScreen = async (body) => {
    setNotice(null)
    if (editing) {
      await onUpdateScreen(editing.screen_id, body)
      setEditingId(null)
      setNotice(`${body.screen_name} was updated.`)
    } else {
      await onAddScreen(body)
      setNotice(`${body.screen_name} was added. Add its show times on its card.`)
    }
  }

  const addTime = async (e, screenId) => {
    e.preventDefault()
    setError(null)
    try {
      await onAddShowTime(screenId, timeForm(screenId))
      setTimeForms({ ...timeForms, [screenId]: { name: '', start_time: '' } })
    } catch (err) {
      setError(err.message)
    }
  }

  const timeForm = (id) => timeForms[id] || { name: '', start_time: '' }
  const setTime = (id, key) => (e) => setTimeForms({ ...timeForms, [id]: { ...timeForm(id), [key]: e.target.value } })

  return (
    <div>
      <Alert onClose={() => setError(null)}>{error}</Alert>
      <Alert kind="success" onClose={() => setNotice(null)}>{notice}</Alert>
      {screens.length === 0 && <p className="muted">No screens yet. Add the first one below.</p>}
      {screens.map((s) => (
        <div key={s.screen_id} className="card screen-card">
          <div className="screen-head">
            <strong>{s.screen_name}</strong>
            <span className="muted">{s.seats} seats</span>
          </div>
          <div className="chips">
            {s.sections.map((sec) => (
              <span key={`${sec.name}-${sec.price}`} className="chip chip-price">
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
          <div className="row">
            <button type="button" className="button button-small button-ghost"
              aria-expanded={openLayouts.has(s.screen_id)} onClick={() => toggleLayout(s.screen_id)}>
              {openLayouts.has(s.screen_id) ? 'Hide seat layout' : 'View seat layout'}
            </button>
            <button type="button" className="button button-small button-ghost"
              disabled={editingId === s.screen_id} onClick={() => { setNotice(null); setEditingId(s.screen_id) }}>
              {editingId === s.screen_id ? 'Editing below…' : 'Edit layout'}
            </button>
          </div>
          {openLayouts.has(s.screen_id) && (
            <div className="layout-preview">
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

      <div ref={designerRef}>
        {/* key: a fresh designer for each screen being edited, and for a new screen */}
        <LayoutDesigner key={editing ? editing.screen_id : 'new'} screen={editing}
          onSave={saveScreen} onCancel={() => setEditingId(null)} />
      </div>
    </div>
  )
}
