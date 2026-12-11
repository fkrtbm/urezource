"""Bookings lifecycle with uRezource Payment Protection (hold → release), timeline, slots, tips, disputes,
plus Stripe Connect (onboarding, separate charges & transfers, refunds, webhook)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import stripe
import fees
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.concurrency import run_in_threadpool
from pymongo.errors import DuplicateKeyError

from core import (
    db, logger, now, as_utc, make_id, strip_id, get_current_user, get_optional_user, private_file_url, make_files_private,
    PUBLIC_APP_URL, STRIPE_CONFIGURED, STRIPE_WEBHOOK_SECRET,
)
from models import BookingIn, PayIn, TipIn, ProgressIn, DisputeIn
from services import create_notification, send_email, booking_receipt_email
from trust import is_blocked_between, is_limited, NEW_MAX_BOOKING_CENTS

router = APIRouter(tags=["bookings"])
LOCAL_TZ = ZoneInfo("America/Toronto")
MIN_CHARGE_CENTS = 50    # Stripe's minimum card payment in CAD

HOLD_DAYS = 3            # dispute window after the provider marks complete
AUTO_RELEASE_DAYS = 7    # paid but never completed → release this long after the scheduled time
MAX_TIP_CENTS = 50000
OPEN_STATES = ("pending", "accepted", "confirmed", "in_progress")
DISPUTE_REASONS = {"no_show", "not_as_described", "poor_quality", "safety", "other"}


# ---------------------------------------------------------------- helpers
async def _booking_for(booking_id: str, user: dict) -> dict:
    booking = await db.bookings.find_one({"id": booking_id})
    if not booking or user["id"] not in (booking["provider_id"], booking["customer_id"]):
        raise HTTPException(404, "Booking not found")
    return booking


def _step(step: str, by: Optional[str] = None, **extra) -> dict:
    return {"$push": {"timeline": {"step": step, "at": now(), "by": by, **extra}}}


async def _update(bid: str, fields: dict, step: Optional[str] = None, by: Optional[str] = None, **extra) -> dict:
    upd: dict = {"$set": fields} if fields else {}
    if step:
        upd.update(_step(step, by, **extra))
    if upd:
        await db.bookings.update_one({"id": bid}, upd)
    return await db.bookings.find_one({"id": bid}, {"_id": 0})


async def _notify(user_id: str, title: str, body: str, bid: str) -> None:
    await create_notification(user_id=user_id, kind="booking", title=title, body=body,
                              link=f"/(app)/booking/{bid}", meta={"booking_id": bid})


def _parse_slot(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.strptime(s[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=LOCAL_TZ)
    except ValueError:
        return None


def _local_now() -> datetime:
    """Slots are wall-clock times in Canadian Eastern time (where availability hours are entered)."""
    return now().astimezone(LOCAL_TZ)


def _provider_share(b: dict) -> int:
    if fees.is_split(b):
        return fees.booking_breakdown(b)["net_cents"]
    return int(b["amount_cents"]) + int(b.get("tip_cents", 0))


def _total(b: dict) -> int:
    """What the customer pays. v2: listed price + tip (no buyer fee). Legacy: price + 20% buyer fee + tip."""
    if b.get("fee_model") == "v4":  # price + 3% service fee + rental protection − discount + tip
        buyer_fee = int(b.get("buyer_fee_cents", 0)) + int(b.get("protection_cents", 0))
    else:
        buyer_fee = 0 if b.get("fee_model") == "v2" else int(b.get("platform_fee_cents", 0))
    return int(b["amount_cents"]) - int(b.get("discount_cents", 0) or 0) + buyer_fee + int(b.get("tip_cents", 0))


def _paid_discount(meta) -> dict:
    """The discount actually charged in the Stripe session (source of truth over the booking doc)."""
    d = meta.get("discount_cents")
    return {"discount_cents": int(d)} if d not in (None, "") else {}


def _clean_tip(cents: int) -> int:
    if cents < 0 or cents > MAX_TIP_CENTS:
        raise HTTPException(400, "Tip must be between $0 and $500")
    return int(cents)


async def send_booking_receipt(booking_id: str) -> None:
    """Email the customer a branded receipt once per paid booking (non-blocking on failure)."""
    b = await db.bookings.find_one_and_update(
        {"id": booking_id, "payment_status": "paid", "receipt_sent_at": {"$exists": False}},
        {"$set": {"receipt_sent_at": now()}},
    )
    if not b:
        return
    customer = await db.users.find_one({"id": b["customer_id"]})
    if not customer or not customer.get("email") or customer.get("status") == "deleted":
        return
    if not customer.get("notify_receipts", True):
        return
    try:
        subject, html = booking_receipt_email(b, customer["display_name"])
        await send_email(to=customer["email"], subject=subject, html=html)
    except Exception as e:
        logger.warning(f"receipt email failed for booking {booking_id}: {e}")
        await db.bookings.update_one({"id": booking_id}, {"$unset": {"receipt_sent_at": ""}})


async def _mark_paid(bid: str, by: Optional[str], extra: Optional[dict] = None) -> dict:
    b = await db.bookings.find_one({"id": bid})
    if b["status"] in ("cancelled", "declined"):
        # The payment landed just as the booking was cancelled: record it and send it straight back.
        b = await _update(bid, {"payment_status": "paid", "paid_at": now(), **(extra or {})}, "paid", by)
        await refund_funds(b, None, "system")
        await db.bookings.update_one({"id": bid}, {"$set": {"payout_status": "refunded"}})
        await _notify(b["customer_id"], "Payment refunded",
                      f"\"{b['listing_title']}\" was already cancelled, so your payment was fully refunded.", bid)
        return await db.bookings.find_one({"id": bid}, {"_id": 0})
    sched = _parse_slot(b.get("scheduled_at")) or _parse_slot(f"{b.get('end_date')}T23:59" if b.get("end_date") else None)
    auto = (sched or now()) + timedelta(days=AUTO_RELEASE_DAYS)
    fields = {"payment_status": "paid", "payout_status": "held", "status": "confirmed",
              "paid_at": now(), "auto_release_at": auto, **(extra or {})}
    b = await _update(bid, fields, "paid", by)
    from routes.promos import consume_hold
    await consume_hold(b)
    if b.get("payout_status") != "held":  # reviewer sample or free booking: nothing is held, no payout reminder, no receipt
        if not b.get("reviewer_demo"):
            await _notify(b["provider_id"], "Booking confirmed", f"{b['customer_name']} confirmed \"{b['listing_title']}\".", bid)
        return b
    await _notify(b["provider_id"], "Booking paid — funds held",
                  f"{b['customer_name']} paid for \"{b['listing_title']}\". uRezource holds the money until it's complete.", bid)
    provider = await db.users.find_one({"id": b["provider_id"]}) or {}
    if STRIPE_CONFIGURED and not _payout_ready(provider) and not provider.get("bank_reminder_sent"):
        await db.users.update_one({"id": provider.get("id")}, {"$set": {"bank_reminder_sent": True}})
        await _notify(b["provider_id"], "Add your bank details to get paid",
                      "You have your first paid booking! Go to Profile → Get paid to add your bank details (about 2 minutes).", bid)
    await send_booking_receipt(bid)
    return b


def _payout_ready(provider: dict) -> bool:
    """Seller has a uRezource-managed (no-dashboard) payout account that can receive transfers."""
    return bool(provider.get("stripe_account_id") and provider.get("stripe_dashboard_none") and provider.get("stripe_transfers_active"))


async def pay_waiting(provider_id: str) -> int:
    """Seller just became payout-ready: send every share that was waiting for bank details."""
    n = 0
    async for b in db.bookings.find({"provider_id": provider_id, "payout_status": "awaiting_bank"}, {"_id": 0}):
        await db.bookings.update_one({"id": b["id"], "payout_status": "awaiting_bank"}, {"$set": {"payout_status": "held"}})
        out = await release_funds(b, "system", "bank_added")
        n += out.get("payout_status") == "paid_out"
    return n


# ---------------------------------------------------------------- money movement
async def _void_checkout(b: dict) -> None:
    """Unpaid booking ended: close its open Stripe attempts (hosted page + in-app sheet) and free any held discount use."""
    sid, pid = b.get("stripe_checkout_session_id"), b.get("stripe_pending_pi")
    if STRIPE_CONFIGURED:
        for close, ref in ((stripe.checkout.Session.expire, sid), (stripe.PaymentIntent.cancel, pid)):
            if ref:
                try:
                    await run_in_threadpool(close, ref)
                except stripe.error.StripeError:
                    pass  # already closed, or just paid (then _mark_paid refunds it)
    from routes.promos import release_hold
    await release_hold(b["id"])


async def release_funds(b: dict, by: str = "system", reason: str = "released") -> dict:
    """Pay the provider their share (price + tip). Idempotent via atomic claim."""
    claimed = await db.bookings.find_one_and_update(
        {"id": b["id"], "payout_status": {"$in": ["held", "disputed"]}, "payment_status": {"$in": ["paid", "partially_refunded"]}},
        {"$set": {"payout_status": "releasing"}},
    )
    if not claimed:
        return await db.bookings.find_one({"id": b["id"]}, {"_id": 0})
    share = int(claimed.get("payout_override_cents", _provider_share(claimed)))
    fields = {"payout_status": "paid_out", "paid_out_at": now(), "payout_cents": max(share, 0), "dispute_open": False}
    try:
        if STRIPE_CONFIGURED and claimed.get("stripe_charge_id") and share > 0 and not claimed.get("destination_charge"):
            provider = await db.users.find_one({"id": claimed["provider_id"]}) or {}
            if not _payout_ready(provider):
                # Released, but the seller hasn't added bank details yet — the share waits and is sent once they do.
                await db.bookings.update_one({"id": claimed["id"]}, {"$set": {
                    "payout_status": "awaiting_bank", "released_at": now(), "payout_cents": max(share, 0), "dispute_open": False}})
                await _notify(claimed["provider_id"], "Money is waiting for you 💚",
                              f"${share / 100:,.2f} for \"{claimed['listing_title']}\" is ready. Add your bank details in Profile → Get paid to receive it.", claimed["id"])
                return await db.bookings.find_one({"id": claimed["id"]}, {"_id": 0})
            tr = await run_in_threadpool(lambda: stripe.Transfer.create(
                amount=share, currency=claimed.get("currency", "cad"), destination=provider["stripe_account_id"],
                transfer_group=f"BOOKING_{claimed['id']}", source_transaction=claimed["stripe_charge_id"],
                metadata={"booking_id": claimed["id"]}, idempotency_key=f"transfer:{claimed['id']}:v1",
            ))
            fields["stripe_transfer_id"] = tr.id
    except Exception as e:
        logger.warning(f"release failed for {claimed['id']}: {e}")
        await db.bookings.update_one({"id": claimed["id"]}, {"$set": {"payout_status": "held", "release_error": str(e)[:300]}})
        return await db.bookings.find_one({"id": claimed["id"]}, {"_id": 0})
    out = await _update(claimed["id"], fields, "paid_out", by)
    if claimed.get("destination_charge") and share > 0:
        # Destination charge: the share already sits in the seller's payout account (payouts are manual), send it to the bank now.
        await db.users.update_one({"id": claimed["provider_id"]}, {"$inc": {"released_unpaid_cents": share}})
        await flush_payouts(claimed["provider_id"])
    await _notify(claimed["provider_id"], "You've been paid 🎉",
                  f"${share / 100:,.2f} for \"{claimed['listing_title']}\" is on its way to your payout account.", claimed["id"])
    return out


async def refund_funds(b: dict, cents: Optional[int] = None, by: str = "system") -> int:
    """Refund the customer (full when cents is None). Returns refunded cents.
    Tips added after payment are separate payments that went straight to the seller, so they aren't part of this refund."""
    total = _total(b) - int(b.get("late_tip_cents", 0) or 0)
    already = int(b.get("refunded_cents", 0) or 0)
    left = max(0, total - already)
    amount = left if cents is None else max(0, min(int(cents), left))
    if amount == 0:
        return 0
    fields: dict = {"refunded_cents": already + amount, "refunded_at": now()}
    pi = b.get("stripe_payment_intent_id")
    if pi and STRIPE_CONFIGURED:
        try:
            refund = await run_in_threadpool(lambda: stripe.Refund.create(
                payment_intent=pi, amount=amount, metadata={"booking_id": b["id"]},
                # destination charge: pull the seller's part back and return uRezource's fee proportionally
                **({"reverse_transfer": True, "refund_application_fee": True} if b.get("destination_charge") else {}),
                idempotency_key=f"refund:{b['id']}:{already}:{amount}",
            ))
            fields["stripe_refund_id"] = refund.id
        except stripe.error.StripeError as e:
            raise HTTPException(502, f"Refund failed: {e.user_message or str(e)}")
    fields["payment_status"] = "refunded" if already + amount >= total else "partially_refunded"
    await _update(b["id"], fields, "refunded", by, amount_cents=amount)
    return amount


