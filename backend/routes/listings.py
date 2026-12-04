"""Listings, favorites, reviews, share links."""
from __future__ import annotations

import fees

from html import escape

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from core import db, now, make_id, strip_id, get_current_user, get_optional_user, safe_regex, PUBLIC_APP_URL
from models import ListingIn, ListingUpdateIn, ReviewIn
from moderation import moderate_listing, screen_review
from trust import blocked_ids, is_limited, listing_asks_offapp, guard_text, NEW_MAX_LISTINGS

router = APIRouter(tags=["listings"])


async def _owned_listing(listing_id: str, user: dict) -> dict:
    listing = await db.listings.find_one({"id": listing_id})
    if not listing or listing.get("status") == "deleted":
        raise HTTPException(404, "Listing not found")
    if listing["provider_id"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(403, "Not your listing")
    return listing


@router.get("/listings")
async def list_listings(q: str = "", category_slug: str = "", listing_type: str = "",
                        institution_id: str = "", province: str = "", limit: int = 50,
                        viewer: Optional[dict] = Depends(get_optional_user)):
    from reviewer import visible_statuses
    query: dict = {"status": {"$in": visible_statuses(viewer)}}  # App Store reviewer also sees the sample listings
    if viewer:
        hidden = await blocked_ids(viewer["id"])
        if hidden:
            query["provider_id"] = {"$nin": list(hidden)}
    if category_slug:
        query["category_slug"] = category_slug
    if listing_type:
        query["listing_type"] = listing_type
    if institution_id:
        query["institution_id"] = institution_id
    if q.strip():
        rx = safe_regex(q)
        query["$or"] = [{"title": {"$regex": rx, "$options": "i"}}, {"description": {"$regex": rx, "$options": "i"}}]
    # Boosted first, then Pro sellers, then verified students, then newest
    rows = await db.listings.find(query, {"_id": 0}).sort("created_at", -1).limit(300).to_list(300)
    seen = {r["id"] for r in rows}  # boosted listings always make the cut, however old
    rows += [r for r in await db.listings.find({**query, "boosted_until": {"$gt": now()}}, {"_id": 0}).limit(100).to_list(100) if r["id"] not in seen]
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    followed: set[str] = set()
    if viewer:  # sellers this student favourited: their listings come right after boosted ones
        followed = {f["provider_id"] async for f in db.favorite_providers.find({"user_id": viewer["id"]}, {"_id": 0, "provider_id": 1})}
    return rank_feed(rows, followed)[:min(limit, 100)]


def rank_feed(rows: list[dict], followed: frozenset | set = frozenset()) -> list[dict]:
    from routes.billing import boost_active
    for r in rows:
        r["is_boosted"] = boost_active(r)
        r["from_favorite"] = r["provider_id"] in followed
    return sorted(rows, key=lambda r: (r["is_boosted"], r["from_favorite"], bool(r.get("provider_pro")), bool(r.get("provider_verified"))), reverse=True)  # stable: newest within groups


MAX_SETUP_DRAFTS = 3  # listings a seller can prepare before payout setup is finished (hidden until then)


async def sync_listing_visibility(provider_id: str, ready: bool) -> None:
    """Paid listings are only public while the seller can receive payouts."""
    if ready:
        rows = await db.listings.find({"provider_id": provider_id, "status": "pending_payouts"}, {"_id": 0}).to_list(200)
        if rows:
            await db.listings.update_many({"provider_id": provider_id, "status": "pending_payouts"}, {"$set": {"status": "active", "published_at": now()}})
            from routes.market import schedule_saved_search_alerts
            for r in rows:
                schedule_saved_search_alerts({**r, "status": "active"})
    else:
        await db.listings.update_many({"provider_id": provider_id, "status": "active", "price_cents": {"$gt": 0}},
                                      {"$set": {"status": "pending_payouts"}})


def _needs_payout_setup(user: dict, price_cents: int) -> bool:
    from core import STRIPE_CONFIGURED
    from routes.bookings import _payout_ready
    return STRIPE_CONFIGURED and int(price_cents or 0) > 0 and not _payout_ready(user)


@router.get("/my/listings")
async def my_listings(user: dict = Depends(get_current_user)):
    return await db.listings.find({"provider_id": user["id"], "status": {"$ne": "deleted"}}, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.get("/listings/{listing_id}")
async def get_listing(listing_id: str, viewer: Optional[dict] = Depends(get_optional_user)):
    doc = await db.listings.find_one({"id": listing_id, "status": {"$ne": "deleted"}}, {"_id": 0})
    from reviewer import DEMO_STATUS, is_reviewer
    if not doc or (doc.get("status") == "pending_payouts" and (not viewer or (viewer["id"] != doc["provider_id"] and viewer.get("role") != "admin"))) \
            or (doc.get("status") == DEMO_STATUS and not is_reviewer(viewer)):
        raise HTTPException(404, "Listing not found")
    if viewer and viewer["id"] != doc["provider_id"]:  # daily views, for boost results
        await db.listing_views.update_one({"listing_id": listing_id, "day": now().date().isoformat()}, {"$inc": {"views": 1}}, upsert=True)
    p = await db.users.find_one({"id": doc["provider_id"]}, {"_id": 0, "reply_minutes": 1, "reply_count": 1, "order_status": 1})
    doc["provider_order_status"] = p.get("order_status") if p and p.get("order_status") in ("open", "closed") else None
    doc["provider_reply_minutes"] = p.get("reply_minutes") if p and (p.get("reply_count") or 0) >= 3 else None
    return doc


@router.get("/listings/{listing_id}/similar")
async def similar_listings(listing_id: str, limit: int = 8, viewer: Optional[dict] = Depends(get_optional_user)):
    """Alternatives: same category first, then same type; same school and verified providers rank higher."""
    base = await db.listings.find_one({"id": listing_id})
    if not base:
        raise HTTPException(404, "Listing not found")
    hidden = list(await blocked_ids(viewer["id"])) if viewer else []
    q = {"status": "active", "id": {"$ne": listing_id}, "provider_id": {"$nin": hidden + [base["provider_id"]]},
         "$or": [{"category_slug": base.get("category_slug")}, {"listing_type": base.get("listing_type")}]}
    rows = await db.listings.find(q, {"_id": 0}).limit(200).to_list(200)
    words = {w for w in (base.get("title", "") + " " + " ".join(base.get("tags") or [])).lower().split() if len(w) > 3}

    def score(l: dict) -> float:
        s = 0.0
        s += 4 if l.get("category_slug") == base.get("category_slug") else 0
        s += 1 if l.get("listing_type") == base.get("listing_type") else 0
        s += 2 if base.get("institution_id") and l.get("institution_id") == base.get("institution_id") else 0
        s += 1 if l.get("provider_verified") else 0
        s += min(len(words & set(l.get("title", "").lower().split())), 3)
        s += float(l.get("rating_avg") or 0) / 5
        return s
    rows.sort(key=score, reverse=True)
    return rows[:max(1, min(limit, 20))]


@router.post("/listings")
async def create_listing(body: ListingIn, user: dict = Depends(get_current_user)):
    await guard_text(user["id"], "listing", body.title, body.description, " ".join(p.name + " " + p.description for p in body.packages), " ".join(body.questions))
    if is_limited(user):
        active = await db.listings.count_documents({"provider_id": user["id"], "status": {"$in": ["active", "held"]}})
        if active >= NEW_MAX_LISTINGS:
            raise HTTPException(403, f"New or unverified accounts can have up to {NEW_MAX_LISTINGS} active listings. "
                                     "Verify your school email to unlock more.")
    doc = {
        "id": make_id(), "provider_id": user["id"], "provider_name": user["display_name"],
        "provider_verified": bool(user.get("verified_school")),
        "institution_id": user.get("institution_id"), "institution_name": user.get("institution_name"),
        **body.model_dump(),
        "status": "active", "rating_avg": 0.0, "rating_count": 0, "created_at": now(),
        "provider_pro": fees.is_pro(user), "is_boosted": False, "boosted_until": None,
    }
    doc.update(await moderate_listing(f"{body.title}\n{body.description}", doc["id"], "listing", user["id"]))
    if listing_asks_offapp(f"{body.title}\n{body.description}"):
        doc.update({"status": "held", "held_reason": "off_platform_payment", "offapp_flag": True})
    if doc["status"] == "active" and _needs_payout_setup(user, body.price_cents):
        drafts = await db.listings.count_documents({"provider_id": user["id"], "status": "pending_payouts"})
        if drafts >= MAX_SETUP_DRAFTS:
            raise HTTPException(403, f"Finish your payout setup (Profile → Get paid) to publish. You can prepare up to {MAX_SETUP_DRAFTS} listings before then.")
        doc["status"] = "pending_payouts"  # saved, hidden from everyone until the seller can get paid
    await db.listings.insert_one(doc)
    from routes.market import schedule_saved_search_alerts
    schedule_saved_search_alerts(doc)
    return strip_id(doc)


@router.patch("/listings/{listing_id}")
async def update_listing(listing_id: str, body: ListingUpdateIn, user: dict = Depends(get_current_user)):
    listing = await _owned_listing(listing_id, user)
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    await guard_text(user["id"], "listing", updates.get("title"), updates.get("description"))
    if "status" in updates and listing.get("status") in ("held", "pending_payouts"):
        updates.pop("status")  # held listings are released only by admins; setup drafts go live when payouts are ready
    if updates.get("status") == "active" and _needs_payout_setup(user, updates.get("price_cents", listing.get("price_cents", 0))):
        updates["status"] = "pending_payouts"
    if "title" in updates or "description" in updates:
        text = f"{updates.get('title', listing['title'])}\n{updates.get('description', listing['description'])}"
        updates.update(await moderate_listing(text, listing_id, "listing", user["id"]))
    updates["updated_at"] = now()
    await db.listings.update_one({"id": listing_id}, {"$set": updates})
    return await db.listings.find_one({"id": listing_id}, {"_id": 0})


@router.delete("/listings/{listing_id}")
async def delete_listing(listing_id: str, user: dict = Depends(get_current_user)):
    await _owned_listing(listing_id, user)
    await db.listings.update_one({"id": listing_id}, {"$set": {"status": "deleted", "deleted_at": now()}})
    await db.favorites.delete_many({"listing_id": listing_id})
    return {"ok": True}


# ---------------------------------------------------------------- favorites
@router.post("/favorites/{listing_id}")
async def toggle_favorite(listing_id: str, user: dict = Depends(get_current_user)):
    existing = await db.favorites.find_one({"user_id": user["id"], "listing_id": listing_id})
    if existing:
        await db.favorites.delete_one({"_id": existing["_id"]})
        return {"favorited": False}
    await db.favorites.insert_one({"id": make_id(), "user_id": user["id"], "listing_id": listing_id, "created_at": now()})
    return {"favorited": True}


@router.get("/favorites")
async def get_favorites(user: dict = Depends(get_current_user)):
    favs = await db.favorites.find({"user_id": user["id"]}, {"_id": 0}).to_list(200)
    ids = [f["listing_id"] for f in favs]
    return await db.listings.find({"id": {"$in": ids}, "status": "active"}, {"_id": 0}).to_list(200)


@router.get("/favorites/ids")
async def favorite_ids(user: dict = Depends(get_current_user)):
    favs = await db.favorites.find({"user_id": user["id"]}, {"_id": 0, "listing_id": 1}).to_list(500)
    return {"ids": [f["listing_id"] for f in favs]}


# ---------------------------------------------------------------- reviews
@router.post("/reviews")
async def create_review(body: ReviewIn, user: dict = Depends(get_current_user)):
    await guard_text(user["id"], "review", body.comment)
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
        "rating": body.rating, "comment": body.comment, "created_at": now(), "status": "published",
    }
    doc.update(await screen_review(body.comment, doc["id"], user["id"]))
    await db.reviews.insert_one(doc)
    await _recompute_rating(booking["listing_id"])
    await db.bookings.update_one({"id": body.booking_id}, {"$set": {"reviewed": True, "reviewed_at": now()}})
    return strip_id(doc)


async def _recompute_rating(listing_id: str) -> None:
    revs = await db.reviews.find({"listing_id": listing_id, "status": "published"}).to_list(1000)
    avg = round(sum(r["rating"] for r in revs) / len(revs), 2) if revs else 0.0
    await db.listings.update_one({"id": listing_id}, {"$set": {"rating_avg": avg, "rating_count": len(revs)}})


@router.get("/listings/{listing_id}/reviews")
async def listing_reviews(listing_id: str):
    return await db.reviews.find({"listing_id": listing_id, "status": "published"}, {"_id": 0}).sort("created_at", -1).to_list(200)


# ---------------------------------------------------------------- share
@router.get("/share/listing/{listing_id}")
async def share_listing_page(listing_id: str):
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
<style>body{{font-family:-apple-system,sans-serif;padding:32px;max-width:600px;margin:auto;background:#000;color:#F5F3EE}}
h1{{color:#7BAF77}} .price{{font-size:24px;font-weight:800;color:#7BAF77}}
a{{display:inline-block;margin-top:24px;padding:14px 24px;background:#7BAF77;color:#0A0A0A;border-radius:999px;text-decoration:none;font-weight:700}}</style>
</head><body>
<h1>uRezource</h1>
<h2>{title}</h2>
<div class="price">{price}</div>
<p>{desc}</p>
<p><em>by {provider}{' at ' + inst if inst else ''}</em></p>
<a href="{deep_link}">Open in uRezource →</a>
</body></html>"""
    return Response(content=html, media_type="text/html")


@router.get("/listings/{listing_id}/share")
async def get_share_link(listing_id: str):
    if not await db.listings.find_one({"id": listing_id, "status": "active"}):
        raise HTTPException(404)
    return {"url": f"{PUBLIC_APP_URL}/api/share/listing/{listing_id}", "deep_link": f"{PUBLIC_APP_URL}/listing/{listing_id}"}
