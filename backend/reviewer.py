"""App Store reviewer demo: one reviewer login + a sample seller with a few sample listings.

Sample listings use status "reviewer_demo", so every public feed (which only shows "active") hides them from real
students; only accounts flagged is_reviewer (and admins) can see and book them. Bookings on them are marked paid
without charging a card. Created at startup only when REVIEWER_EMAIL + REVIEWER_PASSWORD are set.
"""
from __future__ import annotations

import os
import secrets

from core import db, now, make_id, pw

SELLER_EMAIL = "sample.seller@urezource.ca"
DEMO_STATUS = "reviewer_demo"
TUTORING_HOURS = {"days": [0, 1, 2, 3, 4, 5], "start": "10:00", "end": "18:00", "slot_minutes": 60}

SAMPLES = [
    {"title": "Calculus I tutoring (sample)", "listing_type": "service", "category_slug": "tutoring", "price_cents": 3500,
     "description": "Sample listing for App Store review. One-hour MAT135 tutoring session on campus or online: limits, derivatives and exam prep.",
     "tags": ["calculus", "math", "tutoring"], "availability": "Mon–Sat, 10am–6pm", "weekly_availability": TUTORING_HOURS},
    {"title": "Mini fridge rental for the term (sample)", "listing_type": "rental", "category_slug": "storage", "price_cents": 6000,
     "description": "Sample listing for App Store review. Compact 3.1 cu ft fridge, clean and working, pick-up near the main library.",
     "tags": ["fridge", "residence", "rental"]},
    {"title": "ECO101 final exam notes (sample)", "listing_type": "guide", "category_slug": "notes", "price_cents": 1200,
     "description": "Sample listing for App Store review. 40 pages of organised notes covering supply and demand, elasticity and market structures.",
     "tags": ["economics", "notes", "exam"]},
]


def is_reviewer(u: dict | None) -> bool:
    return bool(u and (u.get("is_reviewer") or u.get("role") == "admin"))


def visible_statuses(viewer: dict | None) -> list[str]:
    return ["active", DEMO_STATUS] if viewer and viewer.get("is_reviewer") else ["active"]


async def ensure_reviewer_demo() -> None:
    email, password = os.environ.get("REVIEWER_EMAIL", "").strip().lower(), os.environ.get("REVIEWER_PASSWORD", "")
    if not email or not password:
        return
    inst = await db.institutions.find_one({"name": "University of Toronto"}) or {}
    base = {"contact_verified": True, "verified_school": True, "is_reviewer": True, "role": "user", "auth_providers": ["password"],
            "theme": "system", "institution_id": inst.get("id"), "institution_name": inst.get("name"), "province": inst.get("province"),
            "notify_bookings": True, "notify_messages": True, "notify_marketing": False}
    rev = await db.users.find_one({"email": email})
    if not rev:
        await db.users.insert_one({"id": make_id(), "email": email, "school_email": email, "verified_school_email": email,
                                   "hashed_password": pw.hash(password), "display_name": "App Reviewer", "first_name": "App",
                                   "last_name": "Reviewer", "role_mode": "rezourceful", "created_at": now(), **base})
    elif not pw.verify(password, rev.get("hashed_password") or ""):
        await db.users.update_one({"id": rev["id"]}, {"$set": {"hashed_password": pw.hash(password), **base}})
    seller = await db.users.find_one({"email": SELLER_EMAIL})
    if not seller:
        seller = {"id": make_id(), "email": SELLER_EMAIL, "hashed_password": pw.hash(secrets.token_urlsafe(32)),  # can't log in
                  "display_name": "Sample Seller", "role_mode": "rezourcing", "bio": "Sample account for App Store review.",
                  "created_at": now(), **base}
        await db.users.insert_one(seller)
    if await db.listings.count_documents({"provider_id": seller["id"]}) == 0:
        await db.listings.insert_many([{
            "id": make_id(), "provider_id": seller["id"], "provider_name": seller["display_name"], "provider_verified": True,
            "institution_id": inst.get("id"), "institution_name": inst.get("name"), "currency": "cad", "photos": [], "location": "University of Toronto, St. George campus",
            "cancellation_policy": "flexible", "packages": [], "questions": [], "availability": None, **s, "status": DEMO_STATUS, "reviewer_demo": True,
            "rating_avg": 0.0, "rating_count": 0, "created_at": now(), "provider_pro": False, "is_boosted": False, "boosted_until": None,
        } for s in SAMPLES])
    # Samples created before the hours were set: keep the shown availability and the bookable slots in step.
    await db.listings.update_many({"reviewer_demo": True, "listing_type": "service"},
                                  {"$set": {"availability": SAMPLES[0]["availability"], "weekly_availability": TUTORING_HOURS}})
