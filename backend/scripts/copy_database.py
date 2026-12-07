"""Copy everything from another database into the one the site is set up to use.

Made for moving from the SQLite file to PostgreSQL: set up PostgreSQL in backend/.env first
(see the README), then

    python -m scripts.copy_database                  # copies from backend/booking.db
    python -m scripts.copy_database --from sqlite:///C:/somewhere/old.db
    python -m scripts.copy_database --replace        # the destination has data: empty it first

The source is only read. Everything is checked before anything is written, and the copy is
all or nothing: if a row cannot be copied, the destination is left as it was.
"""
import argparse
import sys
from datetime import date, time
from pathlib import Path

from app import models  # noqa: F401  (imported first: see app/__init__.py; also registers every table)
from app.config import SQLITE_FILE
from app.database import Base, create_database_if_missing, engine, sync_id_counters
from sqlalchemy import Date, Integer, String, Time, create_engine, delete, func, insert, inspect, make_url, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

MAX_SHOWN = 20  # problems listed before the rest are only counted


class CannotCopy(Exception):
    """The copy was not made. `reasons` says why, in words for the person running it."""

    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def _same_database(a, b) -> bool:
    if a.get_backend_name() == b.get_backend_name() == "sqlite":
        return Path(a.database or "").resolve() == Path(b.database or "").resolve()
    return a == b


def _read(source) -> dict[str, list[dict]]:
    """Every row of every table the site knows, keyed by table name. Columns the source does
    not have yet (it may be from an older version of the site) are left to their defaults."""
    rows: dict[str, list[dict]] = {}
    with source.connect() as old:
        look = inspect(old)
        present = set(look.get_table_names())
        for table in Base.metadata.sorted_tables:
            if table.name not in present:
                continue
            there = {c["name"] for c in look.get_columns(table.name)}
            columns = [c for c in table.columns if c.name in there]
            rows[table.name] = [dict(zip((c.name for c in columns), row)) for row in old.execute(select(*columns))]
    return rows


def _problems(rows: dict[str, list[dict]]) -> list[str]:
    """Rows a stricter database would refuse. SQLite keeps text that is too long for its column
    and numbers that are not numbers; PostgreSQL does not."""
    found = []
    kinds = ((Integer, int, "a whole number"), (Date, date, "a date"), (Time, time, "a time"), (String, str, "text"))
    known: dict[tuple[str, str], set] = {}  # (table, column) -> the values that exist there

    def exists(target, value) -> bool:
        place = (target.table.name, target.name)
        if place not in known:
            known[place] = {r.get(target.name) for r in rows[target.table.name]}
        return value in known[place]

    for table in Base.metadata.sorted_tables:
        key = list(table.primary_key.columns)[0].name
        for row in rows.get(table.name, []):
            where = f"{table.name}, {key}={row.get(key)}"
            for column in table.columns:
                if column.name not in row:
                    continue
                value = row[column.name]
                if value is None:
                    if not column.nullable:
                        found.append(f"{where}: {column.name} is empty")
                    continue
                for kind, python_type, name in kinds:
                    if isinstance(column.type, kind) and (not isinstance(value, python_type) or isinstance(value, bool)):
                        found.append(f"{where}: {column.name} is not {name} ({value!r})")
                        break
                else:
                    limit = getattr(column.type, "length", None)
                    if isinstance(value, str) and limit and len(value) > limit:
                        found.append(f"{where}: {column.name} has {len(value)} characters, and {limit} fit")
                for link in column.foreign_keys:
                    target = link.column
                    if target.table.name in rows and not exists(target, value):
                        found.append(f"{where}: {column.name}={value} points at a row of {target.table.name} that does not exist")
    return found


def copy(source_url: str, *, replace: bool = False) -> dict[str, int]:
    """Copy every table from the database at `source_url` into the site's database. Returns how
    many rows each table got. Raises CannotCopy, having changed nothing, when it cannot."""
    source = create_engine(source_url)
    try:
        if _same_database(source.url, engine.url):
            raise CannotCopy(["The copy would go from the site's database into itself. Set up the new database in "
                              "backend/.env first, or name the old one with --from."])
        try:
            rows = _read(source)
        except Exception as exc:  # unreadable file, or a value its column type cannot hold
            raise CannotCopy([f"The source could not be read: {exc}"]) from exc
        if not rows:
            raise CannotCopy(["The source has none of the site's tables. Is it the right database?"])
        found = _problems(rows)
        if found:
            more = [f"... and {len(found) - MAX_SHOWN} more"] if len(found) > MAX_SHOWN else []
            raise CannotCopy(["The destination would refuse these rows; correct them in the source and run again:",
                              *found[:MAX_SHOWN], *more])

        try:
            return _write(rows, replace)
        except SQLAlchemyError as exc:  # cannot be reached, wrong password, or a row it refuses
            raise CannotCopy([f"The destination database did not accept it: {str(exc).splitlines()[0]}"]) from exc
    finally:
        source.dispose()


def _write(rows: dict[str, list[dict]], replace: bool) -> dict[str, int]:
    create_database_if_missing()
    Base.metadata.create_all(engine)
    tables = Base.metadata.sorted_tables
    with Session(engine) as new:  # one transaction: left without a commit, nothing is kept
        full = {t.name: n for t in tables if (n := new.scalar(select(func.count()).select_from(t)))}
        if full and not replace:
            raise CannotCopy(["The destination already has data (" + ", ".join(f"{n} in {t}" for t, n in full.items())
                              + "). Run again with --replace to empty it first."])
        for table in reversed(tables):  # rows that point at others go first
            new.execute(delete(table))
        for table in tables:
            if rows.get(table.name):
                new.execute(insert(table), rows[table.name])
        sync_id_counters(new)

        # Read it all back and compare, value by value, before keeping it.
        copied, wrong = {}, []
        for table in tables:
            key = list(table.primary_key.columns)[0]
            sent = sorted(rows.get(table.name, []), key=lambda row: row[key.name])
            arrived = [dict(row._mapping) for row in new.execute(select(table).order_by(key))]
            copied[table.name] = len(arrived)
            if len(arrived) != len(sent):
                wrong.append(f"{table.name}: {len(sent)} rows read, {len(arrived)} written")
            elif any(there[name] != value for row, there in zip(sent, arrived) for name, value in row.items()):
                wrong.append(f"{table.name}: some values changed on the way")
        if wrong:
            raise CannotCopy(["The copy did not match the source, so nothing was kept:", *wrong])
        new.commit()
    return copied


def _shown(url) -> str:
    """A database's address for the screen: a SQLite file's path, or the address without its password."""
    return url.database or "" if url.get_backend_name() == "sqlite" else url.render_as_string(hide_password=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from", dest="source", default=f"sqlite:///{SQLITE_FILE.as_posix()}",
                        help="address of the database to copy from (default: backend/booking.db)")
    parser.add_argument("--replace", action="store_true", help="empty the destination first if it has data")
    args = parser.parse_args(argv)

    print("From:", _shown(make_url(args.source)))
    print("To:  ", _shown(engine.url))
    try:
        copied = copy(args.source, replace=args.replace)
    except CannotCopy as exc:
        print("\nNothing was copied.", *exc.reasons, sep="\n", file=sys.stderr)
        return 1
    for name, count in copied.items():
        print(f"{name:22} {count:6} rows")
    print(f"Copied {sum(copied.values())} rows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
