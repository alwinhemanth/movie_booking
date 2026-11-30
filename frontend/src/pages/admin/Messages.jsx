import { useApi } from '../../api.js'
import { Loader } from '../../components/common.jsx'

/** Messages sent through the website's contact form. */
export default function Messages() {
  const messages = useApi('/api/admin/messages', { portal: 'admin' })
  return (
    <section>
      <h2>Messages</h2>
      <Loader state={messages}>
        {(items) => items.length === 0 ? <p className="empty">No messages yet.</p> : (
          <table className="table">
            <thead><tr><th>Name</th><th>Email</th><th>Mobile</th><th>Message</th></tr></thead>
            <tbody>
              {items.map((m) => (
                <tr key={m.contact_id}>
                  <td>{m.name}</td>
                  <td><a href={`mailto:${m.email}`}>{m.email}</a></td>
                  <td>{m.mobile}</td>
                  <td className="prewrap">{m.subject}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Loader>
    </section>
  )
}
