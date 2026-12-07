from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import CORS_ORIGINS, FRONTEND_DIST, MEDIA_DIR
from .database import Base, SessionLocal, create_database_if_missing, engine
from .routers import admin, auth, bookings, public, theatre
from .seating import ensure_layouts


@asynccontextmanager
async def lifespan(_app: FastAPI):
    create_database_if_missing()  # PostgreSQL only: a new installation needs nothing done by hand
    Base.metadata.create_all(engine)  # also adds new tables (e.g. seats) to an existing database
    with SessionLocal() as db:
        ensure_layouts(db)  # screens from before seat selection get a default layout
    yield


app = FastAPI(title="Movie Booking API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])

for module in (auth, public, bookings, admin, theatre):
    app.include_router(module.router)

MEDIA_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")


@app.get("/api/health")
def health():
    return {"status": "ok"}


# Serve the built React app (frontend/dist) when it exists, so one process can host everything.
if FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith(("api/", "media/")):
            raise HTTPException(404)
        candidate = (FRONTEND_DIST / path).resolve()
        if path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
