# Movie Booking (Python + React)

A port of the PHP *Online Movie Ticket Booking System* to a **FastAPI** backend and a
**React (Vite)** frontend. It has the same three portals and features, and it uses the same
database tables, so the old data imports directly.

| Portal   | URL                | Who                                                                   |
|----------|--------------------|-----------------------------------------------------------------------|
| Website  | `/`                | Customers: browse, search, book, pay (demo), tickets, cancel, contact |
| Admin    | `/admin/login`     | Movies, theatres (with their logins), screens and show times, upcoming movies, contact messages |
| Theatre  | `/theatre/login`   | Add movies and shows, start or stop running shows, screens and show times, ticket lists |

```
booking/
├── backend/            FastAPI + SQLAlchemy
│   ├── app/
│   │   ├── main.py         app, /media files, serves frontend/dist when built
│   │   ├── models.py       tables (same names as the PHP schema)
│   │   ├── routers/        auth, public, bookings, admin, theatre
│   │   ├── services.py     shared queries and response shapes
│   │   ├── venue.py        screens and show times (shared by admin and theatre)
│   │   ├── security.py     bcrypt passwords, JWT tokens, role checks
│   │   └── uploads.py      image-only uploads with random file names
│   ├── scripts/
│   │   ├── import_php_dump.py   imports legacy/db_movie.sql
│   │   └── set_password.py      reset any login's password
│   ├── media/          posters (images/) and upcoming-movie images (news_images/)
│   └── tests/          pytest suite
└── frontend/           React 19 + React Router + Vite
    └── src/pages/      customer/, admin/, theatre/
```

## Run it (development)

You need Python 3.11+ and Node 18+.

**Backend** (terminal 1):

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m scripts.import_php_dump  # first time only: loads the old PHP data into booking.db
uvicorn app.main:app --reload --port 8000
```

API docs: http://127.0.0.1:8000/docs

**Frontend** (terminal 2):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Vite forwards `/api` and `/media` to the backend on port 8000.

### Logins from the imported data

| Portal   | Username                     | Password   |
|----------|------------------------------|------------|
| Admin    | `admin`                      | `password` |
| Theatre  | `theatre` (theatre "Nadam")  | `password` |
| Customer | `rahulreghunath11@gmail.com` | `rahul`    |

These are the old demo passwords, now stored as bcrypt hashes. Change them before anyone else
can reach the site: `python -m scripts.set_password admin "new-password"`.

## Updating the "now showing" list

The movies on the site come from [`backend/scripts/data/now_showing.json`](backend/scripts/data/now_showing.json),
which holds the movies and a schedule of theatre, screen, start time and movie. To change them,
edit the file and run:

```bash
python -m scripts.seed_now_showing
```

Movies that aren't in the list are removed, the same way the admin "Remove" button removes them
(their bookings are kept). New movies are added, and each schedule slot gets a running show from
today. Running it again with the same file changes nothing. Each movie's `image` must exist
under `backend/media/`.

The current list holds Kerala releases from October to November 2026, taken from Wikipedia's
*List of Malayalam films of 2026* and District's Kochi listings. BookMyShow blocks automated
access, so it wasn't used. The posters are generated title cards, not official artwork;
theatres can add movies with real posters through *Add movie*.

## Seat selection

Customers pick **specific seats** on a seat map. The map shows price sections, aisles, sold
seats and the screen position, and lets customers switch show times and dates. They can book
up to 10 seats at a time, and the price is the sum of the chosen seats.

- **Screen layouts.** In *Screens & times* (admin or theatre), a screen is drawn in the **layout
  designer**: name the price categories (for example Recliner ₹700 and Premium ₹280), pick one,
  then click or drag on a grid to place its seats. Empty cells are aisles and gaps, and an empty
  row is a walkway, so a hall can have any shape, and seats in one row can have different prices.
  Rows are lettered from the screen (the front row is A) unless a row is given its own label;
  seats are numbered from the left.
- **Editing a saved screen.** *View seat layout* shows a screen's seats and *Edit layout* opens
  it in the designer. A seat is the same seat while its label (row and number) stays the same:
  it can be moved or repriced, and existing bookings keep the price they paid. A seat with a
  booking for today or later can't be removed or relabelled. A removed seat that old bookings
  point at is kept in the database but is never shown or sold again.
- **The API also accepts sections** (`sections` in place of `layout`): regular blocks of rows,
  listed from the back of the hall to the front, each with a name, a price, a number of rows,
  seats per row, and the seat numbers that are followed by an aisle.
- **Screens from the PHP data** only had a seat count and one price. On startup and on import,
  each one gets a single "Standard" section with the same capacity and price.
- **No double selling.** A seat is held per show and date by a row in `tbl_booking_seats`, and
  a unique key makes it impossible to sell it twice, even with several server processes. If two
  people pay for the same seat, the second one is told which seat was taken and the map reloads.
  Cancelling releases the seats but keeps them on the booking's history.
- Seats are not held while the customer is paying, so a seat can be taken between choosing it
  and paying. In that case the booking fails with the clash message above, and nobody is charged twice.

The payment step is a **simulation**, as it was in PHP. Card details never leave the browser.
The OTP that approves a payment is `123456` (set it with `DEMO_OTP`).

## Run it as one server (production-style)

```bash
cd frontend && npm run build        # creates frontend/dist
cd ../backend
set SECRET_KEY=<a long random string>   # macOS/Linux: export SECRET_KEY=...
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

