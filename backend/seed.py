"""Startup: indexes + idempotent demo seed."""
from __future__ import annotations

from core import db, pw, now, make_id
from institutions_seed import CANADIAN_INSTITUTIONS, CATEGORIES


async def scan_existing_content() -> None:
    """One-time scan: queue offensive names/bios/reviews for admin review (never deletes)."""
    from trust import is_offensive
    from core import now, make_id
    if await db.meta.find_one({"id": "offensive_scan_v1"}):
        return
    async for u in db.users.find({}, {"_id": 0, "id": 1, "display_name": 1, "bio": 1}):
        if is_offensive(f"{u.get('display_name', '')} {u.get('bio', '')}"):
            await db.reports.insert_one({"id": make_id(), "reporter_id": "system", "reporter_name": "Auto-scan", "target_type": "user",
                                         "target_id": u["id"], "reason": "offensive_content", "subject_user_id": u["id"],
                                         "target_label": u.get("display_name", ""), "status": "open", "created_at": now()})
    async for r in db.reviews.find({}, {"_id": 0, "id": 1, "comment": 1, "reviewer_id": 1}):
        if is_offensive(r.get("comment", "")):
            await db.reports.insert_one({"id": make_id(), "reporter_id": "system", "reporter_name": "Auto-scan", "target_type": "review",
                                         "target_id": r["id"], "reason": "offensive_content", "subject_user_id": r.get("reviewer_id"),
                                         "target_label": r.get("comment", "")[:160], "status": "open", "created_at": now()})
    await db.meta.insert_one({"id": "offensive_scan_v1", "at": now()})


async def ensure_indexes() -> None:
    await scan_existing_content()
    await db.favorite_providers.create_index([("user_id", 1), ("provider_id", 1)], unique=True)
    await db.offers.create_index([("listing_id", 1), ("buyer_id", 1), ("status", 1)])
    await db.saved_searches.create_index([("user_id", 1)])
    await db.blocks.create_index([("blocker_id", 1), ("blocked_id", 1)], unique=True)
    await db.bookings.create_index([("payout_status", 1), ("release_at", 1)])
    await db.disputes.create_index([("status", 1), ("created_at", -1)])
    await db.reports.create_index([("subject_user_id", 1), ("created_at", -1)])
    # Backfill: verified-first ranking + new booking fields on legacy docs
    async for u in db.users.find({"verified_school": True}, {"_id": 0, "id": 1}):
        await db.listings.update_many({"provider_id": u["id"], "provider_verified": {"$exists": False}}, {"$set": {"provider_verified": True}})
    await db.listings.update_many({"provider_verified": {"$exists": False}}, {"$set": {"provider_verified": False}})
    await db.bookings.update_many({"payout_status": {"$exists": False}, "payment_status": "paid", "status": {"$in": ["completed", "reviewed"]}},
                                  {"$set": {"payout_status": "paid_out"}})
    await db.bookings.update_many({"payout_status": {"$exists": False}, "payment_status": "paid"}, {"$set": {"payout_status": "held"}})
    await db.bookings.update_many({"payout_status": {"$exists": False}}, {"$set": {"payout_status": "none"}})
    await db.listings.update_many({"listing_type": "service", "weekly_availability": {"$exists": False}},
                                  {"$set": {"weekly_availability": {"days": [0, 1, 2, 3, 4, 5], "start": "10:00", "end": "18:00", "slot_minutes": 60}}})
    await db.users.create_index("email", unique=True)
    await db.users.create_index("apple_sub", unique=True, partialFilterExpression={"apple_sub": {"$type": "string"}})
    await db.institutions.create_index([("name", 1)])
    await db.listings.create_index([("status", 1), ("category_slug", 1)])
    await db.listings.create_index([("provider_id", 1), ("status", 1)])
    await db.bookings.create_index([("customer_id", 1)])
    await db.bookings.create_index([("provider_id", 1)])
    await db.messages.create_index([("conversation_id", 1), ("created_at", 1)])
    await db.messages.create_index([("to_user_id", 1), ("read", 1)])
    await db.notifications.create_index([("user_id", 1), ("read", 1), ("created_at", -1)])
    await db.stripe_events.create_index("id", unique=True)
    await db.uploads.create_index("id", unique=True)
    await db.verify_codes.create_index("user_id", unique=True)
    await db.password_resets.create_index("token_hash", unique=True)
    await db.password_resets.create_index("expires_at", expireAfterSeconds=0)
    await db.user_sessions.create_index("session_token", unique=True, sparse=True)
    await db.user_sessions.create_index("expires_at", expireAfterSeconds=0)
    await db.favorites.create_index([("user_id", 1), ("listing_id", 1)], unique=True)
    await db.guide_bookmarks.create_index([("user_id", 1), ("guide_id", 1)], unique=True)
    await db.guides.create_index([("status", 1), ("tags", 1)])
    # Security: payout link tokens, private dispute photos, promo holds
    await db.connect_link_tokens.create_index("token_hash", unique=True)
    await db.connect_link_tokens.create_index("expires_at", expireAfterSeconds=86400)
    await db.promo_codes.create_index("code", unique=True)
    await db.discount_holds.create_index("booking_id", unique=True)
    await db.discount_holds.create_index("ukey", unique=True, sparse=True)
    from core import make_files_private
    async for d in db.disputes.find({"photos.0": {"$exists": True}}, {"_id": 0, "photos": 1, "customer_id": 1, "provider_id": 1}):
        await make_files_private(d["photos"], [d["customer_id"], d["provider_id"]])
    await db.uploads.update_many({"purpose": {"$in": ["dispute", "chat"]}}, {"$set": {"private": True}})


