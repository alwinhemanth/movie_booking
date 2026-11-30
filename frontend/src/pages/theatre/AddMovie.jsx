import { useRef, useState } from 'react'
import { api } from '../../api.js'
import { Alert, Field } from '../../components/common.jsx'

export default function AddMovie() {
  const formRef = useRef(null)
  const [status, setStatus] = useState({})

  const submit = async (e) => {
    e.preventDefault()
    try {
      const movie = await api('/api/theatre/movies', { portal: 'theatre', method: 'POST', form: new FormData(e.currentTarget) })
      formRef.current.reset()
      setStatus({ ok: `“${movie.movie_name}” added` })
    } catch (err) {
      setStatus({ error: err.message })
    }
  }

  return (
    <section>
      <h2>Add movie</h2>
      <Alert kind="success" onClose={() => setStatus({})}>{status.ok}</Alert>
      <Alert onClose={() => setStatus({})}>{status.error}</Alert>
      <form ref={formRef} className="card form-narrow" onSubmit={submit}>
        <Field label="Movie name"><input name="movie_name" required maxLength={100} /></Field>
        <Field label="Cast"><input name="cast" required maxLength={500} /></Field>
        <Field label="Description"><textarea name="description" required maxLength={1000} rows={4} /></Field>
        <Field label="Release date"><input name="release_date" type="date" required /></Field>
        <Field label="Poster image" hint="JPG, PNG, GIF or WEBP, up to 5 MB">
          <input name="image" type="file" accept="image/*" required />
        </Field>
        <Field label="Trailer link (YouTube)">
          <input name="video_url" type="url" maxLength={200} placeholder="https://www.youtube.com/watch?v=…" />
        </Field>
        <button className="button">Add movie</button>
      </form>
    </section>
  )
}
