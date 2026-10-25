"""Promo codes + automatic first-booking discount. Discounts are paid from uRezource's cut (capped at it)."""
from __future__ import annotations

import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

import fees
from core import db, now, make_id, strip_id, get_current_user, require_admin, rate_limit

router = APIRouter()
_indexed = False
FIRST_BOOKING_CENTS = 500
CODE_RE = re.compile(r"^[A-Z0-9]{3,20}$")
PAID_STATES = ["processing", "paid", "partially_refunded", "refunded"]


class PromoIn(BaseModel):
    code: str
    kind: Literal["percent", "fixed"]
    value: int  # percent (1-100) or cents


class PromoPatch(BaseModel):
    active: bool


async def quote_discount(b: dict, user: dict, code: Optional[str]) -> dict:
    """Best single discount for this booking (promo code vs first booking — they don't stack)."""
    price = int(b["amount_cents"])
    cap = fees.max_discount(price) if b.get("fee_model") == "v2" else 0
    options = []
    first = not await db.bookings.find_one({"customer_id": user["id"], "id": {"$ne": b["id"]}, "$or": [
        {"payment_status": {"$in": PAID_STATES}},
        # a first-booking discount already reserved by another open checkout
        {"discount_source": "first_booking", "payment_status": "unpaid", "status": {"$in": ["pending", "accepted"]},
         "stripe_checkout_session_id": {"$exists": True}},
    ]})
    if first:
        options.append({"source": "first_booking", "label": "First booking discount", "raw": FIRST_BOOKING_CENTS, "code": None, "promo_id": None})
    if code and code.strip():
        c = code.strip().upper()
        p = await db.promo_codes.find_one({"code": c, "active": True})
        if not p:
            raise HTTPException(404, "That promo code isn't valid")
        raw = (price * int(p["value"]) + 50) // 100 if p["kind"] == "percent" else int(p["value"])
        options.append({"source": "promo", "label": f"Promo {c}", "raw": raw, "code": c, "promo_id": p["id"]})
    if not options or cap <= 0:
        return {"discount_cents": 0, "source": None, "label": "", "code": None, "promo_id": None, "capped": False, "first_booking": first}
    best = max(options, key=lambda o: (min(o["raw"], cap), o["source"] == "promo"))
    d = min(best["raw"], cap)
    return {"discount_cents": d, "source": best["source"], "label": best["label"], "code": best["code"],
            "promo_id": best["promo_id"], "capped": best["raw"] > cap, "first_booking": first}


async def apply_discount(b: dict, user: dict, code: Optional[str]) -> dict:
    q = await quote_discount(b, user, code)
    await db.bookings.update_one({"id": b["id"]}, {"$set": {
        "discount_cents": q["discount_cents"], "discount_source": q["source"], "discount_label": q["label"],
        "promo_code": q["code"], "promo_code_id": q["promo_id"]}})
    b.update(discount_cents=q["discount_cents"])
    return q


@router.get("/bookings/{booking_id}/discount", dependencies=[rate_limit(20, 60)])
async def booking_discount(booking_id: str, code: str = "", user: dict = Depends(get_current_user)):
    b = await db.bookings.find_one({"id": booking_id, "customer_id": user["id"]})
    if not b:
        raise HTTPException(404, "Booking not found")
    if b.get("payment_status") != "unpaid":
        raise HTTPException(409, "This booking is already paid")
    q = await quote_discount(b, user, code)
    q.pop("promo_id")
    return q


# ---------------------------------------------------------------- admin
@router.get("/admin/promo-codes")
async def list_promos(admin: dict = Depends(require_admin)):
    return await db.promo_codes.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)


@router.post("/admin/promo-codes")
async def create_promo(body: PromoIn, admin: dict = Depends(require_admin)):
    code = body.code.strip().upper()
    if not CODE_RE.match(code):
        raise HTTPException(400, "Codes are 3–20 letters or numbers")
    if body.kind == "percent" and not 1 <= body.value <= 100:
        raise HTTPException(400, "Percent off must be between 1 and 100")
    if body.kind == "fixed" and not 1 <= body.value <= 100_000:
        raise HTTPException(400, "Amount off must be between $0.01 and $1,000")
    if await db.promo_codes.find_one({"code": code}):
        raise HTTPException(409, "That code already exists")
    global _indexed
    if not _indexed:
        await db.promo_codes.create_index("code", unique=True)
        _indexed = True
    doc = {"id": make_id(), "code": code, "kind": body.kind, "value": body.value, "active": True, "uses": 0,
           "created_at": now(), "created_by": admin["id"]}
    try:
        await db.promo_codes.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "That code already exists")
    return strip_id(doc)


@router.patch("/admin/promo-codes/{promo_id}")
async def update_promo(promo_id: str, body: PromoPatch, admin: dict = Depends(require_admin)):
    res = await db.promo_codes.find_one_and_update({"id": promo_id}, {"$set": {"active": body.active}}, projection={"_id": 0}, return_document=True)
    if not res:
        raise HTTPException(404, "Promo code not found")
    return res