async def ensure_manual_payouts(user: dict) -> None:
    """uRezource decides when money leaves a seller's payout account (Payment Protection), so payouts are manual."""
    if user.get("payout_schedule_manual") or not user.get("stripe_account_id") or not STRIPE_CONFIGURED:
        return
    try:
        await run_in_threadpool(lambda: stripe.Account.modify(user["stripe_account_id"], settings={"payouts": {"schedule": {"interval": "manual"}}}))
        await db.users.update_one({"id": user["id"]}, {"$set": {"payout_schedule_manual": True}})
    except stripe.error.StripeError as e:
        logger.warning(f"manual payout schedule failed for {user['id']}: {e}")


async def flush_payouts(provider_id: str) -> int:
    """Send released money from the seller's payout account to their bank (as much as Stripe has available)."""
    if not STRIPE_CONFIGURED:
        return 0
    # one flush per seller at a time (a stale lock older than 5 minutes is taken over)
    u = await db.users.find_one_and_update(
        {"id": provider_id, "released_unpaid_cents": {"$gte": 100},
         "$or": [{"payout_lock_at": None}, {"payout_lock_at": {"$lt": now() - timedelta(minutes=5)}}]},
        {"$set": {"payout_lock_at": now()}})
    if not u:
        return 0
    try:
        return await _flush_locked(u)
    finally:
        await db.users.update_one({"id": provider_id}, {"$set": {"payout_lock_at": None}})


async def _flush_locked(u: dict) -> int:
    provider_id = u["id"]
    owed, acct = int(u.get("released_unpaid_cents", 0) or 0), u.get("stripe_account_id")
    if owed < 100 or not acct:
        return 0
    try:
        bal = await run_in_threadpool(lambda: stripe.Balance.retrieve(stripe_account=acct))
        avail = sum(a.amount for a in bal.available if a.currency == "cad")
        amt = min(owed, avail)
        if amt < 100:
            return 0  # still settling at Stripe; the release loop retries
        n = await db.payouts.count_documents({"user_id": provider_id})
        p = await run_in_threadpool(lambda: stripe.Payout.create(amount=amt, currency="cad", stripe_account=acct,
                                                                 idempotency_key=f"payout:{provider_id}:{n}:{amt}"))
    except stripe.error.StripeError as e:
        logger.warning(f"payout failed for {provider_id}: {e}")
        return 0
    await db.users.update_one({"id": provider_id}, {"$inc": {"released_unpaid_cents": -amt}})
    await db.payouts.insert_one({"id": make_id(), "user_id": provider_id, "stripe_payout_id": p.id, "amount_cents": amt,
                                 "method": "standard", "status": p.status, "created_at": now()})
    return amt


async def release_due() -> int:
    """Auto-release held money: 3 days after provider completion, or 7 days after the scheduled time."""
    t = now()
    rows = await db.bookings.find({
        "payout_status": "held", "payment_status": "paid", "dispute_open": {"$ne": True},
        "status": {"$nin": ["cancelled", "declined"]},
        "$or": [{"release_at": {"$lte": t}}, {"auto_release_at": {"$lte": t}}],
    }, {"_id": 0}).to_list(200)
    for b in rows:
        await release_funds(b, "system", "auto")
    return len(rows)


async def release_loop() -> None:
    while True:
        try:
            n = await release_due()
            if n:
                logger.info(f"auto-released {n} bookings")
            await _alert_stale_waiting()
            await _sweep_waiting()
            for pid in await db.users.distinct("id", {"released_unpaid_cents": {"$gte": 100}}):
                await flush_payouts(pid)
        except Exception as e:
            logger.warning(f"release loop error: {e}")
        await asyncio.sleep(600)


async def _sweep_waiting() -> None:
    """Every loop: sellers with money waiting — if Stripe now says they can receive transfers, pay them (no app visit needed)."""
    if not STRIPE_CONFIGURED:
        return
    for pid in await db.bookings.distinct("provider_id", {"payout_status": "awaiting_bank"}):
        await refresh_payout_ready(pid)


async def refresh_payout_ready(provider_id: str) -> bool:
    u = await db.users.find_one({"id": provider_id})
    if not u or not u.get("stripe_account_id") or not u.get("stripe_dashboard_none"):
        return False
    try:
        st = await run_in_threadpool(lambda: _account_state(u["stripe_account_id"]))
    except stripe.error.StripeError:
        return False
    await db.users.update_one({"id": provider_id}, {"$set": {"stripe_transfers_active": st["active"], "stripe_payouts_enabled": st["active"],
                                                           "stripe_charges_enabled": st["active"]}})
    from routes.listings import sync_listing_visibility
    await sync_listing_visibility(provider_id, st["active"])
    if st["active"]:
        await ensure_manual_payouts(u)
        await pay_waiting(provider_id)
    return st["active"]


