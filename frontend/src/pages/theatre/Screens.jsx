import { api, useApi } from '../../api.js'
import { Loader } from '../../components/common.jsx'
import ScreensManager from '../../components/ScreensManager.jsx'

export default function Screens() {
  const theatre = useApi('/api/theatre/me', { portal: 'theatre' })

  const addScreen = async (body) => {
    await api('/api/theatre/screens', { portal: 'theatre', method: 'POST', body })
    theatre.reload()
  }
  const updateScreen = async (screenId, body) => {
    await api(`/api/theatre/screens/${screenId}`, { portal: 'theatre', method: 'PUT', body })
    theatre.reload()
  }
  const addShowTime = async (screenId, body) => {
    await api(`/api/theatre/screens/${screenId}/show-times`, { portal: 'theatre', method: 'POST', body })
    theatre.reload()
  }

  return (
    <section>
      <h2>Screens & show times</h2>
      <Loader state={theatre}>
        {(t) => (
          <ScreensManager screens={t.screens} onAddScreen={addScreen} onUpdateScreen={updateScreen}
            onAddShowTime={addShowTime} />
        )}
      </Loader>
    </section>
  )
}
