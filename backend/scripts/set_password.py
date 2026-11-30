"""Set a new password for any login (admin, theatre or customer).

    python -m scripts.set_password admin "a-new-strong-password"
"""
import sys

from app.database import engine  # imported first: see app/__init__.py
from app.models import Login
from app.security import hash_password
from sqlalchemy import select
from sqlalchemy.orm import Session


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__)
        return 2
    username, password = args
    with Session(engine) as session:
        login = session.scalar(select(Login).where(Login.username == username))
        if login is None:
            print(f"No login named {username!r}", file=sys.stderr)
            return 1
        login.password = hash_password(password)
        session.commit()
    print(f"Password updated for {username}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