async def _alert_stale_waiting() -> None:
    """Money waiting >60 days for bank details → alert admins once per booking to follow up or refund."""
    cutoff = now() - timedelta(days=60)
    async for b in db.bookings.find({"payout_status": "awaiting_bank", "released_at": {"$lte": cutoff}, "stale_alerted": {"$ne": True}}):
        await db.bookings.update_one({"id": b["id"]}, {"$set": {"stale_alerted": True}})
        async for a in db.users.find({"role": "admin"}, {"id": 1}):
            await _notify(a["id"], "Payout waiting 60+ days",
                          f"{b['provider_name']} hasn't added bank details for \"{b['listing_title']}\" (${int(b.get('payout_cents', 0)) / 100:,.2f}). Follow up or refund.", b["id"])


# ---------------------------------------------------------------- slots
def _slots_for_day(av: dict, day: datetime) -> list[str]:
    if day.weekday() not in (av.get("days") or []):
        return []
    try:
        sh, sm = map(int, av.get("start", "09:00").split(":"))
        eh, em = map(int, av.get("end", "17:00").split(":"))
    except ValueError:
        return []
    step = max(15, min(int(av.get("slot_minutes") or 60), 480))
    cur = day.replace(hour=sh, minute=sm)
    end = day.replace(hour=eh, minute=em)
    out = []
    while cur + timedelta(minutes=step) <= end:
        out.append(cur.strftime("%Y-%m-%dT%H:%M"))
        cur += timedelta(minutes=step)
    return out


@router.get("/listings/{listing_id}/slots")
async def listing_slots(listing_id: str, days: int = 14, viewer: Optional[dict] = Depends(get_optional_user)):
    from reviewer import DEMO_STATUS, is_reviewer
    listing = await db.listings.find_one({"id": listing_id, "status": {"$in": ["active", DEMO_STATUS] if is_reviewer(viewer) else ["active"]}})
    if not listing:
        raise HTTPException(404, "Listing not found")
    av = listing.get("weekly_availability")
    taken_rows = await db.bookings.find({"listing_id": listing_id, "status": {"$in": list(OPEN_STATES)}},
                                        {"_id": 0, "scheduled_at": 1, "start_date": 1, "end_date": 1}).to_list(1000)
    if listing.get("listing_type") == "rental":
        return {"mode": "rental", "booked_ranges": [{"start": r["start_date"], "end": r["end_date"]} for r in taken_rows if r.get("start_date")]}
    if not av or not av.get("days"):
        return {"mode": "open", "days": []}
    taken = {r["scheduled_at"] for r in taken_rows if r.get("scheduled_at")}
    today = _local_now().replace(hour=0, minute=0, second=0, microsecond=0)
    cutoff = _local_now().strftime("%Y-%m-%dT%H:%M")
    out = []
    for i in range(max(1, min(days, 30))):
        d = today + timedelta(days=i)
        slots = [{"at": s, "available": s not in taken and s > cutoff} for s in _slots_for_day(av, d)]
        if slots:
            out.append({"date": d.strftime("%Y-%m-%d"), "slots": slots})
    return {"mode": "slots", "slot_minutes": av.get("slot_minutes", 60), "days": out}


# ---------------------------------------------------------------- lifecycle
@router.post("/bookings")
async def create_booking(body: BookingIn, user: dict = Depends(get_current_user)):
    from reviewer import DEMO_STATUS
    listing = await db.listings.find_one({"id": body.listing_id, "status": {"$in": ["active", DEMO_STATUS] if user.get("is_reviewer") else ["active"]}})
    if not listing:
        raise HTTPException(404, "Listing not found")
    demo = listing["status"] == DEMO_STATUS  # App Store reviewer sample: never charged
    if listing["provider_id"] == user["id"]:
        raise HTTPException(400, "Cannot book your own listing")
    if await is_blocked_between(user["id"], listing["provider_id"]):
        raise HTTPException(403, "You can't book this listing")
    provider = await db.users.find_one({"id": listing["provider_id"]}) or {}
    amount = int(listing["price_cents"])
    pkg_extra: dict = {}
    pkgs = listing.get("packages") or []
    if pkgs and not body.offer_id:
        pkg = next((p for p in pkgs if p["tier"] == body.package_tier), None)
        if not pkg:
            raise HTTPException(400, "Pick a package")
        amount = int(pkg["price_cents"])
        pkg_extra = {"package": pkg}
    questions = [q for q in (listing.get("questions") or []) if q.strip()]
    if questions:
        answers = [(a or "").strip()[:500] for a in body.answers]
        if len(answers) < len(questions) or any(not a for a in answers[:len(questions)]):
            raise HTTPException(400, "Please answer the provider's questions")
        pkg_extra["answers"] = [{"question": q, "answer": a} for q, a in zip(questions, answers)]
    if body.offer_id:
        from routes.market import accepted_offer_price
        offered = await accepted_offer_price(body.offer_id, listing["id"], user["id"])
        if offered is None:
            raise HTTPException(409, "That offer isn't accepted or has already been used")
        amount = offered
    if is_limited(provider) and amount > NEW_MAX_BOOKING_CENTS:
        raise HTTPException(403, "This provider is new to uRezource and can take bookings up to $150 for now.")

    extra: dict = {}
    if listing.get("listing_type") == "rental":
        if not body.start_date or not body.end_date or body.end_date < body.start_date:
            raise HTTPException(400, "Pick a start and end date for this rental")
        clash = await db.bookings.find_one({"listing_id": listing["id"], "status": {"$in": list(OPEN_STATES)},
                                            "start_date": {"$lte": body.end_date}, "end_date": {"$gte": body.start_date}})
        if clash:
            raise HTTPException(409, "Those dates are already booked")
        extra = {"start_date": body.start_date, "end_date": body.end_date}
    elif (listing.get("weekly_availability") or {}).get("days"):
        slot = (body.scheduled_at or "")[:16]
        d = _parse_slot(slot)
        if not d or slot not in _slots_for_day(listing["weekly_availability"], d.replace(hour=0, minute=0)) or slot <= _local_now().strftime("%Y-%m-%dT%H:%M"):
            raise HTTPException(400, "Pick an open time slot")
        if await db.bookings.find_one({"listing_id": listing["id"], "scheduled_at": slot, "status": {"$in": list(OPEN_STATES)}}):
            raise HTTPException(409, "That slot was just booked — pick another")
        extra = {"scheduled_at": slot}
    else:
        extra = {"scheduled_at": body.scheduled_at}

    if STRIPE_CONFIGURED and amount > 0 and not demo and not _payout_ready(provider):
        raise HTTPException(409, "This seller is still finishing their payout setup. Please try again soon.")
    fee_fields = fees.v4_fees(amount, listing.get("listing_type"), fees.is_pro(provider))  # locked on the booking
    bid = make_id()
    doc = {
        "id": bid, "listing_id": body.listing_id, "listing_title": listing["title"],
        "listing_type": listing.get("listing_type"), "institution_id": listing.get("institution_id"),
        "customer_id": user["id"], "customer_name": user["display_name"],
        "provider_id": listing["provider_id"], "provider_name": listing["provider_name"],
        "amount_cents": amount, **fee_fields, "tip_cents": 0, "reviewer_demo": demo, "currency": listing["currency"],
        "status": "accepted" if demo else "pending", "payment_status": "unpaid", "payout_status": "none",
        "notes": body.notes or "", "created_at": now(), **extra, **pkg_extra,
        "timeline": [{"step": "requested", "at": now(), "by": user["id"]},
                     *([{"step": "accepted", "at": now(), "by": listing["provider_id"]}] if demo else [])],
    }
    if body.offer_id:
        doc["offer_id"] = body.offer_id
        await db.offers.update_one({"id": body.offer_id}, {"$set": {"status": "booked", "booking_id": bid, "updated_at": now()}})
    await db.bookings.insert_one(doc)
    await _notify(listing["provider_id"], "New booking request", f"{user['display_name']} wants to book \"{listing['title']}\"", bid)
    return strip_id(doc)


