"""Marketplace extras: Make an Offer (with counter-offers) and Saved Searches (alerts on new matching listings)."""
from __future__ import annotations

import asyncio
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import db, logger, now, make_id, strip_id, get_current_user
from services import create_notification
from trust import is_blocked_between, blocked_ids

router = APIRouter(tags=["market"])

OPEN_OFFER = ("pending",)


class OfferIn(BaseModel):
    amount_cents: int = Field(ge=100)
    message: Optional[str] = Field(default=None, max_length=500)


class CounterIn(BaseModel):
    amount_cents: int = Field(ge=100)


class SavedSearchIn(BaseModel):
    q: str = Field(default="", max_length=80)
    category_slug: str = Field(default="", max_length=40)
    listing_type: str = Field(default="", max_length=20)
    max_price_cents: Optional[int] = Field(default=None, ge=0)


# ---------------------------------------------------------------- offers
async def _offer_for(offer_id: str, user: dict) -> dict:
    o = await db.offers.find_one({"id": offer_id})
    if not o or user["id"] not in (o["buyer_id"], o["seller_id"]):
        raise HTTPException(404, "Offer not found")
    return o


def _other(o: dict, uid: str) -> str:
    return o["seller_id"] if uid == o["buyer_id"] else o["buyer_id"]


async def _offer_note(uid: str, title: str, body: str, o: dict) -> None:
    await create_notification(user_id=uid, kind="booking", title=title, body=body,
                              link=f"/listing/{o['listing_id']}", meta={"offer_id": o["id"]})


@router.post("/listings/{listing_id}/offers")
async def make_offer(listing_id: str, body: OfferIn, user: dict = Depends(get_current_user)):
    listing = await db.listings.find_one({"id": listing_id, "status": "active"})
    if not listing:
        raise HTTPException(404, "Listing not found")
    if listing["provider_id"] == user["id"]:
        raise HTTPException(400, "You can't make an offer on your own listing")
    if int(listing["price_cents"]) <= 0:
        raise HTTPException(400, "This listing is free")
    if body.amount_cents >= int(listing["price_cents"]):
        raise HTTPException(400, "Offer must be below the listed price — just book it!")
    if await is_blocked_between(user["id"], listing["provider_id"]):
        raise HTTPException(403, "You can't make an offer on this listing")
    if await db.offers.find_one({"listing_id": listing_id, "buyer_id": user["id"], "status": {"$in": ["pending", "accepted"]}}):
        raise HTTPException(409, "You already have an open offer on this listing")
    o = {
        "id": make_id(), "listing_id": listing_id, "listing_title": listing["title"], "list_price_cents": int(listing["price_cents"]),
        "buyer_id": user["id"], "buyer_name": user["display_name"],
        "seller_id": listing["provider_id"], "seller_name": listing["provider_name"],
        "amount_cents": body.amount_cents, "message": body.message or "", "status": "pending",
        "turn": listing["provider_id"], "history": [{"by": user["id"], "amount_cents": body.amount_cents, "at": now()}],
        "created_at": now(), "updated_at": now(),
    }
    await db.offers.insert_one(o)
    await _offer_note(listing["provider_id"], "New offer 💬", f"{user['display_name']} offered ${body.amount_cents / 100:,.2f} for \"{listing['title']}\"", o)
    return strip_id(o)


@router.get("/offers")
async def list_offers(role: str = "all", listing_id: str = "", user: dict = Depends(get_current_user)):
    q: dict = {"buyer_id": user["id"]} if role == "buyer" else {"seller_id": user["id"]} if role == "seller" else \
        {"$or": [{"buyer_id": user["id"]}, {"seller_id": user["id"]}]}
    if listing_id:
        q["listing_id"] = listing_id
    return await db.offers.find(q, {"_id": 0}).sort("updated_at", -1).to_list(200)


@router.post("/offers/{offer_id}/counter")
async def counter_offer(offer_id: str, body: CounterIn, user: dict = Depends(get_current_user)):
    o = await _offer_for(offer_id, user)
    if o["status"] != "pending" or o["turn"] != user["id"]:
        raise HTTPException(409, "It's not your turn to respond")
    if body.amount_cents >= o["list_price_cents"] and user["id"] == o["buyer_id"]:
        raise HTTPException(400, "Counter must be below the listed price")
    if body.amount_cents > o["list_price_cents"]:
        raise HTTPException(400, "Counter can't be above the listed price")
    other = _other(o, user["id"])
    await db.offers.update_one({"id": offer_id}, {"$set": {"amount_cents": body.amount_cents, "turn": other, "updated_at": now()},
                                                  "$push": {"history": {"by": user["id"], "amount_cents": body.amount_cents, "at": now()}}})
    await _offer_note(other, "Counter-offer", f"{user['display_name']} countered at ${body.amount_cents / 100:,.2f} for \"{o['listing_title']}\"", o)
    return await db.offers.find_one({"id": offer_id}, {"_id": 0})


