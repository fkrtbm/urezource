"""Promo codes + automatic first-booking discount. Discounts are paid from uRezource's cut (capped at it).

Limits (all optional): expiry date (end of day, Toronto), total uses, once per student, minimum booking amount.
A use counts when the booking is paid and is never given back. An open checkout *holds* a use (discount_holds) so
two checkouts can't race for the last use / the first-booking discount; holds expire with the Stripe session (24h)
or are released when the booking is cancelled/declined or re-checked-out.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

import fees
from core import db, now, make_id, strip_id, get_current_user, require_admin, rate_limit

router = APIRouter()
TZ = ZoneInfo("America/Toronto")
FIRST_BOOKING_CENTS = 500
HOLD_HOURS = 24  # Stripe Checkout sessions expire after 24h
CODE_RE = re.compile(r"^[A-Z0-9]{3,20}$")
PAID_STATES = ["processing", "paid", "partially_refunded", "refunded"]


class PromoLimits(BaseModel):
    institution_ids: list[str] = []  # empty = every school
    expires_on: Optional[date] = None
    max_uses: Optional[int] = None
    once_per_user: bool = False
    min_amount_cents: Optional[int] = None


class PromoIn(PromoLimits):
    code: str
    kind: Literal["percent", "fixed"]
    value: int  # percent (1-100) or cents


class PromoPatch(BaseModel):
    active: Optional[bool] = None
    expires_on: Optional[date] = None
    max_uses: Optional[int] = None
    once_per_user: Optional[bool] = None
    min_amount_cents: Optional[int] = None
    institution_ids: Optional[list[str]] = None
    clear: list[Literal["expires_on", "max_uses", "min_amount_cents"]] = []


async def _schools(ids: Optional[list[str]]) -> Optional[dict]:
    if ids is None:
        return None
    ids = list(dict.fromkeys(i for i in ids if i))[:20]
    rows = await db.institutions.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1}).to_list(20)
    if len(rows) != len(ids):
        raise HTTPException(400, "Pick schools from the list")
    names = {r["id"]: r["name"] for r in rows}
    return {"institution_ids": ids, "institution_names": [names[i] for i in ids]}


def _check_limits(d: dict) -> dict:
    out = {}
    if d.get("max_uses") is not None:
        if not 1 <= int(d["max_uses"]) <= 1_000_000:
            raise HTTPException(400, "Total uses must be at least 1")
        out["max_uses"] = int(d["max_uses"])
    if d.get("min_amount_cents") is not None:
        if not 1 <= int(d["min_amount_cents"]) <= 10_000_000:
            raise HTTPException(400, "Minimum booking amount must be more than $0")
        out["min_amount_cents"] = int(d["min_amount_cents"])
    if d.get("expires_on") is not None:
        out["expires_on"] = d["expires_on"].isoformat()
    if d.get("once_per_user") is not None:
        out["once_per_user"] = bool(d["once_per_user"])
    return out


def _today() -> str:
    return datetime.now(TZ).date().isoformat()


async def _release_expired_holds() -> None:
    async for h in db.discount_holds.find({"status": "held", "expires_at": {"$lte": now()}}):
        await release_hold(h["booking_id"])


async def release_hold(booking_id: str) -> None:
    """Free the use held by an unpaid checkout (re-checkout, cancel, decline, expiry)."""
    h = await db.discount_holds.find_one_and_delete({"booking_id": booking_id, "status": "held"})
    if h and h.get("promo_id"):
        await db.promo_codes.update_one({"id": h["promo_id"], "held": {"$gt": 0}}, {"$inc": {"held": -1}})


async def promo_status(p: dict) -> str:
    if not p.get("active", True):
        return "off"
    if p.get("expires_on") and _today() > p["expires_on"]:
        return "expired"
    if p.get("max_uses") and int(p.get("uses", 0)) >= int(p["max_uses"]):
        return "used_up"
    return "active"


async def _promo_problem(p: dict, b: dict, user: dict) -> Optional[str]:
    """Reason a promo can't be used on this booking (None = ok). Ignores this booking's own hold."""
    if not p.get("active", True):
        return "That promo code isn't valid"
    if p.get("expires_on") and _today() > p["expires_on"]:
        return "This code has expired"
    if p.get("institution_ids") and user.get("institution_id") not in p["institution_ids"]:
        names = p.get("institution_names") or []
        return f"This code is only for students at {names[0] if len(names) == 1 else 'selected schools'}"
    if p.get("min_amount_cents") and int(b["amount_cents"]) < int(p["min_amount_cents"]):
        return f"This code needs a booking of ${int(p['min_amount_cents']) / 100:,.2f} or more"
    if p.get("once_per_user"):
        used = await db.bookings.find_one({"customer_id": user["id"], "id": {"$ne": b["id"]}, "promo_code_id": p["id"],
                                           "payment_status": {"$in": PAID_STATES}})
        held = await db.discount_holds.find_one({"ukey": f"once:{p['id']}:{user['id']}", "booking_id": {"$ne": b["id"]}})
        if used or held:
            return "You've already used this code"
    if p.get("max_uses"):
        own = await db.discount_holds.count_documents({"booking_id": b["id"], "promo_id": p["id"], "status": "held"})
        if int(p.get("uses", 0)) + int(p.get("held", 0)) - own >= int(p["max_uses"]):
            return "This code has reached its limit"
    return None


async def _first_eligible(b: dict, user: dict) -> bool:
    if await db.bookings.find_one({"customer_id": user["id"], "id": {"$ne": b["id"]}, "payment_status": {"$in": PAID_STATES}}):
        return False
    return not await db.discount_holds.find_one({"ukey": f"first:{user['id']}", "booking_id": {"$ne": b["id"]}})


async def quote_discount(b: dict, user: dict, code: Optional[str]) -> dict:
    """Best single discount for this booking (promo code vs first booking — they don't stack)."""
    await _release_expired_holds()
    if b.get("reviewer_demo"):  # App Store sample bookings are never charged, so no discount either
        return {"discount_cents": 0, "source": None, "label": "", "code": None, "promo": None, "capped": False, "first_booking": False}
    price = int(b["amount_cents"])
    cap = fees.discount_cap(b)
    options = []
    first = await _first_eligible(b, user)
    if first:
        options.append({"source": "first_booking", "label": "First booking discount", "raw": FIRST_BOOKING_CENTS, "code": None, "promo": None})
    if code and code.strip():
        c = code.strip().upper()
        p = await db.promo_codes.find_one({"code": c})
        if not p:
            raise HTTPException(404, "That promo code isn't valid")
        problem = await _promo_problem(p, b, user)
        if problem:
            raise HTTPException(404 if problem == "That promo code isn't valid" else 409, problem)
        raw = (price * int(p["value"]) + 50) // 100 if p["kind"] == "percent" else int(p["value"])
        options.append({"source": "promo", "label": f"Promo {c}", "raw": raw, "code": c, "promo": p})
    if not options or cap <= 0:
        return {"discount_cents": 0, "source": None, "label": "", "code": None, "promo": None, "capped": False, "first_booking": first}
    best = max(options, key=lambda o: (min(o["raw"], cap), o["source"] == "promo"))
    d = min(best["raw"], cap)
    return {"discount_cents": d, "source": best["source"], "label": best["label"], "code": best["code"],
            "promo": best["promo"], "capped": best["raw"] > cap, "first_booking": first}


async def _acquire(b: dict, user: dict, q: dict) -> Optional[str]:
    """Atomically hold the chosen discount for this booking's checkout. Returns None on success, else the reason."""
    p = q["promo"]
    hold = {"id": make_id(), "booking_id": b["id"], "user_id": user["id"], "kind": q["source"], "status": "held",
            "promo_id": p["id"] if p else None, "created_at": now(), "expires_at": now() + timedelta(hours=HOLD_HOURS)}
    if q["source"] == "first_booking":
        hold["ukey"] = f"first:{user['id']}"
    elif p and p.get("once_per_user"):
        hold["ukey"] = f"once:{p['id']}:{user['id']}"
    if p and p.get("max_uses"):
        ok = await db.promo_codes.find_one_and_update(
            {"id": p["id"], "$expr": {"$lt": [{"$add": [{"$ifNull": ["$uses", 0]}, {"$ifNull": ["$held", 0]}]}, "$max_uses"]}},
            {"$inc": {"held": 1}})
        if not ok:
            return "This code has reached its limit"
    try:
        await db.discount_holds.insert_one(hold)
    except DuplicateKeyError:
        if p and p.get("max_uses"):
            await db.promo_codes.update_one({"id": p["id"]}, {"$inc": {"held": -1}})
        return "You've already used this code"
    if p and not p.get("max_uses"):
        await db.promo_codes.update_one({"id": p["id"]}, {"$inc": {"held": 1}})
    return None


async def apply_discount(b: dict, user: dict, code: Optional[str]) -> dict:
    """Called when a checkout is created: replaces this booking's old hold, then holds the best discount."""
    await release_hold(b["id"])
    q = await quote_discount(b, user, code)
    problem = await _acquire(b, user, q) if q["discount_cents"] else None
    if problem:
        if q["source"] == "promo":
            raise HTTPException(409, problem)
        q = await quote_discount(b, user, None)  # first-booking discount just got claimed by another checkout
        if q["discount_cents"] and await _acquire(b, user, q):
            q = {**q, "discount_cents": 0, "source": None, "label": "", "code": None, "promo": None}
    await db.bookings.update_one({"id": b["id"]}, {"$set": {
        "discount_cents": q["discount_cents"], "discount_source": q["source"], "discount_label": q["label"],
        "promo_code": q["code"], "promo_code_id": q["promo"]["id"] if q["promo"] else None}})
    b.update(discount_cents=q["discount_cents"])
    return q


async def consume_hold(booking: dict) -> None:
    """Booking paid: the held use becomes permanent (never given back on refund/cancel)."""
    h = await db.discount_holds.find_one_and_update({"booking_id": booking["id"], "status": "held"},
                                                    {"$set": {"status": "used", "used_at": now()}})
    pid = booking.get("promo_code_id")
    if pid and booking.get("discount_source") == "promo":
        await db.promo_codes.update_one({"id": pid}, {"$inc": {"uses": 1, **({"held": -1} if h else {})}})


@router.get("/bookings/{booking_id}/discount", dependencies=[rate_limit(20, 60)])
async def booking_discount(booking_id: str, code: str = "", user: dict = Depends(get_current_user)):
    b = await db.bookings.find_one({"id": booking_id, "customer_id": user["id"]})
    if not b:
        raise HTTPException(404, "Booking not found")
    if b.get("payment_status") != "unpaid":
        raise HTTPException(409, "This booking is already paid")
    q = await quote_discount(b, user, code)
    q.pop("promo")
    return q


# ---------------------------------------------------------------- admin
async def _admin_view(p: dict) -> dict:
    return {**p, "status": await promo_status(p), "held": int(p.get("held", 0)), "uses": int(p.get("uses", 0))}


@router.get("/admin/promo-codes")
async def list_promos(admin: dict = Depends(require_admin)):
    await _release_expired_holds()
    rows = await db.promo_codes.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return [await _admin_view(p) for p in rows]


@router.post("/admin/promo-codes")
async def create_promo(body: PromoIn, admin: dict = Depends(require_admin)):
    code = body.code.strip().upper()
    if not CODE_RE.match(code):
        raise HTTPException(400, "Codes are 3–20 letters or numbers")
    if body.kind == "percent" and not 1 <= body.value <= 100:
        raise HTTPException(400, "Percent off must be between 1 and 100")
    if body.kind == "fixed" and not 1 <= body.value <= 100_000:
        raise HTTPException(400, "Amount off must be between $0.01 and $1,000")
    limits = _check_limits(body.model_dump())
    limits.update(await _schools(body.institution_ids) or {})
    doc = {"id": make_id(), "code": code, "kind": body.kind, "value": body.value, "active": True, "uses": 0, "held": 0,
           "once_per_user": False, **limits, "created_at": now(), "created_by": admin["id"]}
    try:
        await db.promo_codes.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "That code already exists")
    return await _admin_view(strip_id(doc))