@router.get("/earnings")
async def provider_earnings(user: dict = Depends(get_current_user)):
    """Provider money overview: held, upcoming (release date set), paid out, tips + recent activity."""
    rows = await db.bookings.find({"provider_id": user["id"], "payment_status": {"$in": ["paid", "partially_refunded"]}},
                                  {"_id": 0, "timeline": 0, "answers": 0}).sort("paid_at", -1).to_list(1000)
    held = upcoming = paid_out = tips = waiting = 0
    upcoming_rows, recent = [], []
    for b in rows:
        share = int(b.get("payout_override_cents", _provider_share(b)))
        ps = b.get("payout_status")
        if ps == "paid_out":
            paid_out += int(b.get("payout_cents", share))
        elif ps == "awaiting_bank":
            waiting += int(b.get("payout_cents", share))
        elif ps in ("held", "disputed", "releasing"):
            if b.get("release_at") and ps != "disputed":
                upcoming += share
                upcoming_rows.append({**b, "share_cents": share})
            else:
                held += share
        if ps != "refunded":
            tips += int(b.get("tip_cents", 0))
        if len(recent) < 30:
            bd = fees.booking_breakdown(b) if fees.is_split(b) else None
            recent.append({**b, "share_cents": share, "breakdown": bd})
    upcoming_rows.sort(key=lambda x: as_utc(x["release_at"]))
    return {
        "currency": "cad", "held_cents": held, "upcoming_cents": upcoming, "paid_out_cents": paid_out, "tips_cents": tips,
        "waiting_bank_cents": waiting,
        "lifetime_cents": held + upcoming + paid_out + waiting, "upcoming": upcoming_rows[:10], "recent": recent,
        "stripe_connected": _payout_ready(user), "stripe_configured": STRIPE_CONFIGURED,
    }


