import os

# SQLAlchemy's optional compiled speedups (_util_cy*.pyd) are blocked by Windows
# Application Control / Smart App Control on some machines. The pure-Python fallback
# behaves identically, so use it unless told otherwise. Must run before SQLAlchemy loads,
# which is why every entry point imports `app` first.
os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT_RUNTIME", "1")
