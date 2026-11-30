import { Link, useSearchParams } from 'react-router-dom'
import { useApi } from '../../api.js'
import { Loader, MovieCard } from '../../components/common.jsx'

export default function Movies() {
  const [params] = useSearchParams()
  const q = params.get('q')?.trim() || ''
  const movies = useApi(q ? `/api/movies?q=${encodeURIComponent(q)}` : '/api/movies')

  return (
    <section>
      <h3 className="section-title">
        {q ? <>Results for “{q}” <Link className="small" to="/movies">clear</Link></> : 'Movies'}
      </h3>
      <Loader state={movies}>
        {(items) =>
          items.length === 0 ? (
            <p className="empty">No movies found.</p>
          ) : (
            <div className="movie-grid">
              {items.map((m) => <MovieCard key={m.movie_id} movie={m} />)}
            </div>
          )
        }
      </Loader>
    </section>
  )
}