@router.get("/bookings")
async def list_bookings(role: str = "customer", user: dict = Depends(get_current_user)):
    query = {"provider_id": user["id"]} if role == "provider" else {"customer_id": user["id"]}
    return await db.bookings.find(query, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.get("/booking-reminders")
async def booking_reminders(user: dict = Depends(get_current_user)):
    """Confirmed bookings happening today or tomorrow (campus time), for the reminder banner."""
    today = now().astimezone(LOCAL_TZ).date()
    d0, d1, d2 = (str(today + timedelta(days=n)) for n in range(3))
    rows = await db.bookings.find(
        {"$and": [{"$or": [{"customer_id": user["id"]}, {"provider_id": user["id"]}]},
                  {"$or": [{"scheduled_at": {"$gte": d0, "$lt": d2}}, {"start_date": {"$in": [d0, d1]}}]}],
         "status": {"$in": ["confirmed", "in_progress"]}},
        {"_id": 0, "id": 1, "listing_id": 1, "listing_title": 1, "scheduled_at": 1, "start_date": 1,
         "customer_id": 1, "customer_name": 1, "provider_name": 1}).to_list(20)
    places = {x["id"]: x.get("location") async for x in db.listings.find(
        {"id": {"$in": [r["listing_id"] for r in rows]}}, {"_id": 0, "id": 1, "location": 1})}
    out = [{"id": r["id"], "title": r["listing_title"], "scheduled_at": r.get("scheduled_at"), "start_date": r.get("start_date"),
            "is_today": (r.get("scheduled_at") or r.get("start_date") or "")[:10] == d0,
            "with_name": r["provider_name"] if r["customer_id"] == user["id"] else r["customer_name"],
            "location": places.get(r["listing_id"])} for r in rows]
    return sorted(out, key=lambda r: r["scheduled_at"] or r["start_date"] or "")[:3]


@router.get("/rebook-suggestions")
async def rebook_suggestions(user: dict = Depends(get_current_user)):
    """Sellers this student has completed a booking with, newest first, with the listing they booked (if still live)."""
    from trust import blocked_ids
    hidden = await blocked_ids(user["id"])
    rows = await db.bookings.find({"customer_id": user["id"], "status": "completed"},
                                  {"_id": 0, "provider_id": 1, "provider_name": 1, "listing_id": 1}).sort("created_at", -1).to_list(100)
    picks: dict[str, dict] = {}
    for r in rows:
        if r["provider_id"] not in hidden:
            picks.setdefault(r["provider_id"], r)
    live = {x["id"]: x async for x in db.listings.find(
        {"id": {"$in": [p["listing_id"] for p in picks.values()]}, "status": "active"},
        {"_id": 0, "id": 1, "title": 1, "price_cents": 1, "currency": 1, "photos": 1, "listing_type": 1})}
    return [{"provider_id": p["provider_id"], "provider_name": p["provider_name"], **live[p["listing_id"]]}
            for p in picks.values() if p["listing_id"] in live][:10]


@router.get("/bookings/{booking_id}")
async def get_booking(booking_id: str, user: dict = Depends(get_current_user)):
    b = strip_id(await _booking_for(booking_id, user))
    dl = as_utc(b["release_at"]) if b.get("release_at") else None
    b["can_dispute"] = (user["id"] == b["customer_id"] and b.get("payment_status") == "paid"
                        and b.get("payout_status") == "held" and not b.get("dispute_open")
                        and b["status"] in ("confirmed", "in_progress", "completed") and (dl is None or dl > now()))
    b["hold_days"] = HOLD_DAYS
    if fees.is_split(b) and (user["id"] == b["provider_id"] or b.get("fee_model") == "v4"):
        b["breakdown"] = fees.booking_breakdown(b)
    listing = await db.listings.find_one({"id": b["listing_id"]}, {"_id": 0, "location": 1, "weekly_availability": 1}) or {}
    b["listing_location"] = listing.get("location")  # for "Add to calendar"
    b["slot_minutes"] = (listing.get("weekly_availability") or {}).get("slot_minutes") or 60
    if b.get("dispute_id"):
        d = await db.disputes.find_one({"id": b["dispute_id"]}, {"_id": 0, "photos": 1})
        b["dispute_photo_urls"] = [private_file_url(p) for p in (d or {}).get("photos", [])]
    return b


@router.post("/bookings/{booking_id}/accept")
async def accept_booking(booking_id: str, user: dict = Depends(get_current_user)):
    b = await _booking_for(booking_id, user)
    if user["id"] != b["provider_id"]:
        raise HTTPException(403, "Only the provider can accept")
    if b["status"] != "pending" and not (b["status"] == "confirmed" and not b.get("accepted_at")):
        raise HTTPException(409, "This booking can't be accepted now")
    new_status = "accepted" if b["status"] == "pending" else b["status"]
    out = await _update(booking_id, {"status": new_status, "accepted_at": now()}, "accepted", user["id"])
    await _notify(b["customer_id"], "Booking accepted ✅", f"{user['display_name']} accepted \"{b['listing_title']}\".", booking_id)
    return out


@router.post("/bookings/{booking_id}/decline")
async def decline_booking(booking_id: str, user: dict = Depends(get_current_user)):
    b = await _booking_for(booking_id, user)
    if user["id"] != b["provider_id"]:
        raise HTTPException(403, "Only the provider can decline")
    if b["status"] not in ("pending", "accepted", "confirmed") or b.get("payout_status") == "paid_out":
        raise HTTPException(409, "This booking can't be declined now")
    if b.get("payment_status") == "paid":
        await refund_funds(b, None, user["id"])
        await db.bookings.update_one({"id": booking_id}, {"$set": {"payout_status": "refunded"}})
    out = await _update(booking_id, {"status": "declined", "declined_at": now()}, "declined", user["id"])
    if b.get("payment_status") == "unpaid":
        await _void_checkout(b)
    await _notify(b["customer_id"], "Booking declined",
                  f"\"{b['listing_title']}\" was declined." + (" You've been fully refunded." if b.get("payment_status") == "paid" else ""), booking_id)
    return out


@router.post("/bookings/{booking_id}/progress")
async def booking_progress(booking_id: str, body: ProgressIn, user: dict = Depends(get_current_user)):
    b = await _booking_for(booking_id, user)
    if user["id"] != b["provider_id"]:
        raise HTTPException(403, "Only the provider can update progress")
    if b["status"] not in ("confirmed", "in_progress"):
        raise HTTPException(409, "Progress can be updated once the booking is paid")
    if any(s["step"] == body.step for s in b.get("timeline", [])):
        return strip_id(b)
    out = await _update(booking_id, {"status": "in_progress", "progress": body.step}, body.step, user["id"])
    label = {"on_my_way": "is on the way", "started": "started your booking", "picked_up": "marked the rental as picked up"}[body.step]
    await _notify(b["customer_id"], "Booking update", f"{user['display_name']} {label} — \"{b['listing_title']}\".", booking_id)
    return out


@router.post("/bookings/{booking_id}/complete")
async def complete_booking(booking_id: str, user: dict = Depends(get_current_user)):
    b = await _booking_for(booking_id, user)
    is_provider = user["id"] == b["provider_id"]
    if b.get("dispute_open"):
        raise HTTPException(409, "A dispute is open on this booking")
    if is_provider:
        if b["status"] not in ("confirmed", "in_progress"):
            raise HTTPException(409, "Only paid bookings can be completed")
        release_at = now() + timedelta(days=HOLD_DAYS)
        out = await _update(booking_id, {"status": "completed", "completed_at": now(), "release_at": release_at}, "completed", user["id"])
        await _notify(b["customer_id"], "Booking marked complete",
                      f"\"{b['listing_title']}\" is complete. Confirm, or report a problem within {HOLD_DAYS} days — then payment is released.", booking_id)
        return out
    # customer confirms → release now
    if b["status"] not in ("confirmed", "in_progress", "completed") or b.get("payment_status") != "paid":
        raise HTTPException(409, "This booking can't be confirmed now")
    fields = {"status": "completed", "customer_confirmed_at": now()}
    if not b.get("completed_at"):
        fields["completed_at"] = now()
    out = await _update(booking_id, fields, "confirmed_by_customer", user["id"])
    out = await release_funds(out, user["id"])
    await _notify(b["provider_id"], "Booking confirmed by customer",
                  f"{user['display_name']} confirmed \"{b['listing_title']}\" — payment released.", booking_id)
    return out


@router.post("/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: str, user: dict = Depends(get_current_user)):
    """Cancel before money is released → full refund (incl. fee and tip)."""
    b = await _booking_for(booking_id, user)
    if b["status"] not in OPEN_STATES or b.get("payout_status") in ("paid_out", "releasing"):
        raise HTTPException(409, f"Cannot cancel a {b['status']} booking")
    if b.get("dispute_open"):
        raise HTTPException(409, "A dispute is open — an admin will resolve it")
    refunded = False
    if b["payment_status"] == "paid":
        await refund_funds(b, None, user["id"])
        await db.bookings.update_one({"id": booking_id}, {"$set": {"payout_status": "refunded"}})
        refunded = True
    out = await _update(booking_id, {"status": "cancelled", "cancelled_at": now(), "cancelled_by": user["id"]}, "cancelled", user["id"])
    if b["payment_status"] == "unpaid":
        await _void_checkout(b)
    other = b["customer_id"] if user["id"] == b["provider_id"] else b["provider_id"]
    await _notify(other, "Booking cancelled",
                  f"{user['display_name']} cancelled \"{b['listing_title']}\"." + (" Payment has been fully refunded." if refunded else ""), booking_id)
    return out


@router.post("/bookings/{booking_id}/dispute")
async def open_dispute(booking_id: str, body: DisputeIn, user: dict = Depends(get_current_user)):
    b = await get_booking(booking_id, user)
    if not b["can_dispute"]:
        raise HTTPException(409, "This booking can't be disputed now")
    from trust import guard_text
    await guard_text(user["id"], "dispute", body.note)
    if body.reason not in DISPUTE_REASONS:
        raise HTTPException(400, "Pick a reason")
    photo_ids = await make_files_private(body.photos[:5], [b["customer_id"], b["provider_id"]], owner_id=user["id"], purpose="dispute")
    d = {"id": make_id(), "booking_id": booking_id, "listing_title": b["listing_title"],
         "customer_id": b["customer_id"], "customer_name": b["customer_name"],
         "provider_id": b["provider_id"], "provider_name": b["provider_name"],
         "amount_cents": _total(b), "reason": body.reason, "note": body.note or "", "photos": photo_ids,
         "status": "open", "created_at": now()}
    await db.disputes.insert_one(d)
    out = await _update(booking_id, {"dispute_open": True, "dispute_id": d["id"], "payout_status": "disputed"},
                        "disputed", user["id"], reason=body.reason)
    await _notify(b["provider_id"], "A problem was reported",
                  f"{user['display_name']} reported a problem with \"{b['listing_title']}\". Payment is on hold while we review.", booking_id)
    return out


# ---------------------------------------------------------------- payment (demo + Stripe)
@router.post("/bookings/{booking_id}/pay")
async def mock_pay_booking(booking_id: str, body: PayIn = PayIn(), user: dict = Depends(get_current_user)):
    """Demo payment path — only available while real Stripe keys are NOT configured."""
    if STRIPE_CONFIGURED:
        raise HTTPException(410, "Demo payments are disabled. Use checkout.")
    b = await db.bookings.find_one({"id": booking_id, "customer_id": user["id"]})
    if not b:
        raise HTTPException(404)
    if b["status"] not in ("pending", "accepted") or b["payment_status"] != "unpaid":
        raise HTTPException(409, "This booking can't be paid now")
    tip = _clean_tip(body.tip_cents)
    from routes.promos import apply_discount
    await apply_discount(b, user, body.promo_code)
    return await _mark_paid(booking_id, user["id"], {"tip_cents": tip})


@router.post("/bookings/{booking_id}/tip")
async def add_tip(booking_id: str, body: TipIn, user: dict = Depends(get_current_user)):
    b = await _booking_for(booking_id, user)
    if user["id"] != b["customer_id"]:
        raise HTTPException(403)
    if b.get("payment_status") != "paid" or b["status"] in ("cancelled", "declined"):
        raise HTTPException(409, "Tips can be added to paid bookings")
    tip = _clean_tip(body.tip_cents)
    if tip == 0:
        raise HTTPException(400, "Choose a tip amount")
    if b.get("reviewer_demo"):
        raise HTTPException(409, "Tips are switched off for sample bookings")
    if STRIPE_CONFIGURED:
        if tip < MIN_CHARGE_CENTS:
            raise HTTPException(400, "Tips by card start at $0.50")
        dest = {}
        if b.get("destination_charge"):
            provider = await db.users.find_one({"id": b["provider_id"]}) or {}
            dest = {"transfer_data": {"destination": provider.get("stripe_account_id")}}
        try:
            if body.mode == "sheet":  # in-app payment sheet (card, Apple Pay, Google Pay)
                from routes.billing import sheet_customer
                cust, extra = await sheet_customer(user)
                pi = await run_in_threadpool(lambda: stripe.PaymentIntent.create(
                    amount=tip, currency=b.get("currency", "cad"), automatic_payment_methods={"enabled": True},
                    description=f"Tip — {b['listing_title']}"[:250], transfer_group=f"BOOKING_{booking_id}",
                    metadata={"booking_id": booking_id, "kind": "tip_sheet", "tip_cents": str(tip)}, **dest, **cust))
                await db.bookings.update_one({"id": booking_id}, {"$push": {"stripe_tip_pi_ids": pi.id}})
                return {"client_secret": pi.client_secret, "payment_intent_id": pi.id, **extra}
        except stripe.error.StripeError as e:
            logger.warning(f"tip payment failed for {booking_id}: {e}")
            raise HTTPException(409, "Couldn't start the tip payment. Please try again.")
        session = await run_in_threadpool(lambda: stripe.checkout.Session.create(
            mode="payment",
            line_items=[{"price_data": {"currency": b.get("currency", "cad"), "product_data": {"name": f"Tip — {b['listing_title']}"},
                                        "unit_amount": tip}, "quantity": 1}],
            success_url=f"{PUBLIC_APP_URL}/(app)/booking/{booking_id}?tipped=1",
            cancel_url=f"{PUBLIC_APP_URL}/(app)/booking/{booking_id}",
            metadata={"booking_id": booking_id, "kind": "tip", "tip_cents": str(tip)},
            payment_intent_data={"transfer_group": f"BOOKING_{booking_id}", "metadata": {"booking_id": booking_id, "kind": "tip"}, **dest},
        ))
        await db.bookings.update_one({"id": booking_id}, {"$push": {"stripe_tip_session_ids": session.id}})
        return {"url": session.url, "session_id": session.id}
    return await _apply_tip(b, tip, None, user["id"])


async def _apply_tip(b: dict, tip: int, charge_id: Optional[str], by: str) -> dict:
    """Tip after payment: if money is still held it's released with the booking; if already paid out, send now."""
    paid_out = b.get("payout_status") == "paid_out"
    if paid_out and STRIPE_CONFIGURED and charge_id and not b.get("destination_charge"):
        provider = await db.users.find_one({"id": b["provider_id"]})
        await run_in_threadpool(lambda: stripe.Transfer.create(
            amount=tip, currency=b.get("currency", "cad"), destination=provider["stripe_account_id"],
            transfer_group=f"BOOKING_{b['id']}", source_transaction=charge_id,
            idempotency_key=f"tip-transfer:{b['id']}:{charge_id}",
        ))
    inc = {"tip_cents": tip, "late_tip_cents": tip}  # late tips are separate payments (see refund_funds)
    if b.get("payout_status") in ("paid_out", "awaiting_bank"):
        inc["payout_cents"] = tip
    await db.bookings.update_one({"id": b["id"]}, {"$inc": inc})
    if paid_out and STRIPE_CONFIGURED and charge_id and b.get("destination_charge"):
        # The tip already sits in the seller's payout account (manual payouts): send it on to their bank.
        await db.users.update_one({"id": b["provider_id"]}, {"$inc": {"released_unpaid_cents": tip}})
        await flush_payouts(b["provider_id"])
    out = await _update(b["id"], {}, "tip", by, amount_cents=tip)
    await _notify(b["provider_id"], "You got a tip! 💚", f"{b['customer_name']} tipped ${tip / 100:,.2f} on \"{b['listing_title']}\".", b["id"])
    return out


# ---------------------------------------------------------------- Stripe Connect
def _require_stripe():
    if not STRIPE_CONFIGURED:
        raise HTTPException(503, "Stripe not configured. Provide a real Stripe test key in backend/.env (STRIPE_API_KEY).")


def _client() -> stripe.StripeClient:
    return stripe.StripeClient(stripe.api_key)


LINK_TTL_MINUTES = 30


async def _link_token(uid: str, kind: str) -> str:
    """Secret, single-use, short-lived token for Stripe's refresh/return URLs (never the public user id)."""
    import hashlib
    import secrets
    raw = secrets.token_urlsafe(32)
    await db.connect_link_tokens.insert_one({"token_hash": hashlib.sha256(raw.encode()).hexdigest(), "user_id": uid, "kind": kind,
                                             "expires_at": now() + timedelta(minutes=LINK_TTL_MINUTES), "used": False, "created_at": now()})
    return raw


async def _consume_link_token(raw: str, kind: str) -> Optional[str]:
    import hashlib
    if not raw:
        return None
    t = await db.connect_link_tokens.find_one_and_update(
        {"token_hash": hashlib.sha256(raw.encode()).hexdigest(), "kind": kind, "used": False, "expires_at": {"$gt": now()}},
        {"$set": {"used": True, "used_at": now()}})
    return t["user_id"] if t else None


def _expired_page() -> HTMLResponse:
    return HTMLResponse(status_code=410, content=(
        "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>Link expired</title></head>"
        "<body style='font-family:-apple-system,Segoe UI,Roboto,sans-serif;background:#000;color:#fff;display:flex;align-items:center;"
        "justify-content:center;min-height:100vh;margin:0;padding:24px;text-align:center'><div style='max-width:420px'>"
        "<h1 style='font-size:22px'>This payout setup link has expired</h1>"
        "<p style='color:#aaa;line-height:1.5'>For your security, payout links work once and only for a short time. "
        "Open the uRezource app and go to <b>Profile → Set up payouts</b> to continue.</p>"
        f"<a href='{PUBLIC_APP_URL}/(app)/(tabs)/profile' style='display:inline-block;margin-top:16px;padding:14px 22px;border-radius:12px;"
        "background:#6B8E23;color:#fff;text-decoration:none;font-weight:700'>Open my profile</a></div></body></html>"))


async def _onboarding_link(account_id: str, uid: str) -> str:
    """Accounts v2 onboarding link (recipient configuration = can receive transfers from uRezource)."""
    refresh_t, return_t = await _link_token(uid, "refresh"), await _link_token(uid, "return")
    link = await run_in_threadpool(lambda: _client().v2.core.account_links.create({
        "account": account_id,
        "use_case": {"type": "account_onboarding", "account_onboarding": {
            "configurations": ["recipient"],
            "refresh_url": f"{PUBLIC_APP_URL}/api/stripe/connect/refresh?t={refresh_t}",
            "return_url": f"{PUBLIC_APP_URL}/api/stripe/connect/return?t={return_t}",
        }},
    }))
    return link.url


def _account_state(account_id: str) -> dict:
    acc = _client().v2.core.accounts.retrieve(account_id, {"include": ["configuration.recipient", "requirements"]})
    status = None
    try:
        status = acc.configuration.recipient.capabilities.stripe_balance.stripe_transfers.status
    except AttributeError:
        pass
    entries = []
    try:
        entries = list(acc.requirements.entries or [])
    except (AttributeError, TypeError):
        pass
    return {"transfers_status": status, "active": status == "active", "requirements_due": len(entries)}


@router.post("/stripe/connect/onboarding")
async def connect_onboarding(user: dict = Depends(get_current_user)):
    _require_stripe()
    try:
        account_id = user.get("stripe_account_id")
        if not account_id or not user.get("stripe_dashboard_none"):
            # uRezource-managed payout account: no Stripe login/dashboard for the seller (legacy express accounts are replaced)
            account = await run_in_threadpool(lambda: _client().v2.core.accounts.create({
                "contact_email": user["email"], "display_name": user["display_name"][:100],
                "identity": {"country": "CA"}, "dashboard": "none",
                "defaults": {"currency": "cad", "responsibilities": {"fees_collector": "application", "losses_collector": "application"}},
                "configuration": {"recipient": {"capabilities": {"stripe_balance": {"stripe_transfers": {"requested": True}}}}},
                "metadata": {"user_id": user["id"]},
            }))
            account_id = account.id
            await db.users.update_one({"id": user["id"]}, {"$set": {
                "stripe_account_id": account_id, "stripe_accounts_v2": True, "stripe_dashboard_none": True,
                "stripe_transfers_active": False, "stripe_form_submitted": False,
                **({"stripe_legacy_account_id": user["stripe_account_id"]} if user.get("stripe_account_id") else {})}})
        url = await _onboarding_link(account_id, user["id"])
        return {"url": url, "stripe_account_id": account_id}
    except stripe.error.AuthenticationError:
        raise HTTPException(503, "Stripe API key is invalid.")
    except stripe.error.StripeError as e:
        logger.warning(f"connect onboarding failed: {e}")
        raise HTTPException(502, "Couldn't start payout setup with Stripe. Please try again shortly.")


@router.get("/stripe/connect/refresh")
async def connect_refresh(t: str = ""):
    uid = await _consume_link_token(t, "refresh")
    u = await db.users.find_one({"id": uid}) if uid else None
    if not u or not u.get("stripe_account_id"):
        return _expired_page()
    try:
        url = await _onboarding_link(u["stripe_account_id"], uid)
    except stripe.error.StripeError:
        return _expired_page()
    return RedirectResponse(url)


@router.get("/stripe/connect/return")
async def connect_return(t: str = ""):
    uid = await _consume_link_token(t, "return")
    if not uid:
        return _expired_page()
    await db.users.update_one({"id": uid}, {"$set": {"stripe_form_submitted": True}})
    return RedirectResponse(f"{PUBLIC_APP_URL}/(app)/(tabs)/profile?stripe=connected")


@router.get("/stripe/connect/status")
async def connect_status(user: dict = Depends(get_current_user)):
    """Seller payout state: not_set_up | checking | needs_more | ready (+ money waiting for bank details)."""
    waiting = 0
    async for b in db.bookings.find({"provider_id": user["id"], "payout_status": "awaiting_bank"}, {"payout_cents": 1}):
        waiting += int(b.get("payout_cents", 0))
    account_id = user.get("stripe_account_id")
    base = {"configured": STRIPE_CONFIGURED, "waiting_cents": waiting}
    if not account_id or not STRIPE_CONFIGURED or not user.get("stripe_dashboard_none"):
        return {**base, "state": "not_set_up", "connected": False, "onboarded": False, "payouts_enabled": False,
                "legacy": bool(account_id and not user.get("stripe_dashboard_none"))}
    try:
        st = await run_in_threadpool(lambda: _account_state(account_id))
    except stripe.error.StripeError:
        return {**base, "state": "not_set_up", "connected": False, "onboarded": False}
    await db.users.update_one({"id": user["id"]}, {"$set": {"stripe_transfers_active": st["active"], "stripe_charges_enabled": st["active"],
                                                           "stripe_payouts_enabled": st["active"]}})
    from routes.listings import sync_listing_visibility
    await sync_listing_visibility(user["id"], st["active"])
    if st["active"]:
        await ensure_manual_payouts(user)
        state = "ready"
        if waiting:
            await pay_waiting(user["id"])
            base["waiting_cents"] = 0
    elif st["requirements_due"] == 0:
        state = "checking"
    else:
        state = "needs_more"  # they started setup (account exists) but Stripe still needs details
    return {**base, "state": state, "connected": True, "details_submitted": st["requirements_due"] == 0,
            "onboarded": st["active"], "payouts_enabled": st["active"], "transfers_status": st["transfers_status"]}


async def _prepare_payment(booking_id: str, body: PayIn, user: dict) -> tuple[dict, dict, dict, dict]:
    """Shared by the in-app payment sheet and the hosted page: validates, frees old attempts, applies the discount."""
    _require_stripe()
    booking = await db.bookings.find_one({"id": booking_id, "customer_id": user["id"]})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking["payment_status"] == "unpaid" and (booking.get("stripe_checkout_session_id") or booking.get("stripe_pending_pi")):
        try:  # an earlier attempt may have gone through without us hearing back yet — never charge twice
            await _sync_attempts(booking)
        except stripe.error.StripeError:
            pass
        booking = await db.bookings.find_one({"id": booking_id})
    if booking["payment_status"] != "unpaid":
        raise HTTPException(409, "Already paid")
    if booking["status"] not in ("pending", "accepted"):
        raise HTTPException(409, "This booking can't be paid now")
    if _total({**booking, "discount_cents": 0, "tip_cents": body.tip_cents}) < MIN_CHARGE_CENTS:
        raise HTTPException(400, "Card payments start at $0.50")
    provider = await db.users.find_one({"id": booking["provider_id"]}) or {}
    if booking.get("fee_model") == "v4":
        if not _payout_ready(provider):
            raise HTTPException(409, "This seller is still finishing their payout setup. Please try again soon.")
        if not provider.get("payout_schedule_manual"):  # Payment Protection: money must not leave before the booking is done
            await ensure_manual_payouts(provider)
            if not (await db.users.find_one({"id": provider["id"]}) or {}).get("payout_schedule_manual"):
                raise HTTPException(409, "This seller's payout setup isn't finished yet. Please try again soon.")
    tip = _clean_tip(body.tip_cents)
    old_sid, old_pi = booking.get("stripe_checkout_session_id"), booking.get("stripe_pending_pi")
    if old_sid:  # only one payable attempt per booking, so the stored discount always matches what's charged
        try:
            await run_in_threadpool(lambda: stripe.checkout.Session.expire(old_sid))
        except stripe.error.StripeError:
            pass  # already expired/completed
    if old_pi:
        try:
            await run_in_threadpool(lambda: stripe.PaymentIntent.cancel(old_pi))
        except stripe.error.StripeError:
            try:
                state = (await run_in_threadpool(lambda: stripe.PaymentIntent.retrieve(old_pi))).status
            except stripe.error.StripeError:
                state = ""
            if state in ("processing", "succeeded"):
                raise HTTPException(409, "Your last payment is still being confirmed. Please wait a moment, then refresh.")
    from routes.promos import apply_discount
    disc = await apply_discount(booking, user, body.promo_code)
    q = fees.v4_booking_breakdown({**booking, "discount_cents": disc["discount_cents"], "tip_cents": tip, "refunded_cents": 0}) \
        if booking.get("fee_model") == "v4" else None
    return booking, disc, q or {}, provider


async def _payment_failed(booking_id: str, e: Exception) -> None:
    from routes.promos import release_hold
    await release_hold(booking_id)  # don't lock a limited code's use if payment never opened
    await db.bookings.update_one({"id": booking_id}, {"$set": {"discount_cents": 0, "discount_source": None, "discount_label": "",
                                                               "promo_code": None, "promo_code_id": None}})
    raise HTTPException(409, f"Couldn't start payment: {getattr(e, 'user_message', None) or 'please try again'}")


def _destination(booking: dict, provider: dict, q: dict) -> dict:
    """Destination charge: the seller's share goes to their payout account, uRezource keeps the application fee."""
    if booking.get("fee_model") != "v4":
        return {}
    return {"transfer_data": {"destination": provider["stripe_account_id"]}, "application_fee_amount": q["application_fee_cents"]}


async def _no_charge(booking_id: str, body: PayIn, user: dict) -> Optional[dict]:
    """Nothing to charge — App Store reviewer samples, and free listings without a tip — so confirm without a card."""
    b = await db.bookings.find_one({"id": booking_id, "customer_id": user["id"]})
    if not b:
        return None
    demo = bool(b.get("reviewer_demo"))
    if not demo and (int(b["amount_cents"]) > 0 or body.tip_cents > 0):
        return None
    if b["payment_status"] == "unpaid" and b["status"] not in ("pending", "accepted"):
        raise HTTPException(409, "This booking can't be confirmed now")
    if await db.bookings.find_one_and_update({"id": booking_id, "payment_status": "unpaid"}, {"$set": {"payment_status": "processing"}}):
        await _mark_paid(booking_id, user["id"], {"tip_cents": 0, "payout_status": "none", "auto_release_at": None,
                                                  "discount_cents": 0, "discount_source": None})
    return {"demo": demo, "free": not demo,
            "message": "Sample booking: marked paid, no card charged." if demo else "Free booking confirmed, no card needed."}


@router.post("/bookings/{booking_id}/payment-sheet")
async def create_payment_sheet(booking_id: str, body: PayIn = PayIn(), user: dict = Depends(get_current_user)):
    """In-app payment (Stripe payment sheet): a PaymentIntent the app confirms natively."""
    if done := await _no_charge(booking_id, body, user):
        return done
    booking, disc, q, provider = await _prepare_payment(booking_id, body, user)
    tip = _clean_tip(body.tip_cents)
    total = q["total_cents"] if q else _total({**booking, "discount_cents": disc["discount_cents"], "tip_cents": tip})
    meta = {"booking_id": booking_id, "kind": "booking", "tip_cents": str(tip), "discount_cents": str(disc["discount_cents"])}
    from routes.billing import sheet_customer
    cust, extra = await sheet_customer(user)
    try:
        pi = await run_in_threadpool(lambda: stripe.PaymentIntent.create(
            amount=total, currency=booking.get("currency", "cad"), automatic_payment_methods={"enabled": True},
            description=f"uRezource — {booking['listing_title']}"[:250], metadata=meta,
            transfer_group=f"BOOKING_{booking_id}", **_destination(booking, provider, q), **cust,
        ))
    except stripe.error.StripeError as e:
        await _payment_failed(booking_id, e)
    await db.bookings.update_one({"id": booking_id}, {"$set": {"stripe_pending_pi": pi.id, "stripe_checkout_session_id": None}})
    return {"client_secret": pi.client_secret, "payment_intent_id": pi.id, "total_cents": total, "quote": q, **extra}


@router.post("/bookings/{booking_id}/checkout")
async def create_stripe_checkout(booking_id: str, body: PayIn = PayIn(), user: dict = Depends(get_current_user)):
    """Hosted Stripe page (used on web). Same destination-charge split as the in-app sheet."""
    if done := await _no_charge(booking_id, body, user):
        return done
    booking, disc, q, provider = await _prepare_payment(booking_id, body, user)
    tip = _clean_tip(body.tip_cents)
    amount, cur = int(booking["amount_cents"]), booking.get("currency", "cad")
    name = booking["listing_title"] + (f" ({disc['label']} −${disc['discount_cents'] / 100:,.2f})" if disc["discount_cents"] else "")
    if booking.get("fee_model") == "v4":
        items = [{"price_data": {"currency": cur, "product_data": {"name": name[:250]}, "unit_amount": amount - disc["discount_cents"]}, "quantity": 1}]
        if q["buyer_fee_cents"]:
            items.append({"price_data": {"currency": cur, "product_data": {"name": "Service fee"}, "unit_amount": q["buyer_fee_cents"]}, "quantity": 1})
        if q["protection_cents"]:
            items.append({"price_data": {"currency": cur, "product_data": {"name": "Trust & Protection fee"}, "unit_amount": q["protection_cents"]}, "quantity": 1})
    else:
        fee = 0 if booking.get("fee_model") == "v2" else int(booking["platform_fee_cents"])
        items = [{"price_data": {"currency": cur, "product_data": {"name": name[:250]}, "unit_amount": amount + fee - disc["discount_cents"]}, "quantity": 1}]
    if tip:
        items.append({"price_data": {"currency": cur, "product_data": {"name": "Tip (100% to provider)"}, "unit_amount": tip}, "quantity": 1})
    from routes.billing import checkout_customer
    cust = await checkout_customer(user)
    try:
        session = await run_in_threadpool(lambda: stripe.checkout.Session.create(
            mode="payment", line_items=items, **cust,
            success_url=f"{PUBLIC_APP_URL}/(app)/booking/{booking_id}?paid=1",
            cancel_url=f"{PUBLIC_APP_URL}/(app)/booking/{booking_id}?cancelled=1",
            metadata={"booking_id": booking_id, "kind": "booking", "tip_cents": str(tip), "discount_cents": str(disc["discount_cents"])},
            payment_intent_data={"transfer_group": f"BOOKING_{booking_id}", "metadata": {"booking_id": booking_id, "kind": "booking_session"},
                                 **_destination(booking, provider, q)},
        ))
    except stripe.error.StripeError as e:
        await _payment_failed(booking_id, e)
    await db.bookings.update_one({"id": booking_id}, {"$set": {"stripe_checkout_session_id": session.id, "stripe_pending_pi": None}})
    return {"url": session.url, "session_id": session.id}


async def _paid_by_intent(pi, by: Optional[str]) -> None:
    """A booking PaymentIntent succeeded (payment sheet) — mark paid once."""
    meta = pi.get("metadata") or {}
    bid = meta.get("booking_id")
    if not bid or meta.get("kind") != "booking" or pi.get("status") != "succeeded":
        return
    b = await db.bookings.find_one({"id": bid}) or {}
    if b.get("stripe_pending_pi") != pi.get("id"):
        return  # an older, replaced attempt
    if await db.bookings.find_one_and_update({"id": bid, "payment_status": "unpaid"}, {"$set": {"payment_status": "processing"}}):
        await _mark_paid(bid, by or b.get("customer_id"), {"tip_cents": int(meta.get("tip_cents") or 0), **_paid_discount(meta),
                                                         "stripe_payment_intent_id": pi.get("id"), "stripe_charge_id": pi.get("latest_charge"),
                                                         "destination_charge": bool(pi.get("transfer_data"))})


async def _tip_by_intent(pi) -> None:
    """A tip PaymentIntent succeeded (in-app sheet) — apply it once."""
    meta = pi.get("metadata") or {}
    bid = meta.get("booking_id")
    if not bid or meta.get("kind") != "tip_sheet" or pi.get("status") != "succeeded":
        return
    res = await db.bookings.update_one({"id": bid, "applied_tip_sessions": {"$ne": pi.get("id")}}, {"$push": {"applied_tip_sessions": pi.get("id")}})
    if res.modified_count:
        b = await db.bookings.find_one({"id": bid})
        await _apply_tip(b, int(meta.get("tip_cents") or 0), pi.get("latest_charge"), b["customer_id"])


@router.post("/bookings/{booking_id}/sync-payment")
async def sync_payment(booking_id: str, user: dict = Depends(get_current_user)):
    """Confirm payment results server-side (works even before a webhook is configured). Idempotent."""
    b = await _booking_for(booking_id, user)
    if STRIPE_CONFIGURED:
        try:
            await _sync_attempts(b)
        except stripe.error.StripeError as e:
            logger.warning(f"sync-payment failed for {booking_id}: {e}")
            raise HTTPException(502, "Couldn't check the payment right now. Please try again in a moment.")
    return await get_booking(booking_id, user)


async def _sync_attempts(b: dict) -> None:
    """Ask Stripe about this booking's open payment attempts (in-app sheet, hosted page, tips) and record what's paid."""
    booking_id = b["id"]
    if b.get("stripe_pending_pi") and b.get("payment_status") == "unpaid":
        pi = await run_in_threadpool(lambda: stripe.PaymentIntent.retrieve(b["stripe_pending_pi"]))
        await _paid_by_intent(pi, b["customer_id"])
    applied = set(b.get("applied_tip_sessions", []))
    for pid in [p for p in b.get("stripe_tip_pi_ids", []) if p not in applied][-3:]:
        await _tip_by_intent(await run_in_threadpool(stripe.PaymentIntent.retrieve, pid))
    for sid in [b.get("stripe_checkout_session_id"), *[s for s in b.get("stripe_tip_session_ids", []) if s not in applied][-3:]]:
        if not sid:
            continue
        s = await run_in_threadpool(lambda: stripe.checkout.Session.retrieve(sid, expand=["payment_intent"]))
        if s.payment_status != "paid":
            continue
        meta = s.metadata or {}
        pi = s.payment_intent
        charge_id = getattr(pi, "latest_charge", None) if pi else None
        pi_id = getattr(pi, "id", None) if pi else None
        if meta.get("kind") == "tip":
            res = await db.bookings.update_one({"id": booking_id, "applied_tip_sessions": {"$ne": sid}}, {"$push": {"applied_tip_sessions": sid}})
            if res.modified_count:
                await _apply_tip(await db.bookings.find_one({"id": booking_id}), int(meta.get("tip_cents") or 0), charge_id, b["customer_id"])
        else:
            claimed = await db.bookings.find_one_and_update({"id": booking_id, "payment_status": "unpaid"}, {"$set": {"payment_status": "processing"}})
            if claimed:
                await _mark_paid(booking_id, b["customer_id"], {"tip_cents": int(meta.get("tip_cents") or 0), **_paid_discount(meta),
                                                               "stripe_payment_intent_id": pi_id, "stripe_charge_id": charge_id,
                                                               "destination_charge": bool(getattr(pi, "transfer_data", None))})


@router.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    payload = await request.body()
    sig = request.headers.get("stripe-signature")
    if not STRIPE_WEBHOOK_SECRET or STRIPE_WEBHOOK_SECRET == "whsec_placeholder":
        logger.warning("stripe webhook received but STRIPE_WEBHOOK_SECRET is not configured — rejected")
        raise HTTPException(503, "Webhook signing secret not configured")
    try:
        event = stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
    except Exception:
        raise HTTPException(400, "Invalid webhook signature")

    eid = event.get("id")
    if eid:
        try:
            await db.stripe_events.insert_one({"id": eid, "type": event.get("type"), "at": now(), "status": "processing"})
        except DuplicateKeyError:
            # Seen before: only take it again if the earlier attempt failed part-way.
            if not await db.stripe_events.find_one_and_update({"id": eid, "status": "failed"}, {"$set": {"status": "processing", "at": now()}}):
                return {"received": True, "duplicate": True}
    try:
        await _process_event(event)
    except Exception:
        if eid:
            await db.stripe_events.update_one({"id": eid}, {"$set": {"status": "failed"}})  # Stripe sends it again
        raise
    if eid:
        await db.stripe_events.update_one({"id": eid}, {"$set": {"status": "done"}})
    return {"received": True}


async def _process_event(event) -> None:
    et = event.get("type")
    obj = event.get("data", {}).get("object", {})
    if et in ("checkout.session.completed", "checkout.session.async_payment_succeeded") and obj.get("payment_status") == "paid":
        meta = obj.get("metadata", {}) or {}
        bid = meta.get("booking_id")
        b = await db.bookings.find_one({"id": bid}) if bid else None
        if b:
            pi_id = obj.get("payment_intent")
            charge_id, pi_dest = None, False
            try:
                pi = await run_in_threadpool(lambda: stripe.PaymentIntent.retrieve(pi_id))
                charge_id, pi_dest = pi.latest_charge, bool(pi.get("transfer_data"))
            except Exception as e:
                logger.warning(f"PI retrieve failed: {e}")
            tip = int(meta.get("tip_cents") or 0)
            if meta.get("kind") == "tip":
                res = await db.bookings.update_one({"id": bid, "applied_tip_sessions": {"$ne": obj.get("id")}}, {"$push": {"applied_tip_sessions": obj.get("id")}})
                if res.modified_count:
                    await _apply_tip(b, tip, charge_id, b["customer_id"])
            elif await db.bookings.find_one_and_update({"id": bid, "payment_status": "unpaid"}, {"$set": {"payment_status": "processing"}}):
                await _mark_paid(bid, b["customer_id"], {"tip_cents": tip, **_paid_discount(meta), "stripe_payment_intent_id": pi_id,
                                                         "stripe_charge_id": charge_id, "destination_charge": bool(obj.get("payment_intent") and pi_dest)})
    elif et == "payment_intent.succeeded":
        await _paid_by_intent(obj, None)
        await _tip_by_intent(obj)
    elif et == "charge.dispute.created":
        b = await db.bookings.find_one({"stripe_charge_id": obj.get("charge")})
        if b:
            await _update(b["id"], {"dispute_open": True, "card_dispute": True,
                                    "payout_status": "disputed" if b.get("payout_status") == "held" else b.get("payout_status")}, "card_dispute")
    elif et in ("payout.paid", "payout.failed", "payout.canceled"):
        acct = event.get("account")
        u = await db.users.find_one({"stripe_account_id": acct}) if acct else None
        if u:
            ok = et == "payout.paid"
            await db.payouts.update_one({"stripe_payout_id": obj.get("id")}, {"$set": {"status": obj.get("status"), "updated_at": now()},
                                         "$setOnInsert": {"id": make_id(), "user_id": u["id"], "amount_cents": obj.get("amount"),
                                                          "method": obj.get("method"), "created_at": now()}}, upsert=True)
            await create_notification(user_id=u["id"], kind="booking", title="Payout deposited 🏦" if ok else "Payout failed",
                                      body=f"${int(obj.get('amount', 0)) / 100:,.2f} " + ("reached your bank." if ok else "couldn't be sent — please check your payout details."),
                                      link="/(app)/earnings", meta={})
    elif et == "account.updated":
        await db.users.update_one({"stripe_account_id": obj.get("id")}, {"$set": {
            "stripe_details_submitted": bool(obj.get("details_submitted")),
            "stripe_charges_enabled": bool(obj.get("charges_enabled")),
            "stripe_payouts_enabled": bool(obj.get("payouts_enabled")),
        }})
        u = await db.users.find_one({"stripe_account_id": obj.get("id")}, {"id": 1})
        if u:
            await refresh_payout_ready(u["id"])  # pays any waiting shares as soon as the seller is ready
    from routes.billing import handle_billing_event
    await handle_billing_event(et, obj)