@router.post("/offers/{offer_id}/accept")
async def accept_offer(offer_id: str, user: dict = Depends(get_current_user)):
    o = await _offer_for(offer_id, user)
    if o["status"] != "pending" or o["turn"] != user["id"]:
        raise HTTPException(409, "It's not your turn to respond")
    await db.offers.update_one({"id": offer_id}, {"$set": {"status": "accepted", "accepted_cents": o["amount_cents"], "accepted_at": now(), "updated_at": now()}})
    other = _other(o, user["id"])
    await _offer_note(other, "Offer accepted 🎉", f"${o['amount_cents'] / 100:,.2f} for \"{o['listing_title']}\" is locked in." +
                      (" Book it now at this price." if other == o["buyer_id"] else ""), o)
    return await db.offers.find_one({"id": offer_id}, {"_id": 0})


@router.post("/offers/{offer_id}/decline")
async def decline_offer(offer_id: str, user: dict = Depends(get_current_user)):
    o = await _offer_for(offer_id, user)
    if o["status"] != "pending":
        raise HTTPException(409, "This offer is closed")
    withdrawn = user["id"] == o["buyer_id"] and o["turn"] != user["id"]
    await db.offers.update_one({"id": offer_id}, {"$set": {"status": "withdrawn" if withdrawn else "declined", "updated_at": now()}})
    other = _other(o, user["id"])
    await _offer_note(other, "Offer withdrawn" if withdrawn else "Offer declined", f"\"{o['listing_title']}\" — the offer was {'withdrawn' if withdrawn else 'declined'}.", o)
    return await db.offers.find_one({"id": offer_id}, {"_id": 0})


async def accepted_offer_price(offer_id: str, listing_id: str, buyer_id: str) -> Optional[int]:
    o = await db.offers.find_one({"id": offer_id, "listing_id": listing_id, "buyer_id": buyer_id, "status": "accepted"})
    return int(o["accepted_cents"]) if o else None


# ---------------------------------------------------------------- saved searches
@router.get("/saved-searches")
async def my_saved_searches(user: dict = Depends(get_current_user)):
    return await db.saved_searches.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(50)


@router.post("/saved-searches")
async def save_search(body: SavedSearchIn, user: dict = Depends(get_current_user)):
    if not (body.q.strip() or body.category_slug or body.listing_type):
        raise HTTPException(400, "Type a search or pick a filter first")
    if await db.saved_searches.count_documents({"user_id": user["id"]}) >= 20:
        raise HTTPException(409, "You can save up to 20 searches")
    key = {"user_id": user["id"], "q": body.q.strip().lower(), "category_slug": body.category_slug, "listing_type": body.listing_type}
    existing = await db.saved_searches.find_one(key, {"_id": 0})
    if existing:
        return existing
    doc = {"id": make_id(), **key, "max_price_cents": body.max_price_cents,
           "institution_id": user.get("institution_id"), "created_at": now()}
    await db.saved_searches.insert_one(doc)
    return strip_id(doc)


@router.delete("/saved-searches/{search_id}")
async def delete_saved_search(search_id: str, user: dict = Depends(get_current_user)):
    await db.saved_searches.delete_one({"id": search_id, "user_id": user["id"]})
    return {"ok": True}


def _matches(s: dict, listing: dict) -> bool:
    if s.get("listing_type") and s["listing_type"] != listing.get("listing_type"):
        return False
    if s.get("category_slug") and s["category_slug"] != listing.get("category_slug"):
        return False
    if s.get("max_price_cents") is not None and int(listing.get("price_cents", 0)) > s["max_price_cents"]:
        return False
    q = (s.get("q") or "").strip()
    if q:
        hay = f"{listing.get('title', '')} {listing.get('description', '')}".lower()
        words = [w for w in re.split(r"\s+", q) if w]
        if not all(w in hay for w in words):
            return False
    return True


