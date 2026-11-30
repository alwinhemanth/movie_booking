import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { media, useApi } from '../../api.js'
import { formatDate, shuffle } from '../../format.js'

/** "Films in Theaters": three random active movies (was movie_sidebar.php). */
export default function FilmsSidebar({ movies: given }) {
  const fetched = useApi(given ? null : '/api/movies')
  const movies = given || fetched.data
  const picks = useMemo(() => shuffle(movies || []).slice(0, 3), [movies])

  return (
    <aside>
      <h3 className="section-title">Films in Theaters</h3>
      {picks.map((m) => (
        <article key={m.movie_id} className="list-item">
          <Link to={`/movies/${m.movie_id}`}>
            <img className="thumb" src={media(m.image)} alt={`${m.movie_name} poster`} />
          </Link>
          <div>
            <Link to={`/movies/${m.movie_id}`}><strong>{m.movie_name}</strong></Link>
            <div className="small muted">Release: {formatDate(m.release_date)}</div>
            <div className="small">Cast: {m.cast}</div>
            <p className="small clamp">{m.description}</p>
          </div>
        </article>
      ))}
    </aside>
  )
}
