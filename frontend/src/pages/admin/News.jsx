import { useRef, useState } from 'react'
import { api, media, useApi } from '../../api.js'
import { Alert, Field, Loader } from '../../components/common.jsx'
import { formatDate } from '../../format.js'

/** Upcoming movies shown on the home page (was add_movie_news.php). */
export default function News() {
  const news = useApi('/api/admin/news', { portal: 'admin' })
  const formRef = useRef(null)
  const [status, setStatus] = useState({})

  const submit = async (e) => {
    e.preventDefault()
    try {
      await api('/api/admin/news', { portal: 'admin', method: 'POST', form: new FormData(e.currentTarget) })
      formRef.current.reset()
      setStatus({ ok: 'Upcoming movie added' })
      news.reload()
    } catch (err) {
      setStatus({ error: err.message })
    }
  }

  const remove = async (n) => {
    if (!window.confirm(`Remove "${n.name}"?`)) return
    try {
      await api(`/api/admin/news/${n.news_id}`, { portal: 'admin', method: 'DELETE' })
      news.reload()
    } catch (err) {
      setStatus({ error: err.message })
    }
  }

  return (
    <section>
      <h2>Upcoming movies</h2>
      <Alert kind="success" onClose={() => setStatus({})}>{status.ok}</Alert>
      <Alert onClose={() => setStatus({})}>{status.error}</Alert>

      <form ref={formRef} className="card form-narrow" onSubmit={submit}>
        <Field label="Movie name"><input name="name" required maxLength={100} /></Field>
        <Field label="Cast"><input name="cast" required maxLength={200} /></Field>
        <Field label="Release date"><input name="news_date" type="date" required /></Field>
        <Field label="Description"><textarea name="description" required maxLength={500} rows={3} /></Field>
        <Field label="Poster image" hint="JPG, PNG, GIF or WEBP, up to 5 MB">
          <input name="attachment" type="file" accept="image/*" required />
        </Field>
        <button className="button">Add</button>
      </form>

      <Loader state={news}>
        {(items) => (
          <ul className="row-list">
            {items.map((n) => (
              <li key={n.news_id}>
                <img className="thumb" src={media(n.attachment)} alt="" />
                <div className="grow">
                  <strong>{n.name}</strong>
                  <div className="small muted">{n.cast} · {formatDate(n.news_date)}</div>
                </div>
                <button type="button" className="button button-small button-danger" onClick={() => remove(n)}>Remove</button>
              </li>
            ))}
          </ul>
        )}
      </Loader>
    </section>
  )
}
