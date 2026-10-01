"""uRezource backend - FastAPI + MongoDB.

Full marketplace API: auth, institutions, categories, listings, bookings,
messaging, reviews, guides, favorites, reports, AI matching, admin.
"""
from __future__ import annotations

import os
import re
import uuid
import base64
import random
import logging
import ipaddress
from datetime import datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional, List, Literal, Annotated
from urllib.parse import urlparse

import httpx
import jwt
import stripe
import requests as sync_requests
from bson import ObjectId
from dotenv import load_dotenv
from fastapi import FastAPI, APIRouter, Depends, HTTPException, status, Query, Request, UploadFile, File
from fastapi.responses import Response, RedirectResponse
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorClient
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field

from institutions_seed import CANADIAN_INSTITUTIONS, CATEGORIES, PROVINCES

# --- setup ---
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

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
APP_NAME = os.environ.get("APP_NAME", "urezource")
EMERGENT_PUSH_KEY = os.environ.get("EMERGENT_PUSH_KEY", "placeholder")
PUSH_BASE_URL = "https://integrations.emergentagent.com"

# Email proxy is a constant per playbook.
EMAIL_BASE_URL = "https://integrations.emergentagent.com"

# Storage proxy
STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
_storage_key: Optional[str] = None

if STRIPE_API_KEY:
    stripe.api_key = STRIPE_API_KEY

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

pw = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger("urezource")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="uRezource API")
api = APIRouter(prefix="/api")


# --- helpers ---
def now() -> datetime:
    return datetime.now(timezone.utc)

def make_id() -> str:
    return str(uuid.uuid4())

def make_token(user_id: str) -> str:
    n = now()
    return jwt.encode(
        {"sub": user_id, "iss": JWT_ISSUER, "iat": n, "exp": n + timedelta(minutes=ACCESS_TOKEN_MINUTES)},
        JWT_SECRET, algorithm="HS256",
    )

def strip_id(doc: dict) -> dict:
    if doc is None:
        return doc
    doc.pop("_id", None)
    doc.pop("hashed_password", None)
    return doc

async def get_current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> dict:
    err = HTTPException(status_code=401, detail="Invalid or expired token")
    if not creds:
        raise err
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"], issuer=JWT_ISSUER)
        uid = payload.get("sub")
        if not uid:
            raise err
        user = await db.users.find_one({"id": uid})
        if not user:
            raise err
        return user
    except jwt.PyJWTError:
        raise err

async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    return user


# --- Models ---
Role = Literal["rezourcing", "rezourcer", "rezourceful"]

class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    role_mode: Role = "rezourcer"

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class ProfileUpdateIn(BaseModel):
    display_name: Optional[str] = None
    role_mode: Optional[Role] = None
    institution_id: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    theme: Optional[Literal["light", "dark", "system"]] = None
    notify_bookings: Optional[bool] = None
    notify_messages: Optional[bool] = None
    notify_marketing: Optional[bool] = None

class ListingIn(BaseModel):
    title: str
    description: str
    category_slug: str
    listing_type: Literal["service", "rental", "guide"]
    price_cents: int = Field(ge=0)
    currency: str = "cad"
    photos: List[str] = []
    location: Optional[str] = None
    availability: Optional[str] = None
    cancellation_policy: Optional[str] = "flexible"

class BookingIn(BaseModel):
    listing_id: str
    scheduled_at: Optional[str] = None
    notes: Optional[str] = None

class MessageIn(BaseModel):
    conversation_id: Optional[str] = None
    to_user_id: str
    listing_id: Optional[str] = None
    booking_id: Optional[str] = None
    text: str

class ReviewIn(BaseModel):
    booking_id: str
    rating: int = Field(ge=1, le=5)
    comment: str = ""

class GuideIn(BaseModel):
    title: str
    body: str
    tags: List[str] = []
    cover_url: Optional[str] = None
    category_slug: Optional[str] = None
    co_author_emails: List[EmailStr] = []

class GuideInviteIn(BaseModel):
    guide_id: str
    email: EmailStr

class AIRequestIn(BaseModel):
    query: str

class ReportIn(BaseModel):
    target_type: Literal["listing", "guide", "user", "message"]
    target_id: str
    reason: str


# --- Startup: indexes + seed ---
@app.on_event("startup")
async def startup():
    await db.users.create_index("email", unique=True)
    await db.institutions.create_index([("name", 1)])
    await db.listings.create_index([("status", 1), ("category_slug", 1)])
    await db.bookings.create_index([("customer_id", 1)])
    await db.messages.create_index([("conversation_id", 1), ("created_at", 1)])
    await db.notifications.create_index([("user_id", 1), ("read", 1), ("created_at", -1)])
    await db.stripe_events.create_index("id", unique=True)
    await db.uploads.create_index("id", unique=True)
    await db.verify_codes.create_index("user_id", unique=True)

    # Seed institutions
    if await db.institutions.count_documents({}) == 0:
        docs = [
            {"id": make_id(), "name": n, "province": p, "type": t, "active": True}
            for (n, p, t) in CANADIAN_INSTITUTIONS
        ]
        await db.institutions.insert_many(docs)

    # Seed categories
    if await db.categories.count_documents({}) == 0:
        docs = [
            {"id": make_id(), "name": n, "slug": s, "kind": k, "icon": ic, "enabled": True}
            for (n, s, k, ic) in CATEGORIES
        ]
        await db.categories.insert_many(docs)

    # Seed admin + demo users + listings
    if await db.users.count_documents({}) == 0:
        await _seed_demo_data()


