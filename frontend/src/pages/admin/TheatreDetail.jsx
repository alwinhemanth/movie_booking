import { useLocation, useParams } from 'react-router-dom'
import { api, useApi } from '../../api.js'
import { Alert, Loader } from '../../components/common.jsx'
import ScreensManager from '../../components/ScreensManager.jsx'

export default function TheatreDetail() {
  const { theatreId } = useParams()
  const location = useLocation()
  const theatre = useApi(`/api/admin/theatres/${theatreId}`, { portal: 'admin' })

  const addScreen = async (body) => {
    await api(`/api/admin/theatres/${theatreId}/screens`, { portal: 'admin', method: 'POST', body })
    theatre.reload()
  }
  const updateScreen = async (screenId, body) => {
    await api(`/api/admin/screens/${screenId}`, { portal: 'admin', method: 'PUT', body })
    theatre.reload()
  }
  const addShowTime = async (screenId, body) => {
    await api(`/api/admin/screens/${screenId}/show-times`, { portal: 'admin', method: 'POST', body })
    theatre.reload()
  }

  return (
    <section>
      <Alert kind="success">{location.state?.flash}</Alert>
      <Loader state={theatre}>
        {(t) => (
          <>
            <h2>{t.name}</h2>
            <table className="table summary">
              <tbody>
                <tr><th>Address</th><td>{t.address}</td></tr>
                <tr><th>Place</th><td>{t.place}</td></tr>
                <tr><th>State</th><td>{t.state}</td></tr>
                <tr><th>PIN</th><td>{t.pin}</td></tr>
              </tbody>
            </table>
            <h3>Screens</h3>
            <ScreensManager screens={t.screens} onAddScreen={addScreen} onUpdateScreen={updateScreen}
              onAddShowTime={addShowTime} />
          </>
        )}
      </Loader>
    </section>
  )
}
