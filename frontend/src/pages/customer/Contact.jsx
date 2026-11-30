import { useState } from 'react'
import { api } from '../../api.js'
import { Alert, Field } from '../../components/common.jsx'

const EMPTY = { name: '', email: '', mobile: '', subject: '' }

export default function Contact() {
  const [form, setForm] = useState(EMPTY)
  const [status, setStatus] = useState({})
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    try {
      const res = await api('/api/contact', { method: 'POST', body: form })
      setStatus({ ok: res.message })
      setForm(EMPTY)
    } catch (err) {
      setStatus({ error: err.message })
    }
  }

  return (
    <div className="auth-box card">
      <h3>Contact us</h3>
      <Alert kind="success">{status.ok}</Alert>
      <Alert>{status.error}</Alert>
      <form onSubmit={submit}>
        <Field label="Name"><input required maxLength={100} value={form.name} onChange={set('name')} /></Field>
        <Field label="Email"><input type="email" required value={form.email} onChange={set('email')} /></Field>
        <Field label="Mobile">
          <input required inputMode="numeric" pattern="[0-9]{10,12}" title="10 to 12 digits"
            value={form.mobile} onChange={set('mobile')} />
        </Field>
        <Field label="Message">
          <textarea required rows={5} maxLength={1000} value={form.subject} onChange={set('subject')} />
        </Field>
        <button className="button button-wide">Send</button>
      </form>
    </div>
  )
}