When `frontend/dist` exists, the backend serves the React app as well, so everything runs at
http://localhost:8000.

## Configuration (environment variables)

| Variable              | Default                          | Meaning |
|-----------------------|----------------------------------|---------|
| `DATABASE_URL`        | `sqlite:///backend/booking.db`   | For MySQL: `mysql+pymysql://user:pass@localhost/movie_booking` |
| `SECRET_KEY`          | insecure dev key (with a warning) | Signs login tokens. **Set this in production.** |
| `TOKEN_TTL_HOURS`     | `12`                             | How long a login lasts |
| `DEMO_OTP`            | `123456`                         | OTP accepted by the demo payment |
| `BOOKING_WINDOW_DAYS` | `5`                              | How many days ahead a show can be booked |
| `APP_TIMEZONE`        | `Asia/Kolkata`                   | Used for "today" and show cut-off times |
| `MEDIA_DIR`           | `backend/media`                  | Where uploaded images are stored |
| `CORS_ORIGINS`        | `http://localhost:5173`          | Comma-separated, for running the frontend elsewhere |

**MySQL:** point `DATABASE_URL` at a **new, empty** database (not the old `db_movie`). The tables
are created on startup, then run `python -m scripts.import_php_dump` to copy the old data in.
The old schema stores plain-text passwords in 50-character columns, so it can't be reused as is.

## Tests

```bash
cd backend
python -m pytest
```

The tests cover the full booking flow, overbooking, OTP and date checks, keeping bookings
private, cancelling, keeping the portals apart, theatres not touching each other's data,
rejecting non-image uploads, and the legacy import.

## What changed from the PHP version

The features are the same. The known problems were fixed during the port:

| PHP problem | Now |
|---|---|
| `check_login.php?theatre=N` logged anyone into the theatre panel (shared `$_SESSION['theatre']`) | A separate signed token per portal, with the role checked on every request |
| SQL built from `$_GET`/`$_POST` (SQL injection, login bypass) | SQLAlchemy queries with bound parameters |
| Plain-text passwords | bcrypt hashes (the importer hashes existing passwords) |
| Admin and theatre `process_*.php`/`save_*.php` had no login check | Every admin and theatre endpoint requires that role |
| Unchecked uploads saved with their original name (a `.php` file could be uploaded and run) | Images only, checked by content, saved under random names |
| Price taken from a hidden form field; seat limit only checked in the browser | Price and seats are calculated on the server, with a lock against double-booking |
| Anyone could cancel or view any booking by ID | Customers can only see and cancel their own bookings |
| Receipt showed the last browsed movie, the screen's first show time, and the booking date | The ticket shows the booking's own movie, show time and show date |
| Fake bank page with real-bank branding; full card number shown | A clearly labelled demo payment; card details stay in the browser |
| Registration saved the literal text `gender`; the contact form's SQL was broken; booking IDs could collide | Fixed; booking IDs are unique |
| Admin "delete movie" orphaned shows and bookings | The movie is hidden and its shows stopped; bookings are kept |
| Cancel deleted the booking row | The booking is marked cancelled and its seats are released |

Small behaviour changes:
- Search matches part of a name instead of the exact name.
- Today's show can't be booked after it has started.
- Theatre ticket lists filter by the **show date**. The PHP version used the date the booking was made.
- "Today's shows" and the theatre dashboard showed the same list, so they are merged into "Running shows".
- The admin portal gets a list of theatres and a list of contact messages. The PHP version saved messages but never showed them.

The importer skips rows that point at missing records, such as two old bookings for a deleted
user and duplicate theatre usernames, and lists each one it skips.
