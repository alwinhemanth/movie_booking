import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, useApi } from '../../api.js'
import { Alert, Field, Loader } from '../../components/common.jsx'
import { formatTime, todayIso } from '../../format.js'

export default function AddShow() {
  const navigate = useNavigate()
  const movies = useApi('/api/theatre/movies', { portal: 'theatre' })
  const theatre = useApi('/api/theatre/me', { portal: 'theatre' })
  const [form, setForm] = useState({ movie_id: '', screen_id: '', show_time_ids: [], start_date: todayIso() })
  const [error, setError] = useState(null)

  const screen = theatre.data?.screens.find((s) => String(s.screen_id) === form.screen_id)

  const toggleTime = (id) => setForm((f) => ({
    ...f,
    show_time_ids: f.show_time_ids.includes(id) ? f.show_time_ids.filter((x) => x !== id) : [...f.show_time_ids, id],
  }))

  const submit = async (e) => {
    e.preventDefault()
    if (form.show_time_ids.length === 0) {
      setError('Pick at least one show time')
      return
    }
    setError(null)
    try {
      await api('/api/theatre/shows', {
        portal: 'theatre',
        method: 'POST',
        body: { movie_id: Number(form.movie_id), show_time_ids: form.show_time_ids, start_date: form.start_date },
      })
      navigate('/theatre/shows')
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section>
      <h2>Add show</h2>
      <Alert onClose={() => setError(null)}>{error}</Alert>
      <Loader state={theatre}>
        {(t) => (
          <form className="card form-narrow" onSubmit={submit}>
            <Field label="Movie">
              <select required value={form.movie_id} onChange={(e) => setForm({ ...form, movie_id: e.target.value })}>
                <option value="">Select movie</option>
                {(movies.data || []).map((m) => <option key={m.movie_id} value={m.movie_id}>{m.movie_name}</option>)}
              </select>
            </Field>
            <Field label="Screen">
              <select required value={form.screen_id}
                onChange={(e) => setForm({ ...form, screen_id: e.target.value, show_time_ids: [] })}>
                <option value="">Select screen</option>
                {t.screens.map((s) => <option key={s.screen_id} value={s.screen_id}>{s.screen_name}</option>)}
              </select>
            </Field>
            {screen && (
              <fieldset className="field">
                <legend className="field-label">Show times</legend>
                {screen.show_times.length === 0 ? (
                  <span className="muted small">No show times on this screen yet. Add them under “Screens & times”.</span>
                ) : (
                  <div className="chips">
                    {screen.show_times.map((st) => (
                      <label key={st.st_id} className="chip chip-check">
                        <input type="checkbox" checked={form.show_time_ids.includes(st.st_id)} onChange={() => toggleTime(st.st_id)} />
                        {formatTime(st.start_time)} · {st.name}
                      </label>
                    ))}
                  </div>
                )}
              </fieldset>
            )}
            <Field label="Start date">
              <input type="date" required min={todayIso()} value={form.start_date}
                onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
            </Field>
            <button className="button">Add show</button>
          </form>
        )}
      </Loader>
    </section>
  )
}