async def _seed_demo_data():
    uoft = await db.institutions.find_one({"name": "University of Toronto"})
    mcgill = await db.institutions.find_one({"name": "McGill University"})

    demo_users = [
        ("admin@urezource.ca", "Admin1234!", "uRezource Admin", "admin", "rezourceful", uoft),
        ("maya@urezource.ca", "Demo1234!", "Maya Chen", "user", "rezourcing", uoft),
        ("liam@urezource.ca", "Demo1234!", "Liam Patel", "user", "rezourceful", mcgill),
        ("sara@urezource.ca", "Demo1234!", "Sara Okonkwo", "user", "rezourcer", uoft),
    ]
    inserted = {}
    for email, password, name, role, mode, inst in demo_users:
        uid = make_id()
        doc = {
            "id": uid, "email": email, "hashed_password": pw.hash(password),
            "display_name": name, "role": role, "role_mode": mode,
            "institution_id": inst["id"] if inst else None,
            "institution_name": inst["name"] if inst else None,
            "bio": f"Hi, I'm {name.split()[0]}!", "avatar_url": None,
            "theme": "system", "created_at": now(), "verified_school": True,
        }
        await db.users.insert_one(doc)
        inserted[email] = doc

    maya = inserted["maya@urezource.ca"]
    liam = inserted["liam@urezource.ca"]

    demo_listings = [
        (maya, "MCAT Tutoring — 99th percentile", "One-on-one MCAT prep. Focused on CARS and Bio.", "tutoring", "service", 4500, "St. George Campus", "Weekdays 6-9pm"),
        (maya, "Grad Photos on campus", "Editorial-style grad portraits at U of T. 2hr session + 30 edits.", "grad-photos", "service", 12000, "St. George Campus", "Weekends"),
        (liam, "Move-in help near McGill", "Two person crew, 3 hours, dolly included.", "moving", "service", 8000, "Milton-Parc", "Aug 15 - Sep 5"),
        (liam, "IKEA Malm dresser (rent)", "3-drawer, white. Rent by the semester.", "storage", "rental", 3000, "McGill Ghetto", "Sep-Dec"),
        (maya, "Organic Chem Notes — Full Course", "Hand-crafted notes. 82 pages. Free.", "notes", "guide", 0, None, None),
    ]
    for user, title, desc, cat, ltype, price, loc, avail in demo_listings:
        await db.listings.insert_one({
            "id": make_id(), "provider_id": user["id"], "provider_name": user["display_name"],
            "institution_id": user["institution_id"], "institution_name": user["institution_name"],
            "title": title, "description": desc, "category_slug": cat, "listing_type": ltype,
            "price_cents": price, "currency": "cad",
            "photos": [], "location": loc, "availability": avail,
            "cancellation_policy": "flexible",
            "status": "active", "rating_avg": 4.8, "rating_count": 12,
            "created_at": now(),
        })

    demo_guides = [
        (liam, "How to survive frosh week", "Hydrate, meet 3 people/day, skip the boat cruise.", ["frosh", "life"]),
        (maya, "Landing your first co-op", "Tailor resume to 1 role. Cold DMs work. Own the story.", ["career", "coop"]),
    ]
    for user, title, body, tags in demo_guides:
        await db.guides.insert_one({
            "id": make_id(), "author_id": user["id"], "author_name": user["display_name"],
            "title": title, "body": body, "tags": tags, "cover_url": None,
            "category_slug": "guides", "status": "published",
            "institution_id": user["institution_id"], "institution_name": user["institution_name"],
            "created_at": now(), "views": 100, "bookmarks": 12,
        })


# --- Storage helpers ---
def _init_storage_sync() -> Optional[str]:
    global _storage_key
    if _storage_key:
        return _storage_key
    if not EMERGENT_LLM_KEY:
        return None
    try:
        resp = sync_requests.post(f"{STORAGE_URL}/init", json={"emergent_key": EMERGENT_LLM_KEY}, timeout=30)
        resp.raise_for_status()
        _storage_key = resp.json().get("storage_key")
        return _storage_key
    except Exception as e:
        logger.warning(f"storage init failed: {e}")
        return None

def _put_object_sync(path: str, data: bytes, content_type: str) -> dict:
    global _storage_key
    key = _init_storage_sync()
    if not key:
        raise RuntimeError("Storage not initialized")
    resp = sync_requests.put(
        f"{STORAGE_URL}/objects/{path}",
        headers={"X-Storage-Key": key, "Content-Type": content_type},
        data=data, timeout=120,
    )
    if resp.status_code == 503:
        # stale key: reset and retry once
        _storage_key = None
        key = _init_storage_sync()
        resp = sync_requests.put(
            f"{STORAGE_URL}/objects/{path}",
            headers={"X-Storage-Key": key, "Content-Type": content_type},
            data=data, timeout=120,
        )
    resp.raise_for_status()
    return resp.json()

def _get_object_sync(path: str) -> tuple[bytes, str]:
    global _storage_key
    key = _init_storage_sync()
    resp = sync_requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=60)
    if resp.status_code == 503:
        _storage_key = None
        key = _init_storage_sync()
        resp = sync_requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=60)
    resp.raise_for_status()
    return resp.content, resp.headers.get("Content-Type", "application/octet-stream")


# --- Email helpers (Emergent Resend) ---
_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = ("reply with your password", "reply with the code", "send your password", "cvv",
             "send us your password", "enter your password below", "confirm your card number",
             "your full card number", "seed phrase", "recovery phrase", "verify your card",
             "social security number", "confirm your bank details")
_HOSTISH = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)

def _host_ok(host: str) -> bool:
    if not host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not any(host == s or host.endswith("." + s) for s in _SHORTENERS)

def _same_site(shown: str, real: str) -> bool:
    return shown == real or real.endswith("." + shown) or shown.endswith("." + real)

class _EmailScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.anchors = set(), [], []
        self._href, self._text = None, []
    def handle_starttag(self, tag, attrs):
        self.tags.add(tag.lower())
        self.urls += [v for k, v in attrs if k.lower() in ("href", "src") and v]
        if tag.lower() == "a":
            self._href = dict((k.lower(), v) for k, v in attrs).get("href")
            self._text = []
    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)
    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text)))
            self._href, self._text = None, []

def _assert_safe_email(subject: str, html: str) -> None:
    scan = _EmailScan(); scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email (G2)")
    body = f"{subject}\n{html}".lower()
    for p in _CRED_ASK:
        if p in body:
            raise ValueError(f"Email asks the recipient for credentials: {p!r} (G2)")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r} (G3)")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened, numeric-host or credential-bearing URL: {url!r} (G3)")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} ≠ real link host {real!r} (G3)")

async def send_email(*, to: str, subject: str, html: str) -> Optional[str]:
    _assert_safe_email(subject, html)
    if not EMERGENT_EMAIL_KEY:
        logger.warning("EMERGENT_EMAIL_KEY not set — skipping actual email send")
        return None
    payload = {"to": [to], "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{EMAIL_BASE_URL}/api/v1/email/send",
            headers={"X-Email-Key": EMERGENT_EMAIL_KEY},
            json=payload,
        )
    if resp.status_code >= 400:
        logger.error(f"email send failed: {resp.status_code} {resp.text}")
        raise HTTPException(502, "Failed to send email")
    return resp.json().get("id")


# --- Notification helper ---
async def create_notification(*, user_id: str, kind: str, title: str, body: str, link: Optional[str] = None, meta: Optional[dict] = None) -> None:
    """Create an in-app notification (respects user's notification preferences).
    Also fires a push notification (if EMERGENT_PUSH_KEY is set to a real value).
    """
    user = await db.users.find_one({"id": user_id})
    if not user:
        return
    if kind == "booking" and not user.get("notify_bookings", True):
        return
    if kind == "message" and not user.get("notify_messages", True):
        return
    if kind == "marketing" and not user.get("notify_marketing", False):
        return
    doc = {
        "id": make_id(), "user_id": user_id, "kind": kind, "title": title,
        "body": body, "link": link, "meta": meta or {},
        "read": False, "created_at": now(),
    }
    await db.notifications.insert_one(doc)
    # Fire-and-forget push notification (non-blocking)
    try:
        await send_push([user_id], {
            "title": title, "message": body,
            "action_url": link or "/",
        })
    except Exception as e:
        logger.warning(f"push send failed (non-blocking): {e}")


