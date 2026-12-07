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
│   │   ├── oauth.py        sign in with Google (OAuth 2.1 with PKCE)
│   │   ├── login_codes.py  one-time login codes: the rules for email and phone
│   │   ├── phone_login.py  log in with a phone number and an OTP by text
│   │   ├── mailer.py       sending email over SMTP
│   │   ├── remote.py       asking other services over HTTPS (Google, Twilio)
│   │   └── uploads.py      image-only uploads with random file names
│   ├── scripts/
│   │   ├── site_content.py      saves what the site shows into data/, and loads it on a fresh copy
│   │   ├── import_php_dump.py   imports legacy/db_movie.sql (the old PHP data, not in the repository)
│   │   ├── copy_database.py     moves the data to another database (SQLite to PostgreSQL)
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
python -m scripts.site_content load  # first time only: fills the empty database with the site's content
uvicorn app.main:app --port 8000
```

The first-time step loads [`backend/scripts/data/site_content.json`](backend/scripts/data/site_content.json):
the theatres with their screens and seat layouts, the movies with their posters and trailer
links, the shows and the upcoming movies. With no other settings the data goes into a SQLite
file, `backend/booking.db`; see "Database: PostgreSQL" for the other choice. Sign-in with Google,
login codes by email and OTPs by text need their keys in `backend/.env`, which is never in the
repository: copy it from the other computer, or fill in [backend/.env.example](backend/.env.example).

API docs: http://127.0.0.1:8000/docs

**Frontend** (terminal 2):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Vite forwards `/api` and `/media` to the backend on port 8000.

### Logins after the first-time step

| Portal   | Username                     | Password   |
|----------|------------------------------|------------|
| Admin    | `admin`                      | `password` |
| Theatre  | `theatre` (theatre "Nadam"); the others are listed under `theatre_logins` in the content file | `password` |
| Customer | register on the site, or log in with Google, an email code or a phone OTP | |

Passwords are never kept in the repository, so loading the content gives the admin and every
theatre this first password. Change them before anyone else can reach the site:
`python -m scripts.set_password admin "new-password"`. Customers, their bookings and contact
messages are not in the repository either.

### Keeping the content in the repository

After movies, posters, trailer links, theatres or shows change on the site, save them again and
commit the file together with any new images under `backend/media/`:

```bash
python -m scripts.site_content save
```

The content file is only loaded into an empty database, so a computer that already has data
keeps its own.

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

## Sign in with Google (OAuth 2.1)

Customers can sign in with their Google account from the login and register pages. The button
appears once a Google client ID and secret are set; until then the site works as before.
Admin and theatre logins stay password-only.

### Set it up

1. Open the [Google Cloud console](https://console.cloud.google.com/), pick or create a project,
   and go to **Google Auth Platform**. The first time, it asks for an app name and a support
   email.
2. Under **Audience**, add the Google accounts that should be able to sign in as **Test users**.
   This is needed while the app's publishing status is "Testing".
3. Under **Clients**, choose **Create client**, then **Web application**. Under **Authorized
   redirect URIs**, add the site's callback page for every address the site is opened at:
   `http://localhost:5173/login/callback` for development and
   `http://localhost:8000/login/callback` for the one-server setup. A live site needs its own,
   with https: `https://your-site/login/callback`.
4. Copy `backend/.env.example` to `backend/.env` and paste in the client ID and the client
   secret. Google shows the secret only once. `backend/.env` is never committed.
5. Restart the backend. The login page now shows **Continue with Google**.

Open the site at exactly the address you registered: `localhost` and `127.0.0.1` count as
different addresses. Google can take a few minutes to apply a new redirect URI.

### How it works

It is the OAuth 2.1 authorization code flow with PKCE, with OpenID Connect on top to learn who
signed in. The browser's half is [frontend/src/oauth.js](frontend/src/oauth.js) and the server's
half is [backend/app/oauth.py](backend/app/oauth.py).

1. The login page makes a random `state`, `nonce` and PKCE code verifier, keeps them in the
   browser tab, and sends the browser to Google with the verifier's SHA-256 hash.
