"""uRezource backend — FastAPI + MongoDB.

App factory: wires routers (see routes/), startup indexes + seed, CORS. All routes live under /api.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, APIRouter
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from core import client, CORS_ORIGINS
from seed import ensure_indexes, seed
from routes import auth, listings, bookings, guides, messages, community, admin, safety, market, promos, verify_signup, billing, legal


@asynccontextmanager
async def lifespan(_: FastAPI):
    await ensure_indexes()
    await seed()
    from reviewer import ensure_reviewer_demo
    await ensure_reviewer_demo()
    import asyncio
    release_task = asyncio.create_task(bookings.release_loop())
    yield
    release_task.cancel()
    try:
        from jev import get_jev_client
        await get_jev_client().aclose()
    except Exception:
        pass
    client.close()


app = FastAPI(title="uRezource API", lifespan=lifespan)
api = APIRouter(prefix="/api")

for r in (auth.router, listings.router, bookings.router, guides.router, messages.router, community.router, admin.router, safety.router, market.router, promos.router, verify_signup.router, billing.router, legal.router):
    api.include_router(r)


@api.get("/")
async def root():
    return {"service": "uRezource", "status": "ok"}


@api.get("/brand/logo.png")
async def brand_logo():
    """Public logo used in transactional email headers."""
    return FileResponse(Path(__file__).parent / "static" / "logo.png", media_type="image/png",
                        headers={"Cache-Control": "public, max-age=604800"})


app.include_router(api)
app.add_middleware(
    CORSMiddleware, allow_origins=CORS_ORIGINS, allow_origin_regex=r"https://.*\.emergentagent\.com",
    allow_credentials=False, allow_methods=["*"], allow_headers=["*"],
)
