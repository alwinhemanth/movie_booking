"""Keep what the site shows in the repository, so a fresh copy of the project shows the same.

    python -m scripts.site_content save     # database -> scripts/data/site_content.json
    python -m scripts.site_content load     # scripts/data/site_content.json -> an empty database

`save` writes the theatres with their screens, seat layouts and show times, the movies that
are showing (with their posters' file names and trailer links), their shows, and the upcoming
movies. Commit the file together with the images in media/ that it names.

It leaves out everything about people: customers, their logins, bookings, contact messages.
Passwords are never written either, so `load` gives the admin and every theatre the password
"password" (the admin's login name is "admin"). Change them before anyone else can reach the
site: python -m scripts.set_password <login name> "<new password>".
"""
import argparse
import json
import sys
from datetime import date, time
from pathlib import Path

from app import models  # noqa: F401  (imported first: see app/__init__.py; also registers every table)
from app.config import MEDIA_DIR, today
from app.database import Base, create_database_if_missing, engine, sync_id_counters
from app.models import (REMOVED_SEAT, Login, Movie, MovieStatus, News, Screen, Seat, Show, ShowStatus, ShowTime,
                        Theatre, UserType)
from app.security import hash_password
from sqlalchemy import Date, Time, func, insert, select
from sqlalchemy.orm import Session

from scripts.copy_database import _problems

DEFAULT_FILE = Path(__file__).resolve().parent / "data" / "site_content.json"
DEMO_PASSWORD = "password"
# What is saved, in the order it can be loaded, and which rows of it.
CONTENT = (
    (Theatre, None),
    (Movie, Movie.status == MovieStatus.ACTIVE),
    (News, None),
    (Screen, None),
    (Seat, Seat.section_order != REMOVED_SEAT),  # seats taken out of a layout only matter to old bookings
    (ShowTime, None),
    (Show, Show.status == ShowStatus.AVAILABLE),
)


class CannotDo(Exception):
    """Nothing was saved or loaded. `reasons` says why, in words for the person running it."""

    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def _images(tables: dict[str, list[dict]]) -> list[str]:
    """The files in media/ that the content names."""
    return sorted({row["image"] for row in tables.get("tbl_movie", [])}
                  | {row["attachment"] for row in tables.get("tbl_news", [])})


def _checked(tables: dict[str, list[dict]]) -> None:
    incomplete = [f"{name}: a row has no {column.name}"
                  for name, rows in tables.items() for row in rows for column in Base.metadata.tables[name].columns
                  if column.name not in row and column.default is None]
    if incomplete:
        raise CannotDo(["The content is incomplete:", *incomplete[:20]])
    missing = [name for name in _images(tables) if not (MEDIA_DIR / name).is_file()]
    if missing:
        raise CannotDo([f"These images are named but are not in {MEDIA_DIR}:", *missing])
    wrong = _problems(tables)
    if wrong:
        raise CannotDo(["The content does not hold together:", *wrong[:20]])


def save(path: Path = DEFAULT_FILE) -> dict[str, int]:
    """Write the site's content to `path`. Returns how many rows of each table were written."""
    tables: dict[str, list[dict]] = {}
    with Session(engine) as db:
        for model, which in CONTENT:
            table = model.__table__
            query = select(table).order_by(*table.primary_key.columns)
            rows = db.execute(query if which is None else query.where(which))
            tables[table.name] = [
                {name: value.isoformat() if isinstance(value, (date, time)) else value for name, value in row._mapping.items()}
                for row in rows]
        theatres = {row["id"] for row in tables["tbl_theatre"]}
        logins = [{"theatre_id": login.user_id, "username": login.username}
                  for login in db.scalars(select(Login).where(Login.user_type == UserType.THEATRE).order_by(Login.user_id))
                  if login.user_id in theatres]
    _checked(_typed(tables))

    lines = ["{", f' "saved_on": {json.dumps(today().isoformat())},',
             ' "theatre_logins": ' + json.dumps(logins, ensure_ascii=False) + ",", ' "tables": {']
    for number, (name, rows) in enumerate(tables.items()):
        lines.append(f"  {json.dumps(name)}: [")
        lines += [f"   {json.dumps(row, ensure_ascii=False)}{',' if i < len(rows) - 1 else ''}" for i, row in enumerate(rows)]
        lines.append("  ]" + ("," if number < len(tables) - 1 else ""))
    lines += [" }", "}"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return {name: len(rows) for name, rows in tables.items()}


def _typed(tables: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """Rows as the database wants them: dates and times are text in the file."""
    typed = {}
    for name, rows in tables.items():
        table = Base.metadata.tables[name]
        turn = {c.name: date.fromisoformat if isinstance(c.type, Date) else time.fromisoformat
                for c in table.columns if isinstance(c.type, (Date, Time))}
        typed[name] = [{key: turn[key](value) if key in turn and isinstance(value, str) else value
                        for key, value in row.items() if key in table.c} for row in rows]
    return typed


def load(path: Path = DEFAULT_FILE) -> dict[str, int]:
    """Fill an empty database from `path`. Returns how many rows of each table were added,
    with the logins that were made under "logins"."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        tables = _typed({name: saved["tables"].get(name, []) for name in (m.__tablename__ for m, _ in CONTENT)})
        wanted = [(int(entry["theatre_id"]), str(entry["username"])) for entry in saved.get("theatre_logins", [])]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CannotDo([f"{path} could not be read as saved site content: {exc}"]) from exc
    _checked(tables)

    create_database_if_missing()
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        full = {t.name: n for t in Base.metadata.sorted_tables if (n := db.scalar(select(func.count()).select_from(t)))}
        if full:
            raise CannotDo(["The database already has data (" + ", ".join(f"{n} in {t}" for t, n in full.items())
                            + "). Saved content is only loaded into an empty database."])
        for model, _ in CONTENT:
            if tables[model.__tablename__]:
                db.execute(insert(model.__table__), tables[model.__tablename__])
        secret = hash_password(DEMO_PASSWORD)
        theatres = {row["id"] for row in tables["tbl_theatre"]}
        logins = [("admin", 0, UserType.ADMIN)] + [(name, theatre, UserType.THEATRE) for theatre, name in wanted
                                                   if theatre in theatres and name != "admin"]
        db.add_all(Login(user_id=user_id, username=name, password=secret, user_type=kind) for name, user_id, kind in logins)
        sync_id_counters(db)
        db.commit()
    return {**{name: len(rows) for name, rows in tables.items()}, "logins": len(logins)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("save", "load"))
    parser.add_argument("file", nargs="?", type=Path, default=DEFAULT_FILE)
    args = parser.parse_args(argv)
    try:
        counts = save(args.file) if args.what == "save" else load(args.file)
    except CannotDo as exc:
        print(f"Nothing was {'saved' if args.what == 'save' else 'loaded'}.", *exc.reasons, sep="\n", file=sys.stderr)
        return 1
    for name, count in counts.items():
        print(f"{name:16} {count:5}")
    if args.what == "save":
        print(f"Saved to {args.file}. Commit it together with the images it names in {MEDIA_DIR}.")
    else:
        print(f'Loaded. The admin login is "admin" and every login\'s password is "{DEMO_PASSWORD}": change them '
              "(python -m scripts.set_password) before anyone else can reach the site.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