async def seed() -> None:
    if await db.institutions.count_documents({}) == 0:
        await db.institutions.insert_many([
            {"id": make_id(), "name": n, "province": p, "type": t, "active": True} for (n, p, t) in CANADIAN_INSTITUTIONS
        ])
    if await db.categories.count_documents({}) == 0:
        await db.categories.insert_many([
            {"id": make_id(), "name": n, "slug": s, "kind": k, "icon": ic, "enabled": True} for (n, s, k, ic) in CATEGORIES
        ])
    if await db.users.count_documents({}) == 0:
        await _seed_demo_data()


async def _seed_demo_data() -> None:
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
        doc = {
            "id": make_id(), "email": email, "hashed_password": pw.hash(password),
            "display_name": name, "role": role, "role_mode": mode,
            "institution_id": inst["id"] if inst else None, "institution_name": inst["name"] if inst else None,
            "bio": f"Hi, I'm {name.split()[0]}!", "avatar_url": None, "theme": "system",
            "created_at": now(), "verified_school": True, "auth_providers": ["password"],
            "notify_bookings": True, "notify_messages": True, "notify_marketing": False,
        }
        await db.users.insert_one(doc)
        inserted[email] = doc
    maya, liam = inserted["maya@urezource.ca"], inserted["liam@urezource.ca"]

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
            "price_cents": price, "currency": "cad", "photos": [], "location": loc, "availability": avail,
            "cancellation_policy": "flexible", "status": "active", "rating_avg": 4.8, "rating_count": 12, "created_at": now(),
        })
    demo_guides = [
        (liam, "How to survive frosh week", "Hydrate, meet 3 people/day, skip the boat cruise.", ["frosh", "life"]),
        (maya, "Landing your first co-op", "Tailor resume to 1 role. Cold DMs work. Own the story.", ["career", "coop"]),
    ]
    for user, title, body, tags in demo_guides:
        await db.guides.insert_one({
            "id": make_id(), "author_id": user["id"], "author_name": user["display_name"], "author_avatar_url": None,
            "co_authors": [], "title": title, "body": body, "tags": tags, "cover_url": None,
            "category_slug": "guides", "status": "published",
            "institution_id": user["institution_id"], "institution_name": user["institution_name"],
            "created_at": now(), "views": 100, "bookmarks": 12,
        })