2. Google sends the browser back to `/login/callback` with a one-time code.
3. That page checks `state`, then posts the code and the verifier to the backend. The backend
   trades them for Google's ID token, server to server and with the client secret, and checks
   the token: signature (against Google's published keys), issuer, audience, expiry, age and
   `nonce`. Then it logs the customer in with the site's own token, as a password login does.

What OAuth 2.1 asks for, and where it is done:

- **PKCE on every sign-in**, with S256. A provider that does not offer it is refused.
- **Exact redirect addresses.** The backend only accepts the addresses in `OAUTH_REDIRECT_URIS`.
- **No implicit flow and no password grant.** Only `response_type=code` is ever requested.
- **No tokens in addresses.** Google's tokens never reach the browser, and the site's own token
  is returned in the body of a POST.

### Accounts

- The first sign-in creates a customer account from the Google name and email. The email must be
  verified by Google. Google does not share a phone number, age or gender, so those stay empty,
  and a theatre's ticket list shows no phone number for these customers.
- A person is recognised by Google's ID for them, not by their email, so a changed email is
  still the same account.
- If the email already belongs to an account, Google sign-in joins it only when the address is
  already proven to be its owner's (see "Accounts and proven addresses" below). For an account
  that was registered with a password and never proven, the sign-in is refused: the site does
  not verify emails when someone registers, so a matching email does not show who owns it.
- An account made with Google has no password, and its email cannot be registered with a
  password later.

### Another provider

Any OpenID Connect provider that offers PKCE works in place of Google: set `OAUTH_ISSUER` to its
issuer address and `OAUTH_PROVIDER_NAME` to the name for the button.

## Log in with a code by email

Customers can log in without a password: the login and register pages offer **Login with email
ID**. They enter their email address, the site emails them a 6-digit code, and entering the
code logs them in. The first login for an address makes its account, so it is also a way to
sign up. The option appears once the site has an email account to send from.

### Set it up

The site sends the codes from an ordinary email account over SMTP. With Gmail:

1. Turn on 2-Step Verification for the Google account, then create an **app password** at
   https://myaccount.google.com/apppasswords.
2. In `backend/.env`, set `SMTP_USERNAME` to the Gmail address and `SMTP_PASSWORD` to the app
   password (not the account's own password).
3. Restart the backend.

For another mail service, also set `SMTP_HOST` and `SMTP_PORT` (and `SMTP_SECURITY=ssl` for
port 465). To try the flow without an email account, set `EMAIL_CODES_IN_LOG=1`: the emails are
then written to the backend's log instead of being sent. That is for development only.

The email is written in [backend/app/emails.py](backend/app/emails.py). It goes out as HTML in
the site's colours, with the code in large type, together with a plain-text version for email
programs that do not show HTML. It has no images or links, so nothing in it can be blocked and
there is nowhere a link could lead.

### What keeps a code safe

The rules are in [backend/app/login_codes.py](backend/app/login_codes.py).

- A code works once, for 10 minutes, and only the newest code for an address counts.
- After 5 wrong tries a code is dead, so guessing gets five chances in a million.
- An address can be sent one code a minute and 10 unused codes a day, and the whole site 100
  unused codes an hour, so the site cannot be used to flood somebody's mailbox.
- Only a keyed hash of a code is stored, and the code never appears in an address.
- The answer to "email me a code" is the same whether or not the address has an account.

### Accounts and proven addresses

An address is **proven** once its owner has logged in with a code sent to it, or made the
account by signing in with Google. Registering with a password proves nothing, because the
site does not check that the address is real.

- A code logs its owner into the account with that address, whichever way the account was made.
- The first time a code proves the address of an account that was registered with a password,
  that password is switched off and the customer is told. Whoever set it had never shown the
  address was theirs, so it cannot be trusted. From then on the account uses codes or Google.
- Google sign-in joins an existing account only when its address is already proven. For an
  unproven password account it is refused, and the person is told to use their password or a
  code.
- An address that belongs to a theatre or admin login cannot be used for a customer account.

## Log in with a phone number

Customers can log in with their mobile number: the login and register pages offer **Login with
phone number**. They enter the number, an OTP is texted to it, and entering the OTP logs them
in. The first login for a number makes its account. The option appears once the site has an SMS
service to send from.

Texts cost money, so this needs an account with an SMS service. The site uses
[Twilio Verify](https://www.twilio.com/docs/verify), which makes the OTP, texts it and checks it.

### Set it up

1. Create a Twilio account and verify your own mobile number when it asks. A trial account can
   text only numbers that are verified in the Twilio console.
2. In the Twilio console, open **Verify**, then **Services**, and create a service. Its name
   appears in the text message. Keep the code length at 6 digits. Copy the **Service SID**
   (it starts with `VA`).
3. From the console's home page, copy the **Account SID** (it starts with `AC`) and the
   **Auth Token**.
4. In `backend/.env`, set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and
   `TWILIO_VERIFY_SERVICE_SID`, then restart the backend.

To try the flow without an SMS service, set `SMS_CODES_IN_LOG=1`: the site then makes the OTP
itself and writes it to the backend's log instead of texting it. That is for development only.

### Rules

The code is in [backend/app/phone_login.py](backend/app/phone_login.py).

- **Indian mobile numbers only**: ten digits starting with 6 to 9, typed with or without `+91`.
  Texts to other countries cost more, and making sites text far-away numbers is a known fraud.
- **Limits before anything is sent**: one text a minute and 5 unused OTPs a day for a number,
  and 50 unused an hour for the whole site. Texts that led to a login are not counted.
- **The OTP** works once, lasts 10 minutes and allows 5 tries. With Twilio these are Twilio's
  rules; in development mode the site applies the same ones itself. Twilio is only asked to
  check an OTP for a number the site texted in the last ten minutes.
- **Accounts**: a number's account is its own account, named "Guest" and the number's last four
  digits, and is separate from accounts that log in with an email address or Google. The
  contact number a customer types when registering with a password is never a way in: nobody
  checked it, and several accounts may share it.

## Database: PostgreSQL

Out of the box the site keeps its data in a SQLite file (`backend/booking.db`): nothing to
install, good for trying it out. For real use, point it at **PostgreSQL**, which copes with many
people booking at once and with more than one copy of the backend.

### Set it up

1. Install PostgreSQL and remember the password you give its `postgres` user.
2. In `backend/.env`, set `POSTGRES_PASSWORD` to that password, written as it is.
3. Start the backend. It makes a database called `booking` if the server has none, and the
   tables in it.

The other settings have defaults that suit a PostgreSQL on the same computer: `POSTGRES_USER`
(`postgres`), `POSTGRES_HOST` (`localhost`), `POSTGRES_PORT` (`5432`) and `POSTGRES_DB`
(`booking`). A hosted PostgreSQL that hands out one address can be given whole as
`DATABASE_URL=postgresql+pg8000://user:password@host:5432/name`, which wins over the others.

### Bring the data over from SQLite

With PostgreSQL set up as above and the backend stopped:

```bash
cd backend
python -m scripts.copy_database            # copies backend/booking.db into PostgreSQL
```

It only reads the SQLite file, which stays as a backup. Before writing anything it lists rows
PostgreSQL would refuse (SQLite accepts text that is too long for its column; PostgreSQL does
not). After writing, it reads everything back and compares it with the source, and keeps the
copy only if they match. `--replace` empties a destination that already has data, and
`--from <address>` copies from another database.

The driver is [pg8000](https://github.com/tlocke/pg8000), which is plain Python: nothing to
compile, and nothing for Windows application control to block.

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
| `POSTGRES_PASSWORD`   | empty                            | Switches the site to PostgreSQL (see "Database: PostgreSQL"): the password of the database user |
| `POSTGRES_USER`, `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB` | `postgres`, `localhost`, `5432`, `booking` | Where that PostgreSQL is |
| `DATABASE_URL`        | the SQLite file `backend/booking.db` | A whole database address, which wins over the settings above. PostgreSQL: `postgresql+pg8000://user:pass@host:5432/name`. MySQL: `mysql+pymysql://user:pass@localhost/movie_booking` |
| `SECRET_KEY`          | insecure dev key (with a warning) | Signs login tokens. **Set this in production.** |
| `TOKEN_TTL_HOURS`     | `12`                             | How long a login lasts |
| `DEMO_OTP`            | `123456`                         | OTP accepted by the demo payment |
| `BOOKING_WINDOW_DAYS` | `5`                              | How many days ahead a show can be booked |
| `APP_TIMEZONE`        | `Asia/Kolkata`                   | Used for "today" and show cut-off times |
| `MEDIA_DIR`           | `backend/media`                  | Where uploaded images are stored |
| `CORS_ORIGINS`        | `http://localhost:5173`          | Comma-separated, for running the frontend elsewhere |
| `OAUTH_CLIENT_ID`, `OAUTH_CLIENT_SECRET` | empty         | Switch on "Continue with Google" (see above). Both are needed. |
| `OAUTH_REDIRECT_URIS` | `http://localhost:5173/login/callback`, `http://localhost:8000/login/callback` | Comma-separated. The site's `/login/callback` page at every address the site is opened at |
| `OAUTH_ISSUER`, `OAUTH_PROVIDER_NAME` | `https://accounts.google.com`, `Google` | For an OpenID Connect provider other than Google |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | empty                 | Switch on "Login with email ID": the email account the login codes are sent from. Both are needed |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY` | `smtp.gmail.com`, `587`, `starttls` | The mail server. Use `SMTP_SECURITY=ssl` with port 465 |
| `SMTP_FROM`, `SITE_NAME` | the username, `Movie Booking`  | The address and the name the emails come from |
| `EMAIL_CODES_IN_LOG`  | off                              | Development only: `1` writes the emails to the backend log instead of sending them |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_VERIFY_SERVICE_SID` | empty | Switch on "Login with phone number": the Twilio account and Verify service that text the OTPs. All three are needed |
| `SMS_CODES_IN_LOG`    | off                              | Development only: `1` writes OTPs to the backend log instead of texting them |
| `ENV_FILE`            | `backend/.env`                   | A file of settings to read at startup. Real environment variables win over it. `none` reads no file |

Settings can be given as environment variables or kept in `backend/.env`
(copy [backend/.env.example](backend/.env.example)).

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
rejecting non-image uploads, and the legacy import. Signing in with Google is tested against a
stand-in provider that follows the same protocol ([tests/fake_oidc.py](backend/tests/fake_oidc.py)).
Login codes are tested with the emails caught before they leave, and the tests never read
`backend/.env`, so they cannot use a real account.

The tests run on a throwaway SQLite file. To run them on PostgreSQL as well, name a **scratch**
database (every test empties it, so never the real one):

```bash
set TEST_DATABASE_URL=postgresql+pg8000://postgres:password@localhost:5432/booking_test
python -m pytest
```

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