async def send_push(recipients: List[str], data: dict) -> None:
    """Send push via Emergent managed relay. Silently no-ops when key is placeholder or in preview."""
    if not recipients:
        return
    if not EMERGENT_PUSH_KEY or EMERGENT_PUSH_KEY == "placeholder":
        return  # dormant until deploy replaces key
    if "title" not in data or "message" not in data:
        return
    payload = {"recipients": recipients[:100], "data": data}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{PUSH_BASE_URL}/api/v1/push/trigger",
                headers={"X-Push-Key": EMERGENT_PUSH_KEY},
                json=payload,
            )
        if resp.status_code >= 400:
            logger.warning(f"push send returned {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        logger.warning(f"push relay error: {e}")


# --- Routes: auth ---
@api.post("/auth/signup")
async def signup(body: SignupIn):
    email = body.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(409, "Email already registered")
    uid = make_id()
    doc = {
        "id": uid, "email": email, "hashed_password": pw.hash(body.password),
        "display_name": body.display_name, "role": "user", "role_mode": body.role_mode,
        "institution_id": None, "institution_name": None,
        "bio": "", "avatar_url": None, "theme": "system",
        "created_at": now(), "verified_school": False,
        "notify_bookings": True, "notify_messages": True, "notify_marketing": False,
    }
    await db.users.insert_one(doc)
    return {"access_token": make_token(uid), "user": strip_id(dict(doc))}

@api.post("/auth/login")
async def login(body: LoginIn):
    email = body.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not pw.verify(body.password, user["hashed_password"]):
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token": make_token(user["id"]), "user": strip_id(dict(user))}

@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return strip_id(dict(user))

@api.patch("/auth/me")
async def update_me(body: ProfileUpdateIn, user: dict = Depends(get_current_user)):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if "institution_id" in updates:
        inst = await db.institutions.find_one({"id": updates["institution_id"]})
        if inst:
            updates["institution_name"] = inst["name"]
            updates["verified_school"] = True
    if updates:
        await db.users.update_one({"id": user["id"]}, {"$set": updates})
    updated = await db.users.find_one({"id": user["id"]})
    return strip_id(dict(updated))


# --- Routes: institutions & categories ---
@api.get("/institutions")
async def list_institutions(q: str = "", province: str = "", limit: int = 100):
    query: dict = {"active": True}
    if province:
        query["province"] = province
    if q:
        query["name"] = {"$regex": q, "$options": "i"}
    docs = await db.institutions.find(query, {"_id": 0}).limit(limit).to_list(limit)
    return docs

@api.get("/provinces")
async def list_provinces():
    return [{"code": c, "name": n} for c, n in PROVINCES]

@api.get("/categories")
async def list_categories():
    return await db.categories.find({"enabled": True}, {"_id": 0}).to_list(200)


# --- Routes: listings ---
@api.get("/listings")
async def list_listings(
    q: str = "", category_slug: str = "", listing_type: str = "",
    institution_id: str = "", province: str = "", limit: int = 50
):
    query: dict = {"status": "active"}
    if category_slug:
        query["category_slug"] = category_slug
    if listing_type:
        query["listing_type"] = listing_type
    if institution_id:
        query["institution_id"] = institution_id
    if q:
        query["$or"] = [
            {"title": {"$regex": q, "$options": "i"}},
            {"description": {"$regex": q, "$options": "i"}},
        ]
    docs = await db.listings.find(query, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    return docs

@api.get("/listings/{listing_id}")
async def get_listing(listing_id: str):
    doc = await db.listings.find_one({"id": listing_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Listing not found")
    return doc

@api.post("/listings")
async def create_listing(body: ListingIn, user: dict = Depends(get_current_user)):
    lid = make_id()
    doc = {
        "id": lid, "provider_id": user["id"], "provider_name": user["display_name"],
        "institution_id": user.get("institution_id"), "institution_name": user.get("institution_name"),
        **body.model_dump(),
        "status": "active", "rating_avg": 0.0, "rating_count": 0, "created_at": now(),
    }
    await db.listings.insert_one(doc)
    return strip_id(doc)

@api.patch("/listings/{listing_id}")
async def update_listing(listing_id: str, body: ListingIn, user: dict = Depends(get_current_user)):
    listing = await db.listings.find_one({"id": listing_id})
    if not listing:
        raise HTTPException(404, "Listing not found")
    if listing["provider_id"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(403, "Not your listing")
    await db.listings.update_one({"id": listing_id}, {"$set": body.model_dump()})
    updated = await db.listings.find_one({"id": listing_id}, {"_id": 0})
    return updated

@api.delete("/listings/{listing_id}")
async def delete_listing(listing_id: str, user: dict = Depends(get_current_user)):
    listing = await db.listings.find_one({"id": listing_id})
    if not listing:
        raise HTTPException(404)
    if listing["provider_id"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(403)
    await db.listings.update_one({"id": listing_id}, {"$set": {"status": "deleted"}})
    return {"ok": True}

@api.get("/my/listings")
async def my_listings(user: dict = Depends(get_current_user)):
    docs = await db.listings.find(
        {"provider_id": user["id"], "status": {"$ne": "deleted"}}, {"_id": 0}
    ).sort("created_at", -1).to_list(200)
    return docs


# --- Favorites ---
@api.post("/favorites/{listing_id}")
async def toggle_favorite(listing_id: str, user: dict = Depends(get_current_user)):
    existing = await db.favorites.find_one({"user_id": user["id"], "listing_id": listing_id})
    if existing:
        await db.favorites.delete_one({"_id": existing["_id"]})
        return {"favorited": False}
    await db.favorites.insert_one({"id": make_id(), "user_id": user["id"], "listing_id": listing_id, "created_at": now()})
    return {"favorited": True}

@api.get("/favorites")
async def get_favorites(user: dict = Depends(get_current_user)):
    favs = await db.favorites.find({"user_id": user["id"]}, {"_id": 0}).to_list(200)
    ids = [f["listing_id"] for f in favs]
    listings = await db.listings.find({"id": {"$in": ids}, "status": "active"}, {"_id": 0}).to_list(200)
    return listings


# --- Bookings ---
@api.post("/bookings")
async def create_booking(body: BookingIn, user: dict = Depends(get_current_user)):
    listing = await db.listings.find_one({"id": body.listing_id})
    if not listing:
        raise HTTPException(404, "Listing not found")
    if listing["provider_id"] == user["id"]:
        raise HTTPException(400, "Cannot book your own listing")
    amount = int(listing["price_cents"])
    fee = (amount * PLATFORM_FEE_BPS) // 10000
    bid = make_id()
    doc = {
        "id": bid, "listing_id": body.listing_id, "listing_title": listing["title"],
        "customer_id": user["id"], "customer_name": user["display_name"],
        "provider_id": listing["provider_id"], "provider_name": listing["provider_name"],
        "amount_cents": amount, "platform_fee_cents": fee, "currency": listing["currency"],
        "status": "pending",  # pending -> confirmed -> completed -> reviewed
        "payment_status": "unpaid",  # unpaid -> paid -> refunded
        "scheduled_at": body.scheduled_at, "notes": body.notes or "",
        "created_at": now(),
    }
    await db.bookings.insert_one(doc)
    await create_notification(
        user_id=listing["provider_id"], kind="booking",
        title="New booking request",
        body=f"{user['display_name']} wants to book \"{listing['title']}\"",
        link=f"/(app)/booking/{bid}", meta={"booking_id": bid, "listing_id": body.listing_id},
    )
    return strip_id(doc)

@api.get("/bookings")
async def list_bookings(role: str = "customer", user: dict = Depends(get_current_user)):
    if role == "provider":
        query = {"provider_id": user["id"]}
    else:
        query = {"customer_id": user["id"]}
    docs = await db.bookings.find(query, {"_id": 0}).sort("created_at", -1).to_list(200)
    return docs

@api.post("/bookings/{booking_id}/pay")
async def mock_pay_booking(booking_id: str, user: dict = Depends(get_current_user)):
    """Mock Stripe checkout — mark as paid. Real Stripe flow can be wired later."""
    booking = await db.bookings.find_one({"id": booking_id})
    if not booking or booking["customer_id"] != user["id"]:
        raise HTTPException(404)
    await db.bookings.update_one({"id": booking_id}, {"$set": {"payment_status": "paid", "status": "confirmed", "paid_at": now()}})
    updated = await db.bookings.find_one({"id": booking_id}, {"_id": 0})
    return updated

@api.post("/bookings/{booking_id}/complete")
async def complete_booking(booking_id: str, user: dict = Depends(get_current_user)):
    booking = await db.bookings.find_one({"id": booking_id})
    if not booking:
        raise HTTPException(404)
    if user["id"] not in (booking["provider_id"], booking["customer_id"]):
        raise HTTPException(403)
    await db.bookings.update_one({"id": booking_id}, {"$set": {"status": "completed", "completed_at": now()}})
    updated = await db.bookings.find_one({"id": booking_id}, {"_id": 0})
    return updated

@api.post("/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: str, user: dict = Depends(get_current_user)):
    booking = await db.bookings.find_one({"id": booking_id})
    if not booking or user["id"] not in (booking["provider_id"], booking["customer_id"]):
        raise HTTPException(404)
    await db.bookings.update_one({"id": booking_id}, {"$set": {"status": "cancelled"}})
    return {"ok": True}


# --- Reviews ---
@api.post("/reviews")
async def create_review(body: ReviewIn, user: dict = Depends(get_current_user)):
    booking = await db.bookings.find_one({"id": body.booking_id})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking["customer_id"] != user["id"]:
        raise HTTPException(403, "Only the customer can review")
    if booking["status"] != "completed":
        raise HTTPException(400, "Booking must be completed before reviewing")
    if await db.reviews.find_one({"booking_id": body.booking_id}):
        raise HTTPException(409, "Already reviewed")
    doc = {
        "id": make_id(), "booking_id": body.booking_id,
        "listing_id": booking["listing_id"], "provider_id": booking["provider_id"],
        "reviewer_id": user["id"], "reviewer_name": user["display_name"],
        "rating": body.rating, "comment": body.comment, "created_at": now(),
    }
    await db.reviews.insert_one(doc)
    # update listing avg
    revs = await db.reviews.find({"listing_id": booking["listing_id"]}).to_list(1000)
    avg = sum(r["rating"] for r in revs) / len(revs)
    await db.listings.update_one({"id": booking["listing_id"]}, {"$set": {"rating_avg": round(avg, 2), "rating_count": len(revs)}})
    await db.bookings.update_one({"id": body.booking_id}, {"$set": {"status": "reviewed"}})
    return strip_id(doc)

@api.get("/listings/{listing_id}/reviews")
async def listing_reviews(listing_id: str):
    return await db.reviews.find({"listing_id": listing_id}, {"_id": 0}).sort("created_at", -1).to_list(200)


# --- Messages ---
def _conv_key(a: str, b: str, listing_id: Optional[str]) -> str:
    lo, hi = sorted([a, b])
    return f"{lo}:{hi}:{listing_id or 'none'}"

@api.post("/messages")
async def send_message(body: MessageIn, user: dict = Depends(get_current_user)):
    other = await db.users.find_one({"id": body.to_user_id})
    if not other:
        raise HTTPException(404, "Recipient not found")
    key = _conv_key(user["id"], body.to_user_id, body.listing_id)
    conv = await db.conversations.find_one({"key": key})
    if not conv:
        conv = {
            "id": make_id(), "key": key, "participants": [user["id"], body.to_user_id],
            "participant_names": {user["id"]: user["display_name"], body.to_user_id: other["display_name"]},
            "listing_id": body.listing_id, "booking_id": body.booking_id,
            "last_message": body.text, "last_at": now(), "created_at": now(),
        }
        await db.conversations.insert_one(conv)
    else:
        await db.conversations.update_one({"id": conv["id"]}, {"$set": {"last_message": body.text, "last_at": now()}})

    msg = {
        "id": make_id(), "conversation_id": conv["id"],
        "from_user_id": user["id"], "from_user_name": user["display_name"],
        "to_user_id": body.to_user_id, "text": body.text,
        "created_at": now(), "read": False,
    }
    await db.messages.insert_one(msg)
    await create_notification(
        user_id=body.to_user_id, kind="message",
        title=f"New message from {user['display_name']}",
        body=body.text[:100],
        link=f"/(app)/conversation/{conv['id']}",
        meta={"conversation_id": conv["id"]},
    )
    return strip_id(msg)

@api.get("/conversations")
async def list_conversations(user: dict = Depends(get_current_user)):
    convs = await db.conversations.find({"participants": user["id"]}, {"_id": 0}).sort("last_at", -1).to_list(200)
    return convs

@api.get("/conversations/{conv_id}/messages")
async def conv_messages(conv_id: str, user: dict = Depends(get_current_user)):
    conv = await db.conversations.find_one({"id": conv_id})
    if not conv or user["id"] not in conv["participants"]:
        raise HTTPException(404)
    msgs = await db.messages.find({"conversation_id": conv_id}, {"_id": 0}).sort("created_at", 1).to_list(1000)
    await db.messages.update_many({"conversation_id": conv_id, "to_user_id": user["id"]}, {"$set": {"read": True}})
    return msgs


# --- Guides ---
@api.get("/guides")
async def list_guides(q: str = "", tag: str = "", institution_id: str = "", limit: int = 50):
    query: dict = {"status": "published"}
    if tag:
        query["tags"] = tag
    if institution_id:
        query["institution_id"] = institution_id
    if q:
        query["$or"] = [
            {"title": {"$regex": q, "$options": "i"}},
            {"body": {"$regex": q, "$options": "i"}},
        ]
    return await db.guides.find(query, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)

@api.get("/guides/{guide_id}")
async def get_guide(guide_id: str):
    doc = await db.guides.find_one({"id": guide_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404)
    await db.guides.update_one({"id": guide_id}, {"$inc": {"views": 1}})
    return doc

@api.post("/guides")
async def create_guide(body: GuideIn, user: dict = Depends(get_current_user)):
    # Resolve co-author emails to user IDs (must be existing users)
    co_authors = []
    for e in (body.co_author_emails or []):
        em = str(e).lower().strip()
        if em == user["email"]:
            continue
        co = await db.users.find_one({"email": em})
        if co:
            co_authors.append({"id": co["id"], "email": co["email"], "display_name": co["display_name"], "avatar_url": co.get("avatar_url")})
    guide_data = body.model_dump()
    guide_data.pop("co_author_emails", None)
    doc = {
        "id": make_id(), "author_id": user["id"], "author_name": user["display_name"],
        "author_avatar_url": user.get("avatar_url"),
        "co_authors": co_authors,
        "institution_id": user.get("institution_id"), "institution_name": user.get("institution_name"),
        **guide_data,
        "status": "published", "views": 0, "bookmarks": 0, "created_at": now(),
    }
    await db.guides.insert_one(doc)
    # Notify co-authors
    for co in co_authors:
        await create_notification(
            user_id=co["id"], kind="guide",
            title=f"{user['display_name']} added you as co-author",
            body=f'"{body.title}" — you both get credit on uRezource.',
            link=f"/(app)/guide/{doc['id']}",
            meta={"guide_id": doc["id"]},
        )
    return strip_id(doc)

@api.post("/guides/{guide_id}/co-authors")
async def add_co_author(guide_id: str, body: GuideInviteIn, user: dict = Depends(get_current_user)):
    guide = await db.guides.find_one({"id": guide_id})
    if not guide:
        raise HTTPException(404)
    if guide["author_id"] != user["id"]:
        raise HTTPException(403, "Only the primary author can add co-authors")
    em = str(body.email).lower().strip()
    if em == user["email"]:
        raise HTTPException(400, "You are already the author")
    co = await db.users.find_one({"email": em})
    if not co:
        raise HTTPException(404, "No uRezource user with that email")
    existing = guide.get("co_authors", []) or []
    if any(c["id"] == co["id"] for c in existing):
        raise HTTPException(409, "Already a co-author")
    new_co = {"id": co["id"], "email": co["email"], "display_name": co["display_name"], "avatar_url": co.get("avatar_url")}
    existing.append(new_co)
    await db.guides.update_one({"id": guide_id}, {"$set": {"co_authors": existing}})
    await create_notification(
        user_id=co["id"], kind="guide",
        title=f"{user['display_name']} added you as co-author",
        body=f'"{guide["title"]}" — you both get credit.',
        link=f"/(app)/guide/{guide_id}",
        meta={"guide_id": guide_id},
    )
    return {"ok": True, "co_authors": existing}

@api.delete("/guides/{guide_id}/co-authors/{co_id}")
async def remove_co_author(guide_id: str, co_id: str, user: dict = Depends(get_current_user)):
    guide = await db.guides.find_one({"id": guide_id})
    if not guide:
        raise HTTPException(404)
    if guide["author_id"] != user["id"] and co_id != user["id"]:
        raise HTTPException(403)
    remaining = [c for c in (guide.get("co_authors") or []) if c["id"] != co_id]
    await db.guides.update_one({"id": guide_id}, {"$set": {"co_authors": remaining}})
    return {"ok": True, "co_authors": remaining}


# --- Reports ---
@api.post("/reports")
async def create_report(body: ReportIn, user: dict = Depends(get_current_user)):
    doc = {
        "id": make_id(), "reporter_id": user["id"],
        **body.model_dump(),
        "status": "open", "created_at": now(),
    }
    await db.reports.insert_one(doc)
    return {"ok": True, "id": doc["id"]}


# --- AI Request Matching (Emergent LLM) ---
@api.post("/ai/match")
async def ai_match(body: AIRequestIn, user: dict = Depends(get_current_user)):
    parsed = await _parse_query_with_llm(body.query)
    # attempt to match listings
    match_query: dict = {"status": "active"}
    if parsed.get("listing_type"):
        match_query["listing_type"] = parsed["listing_type"]
    if parsed.get("category_slug"):
        match_query["category_slug"] = parsed["category_slug"]
    if parsed.get("keywords"):
        kw = " ".join(parsed["keywords"])
        match_query["$or"] = [
            {"title": {"$regex": kw, "$options": "i"}},
            {"description": {"$regex": kw, "$options": "i"}},
        ]
    matches = await db.listings.find(match_query, {"_id": 0}).limit(20).to_list(20)
    # if no matches, fall back to keyword search only
    if not matches and parsed.get("keywords"):
        kw = "|".join(parsed["keywords"])
        matches = await db.listings.find({"status": "active", "$or": [
            {"title": {"$regex": kw, "$options": "i"}},
            {"description": {"$regex": kw, "$options": "i"}},
        ]}, {"_id": 0}).limit(20).to_list(20)

    doc = {
        "id": make_id(), "user_id": user["id"], "query": body.query,
        "parsed": parsed, "match_count": len(matches),
        "matched": bool(matches), "created_at": now(),
    }
    await db.ai_requests.insert_one(doc)
    return {"parsed": parsed, "matches": matches, "unmatched": not matches}


async def _parse_query_with_llm(query: str) -> dict:
    """Use Emergent LLM to parse student query into structured intent."""
    fallback = {"listing_type": None, "category_slug": None, "keywords": query.split()[:5], "budget_cents": None, "timing": None, "location": None}
    if not EMERGENT_LLM_KEY:
        return fallback
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        import json, re
        system = (
            "You parse Canadian student marketplace queries into JSON. "
            "Return ONLY valid JSON with keys: listing_type (service|rental|guide|null), "
            "category_slug (one of: tutoring, grad-photos, moving, meal-prep, notes, "
            "fitness, beauty, rides, textbooks, storage, bikes, electronics, kitchen, "
            "guides, how-tos, or null), keywords (array of strings), budget_cents (int|null), "
            "timing (string|null), location (string|null)."
        )
        chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=make_id(), system_message=system).with_model("openai", "gpt-5.4-mini")
        resp = await chat.send_message(UserMessage(text=query))
        text = resp if isinstance(resp, str) else str(resp)
        # extract JSON
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            data = json.loads(m.group(0))
            fallback.update({k: data.get(k, fallback.get(k)) for k in fallback})
        return fallback
    except Exception as e:
        logger.warning(f"AI parse failed: {e}")
        return fallback


# --- File uploads (Emergent Object Storage) ---
@api.post("/uploads")
async def upload_file(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    contents = await file.read()
    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(413, "File too large (max 10MB)")
    ext = (file.filename or "").rsplit(".", 1)[-1].lower() or "bin"
    if ext not in ("jpg", "jpeg", "png", "webp", "gif", "heic"):
        raise HTTPException(415, "Unsupported file type")
    file_id = make_id()
    obj_path = f"{APP_NAME}/uploads/{user['id']}/{file_id}.{ext}"
    try:
        result = await run_in_threadpool(_put_object_sync, obj_path, contents, file.content_type or "application/octet-stream")
    except Exception as e:
        logger.error(f"upload failed: {e}")
        raise HTTPException(502, "Upload failed")
    doc = {
        "id": file_id, "owner_id": user["id"], "storage_path": result["path"],
        "content_type": file.content_type or "application/octet-stream",
        "size": result.get("size", len(contents)), "created_at": now(),
    }
    await db.uploads.insert_one(doc)
    return {"id": file_id, "url": f"/api/files/{file_id}"}

@api.get("/files/{file_id}")
async def get_file(file_id: str):
    """Public read of an uploaded file (listings/profiles are public)."""
    upload = await db.uploads.find_one({"id": file_id})
    if not upload:
        raise HTTPException(404, "File not found")
    try:
        content, ctype = await run_in_threadpool(_get_object_sync, upload["storage_path"])
    except Exception as e:
        logger.error(f"file fetch failed: {e}")
        raise HTTPException(502, "Fetch failed")
    return Response(content=content, media_type=upload.get("content_type") or ctype)


# --- Stripe Connect ---
@api.post("/stripe/connect/onboarding")
async def connect_onboarding(user: dict = Depends(get_current_user)):
    if not STRIPE_API_KEY or STRIPE_API_KEY == "sk_test_emergent":
        raise HTTPException(503, "Stripe payouts not configured yet. Provide a real Stripe test key in backend/.env (STRIPE_API_KEY) to enable this.")
    try:
        account_id = user.get("stripe_account_id")
        if not account_id:
            account = await run_in_threadpool(
                lambda: stripe.Account.create(
                    type="express",
                    capabilities={"card_payments": {"requested": True}, "transfers": {"requested": True}},
                    metadata={"user_id": user["id"]},
                )
            )
            account_id = account.id
            await db.users.update_one({"id": user["id"]}, {"$set": {"stripe_account_id": account_id}})

        link = await run_in_threadpool(
            lambda: stripe.AccountLink.create(
                account=account_id,
                type="account_onboarding",
                refresh_url=f"{PUBLIC_APP_URL}/api/stripe/connect/refresh?uid={user['id']}",
                return_url=f"{PUBLIC_APP_URL}/api/stripe/connect/return?uid={user['id']}",
            )
        )
        return {"url": link.url, "stripe_account_id": account_id}
    except stripe.error.AuthenticationError:
        raise HTTPException(503, "Stripe API key is invalid. Please provide a real sk_test_... key in backend/.env")
    except stripe.error.StripeError as e:
        raise HTTPException(502, f"Stripe error: {e.user_message or str(e)}")

@api.get("/stripe/connect/refresh")
async def connect_refresh(uid: str):
    u = await db.users.find_one({"id": uid})
    if not u or not u.get("stripe_account_id"):
        raise HTTPException(404)
    link = await run_in_threadpool(
        lambda: stripe.AccountLink.create(
            account=u["stripe_account_id"], type="account_onboarding",
            refresh_url=f"{PUBLIC_APP_URL}/api/stripe/connect/refresh?uid={uid}",
            return_url=f"{PUBLIC_APP_URL}/api/stripe/connect/return?uid={uid}",
        )
    )
    return RedirectResponse(link.url)

@api.get("/stripe/connect/return")
async def connect_return(uid: str):
    # Deep-link back into the app
    return RedirectResponse(f"{PUBLIC_APP_URL}/(app)/(tabs)/profile?stripe=connected")

@api.get("/stripe/connect/status")
async def connect_status(user: dict = Depends(get_current_user)):
    account_id = user.get("stripe_account_id")
    if not account_id or not STRIPE_API_KEY or STRIPE_API_KEY == "sk_test_emergent":
        return {"connected": False, "onboarded": False, "charges_enabled": False, "payouts_enabled": False, "configured": bool(STRIPE_API_KEY and STRIPE_API_KEY != "sk_test_emergent")}
    try:
        account = await run_in_threadpool(lambda: stripe.Account.retrieve(account_id))
    except stripe.error.StripeError:
        return {"connected": False, "onboarded": False}
    status_data = {
        "connected": True, "account_id": account.id,
        "details_submitted": bool(account.details_submitted),
        "charges_enabled": bool(account.charges_enabled),
        "payouts_enabled": bool(account.payouts_enabled),
        "onboarded": bool(account.details_submitted and account.charges_enabled),
        "configured": True,
    }
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "stripe_details_submitted": status_data["details_submitted"],
        "stripe_charges_enabled": status_data["charges_enabled"],
        "stripe_payouts_enabled": status_data["payouts_enabled"],
    }})
    return status_data

@api.post("/bookings/{booking_id}/checkout")
async def create_stripe_checkout(booking_id: str, user: dict = Depends(get_current_user)):
    if not STRIPE_API_KEY or STRIPE_API_KEY == "sk_test_emergent":
        raise HTTPException(503, "Stripe not configured. Provide a real Stripe test key in backend/.env")
    booking = await db.bookings.find_one({"id": booking_id, "customer_id": user["id"]})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking["payment_status"] == "paid":
        raise HTTPException(409, "Already paid")

    provider = await db.users.find_one({"id": booking["provider_id"]})
    account_id = provider.get("stripe_account_id") if provider else None
    if not account_id:
        raise HTTPException(409, "Provider has not connected Stripe. Ask them to complete payout setup.")

    account = await run_in_threadpool(lambda: stripe.Account.retrieve(account_id))
    if not account.charges_enabled:
        raise HTTPException(409, "Provider onboarding is incomplete")

    amount = int(booking["amount_cents"])
    fee = int(booking["platform_fee_cents"])
    total = amount + fee

    if booking.get("stripe_checkout_session_id"):
        try:
            old = await run_in_threadpool(lambda: stripe.checkout.Session.retrieve(booking["stripe_checkout_session_id"]))
            if old.status == "open":
                return {"url": old.url, "session_id": old.id}
        except Exception:
            pass

    session = await run_in_threadpool(lambda: stripe.checkout.Session.create(
        mode="payment",
        line_items=[{
            "price_data": {
                "currency": booking.get("currency", "cad"),
                "product_data": {"name": booking["listing_title"]},
                "unit_amount": total,
            },
            "quantity": 1,
        }],
        success_url=f"{PUBLIC_APP_URL}/(app)/booking/{booking_id}?paid=1",
        cancel_url=f"{PUBLIC_APP_URL}/(app)/booking/{booking_id}?cancelled=1",
        metadata={"booking_id": booking_id},
        payment_intent_data={
            "application_fee_amount": fee,
            "transfer_data": {"destination": account_id},
        },
    ))
    await db.bookings.update_one({"id": booking_id}, {"$set": {"stripe_checkout_session_id": session.id}})
    return {"url": session.url, "session_id": session.id}

@app.post("/api/stripe/webhook")
async def stripe_webhook(request: Request):
    payload = await request.body()
    sig = request.headers.get("stripe-signature")
    try:
        if STRIPE_WEBHOOK_SECRET and STRIPE_WEBHOOK_SECRET != "whsec_placeholder":
            event = stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
        else:
            import json as _j
            event = _j.loads(payload)
    except Exception:
        raise HTTPException(400, "Invalid webhook")

    eid = event.get("id")
    if eid:
        if await db.stripe_events.find_one({"id": eid}):
            return {"received": True, "duplicate": True}
        await db.stripe_events.insert_one({"id": eid, "type": event.get("type"), "at": now()})

    et = event.get("type")
    obj = event.get("data", {}).get("object", {})
    if et == "checkout.session.completed" and obj.get("payment_status") == "paid":
        bid = obj.get("metadata", {}).get("booking_id")
        if bid:
            await db.bookings.update_one({"id": bid}, {"$set": {
                "payment_status": "paid", "status": "confirmed", "paid_at": now(),
                "stripe_payment_intent_id": obj.get("payment_intent"),
            }})
    elif et == "account.updated":
        acct_id = obj.get("id")
        await db.users.update_one({"stripe_account_id": acct_id}, {"$set": {
            "stripe_details_submitted": bool(obj.get("details_submitted")),
            "stripe_charges_enabled": bool(obj.get("charges_enabled")),
            "stripe_payouts_enabled": bool(obj.get("payouts_enabled")),
        }})
    return {"received": True}


# --- Verified Student (email code) ---
class SendCodeIn(BaseModel):
    school_email: EmailStr

class VerifyCodeIn(BaseModel):
    school_email: EmailStr
    code: str

@api.post("/verify/send-code")
async def send_school_code(body: SendCodeIn, user: dict = Depends(get_current_user)):
    email = body.school_email.lower().strip()
    domain = email.split("@")[-1]
    # Tighter edu-domain check: must end with .edu, .ac, .ca (country TLD) OR match known institution
    KNOWN_SCHOOL_DOMAINS = {
        "utoronto.ca", "mail.utoronto.ca", "mcgill.ca", "mail.mcgill.ca",
        "ubc.ca", "student.ubc.ca", "queensu.ca", "uwaterloo.ca", "yorku.ca",
        "concordia.ca", "uottawa.ca", "ualberta.ca", "umanitoba.ca",
        "dal.ca", "sfu.ca", "torontomu.ca", "ryerson.ca", "carleton.ca",
        "ucalgary.ca", "usask.ca", "uvic.ca", "uwo.ca", "mcmaster.ca",
        "smu.ca", "acadiau.ca", "unb.ca", "mun.ca", "upei.ca",
        "algonquincollege.com", "senecapolytechnic.ca", "humber.ca",
        "georgebrown.ca", "sheridancollege.ca", "conestogac.on.ca",
        "polymtl.ca", "hec.ca", "usherbrooke.ca", "ulaval.ca", "umontreal.ca", "uqam.ca",
    }
    is_edu = domain.endswith(".edu") or ".edu." in domain
    is_known = domain in KNOWN_SCHOOL_DOMAINS or any(domain.endswith("." + d) for d in KNOWN_SCHOOL_DOMAINS)
    if not (is_edu or is_known):
        raise HTTPException(400, "Please use a school email (.edu or recognized Canadian institution domain like utoronto.ca)")

    code = f"{random.randint(100000, 999999)}"
    subject = f"Your {EMAIL_FROM_NAME} verification code"
    html = (
        f'<table role="presentation" width="100%"><tr><td style="padding:24px;'
        f'font-family:Arial,sans-serif;max-width:520px;margin:auto">'
        f'<h1 style="color:#577A55;margin:0 0 16px 0">{escape(EMAIL_FROM_NAME)}</h1>'
        f'<p style="font-size:15px">Hi {escape(user["display_name"])},</p>'
        f'<p style="font-size:15px">Here is your verification code:</p>'
        f'<div style="font-size:34px;font-weight:800;letter-spacing:6px;'
        f'padding:16px;background:#DEE8DD;border-radius:12px;text-align:center;'
        f'color:#324B30;margin:12px 0">{escape(code)}</div>'
        f'<p style="font-size:13px;color:#555">This code expires in 15 minutes. '
        f'Enter it in the app to earn your Verified Student badge.</p>'
        f'<p style="font-size:12px;color:#888;margin-top:24px">Sent by {escape(EMAIL_FROM_NAME)}. '
        f'We will never ask for your password by email.</p>'
        f'</td></tr></table>'
    )
    try:
        await send_email(to=email, subject=subject, html=html)
    except Exception as e:
        logger.error(f"verify code email failed: {e}")
        raise HTTPException(502, "Couldn't send email. Please try again later.")

    # Insert AFTER successful email send so no orphan codes
    await db.verify_codes.update_one(
        {"user_id": user["id"]},
        {"$set": {
            "user_id": user["id"], "school_email": email, "code": code,
            "expires_at": now() + timedelta(minutes=15),
            "created_at": now(), "attempts": 0,
        }},
        upsert=True,
    )
    return {"ok": True, "email": email}

@api.post("/verify/confirm-code")
async def confirm_school_code(body: VerifyCodeIn, user: dict = Depends(get_current_user)):
    rec = await db.verify_codes.find_one({"user_id": user["id"]})
    if not rec:
        raise HTTPException(400, "No verification code was requested")
    if rec.get("attempts", 0) >= 5:
        raise HTTPException(429, "Too many attempts. Request a new code.")
    exp = rec.get("expires_at")
    if exp and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp and exp < now():
        raise HTTPException(400, "Code expired. Request a new one.")
    await db.verify_codes.update_one({"user_id": user["id"]}, {"$inc": {"attempts": 1}})
    if rec["code"] != body.code.strip() or rec["school_email"] != body.school_email.lower().strip():
        raise HTTPException(400, "Invalid code")
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "verified_school": True, "verified_school_email": rec["school_email"], "verified_at": now(),
    }})
    await db.verify_codes.delete_one({"user_id": user["id"]})
    updated = await db.users.find_one({"id": user["id"]})
    return strip_id(dict(updated))


# --- Shareable listing links ---
@api.get("/share/listing/{listing_id}")
async def share_listing_page(listing_id: str):
    """Returns HTML with OG tags for social sharing on IG, iMessage, etc."""
    l = await db.listings.find_one({"id": listing_id, "status": "active"})
    if not l:
        return Response(content="<h1>Listing not found</h1>", media_type="text/html", status_code=404)
    price = "Free" if l["price_cents"] == 0 else f"${l['price_cents']/100:.0f} {l['currency'].upper()}"
    desc = escape((l.get("description") or "")[:180])
    title = escape(l["title"])
    provider = escape(l.get("provider_name") or "")
    inst = escape(l.get("institution_name") or "")
    deep_link = f"{PUBLIC_APP_URL}/listing/{listing_id}"
    html = f"""<!doctype html><html><head>
<meta charset="utf-8">
<title>{title} · uRezource</title>
<meta property="og:title" content="{title} · uRezource">
<meta property="og:description" content="{price} — {desc} — by {provider}{' at ' + inst if inst else ''}">
<meta property="og:url" content="{deep_link}">
<meta name="twitter:card" content="summary_large_image">
<meta http-equiv="refresh" content="1;url={deep_link}">
<style>body{{font-family:-apple-system,sans-serif;padding:32px;max-width:600px;margin:auto;background:#FDFBF7;color:#1C1D1A}}
h1{{color:#577A55}} .price{{font-size:24px;font-weight:800;color:#577A55}}
a{{display:inline-block;margin-top:24px;padding:14px 24px;background:#577A55;color:#fff;border-radius:999px;text-decoration:none;font-weight:700}}</style>
</head><body>
<h1>uRezource</h1>
<h2>{title}</h2>
<div class="price">{price}</div>
<p>{desc}</p>
<p><em>by {provider}{' at ' + inst if inst else ''}</em></p>
<a href="{deep_link}">Open in uRezource →</a>
</body></html>"""
    return Response(content=html, media_type="text/html")

@api.get("/listings/{listing_id}/share")
async def get_share_link(listing_id: str):
    l = await db.listings.find_one({"id": listing_id, "status": "active"})
    if not l:
        raise HTTPException(404)
    url = f"{PUBLIC_APP_URL}/api/share/listing/{listing_id}"
    return {"url": url, "deep_link": f"{PUBLIC_APP_URL}/listing/{listing_id}"}


# --- Notifications ---
@api.get("/notifications")
async def list_notifications(user: dict = Depends(get_current_user), limit: int = 50):
    docs = await db.notifications.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    return docs

@api.get("/notifications/unread-count")
async def unread_count(user: dict = Depends(get_current_user)):
    n = await db.notifications.count_documents({"user_id": user["id"], "read": False})
    return {"count": n}

@api.post("/notifications/read-all")
async def read_all(user: dict = Depends(get_current_user)):
    await db.notifications.update_many({"user_id": user["id"], "read": False}, {"$set": {"read": True}})
    return {"ok": True}

@api.post("/notifications/{nid}/read")
async def read_one(nid: str, user: dict = Depends(get_current_user)):
    await db.notifications.update_one({"id": nid, "user_id": user["id"]}, {"$set": {"read": True}})
    return {"ok": True}


# --- Campus Leaderboard ---
@api.get("/leaderboard")
async def leaderboard(institution_id: str = "", limit: int = 20):
    """Top providers, ranked by rating × log(review count)."""
    match: dict = {"status": "active", "rating_count": {"$gt": 0}}
    if institution_id:
        match["institution_id"] = institution_id
    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$provider_id",
            "provider_name": {"$first": "$provider_name"},
            "institution_id": {"$first": "$institution_id"},
            "institution_name": {"$first": "$institution_name"},
            "avg_rating": {"$avg": "$rating_avg"},
            "total_reviews": {"$sum": "$rating_count"},
            "listing_count": {"$sum": 1},
        }},
        {"$addFields": {
            "score": {"$multiply": ["$avg_rating", {"$ln": {"$add": ["$total_reviews", 1]}}]},
        }},
        {"$sort": {"score": -1, "avg_rating": -1}},
        {"$limit": limit},
    ]
    top = await db.listings.aggregate(pipeline).to_list(limit)
    # enrich with user info (avatar, verified badge)
    user_ids = [t["_id"] for t in top]
    users = {u["id"]: u for u in await db.users.find({"id": {"$in": user_ids}}, {"_id": 0, "hashed_password": 0}).to_list(200)}
    result = []
    for i, t in enumerate(top):
        u = users.get(t["_id"], {})
        result.append({
            "rank": i + 1,
            "provider_id": t["_id"],
            "provider_name": t["provider_name"],
            "institution_id": t.get("institution_id"),
            "institution_name": t.get("institution_name"),
            "avatar_url": u.get("avatar_url"),
            "verified_school": u.get("verified_school", False),
            "avg_rating": round(t["avg_rating"], 2),
            "total_reviews": t["total_reviews"],
            "listing_count": t["listing_count"],
            "score": round(t["score"], 3),
        })
    return result