async def notify_saved_searches(listing: dict) -> None:
    """Alert students whose saved searches match a newly live listing (one alert per user)."""
    try:
        if listing.get("status") != "active":
            return
        hidden = await blocked_ids(listing["provider_id"])
        notified: set[str] = set()
        async for s in db.saved_searches.find({"user_id": {"$ne": listing["provider_id"]}}, {"_id": 0}).limit(5000):
            uid = s["user_id"]
            if uid in notified or uid in hidden or not _matches(s, listing):
                continue
            notified.add(uid)
            label = s.get("q") or (s.get("category_slug") or s.get("listing_type") or "your search").replace("-", " ")
            await create_notification(user_id=uid, kind="saved_search", title=f"New match for “{label}”",
                                      body=f"{listing['title']} · ${int(listing['price_cents']) / 100:,.2f}",
                                      link=f"/listing/{listing['id']}", meta={"listing_id": listing["id"], "saved_search_id": s["id"]})
    except Exception as e:
        logger.warning(f"saved search fan-out failed: {e}")


def schedule_saved_search_alerts(listing: dict) -> None:
    asyncio.create_task(notify_saved_searches(dict(listing)))
    if listing.get("status") == "active":
        asyncio.create_task(notify_favoriters(dict(listing)))


# ---------------------------------------------------------------- fees, cash-out, revenue
import csv  # noqa: E402
import io  # noqa: E402
import stripe  # noqa: E402
from fastapi.concurrency import run_in_threadpool  # noqa: E402
from fastapi.responses import Response  # noqa: E402
import fees  # noqa: E402
from core import require_admin, as_utc, STRIPE_CONFIGURED  # noqa: E402
from routes.bookings import LOCAL_TZ  # noqa: E402


@router.get("/fees")
async def fee_info():
    return fees.fee_table()


@router.get("/fees/preview")
async def fee_preview(price_cents: int = 0, listing_type: str = "service", pro: bool = False):
    return fees.v4_quote(max(0, min(price_cents, 10_000_000)), listing_type, pro)


@router.post("/earnings/instant-payout")
async def instant_payout(user: dict = Depends(get_current_user)):
    """Cash out the released balance to the provider's debit card (1.5%, min $0.60)."""
    if not STRIPE_CONFIGURED or not user.get("stripe_account_id"):
        raise HTTPException(409, "Set up payouts first")
    acct = user["stripe_account_id"]
    try:
        bal = await run_in_threadpool(lambda: stripe.Balance.retrieve(stripe_account=acct))
        avail = sum(a.amount for a in (getattr(bal, "instant_available", None) or bal.available) if a.currency == "cad")
        fee = max(fees.INSTANT_MIN, (avail * fees.INSTANT_PAYOUT_BPS + 5000) // 10000)
        if avail - fee < 100:
            raise HTTPException(409, "Not enough released money to cash out yet")
        p = await run_in_threadpool(lambda: stripe.Payout.create(amount=avail - fee, currency="cad", method="instant",
                                                                 stripe_account=acct, idempotency_key=f"instant:{acct}:{avail}:{now().date()}"))
    except stripe.error.StripeError as e:
        raise HTTPException(409, e.user_message or "Instant cash-out needs a Canadian debit card on your payout account")
    await db.payouts.insert_one({"id": make_id(), "user_id": user["id"], "stripe_payout_id": p.id, "amount_cents": avail - fee,
                                 "fee_cents": fee, "method": "instant", "status": p.status, "created_at": now()})
    return {"ok": True, "amount_cents": avail - fee, "fee_cents": fee, "status": p.status}


@router.get("/earnings/payouts")
async def payout_history(user: dict = Depends(get_current_user)):
    return await db.payouts.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)


async def _revenue_rows() -> list[dict]:
    return await db.bookings.find({"fee_model": {"$in": ["v2", "v4"]}, "payment_status": {"$in": ["paid", "partially_refunded"]}},
                                  {"_id": 0, "timeline": 0, "answers": 0}).to_list(20000)


