from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import engine
from app.models import Login, Movie, Theatre
from scripts.import_php_dump import DEFAULT_DUMP, import_dump, parse_dump


def test_parser_handles_escapes():
    sql = r"INSERT INTO `t` (`a`, `b`, `c`) VALUES (1, 'it\'s ''ok''', NULL), (2, 'x,y)', 3);"
    assert parse_dump(sql)["t"] == [{"a": "1", "b": "it's 'ok'", "c": None}, {"a": "2", "b": "x,y)", "c": "3"}]


def test_legacy_dump_imports_and_logins_still_work(client):
    with Session(engine) as session:
        report = import_dump(DEFAULT_DUMP.read_text(encoding="utf-8"), session)
        assert session.scalar(select(func.count()).select_from(Movie)) == report["tbl_movie"]["imported"] > 0
        assert session.scalar(select(func.count()).select_from(Theatre)) > 0
        assert all(l.password.startswith("$2") for l in session.scalars(select(Login)))
    # The dump has three logins named USR389436; only the first is kept.
    assert any("duplicate username" in s for s in report["tbl_login"]["skipped"])
    assert report["seat layouts"]["imported"] == report["tbl_screens"]["imported"]

    for username, password, portal in [("admin", "password", "admin"), ("theatre", "password", "theatre"),
                                       ("rahulreghunath11@gmail.com", "rahul", "customer")]:
        r = client.post("/api/auth/login", json={"username": username, "password": password, "portal": portal})
        assert r.status_code == 200, (username, r.text)
    assert client.get("/api/movies").json()