# --- Support (contact request) ---
class SupportIn(BaseModel):
    subject: str
    message: str

@api.post("/support")
async def support(body: SupportIn, user: dict = Depends(get_current_user)):
    doc = {"id": make_id(), "user_id": user["id"], "user_email": user["email"],
           "subject": body.subject, "message": body.message,
           "status": "open", "created_at": now()}
    await db.support_tickets.insert_one(doc)
    return {"ok": True, "id": doc["id"]}


# --- Push registration ---
class RegisterPushIn(BaseModel):
    user_id: str
    platform: str
    device_token: str

@api.post("/register-push", status_code=201)
async def register_push(body: RegisterPushIn, user: dict = Depends(get_current_user)):
    if body.user_id != user["id"]:
        raise HTTPException(403, "user_id mismatch")
    # Store device token locally for reference
    await db.push_tokens.update_one(
        {"user_id": user["id"], "device_token": body.device_token},
        {"$set": {"user_id": user["id"], "platform": body.platform, "device_token": body.device_token, "updated_at": now()}},
        upsert=True,
    )
    # Relay to Emergent push service (SuprSend) — silently no-ops until deployed
    if EMERGENT_PUSH_KEY and EMERGENT_PUSH_KEY != "placeholder":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{PUSH_BASE_URL}/api/v1/push/users/register",
                    headers={"X-Push-Key": EMERGENT_PUSH_KEY},
                    json={"user_id": body.user_id, "platform": body.platform, "device_token": body.device_token},
                )
                if resp.status_code >= 400:
                    logger.warning(f"push register upstream {resp.status_code}: {resp.text[:200]}")
        except Exception as e:
            logger.warning(f"push register relay error: {e}")
    return {"status": "registered"}