@router.get("/admin/revenue")
async def admin_revenue(admin: dict = Depends(require_admin)):
    rows = await _revenue_rows()
    t = now().astimezone(LOCAL_TZ)
    out = {"today": 0, "month": 0, "all_time": 0, "discounts_cents": 0, "processing_cents": 0, "net_cents": 0, "held_for_providers_cents": 0}
    for b in rows:
        bd = fees.booking_breakdown(b)
        paid = as_utc(b["paid_at"]).astimezone(LOCAL_TZ) if b.get("paid_at") else None
        earned = bd["platform_cut_cents"] - bd["discount_cents"]  # fees after promos/first-booking discounts
        out["all_time"] += earned
        out["discounts_cents"] += bd["discount_cents"]
        if paid and paid.year == t.year and paid.month == t.month:
            out["month"] += earned
            if paid.day == t.day:
                out["today"] += earned
        out["processing_cents"] += bd["platform_processing_cents"]
        out["net_cents"] += bd["platform_net_cents"]
        if b.get("payout_status") in ("held", "disputed", "releasing", "awaiting_bank"):
            out["held_for_providers_cents"] += bd["net_cents"]
    return out


@router.get("/admin/revenue.csv")
async def admin_revenue_csv(month: str = "", admin: dict = Depends(require_admin)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["booking_id", "paid_at", "listing", "price", "tip", "fee_pct", "platform_cut", "discount", "discount_source", "platform_processing", "platform_net", "provider_net", "payout_status"])
    for b in await _revenue_rows():
        paid = as_utc(b["paid_at"]).astimezone(LOCAL_TZ) if b.get("paid_at") else None
        if month and (not paid or paid.strftime("%Y-%m") != month):
            continue
        bd = fees.booking_breakdown(b)
        w.writerow([b["id"], paid.isoformat() if paid else "", b["listing_title"], bd["price_cents"] / 100, bd["tip_cents"] / 100,
                    bd["cut_bps"] / 100, bd["platform_cut_cents"] / 100, bd["discount_cents"] / 100, b.get("discount_source") or "",
                    bd["platform_processing_cents"] / 100,
                    bd["platform_net_cents"] / 100, bd["net_cents"] / 100, b.get("payout_status")])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=urezource-revenue-{month or 'all'}.csv"})


# ---------------------------------------------------------------- favourite Rezourcers
@router.get("/favorites/providers")
async def my_favorite_providers(user: dict = Depends(get_current_user)):
    favs = await db.favorite_providers.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)
    out = []
    for f in favs:
        p = await db.users.find_one({"id": f["provider_id"], "status": {"$ne": "deleted"}})
        if not p:
            continue
        latest = await db.listings.find({"provider_id": p["id"], "status": "active"}, {"_id": 0}).sort("created_at", -1).to_list(3)
        out.append({"provider": {"id": p["id"], "display_name": p["display_name"], "avatar_url": p.get("avatar_url"),
                                 "verified_school": bool(p.get("verified_school")), "offer": p.get("offer", "")}, "latest": latest})
    return out


@router.get("/favorites/providers/{provider_id}")
async def is_favorite_provider(provider_id: str, user: dict = Depends(get_current_user)):
    return {"favorite": bool(await db.favorite_providers.find_one({"user_id": user["id"], "provider_id": provider_id}))}


@router.post("/favorites/providers/{provider_id}")
async def toggle_favorite_provider(provider_id: str, user: dict = Depends(get_current_user)):
    if provider_id == user["id"]:
        raise HTTPException(400, "You can't favourite yourself")
    if not await db.users.find_one({"id": provider_id}):
        raise HTTPException(404, "User not found")
    if await db.favorite_providers.find_one_and_delete({"user_id": user["id"], "provider_id": provider_id}):
        await db.users.update_one({"id": provider_id, "favorites_count": {"$gt": 0}}, {"$inc": {"favorites_count": -1}})
        return {"favorite": False}
    await db.favorite_providers.insert_one({"user_id": user["id"], "provider_id": provider_id, "created_at": now()})
    await db.users.update_one({"id": provider_id}, {"$inc": {"favorites_count": 1}})
    return {"favorite": True}


async def notify_favoriters(listing: dict) -> None:
    try:
        async for f in db.favorite_providers.find({"provider_id": listing["provider_id"]}, {"_id": 0, "user_id": 1}).limit(5000):
            u = await db.users.find_one({"id": f["user_id"]}, {"_id": 0, "notify_favorites": 1})
            if u and u.get("notify_favorites", True) is False:
                continue
            await create_notification(user_id=f["user_id"], kind="saved_search", title=f"New from {listing['provider_name']} 💚",
                                      body=listing["title"], link=f"/listing/{listing['id']}", meta={"listing_id": listing["id"]})
    except Exception as e:
        logger.warning(f"favourite fan-out failed: {e}")
