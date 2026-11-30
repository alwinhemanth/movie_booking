import { Link } from 'react-router-dom'
import { useApi } from '../../api.js'
import { Loader } from '../../components/common.jsx'

export default function Theatres() {
  const theatres = useApi('/api/admin/theatres', { portal: 'admin' })
  return (
    <section>
      <div className="heading-row">
        <h2>Theatres</h2>
        <Link to="/admin/theatres/new" className="button">Add theatre</Link>
      </div>
      <Loader state={theatres}>
        {(items) => items.length === 0 ? <p className="empty">No theatres yet.</p> : (
          <table className="table">
            <thead><tr><th>Name</th><th>Address</th><th>Place</th><th>State</th><th>PIN</th><th /></tr></thead>
            <tbody>
              {items.map((t) => (
                <tr key={t.id}>
                  <td><strong>{t.name}</strong></td>
                  <td>{t.address}</td>
                  <td>{t.place}</td>
                  <td>{t.state}</td>
                  <td>{t.pin}</td>
                  <td><Link to={`/admin/theatres/${t.id}`}>Screens & times</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Loader>
    </section>
  )
}