# --- Admin ---
@api.get("/admin/stats")
async def admin_stats(admin: dict = Depends(require_admin)):
    return {
        "users": await db.users.count_documents({}),
        "listings": await db.listings.count_documents({"status": "active"}),
        "bookings": await db.bookings.count_documents({}),
        "reports_open": await db.reports.count_documents({"status": "open"}),
        "ai_unmatched": await db.ai_requests.count_documents({"matched": False}),
        "institutions": await db.institutions.count_documents({"active": True}),
    }

@api.get("/admin/reports")
async def admin_reports(admin: dict = Depends(require_admin)):
    return await db.reports.find({}, {"_id": 0}).sort("created_at", -1).to_list(200)

@api.get("/admin/users")
async def admin_users(admin: dict = Depends(require_admin)):
    users = await db.users.find({}, {"_id": 0, "hashed_password": 0}).to_list(500)
    return users

@api.get("/admin/ai-unmatched")
async def admin_ai_unmatched(admin: dict = Depends(require_admin)):
    return await db.ai_requests.find({"matched": False}, {"_id": 0}).sort("created_at", -1).to_list(200)


# --- Health ---
@api.get("/")
async def root():
    return {"service": "uRezource", "status": "ok"}


app.include_router(api)
app.add_middleware(
    CORSMiddleware, allow_credentials=True, allow_origins=["*"],
    allow_methods=["*"], allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown():
    client.close()
