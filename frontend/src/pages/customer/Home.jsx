import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { media, useApi } from '../../api.js'
import { Loader } from '../../components/common.jsx'
import { formatDate, shuffle } from '../../format.js'
import FilmsSidebar from './FilmsSidebar.jsx'

export default function Home() {
  const news = useApi('/api/news')
  const movies = useApi('/api/movies')
  const trending = useMemo(() => shuffle(movies.data || []), [movies.data])

  return (
    <div className="three-col">
      <section>
        <h3 className="section-title">Upcoming Movies</h3>
        <Loader state={news}>
          {(items) =>
            items.length === 0 ? (
              <p className="muted">Nothing announced yet.</p>
            ) : (
              items.map((n) => (
                <article key={n.news_id} className="list-item">
                  <img className="thumb" src={media(n.attachment)} alt={`${n.name} poster`} />
                  <div>
                    <strong>{n.name}</strong>
                    <div className="small">Cast: {n.cast}</div>
                    <div className="small muted">Release: {formatDate(n.news_date)}</div>
                    <p className="small">{n.description}</p>
                  </div>
                </article>
              ))
            )
          }
        </Loader>
      </section>

      <section>
        <h3 className="section-title">Trending Trailers</h3>
        <Loader state={movies}>
          {() => (
            <div className="trailer-grid">
              {trending.map((m) => (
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
          )}
        </Loader>
      </section>

      <FilmsSidebar movies={movies.data} />
    </div>
  )
}
