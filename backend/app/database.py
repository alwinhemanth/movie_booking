from sqlalchemy import create_engine, event, make_url, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import DATABASE_URL

_is_sqlite = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=True,
)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_database_if_missing(url: str = DATABASE_URL) -> bool:
    """Make the PostgreSQL database the URL names if the server does not have it yet, so a new
    installation needs nothing done by hand. Returns whether it was made. Other databases need
    no such step (SQLite makes its file when first used)."""
    target = make_url(url)
    if target.get_backend_name() != "postgresql" or not target.database:
        return False
    # A database cannot be made from inside itself, or inside a transaction: ask from the
    # "postgres" database that every server has, with each statement applied at once.
    server = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with server.connect() as connection:
            if connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": target.database}):
                return False
            connection.execute(text(f"CREATE DATABASE {server.dialect.identifier_preparer.quote(target.database)}"))
            return True
    finally:
        server.dispose()


def sync_id_counters(db: Session) -> None:
    """Move every table's ID counter past the highest ID in use. Needed on PostgreSQL after rows
    were added with IDs of their own (an import, or a copy from another database): its counters
    only move when it hands out an ID itself. SQLite and MySQL always continue from the highest."""
    if db.get_bind().dialect.name != "postgresql":
        return
    quote = db.get_bind().dialect.identifier_preparer.quote
    for table in Base.metadata.sorted_tables:
        column = table.autoincrement_column
        if column is None:
            continue
        db.execute(text(
            "SELECT setval(pg_get_serial_sequence(:table, :column), "
            f"COALESCE((SELECT MAX({quote(column.name)}) FROM {quote(table.name)}), 0) + 1, false)"
        ), {"table": table.name, "column": column.name})
