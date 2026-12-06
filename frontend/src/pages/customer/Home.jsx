import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { media, useApi } from '../../api.js'
import { Loader, Pagination, usePaged } from '../../components/common.jsx'
import { formatDate, shuffle } from '../../format.js'
import FilmsSidebar from './FilmsSidebar.jsx'

const UPCOMING_PER_PAGE = 3
const TRAILERS_PER_PAGE = 4
const NONE = []

export default function Home() {
  const news = useApi('/api/news')
  const movies = useApi('/api/movies')
  const trending = useMemo(() => shuffle(movies.data || []), [movies.data])
  const upcoming = usePaged(news.data || NONE, UPCOMING_PER_PAGE)
  const trailers = usePaged(trending, TRAILERS_PER_PAGE)

  return (
    <div className="three-col">
      <section>
        <h3 className="section-title">Upcoming Movies</h3>
        <Loader state={news}>
          {(items) =>
            items.length === 0 ? (
              <p className="muted">Nothing announced yet.</p>
            ) : (
              <>
                {upcoming.visible.map((n) => (
                  <article key={n.news_id} className="list-item">
                    <img className="thumb" src={media(n.attachment)} alt={`${n.name} poster`} />
                    <div>
                      <strong>{n.name}</strong>
                      <div className="small">Cast: {n.cast}</div>
                      <div className="small muted">Release: {formatDate(n.news_date)}</div>
                      <p className="small">{n.description}</p>
                    </div>
                  </article>
                ))}
                <Pagination {...upcoming.pager} label="Upcoming movies pages" />
              </>
            )
          }
        </Loader>
      </section>

      <section>
        <h3 className="section-title">Trending Trailers</h3>
        <Loader state={movies}>
          {() => (
            <>
              <div className="trailer-grid">
                {trailers.visible.map((m) => (
                  <div key={m.movie_id} className="trailer">
                    <Link to={`/movies/${m.movie_id}`}>
                      <img className="poster" src={media(m.image)} alt={`${m.movie_name} poster`} />
                    </Link>
                    {m.video_url ? (
                      <a href={m.video_url} target="_blank" rel="noreferrer">▶ {m.movie_name}</a>
                    ) : (
                      <Link to={`/movies/${m.movie_id}`}>{m.movie_name}</Link>
                    )}
                  </div>
                ))}
              </div>
              <Pagination {...trailers.pager} label="Trending trailers pages" />
            </>
          )}
        </Loader>
      </section>

      <FilmsSidebar movies={movies.data} />
    </div>
  )
}
