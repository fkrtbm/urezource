"""Startup: indexes + idempotent demo seed."""
from __future__ import annotations

import os

from pymongo.errors import OperationFailure

from core import db, now, make_id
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
    # Hot paths: feed, slot checks, payment webhooks, boost results, reviews. Best-effort: an index that already
    # exists with other options must never stop the app from starting.
    for coll, keys, opts in (
        (db.listings, [("status", 1), ("created_at", -1)], {}),
        (db.bookings, [("listing_id", 1), ("status", 1)], {}),
        (db.bookings, [("stripe_charge_id", 1)], {"sparse": True}),
        (db.users, [("stripe_account_id", 1)], {"sparse": True}),
        (db.listing_views, [("listing_id", 1), ("day", 1)], {}),
        (db.boosts, [("listing_id", 1), ("status", 1)], {}),
        (db.reviews, [("listing_id", 1), ("status", 1)], {}),
        (db.conversations, [("participants", 1), ("last_at", -1)], {}),
    ):
        try:
            await coll.create_index(keys, **opts)
        except OperationFailure:
            pass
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
    await db.signup_codes.create_index("user_id", unique=True)
    await db.users.create_index("phone", unique=True, partialFilterExpression={"phone": {"$type": "string"}})
    # Legacy: unverified accounts must not hold a phone number (moved to pending_phone)
    async for u in db.users.find({"phone": {"$type": "string"}, "contact_verified": {"$ne": True}}, {"id": 1, "phone": 1}):
        await db.users.update_one({"id": u["id"]}, {"$unset": {"phone": ""}, "$set": {"pending_phone": u["phone"]}})
    # Beta hygiene: hide automated-test fixtures from public feeds (never deletes; set KEEP_TEST_FIXTURES=1 to skip)
    import os
    if os.environ.get("KEEP_TEST_FIXTURES") != "1":
        test_re = {"$regex": r"^\s*TEST[_ ]", "$options": "i"}
        await db.listings.update_many({"title": test_re, "status": {"$ne": "removed"}}, {"$set": {"status": "removed", "hidden_reason": "test_fixture"}})
        await db.guides.update_many({"title": test_re, "status": {"$ne": "removed"}}, {"$set": {"status": "removed", "hidden_reason": "test_fixture"}})
    # Ratings shown must match the reviews people can actually read
    async for l in db.listings.find({}, {"id": 1, "rating_avg": 1, "rating_count": 1}):
        revs = await db.reviews.find({"listing_id": l["id"], "status": "published"}, {"rating": 1}).to_list(5000)
        cnt = len(revs)
        avg = round(sum(int(r.get("rating", 0)) for r in revs) / cnt, 2) if cnt else 0.0
        if cnt != l.get("rating_count") or abs(avg - float(l.get("rating_avg") or 0)) > 0.001:
            await db.listings.update_one({"id": l["id"]}, {"$set": {"rating_avg": avg, "rating_count": cnt}})


async def seed() -> None:
    if await db.institutions.count_documents({}) == 0:
        await db.institutions.insert_many([
            {"id": make_id(), "name": n, "province": p, "type": t, "active": True} for (n, p, t) in CANADIAN_INSTITUTIONS
        ])
    if await db.categories.count_documents({}) == 0:
        await db.categories.insert_many([
            {"id": make_id(), "name": n, "slug": s, "kind": k, "icon": ic, "enabled": True} for (n, s, k, ic) in CATEGORIES
        ])
    if await db.users.count_documents({"role": "admin"}) == 0 and os.environ.get("ADMIN_EMAIL") and os.environ.get("ADMIN_PASSWORD"):
        # Production: no demo data. The first admin comes from env (never a password in source).
        from core import pw
        await db.users.insert_one({"id": make_id(), "email": os.environ["ADMIN_EMAIL"].lower(), "hashed_password": pw.hash(os.environ["ADMIN_PASSWORD"]),
                                   "display_name": "uRezource Admin", "role": "admin", "role_mode": "rezourceful", "contact_verified": True,
                                   "created_at": now(), "auth_providers": ["password"], "theme": "system"})
