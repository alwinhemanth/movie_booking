import { Link, useParams } from 'react-router-dom'
import { useApi } from '../../api.js'
import { Loader, Poster } from '../../components/common.jsx'
import { formatDate, formatTime, trailerUrl } from '../../format.js'
import FilmsSidebar from './FilmsSidebar.jsx'

export function MovieInfo({ movie }) {
  return (
    <div className="movie-info">
      <Poster movie={movie} className="poster-large" />
      <div>
        <h2>{movie.movie_name}</h2>
        <p><strong>Cast:</strong> {movie.cast}</p>
        <p><strong>Release date:</strong> {formatDate(movie.release_date)}</p>
        <p>{movie.description}</p>
        <a className="button" href={trailerUrl(movie)} target="_blank" rel="noreferrer"
          title={movie.video_url ? undefined : 'Opens a YouTube search for the trailer'}>▶ Watch trailer</a>
      </div>
    </div>
  )
}

export default function MovieDetail() {
  const { movieId } = useParams()
  const movie = useApi(`/api/movies/${movieId}`)

  return (
    <div className="two-col">
      <Loader state={movie}>
        {(m) => (
          <section>
            <MovieInfo movie={m} />
            <h3 className="section-title">Book tickets</h3>
            {m.theatres.length === 0 ? (
              <p className="empty">No shows available.</p>
            ) : (
              <table className="table">
                <tbody>
                  {m.theatres.map((t) => (
                    <tr key={t.id}>
                      <td><strong>{t.name}</strong><div className="small muted">{t.place}</div></td>
                      <td className="showtimes">
                        {t.shows.map((s) => (
                          <Link key={s.show_id} to={`/book/${s.show_id}`} className="button button-outline"
                            title={`${s.name} show · ${s.screen_name}`}>
                            {formatTime(s.start_time)}
                          </Link>
                        ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        )}
      </Loader>
      <FilmsSidebar />
    </div>
  )
}
