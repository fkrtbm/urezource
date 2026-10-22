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
