import { Link, Route, Routes } from 'react-router-dom'
import { RequireAuth } from './auth.jsx'
import PanelLayout from './components/PanelLayout.jsx'
import SiteLayout from './components/SiteLayout.jsx'
import PanelLogin from './pages/PanelLogin.jsx'

import Booking from './pages/customer/Booking.jsx'
import CodeLogin from './pages/customer/CodeLogin.jsx'
import Contact from './pages/customer/Contact.jsx'
import Home from './pages/customer/Home.jsx'
import Login from './pages/customer/Login.jsx'
import MovieDetail from './pages/customer/MovieDetail.jsx'
import Movies from './pages/customer/Movies.jsx'
import MyBookings from './pages/customer/MyBookings.jsx'
import OAuthCallback from './pages/customer/OAuthCallback.jsx'
import Register from './pages/customer/Register.jsx'
import Ticket from './pages/customer/Ticket.jsx'

import AdminMovies from './pages/admin/AdminMovies.jsx'
import Messages from './pages/admin/Messages.jsx'
import NewTheatre from './pages/admin/NewTheatre.jsx'
import News from './pages/admin/News.jsx'
import TheatreDetail from './pages/admin/TheatreDetail.jsx'
import Theatres from './pages/admin/Theatres.jsx'

import AddMovie from './pages/theatre/AddMovie.jsx'
import AddShow from './pages/theatre/AddShow.jsx'
import Dashboard from './pages/theatre/Dashboard.jsx'
import Screens from './pages/theatre/Screens.jsx'
import Shows from './pages/theatre/Shows.jsx'
import Tickets from './pages/theatre/Tickets.jsx'

const customer = (page) => <RequireAuth portal="customer">{page}</RequireAuth>

function NotFound() {
  return (
    <div className="empty">
      <h2>Page not found</h2>
      <Link to="/">Back to home</Link>
    </div>
  )
}

export default function App() {
  return (
    <Routes>
      <Route element={<SiteLayout />}>
        <Route index element={<Home />} />
        <Route path="movies" element={<Movies />} />
        <Route path="movies/:movieId" element={<MovieDetail />} />
        <Route path="login" element={<Login />} />
        <Route path="login/callback" element={<OAuthCallback />} />
        {/* The keys keep what was typed on one from carrying over to the other. */}
        <Route path="login/code" element={<CodeLogin key="email" kind="email" />} />
        <Route path="login/phone" element={<CodeLogin key="phone" kind="phone" />} />
        <Route path="register" element={<Register />} />
        <Route path="contact" element={<Contact />} />
        <Route path="book/:showId" element={customer(<Booking />)} />
        <Route path="bookings" element={customer(<MyBookings />)} />
        <Route path="bookings/:bookId" element={customer(<Ticket />)} />
        <Route path="*" element={<NotFound />} />
      </Route>

      <Route path="admin/login" element={<PanelLogin portal="admin" />} />
      <Route path="admin" element={<RequireAuth portal="admin"><PanelLayout portal="admin" /></RequireAuth>}>
        <Route index element={<AdminMovies />} />
        <Route path="theatres" element={<Theatres />} />
        <Route path="theatres/new" element={<NewTheatre />} />
        <Route path="theatres/:theatreId" element={<TheatreDetail />} />
        <Route path="news" element={<News />} />
        <Route path="messages" element={<Messages />} />
      </Route>

      <Route path="theatre/login" element={<PanelLogin portal="theatre" />} />
      <Route path="theatre" element={<RequireAuth portal="theatre"><PanelLayout portal="theatre" /></RequireAuth>}>
        <Route index element={<Dashboard />} />
        <Route path="shows" element={<Shows />} />
        <Route path="shows/new" element={<AddShow />} />
        <Route path="movies/new" element={<AddMovie />} />
        <Route path="screens" element={<Screens />} />
        <Route path="tickets" element={<Tickets />} />
      </Route>
    </Routes>
  )
}
