"""Import the PHP project's MySQL dump (db_movie.sql) into the new database.

    python -m scripts.import_php_dump                      # uses scripts/legacy/db_movie.sql
    python -m scripts.import_php_dump path/to/dump.sql --reset

- Passwords are bcrypt-hashed on the way in (existing logins keep working).
- Rows that point at missing records (orphans), duplicate usernames and invalid dates are
  skipped and reported, because the new schema enforces foreign keys.
"""
import argparse
import re
import sys
from datetime import date, time
from pathlib import Path

from app import models  # imported first: see app/__init__.py
from app.database import Base, engine, sync_id_counters
from app.seating import ensure_layouts
from app.security import hash_password
from sqlalchemy import Date, Integer, Time, func, insert, select
from sqlalchemy.orm import Session

DEFAULT_DUMP = Path(__file__).resolve().parent / "legacy" / "db_movie.sql"

# Parents before children, so foreign keys can be checked as we go.
TABLE_ORDER = [
    "tbl_theatre", "tbl_registration", "tbl_login", "tbl_screens", "tbl_show_time",
    "tbl_movie", "tbl_shows", "tbl_bookings", "tbl_news", "tbl_contact",
]

_INSERT_RE = re.compile(r"INSERT INTO `(\w+)` \(([^)]*)\) VALUES\s*", re.IGNORECASE)
_ESCAPES = {"0": "\0", "n": "\n", "r": "\r", "t": "\t", "Z": "\x1a"}


def _parse_string(sql: str, i: int) -> tuple[str, int]:
    """Parse a single-quoted MySQL string starting at sql[i] == "'"."""
    out, i = [], i + 1
    while True:
        ch = sql[i]
        if ch == "\\":
            out.append(_ESCAPES.get(sql[i + 1], sql[i + 1]))
            i += 2
        elif ch == "'":
            if sql[i + 1 : i + 2] == "'":
                out.append("'")
                i += 2
            else:
                return "".join(out), i + 1
        else:
            out.append(ch)
            i += 1


def _parse_rows(sql: str, i: int) -> tuple[list[list], int]:
    """Parse `(v, ...), (v, ...);` starting at i. Returns rows and the index after ';'."""
    rows = []
    while True:
        while sql[i] in " \t\r\n,":
            i += 1
        if sql[i] == ";":
            return rows, i + 1
        if sql[i] != "(":
            raise ValueError(f"Unexpected {sql[i]!r} at offset {i}")
        i += 1
        row = []
        while True:
            while sql[i] in " \t\r\n":
                i += 1
            if sql[i] == "'":
                value, i = _parse_string(sql, i)
            else:
                end = i
                while sql[end] not in ",)":
                    end += 1
                raw = sql[i:end].strip()
                value = None if raw.upper() == "NULL" else raw
                i = end
            row.append(value)
            while sql[i] in " \t\r\n":
                i += 1
            if sql[i] == ",":
                i += 1
            elif sql[i] == ")":
                i += 1
                break
        rows.append(row)


def parse_dump(sql: str) -> dict[str, list[dict]]:
    tables: dict[str, list[dict]] = {}
    pos = 0
    while match := _INSERT_RE.search(sql, pos):
        columns = [c.strip().strip("`") for c in match.group(2).split(",")]
        rows, pos = _parse_rows(sql, match.end())
        tables.setdefault(match.group(1), []).extend(dict(zip(columns, row)) for row in rows)
    return tables


def _convert(column, raw):
    if raw is None:
        return None
    if isinstance(column.type, Date):
        return date.fromisoformat(raw)
    if isinstance(column.type, Time):
        return time.fromisoformat(raw)
    if isinstance(column.type, Integer):
        return int(raw)
    return str(raw)


def import_dump(sql: str, session: Session) -> dict[str, dict]:
    parsed = parse_dump(sql)
    report: dict[str, dict] = {}
    seen_keys: dict[str, set] = {}
    usernames: set[str] = set()
    ticket_ids: set[str] = set()

    for name in TABLE_ORDER:
        table = Base.metadata.tables[name]
        pk = list(table.primary_key.columns)[0]
        imported, skipped = 0, []
        seen_keys[name] = set()

        for raw_row in parsed.get(name, []):
            try:
                row = {col: _convert(table.c[col], value) for col, value in raw_row.items() if col in table.c}
            except ValueError as exc:
                skipped.append(f"{pk.name}={raw_row.get(pk.name)}: invalid value ({exc})")
                continue

            missing = [
                f"{fk.parent.name}={row.get(fk.parent.name)}"
                for fk in table.foreign_keys
                if row.get(fk.parent.name) is not None
                and row[fk.parent.name] not in seen_keys.get(fk.column.table.name, set())
            ]
            if missing:
                skipped.append(f"{pk.name}={row.get(pk.name)}: refers to missing {', '.join(missing)}")
                continue

            if name == "tbl_login":
                if row["username"] in usernames:
                    skipped.append(f"id={row['id']}: duplicate username {row['username']!r}")
                    continue
                usernames.add(row["username"])
                if row["user_type"] == models.UserType.CUSTOMER:
                    row["username"] = row["username"].lower()
                row["password"] = hash_password(row["password"])

            if name == "tbl_bookings":
                # Old rows can have a blank or repeated ticket id; ticket ids are now unique.
                if not row.get("ticket_id") or row["ticket_id"] in ticket_ids:
                    row["ticket_id"] = f"LEGACY{row['book_id']}"
                ticket_ids.add(row["ticket_id"])

            session.execute(insert(table), [row])
            seen_keys[name].add(row[pk.name])
            imported += 1

        report[name] = {"imported": imported, "skipped": skipped}
    sync_id_counters(session)  # the rows came with their own IDs
    session.commit()
    # The PHP screens only had a seat count; give each a seat layout of that size.
    report["seat layouts"] = {"imported": ensure_layouts(session), "skipped": []}
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dump", nargs="?", type=Path, default=DEFAULT_DUMP)
    parser.add_argument("--reset", action="store_true", help="drop and recreate all tables first")
    args = parser.parse_args(argv)

    if args.reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        if session.scalar(select(func.count()).select_from(models.Login)):
            print("The database already has data. Re-run with --reset to replace it.", file=sys.stderr)
            return 1
        report = import_dump(args.dump.read_text(encoding="utf-8"), session)

    for name, result in report.items():
        print(f"{name:18} imported {result['imported']:3}  skipped {len(result['skipped'])}")
        for reason in result["skipped"]:
            print(f"    - {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