@router.patch("/admin/promo-codes/{promo_id}")
async def update_promo(promo_id: str, body: PromoPatch, admin: dict = Depends(require_admin)):
    sets = _check_limits(body.model_dump(exclude_unset=True))
    sets.update(await _schools(body.institution_ids) or {})
    if body.active is not None:
        sets["active"] = body.active
    upd: dict = {}
    if sets:
        upd["$set"] = sets
    if body.clear:
        upd["$unset"] = {k: "" for k in body.clear if k not in sets}
    if not upd:
        raise HTTPException(400, "Nothing to update")
    res = await db.promo_codes.find_one_and_update({"id": promo_id}, upd, projection={"_id": 0}, return_document=True)
    if not res:
        raise HTTPException(404, "Promo code not found")
    return await _admin_view(res)


@router.get("/admin/promo-codes/{promo_id}/report")
async def promo_report(promo_id: str, admin: dict = Depends(require_admin)):
    """How a code performed: uses, students, discount given, booking value, by school, recent redemptions."""
    p = await db.promo_codes.find_one({"id": promo_id}, {"_id": 0})
    if not p:
        raise HTTPException(404, "Promo code not found")
    rows = await db.bookings.find({"promo_code_id": promo_id, "payment_status": {"$in": PAID_STATES[1:]}},
                                  {"_id": 0, "id": 1, "customer_id": 1, "listing_title": 1, "amount_cents": 1, "discount_cents": 1,
                                   "refunded_cents": 1, "paid_at": 1, "created_at": 1}).sort("paid_at", -1).to_list(5000)
    users = {u["id"]: u for u in await db.users.find({"id": {"$in": list({r["customer_id"] for r in rows})}},
                                                     {"_id": 0, "id": 1, "institution_name": 1}).to_list(5000)}
    by_school: dict = {}
    for r in rows:
        school = users.get(r["customer_id"], {}).get("institution_name") or "Unknown school"
        s = by_school.setdefault(school, {"school": school, "uses": 0, "discount_cents": 0, "booking_cents": 0})
        s["uses"] += 1
        s["discount_cents"] += int(r.get("discount_cents") or 0)
        s["booking_cents"] += int(r["amount_cents"])
    total_disc = sum(int(r.get("discount_cents") or 0) for r in rows)
    total_value = sum(int(r["amount_cents"]) for r in rows)
    return {
        "promo": await _admin_view(p),
        "uses": len(rows), "students": len({r["customer_id"] for r in rows}),
        "discount_cents": total_disc, "booking_cents": total_value,
        "avg_booking_cents": total_value // len(rows) if rows else 0,
        "refunded_uses": sum(1 for r in rows if int(r.get("refunded_cents") or 0) > 0),
        "by_school": sorted(by_school.values(), key=lambda x: -x["uses"]),
        "recent": [{"booking_id": r["id"], "listing_title": r["listing_title"], "discount_cents": int(r.get("discount_cents") or 0),
                    "amount_cents": int(r["amount_cents"]), "paid_at": r.get("paid_at"),
                    "school": users.get(r["customer_id"], {}).get("institution_name")} for r in rows[:20]],
    }
