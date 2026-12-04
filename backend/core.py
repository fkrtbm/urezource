"""Shared config, database handle, and auth helpers for the uRezource API."""
from __future__ import annotations

import os
import re
import time
import uuid
import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import jwt
import stripe
from dotenv import load_dotenv, dotenv_values
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorClient
from pwdlib import PasswordHash

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")  # deployment-injected env wins over committed .env
# Preview pods can carry a stale placeholder Stripe key in the process env; prefer the managed .env value then.
if os.environ.get("STRIPE_API_KEY") in ("", "sk_test_emergent"):
    _file_key = dotenv_values(ROOT_DIR / ".env").get("STRIPE_API_KEY")
    if _file_key and _file_key != "sk_test_emergent":
        os.environ["STRIPE_API_KEY"] = _file_key

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ISSUER = os.environ.get("JWT_ISSUER", "urezource-api")
ACCESS_TOKEN_MINUTES = int(os.environ.get("ACCESS_TOKEN_MINUTES", "10080"))
PLATFORM_FEE_BPS = int(os.environ.get("PLATFORM_FEE_BPS", "2000"))
EMERGENT_LLM_KEY = os.environ.get("EMERGENT_LLM_KEY", "")
EMERGENT_EMAIL_KEY = os.environ.get("EMERGENT_EMAIL_KEY", "")
EMAIL_FROM_NAME = os.environ.get("EMAIL_FROM_NAME", "uRezource")
STRIPE_API_KEY = os.environ.get("STRIPE_API_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
PUBLIC_APP_URL = os.environ.get("PUBLIC_APP_URL", "")
# Browsers only: native apps send no Origin. Allow the public web app + local dev; extra via CORS_ORIGINS (comma-separated).
CORS_ORIGINS = [o for o in {PUBLIC_APP_URL.rstrip("/"), "http://localhost:3000", "http://localhost:8081",
                            *[x.strip() for x in os.environ.get("CORS_ORIGINS", "").split(",")]} if o]
APP_NAME = os.environ.get("APP_NAME", "urezource")
EMERGENT_PUSH_KEY = os.environ.get("EMERGENT_PUSH_KEY", "placeholder")

# Integration proxy base URLs are constants per the playbooks (survive deployment).
INTEGRATIONS_BASE_URL = "https://integrations.emergentagent.com"
PUSH_BASE_URL = INTEGRATIONS_BASE_URL
EMAIL_BASE_URL = INTEGRATIONS_BASE_URL
STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or INTEGRATIONS_BASE_URL
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"

STRIPE_CONFIGURED = bool(STRIPE_API_KEY and STRIPE_API_KEY != "sk_test_emergent")
if STRIPE_API_KEY:
    stripe.api_key = STRIPE_API_KEY

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

pw = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger("urezource")
logging.basicConfig(level=logging.INFO)


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def make_id() -> str:
    return str(uuid.uuid4())


def make_token(user: dict) -> str:
    """JWT carries the user's token_version; bumping it (password change/reset/delete) revokes all older tokens."""
    n = now()
    return jwt.encode(
        {"sub": user["id"], "iss": JWT_ISSUER, "iat": n, "exp": n + timedelta(minutes=ACCESS_TOKEN_MINUTES),
         "ver": int(user.get("token_version", 0))},
        JWT_SECRET, algorithm="HS256",
    )


def strip_id(doc: dict) -> dict:
    if doc is None:
        return doc
    doc.pop("_id", None)
    doc.pop("hashed_password", None)
    return doc


def public_user(u: dict) -> dict:
    """Fields of a user that are safe to show to other users."""
    return {
        "id": u["id"], "display_name": u["display_name"], "avatar_url": u.get("avatar_url"),
        "bio": u.get("bio", ""), "offer": u.get("offer", ""), "skills": u.get("skills") or [], "website": u.get("website", ""),
        "favorites_count": int(u.get("favorites_count", 0)), "institution_id": u.get("institution_id"),
        "institution_name": u.get("institution_name"), "verified_school": bool(u.get("verified_school")),
        "role_mode": u.get("role_mode"), "created_at": u.get("created_at"),
        "order_status": u.get("order_status") if u.get("order_status") in ("open", "closed") else None,
    }


async def get_current_user(request: Request, creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> dict:
    err = HTTPException(status_code=401, detail="Invalid or expired token")
    if not creds:
        raise err
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"], issuer=JWT_ISSUER)
    except jwt.PyJWTError:
        raise err
    uid = payload.get("sub")
    if not uid:
        raise err
    user = await db.users.find_one({"id": uid})
    if not user or user.get("status") == "deleted":
        raise err
    if user.get("status") == "suspended":
        raise HTTPException(status_code=403, detail="Your account is suspended. Contact support@urezource.ca.")
    if int(payload.get("ver", 0)) != int(user.get("token_version", 0)):
        raise err  # revoked by a password change / reset / account deletion
    # Verified sign-up gate (server-side): unverified accounts can read and finish verification, but not write.
    if (request.method not in ("GET", "HEAD", "OPTIONS") and user.get("role") != "admin" and not user.get("contact_verified")
            and not request.url.path.startswith(("/api/auth/", "/api/push/", "/api/uploads"))):
        raise HTTPException(status_code=403, detail="Please verify your school email and phone first.")
    return user


async def get_optional_user(request: Request, creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> Optional[dict]:
    """Like get_current_user but returns None for anonymous/invalid tokens (public endpoints that personalize)."""
    if not creds:
        return None
    try:
        return await get_current_user(request, creds)
    except HTTPException:
        return None


def safe_regex(term: str, max_len: int = 64) -> str:
    """User search input -> literal (escaped) regex, length-capped, so it can never trigger ReDoS."""
    return re.escape(term.strip()[:max_len])


# ---- tiny in-memory per-IP rate limiter for credential endpoints (single-instance; swap for Redis at scale)
_rate_buckets: dict[str, list[float]] = defaultdict(list)


def client_key(request: Request, scope: str = "") -> str:
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[-1].strip()  # last hop = added by our ingress, not client-controlled
    return f"{request.url.path}:{scope}:{ip}"


def rl_check(key: str, limit: int, window_seconds: int) -> None:
    cutoff = time.monotonic() - window_seconds
    _rate_buckets[key] = [t for t in _rate_buckets[key] if t > cutoff]
    if len(_rate_buckets[key]) >= limit:
        raise HTTPException(429, "Too many attempts. Please wait a minute and try again.")


def rl_hit(key: str) -> None:
    _rate_buckets[key].append(time.monotonic())


def rate_limit(limit: int, window_seconds: int):
    """Dependency: every call counts (signup, forgot/reset password, social exchanges)."""
    async def dep(request: Request):
        key = client_key(request)
        rl_check(key, limit, window_seconds)
        rl_hit(key)
    return Depends(dep)


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    return user


# ---------------------------------------------------------------- private file links
import hashlib as _hashlib  # noqa: E402
import hmac as _hmac  # noqa: E402

FILE_LINK_TTL = 3600


def file_sig(file_id: str, exp: int) -> str:
    return _hmac.new(JWT_SECRET.encode(), f"file:{file_id}:{exp}".encode(), _hashlib.sha256).hexdigest()[:40]


def private_file_url(file_id: str) -> str:
    """Short-lived signed link for a private upload (only handed to people allowed to see it)."""
    exp = (int(time.time()) // FILE_LINK_TTL + 2) * FILE_LINK_TTL  # 1–2h, stable within the hour for caching
    return f"/api/files/{file_id}?exp={exp}&sig={file_sig(file_id, exp)}"


def valid_file_sig(file_id: str, exp: Optional[int], sig: Optional[str]) -> bool:
    return bool(exp and sig and exp > time.time() and _hmac.compare_digest(file_sig(file_id, int(exp)), sig))


def file_id_of(ref: str) -> str:
    """Accepts an upload id, '/api/files/<id>' or a full URL and returns the id."""
    ref = (ref or "").split("?")[0].rstrip("/")
    return ref.rsplit("/", 1)[-1]


async def make_files_private(refs: list, allowed_user_ids: list, owner_id: Optional[str] = None, purpose: Optional[str] = None) -> list:
    """Mark referenced uploads private for the given people. Returns ids that exist (and belong to owner / have purpose when given).
    New disputes pass purpose='dispute' so public images (avatars, listing photos) can't be hidden by attaching them."""
    ids = []
    for r in refs:
        fid = file_id_of(str(r))
        q = {"id": fid, **({"owner_id": owner_id} if owner_id else {}), **({"purpose": purpose} if purpose else {})}
        res = await db.uploads.update_one(q, {"$set": {"private": True}, "$addToSet": {"allowed_user_ids": {"$each": allowed_user_ids}}})
        if res.matched_count:
            ids.append(fid)
    return ids
