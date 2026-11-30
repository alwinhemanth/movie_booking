import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../api.js'
import { Alert, Field } from '../../components/common.jsx'

const EMPTY = { name: '', address: '', place: '', state: '', pin: '', username: '', password: '' }

export default function NewTheatre() {
  const navigate = useNavigate()
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState(null)
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  useEffect(() => {
    api('/api/admin/theatres/credentials', { portal: 'admin' })
      .then((creds) => setForm((f) => ({ ...f, ...creds })))
      .catch(() => {})
  }, [])

  const submit = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      const theatre = await api('/api/admin/theatres', { portal: 'admin', method: 'POST', body: form })
      navigate(`/admin/theatres/${theatre.id}`, {
        state: { flash: `Theatre added. Login: ${form.username} / ${form.password}. Share these with the theatre now; the password can't be shown again.` },
      })
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section>
      <h2>Add theatre</h2>
      <Alert onClose={() => setError(null)}>{error}</Alert>
      <form className="card form-narrow" onSubmit={submit}>
        <Field label="Theatre name"><input required maxLength={100} value={form.name} onChange={set('name')} /></Field>
        <Field label="Address"><input required maxLength={100} value={form.address} onChange={set('address')} /></Field>
        <div className="row">
          <Field label="Place"><input required maxLength={100} value={form.place} onChange={set('place')} /></Field>
          <Field label="State"><input required maxLength={50} value={form.state} onChange={set('state')} /></Field>
          <Field label="PIN code">
            <input required inputMode="numeric" pattern="[0-9]{6}" title="6 digit PIN code"
              value={form.pin} onChange={set('pin')} />
          </Field>
        </div>
        <h4>Theatre login</h4>
        <div className="row">
          <Field label="Username"><input required minLength={3} value={form.username} onChange={set('username')} /></Field>
          <Field label="Password"><input required minLength={6} value={form.password} onChange={set('password')} /></Field>
        </div>
        <button className="button">Add theatre</button>
      </form>
    </section>
  )
}
