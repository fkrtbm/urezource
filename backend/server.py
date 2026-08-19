"""uRezource backend - FastAPI + MongoDB.

Full marketplace API: auth, institutions, categories, listings, bookings,
messaging, reviews, guides, favorites, reports, AI matching, admin.
"""
from __future__ import annotations

import os
import uuid
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, List, Literal, Annotated

import jwt
from bson import ObjectId
from dotenv import load_dotenv
from fastapi import FastAPI, APIRouter, Depends, HTTPException, status, Query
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
    doc = {
        "id": make_id(), "author_id": user["id"], "author_name": user["display_name"],
        "institution_id": user.get("institution_id"), "institution_name": user.get("institution_name"),
        **body.model_dump(),
        "status": "published", "views": 0, "bookmarks": 0, "created_at": now(),
    }
    await db.guides.insert_one(doc)
    return strip_id(doc)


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
