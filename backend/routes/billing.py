"""uRezource Pro (Stripe Billing, $7.99 CAD/month) and paid listing boosts ($2.99 CAD for 7 days).
Both are paid to the uRezource platform account (no seller split)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

import stripe
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

import fees
from core import db, logger, now, as_utc, make_id, get_current_user, PUBLIC_APP_URL, STRIPE_CONFIGURED

router = APIRouter(tags=["billing"])

PRO_PRICE_CENTS = 799
PRO_LOOKUP = "urezource_pro_monthly_cad_799"
BOOST_PRICE_CENTS = 299
BOOST_DAYS = 7


class PayModeIn(BaseModel):
    mode: Literal["sheet", "checkout"] = "sheet"


def _require_stripe() -> None:
    if not STRIPE_CONFIGURED:
        raise HTTPException(503, "Payments aren't set up yet.")


@router.get("/payments/config")
async def payments_config():
    """Publishable key for the in-app payment sheet (safe to share with the app)."""
    import os
    return {"publishable_key": os.environ.get("STRIPE_PUBLISHABLE_KEY", ""), "configured": STRIPE_CONFIGURED,
            "pro_price_cents": PRO_PRICE_CENTS, "boost_price_cents": BOOST_PRICE_CENTS, "boost_days": BOOST_DAYS}


# ---------------------------------------------------------------- Pro subscription
async def _pro_price_id() -> str:
    m = await db.meta.find_one({"id": "pro_price"})
    if m:
        return m["price_id"]

    def make() -> str:
        found = stripe.Price.list(lookup_keys=[PRO_LOOKUP], limit=1).data
        if found:
            return found[0].id
        product = stripe.Product.create(name="uRezource Pro", description="8% seller fee, Pro badge and top placement")
        return stripe.Price.create(product=product.id, unit_amount=PRO_PRICE_CENTS, currency="cad",
                                   recurring={"interval": "month"}, lookup_key=PRO_LOOKUP).id
    pid = await run_in_threadpool(make)
    await db.meta.update_one({"id": "pro_price"}, {"$set": {"price_id": pid}}, upsert=True)
    return pid


async def _customer_id(user: dict) -> str:
    if user.get("stripe_customer_id"):
        return user["stripe_customer_id"]
    c = await run_in_threadpool(lambda: stripe.Customer.create(email=user["email"], name=user["display_name"], metadata={"user_id": user["id"]}))
    await db.users.update_one({"id": user["id"]}, {"$set": {"stripe_customer_id": c.id}})
    return c.id


async def sheet_customer(user: dict) -> tuple[dict, dict]:
    """In-app sheet: lets a student tick "save this card" and pay with a card saved earlier.
    Returns (PaymentIntent arguments, fields for the app). Paying still works if this can't be set up."""
    try:
        cust = await _customer_id(user)
        key = await run_in_threadpool(lambda: stripe.EphemeralKey.create(customer=cust, stripe_version=stripe.api_version))
        return {"customer": cust}, {"customer_id": cust, "ephemeral_key": key.secret}
    except stripe.error.StripeError as e:
        logger.warning(f"saved cards unavailable for {user['id']}: {e}")
        return {}, {}


async def checkout_customer(user: dict) -> dict:
    """Hosted page: same saved cards, with Stripe's own "save my card" tick box."""
    try:
        return {"customer": await _customer_id(user),
                "saved_payment_method_options": {"payment_method_save": "enabled",
                                                 "allow_redisplay_filters": ["always", "limited", "unspecified"]}}
    except stripe.error.StripeError as e:
        logger.warning(f"saved cards unavailable for {user['id']}: {e}")
        return {}


@router.get("/payments/cards")
async def saved_cards(user: dict = Depends(get_current_user)):
    if not (STRIPE_CONFIGURED and user.get("stripe_customer_id")):
        return []
    try:
        pms = await run_in_threadpool(lambda: stripe.PaymentMethod.list(customer=user["stripe_customer_id"], type="card", limit=10))
    except stripe.error.StripeError as e:
        logger.warning(f"listing saved cards failed: {e}")
        raise HTTPException(502, "Couldn't load your saved cards. Please try again.")
    return [{"id": p.id, "brand": p.card.brand, "last4": p.card.last4, "exp_month": p.card.exp_month, "exp_year": p.card.exp_year} for p in pms.data]


@router.delete("/payments/cards/{card_id}")
async def remove_saved_card(card_id: str, user: dict = Depends(get_current_user)):
    _require_stripe()
    try:
        pm = await run_in_threadpool(lambda: stripe.PaymentMethod.retrieve(card_id))
        if not user.get("stripe_customer_id") or pm.customer != user["stripe_customer_id"]:
            raise HTTPException(404, "Card not found")
        await run_in_threadpool(lambda: stripe.PaymentMethod.detach(card_id))
    except stripe.error.InvalidRequestError:
        raise HTTPException(404, "Card not found")
    except stripe.error.StripeError as e:
        logger.warning(f"removing saved card failed: {e}")
        raise HTTPException(502, "Couldn't remove the card. Please try again.")
    return {"removed": True}


def _period_end(sub) -> Optional[datetime]:
    ts = sub.get("current_period_end")
    if not ts:
        try:
            ts = sub["items"]["data"][0]["current_period_end"]  # newer API versions keep it on the item
        except (KeyError, IndexError, TypeError):
            ts = None
    return datetime.fromtimestamp(int(ts), tz=timezone.utc) if ts else None


async def apply_subscription(sub) -> None:
    uid = (sub.get("metadata") or {}).get("user_id")
    u = await db.users.find_one({"id": uid}) if uid else await db.users.find_one({"stripe_customer_id": sub.get("customer")})
    if not u:
        return
    status = sub.get("status")
    tier = "pro" if status in ("active", "trialing") else "free"
    await db.users.update_one({"id": u["id"]}, {"$set": {
        "subscription_tier": tier, "subscription_status": status, "stripe_subscription_id": sub.get("id"),
        "pro_renews_at": _period_end(sub), "pro_cancel_at_period_end": bool(sub.get("cancel_at_period_end"))}})
    await db.listings.update_many({"provider_id": u["id"]}, {"$set": {"provider_pro": tier == "pro"}})


def _pro_view(u: dict) -> dict:
    return {"tier": u.get("subscription_tier") or "free", "status": u.get("subscription_status"), "is_pro": fees.is_pro(u),
            "renews_at": u.get("pro_renews_at"), "cancel_at_period_end": bool(u.get("pro_cancel_at_period_end")),
            "price_cents": PRO_PRICE_CENTS, "pro_percent": fees.PRO_BPS / 100}


@router.get("/billing/pro")
async def pro_status(user: dict = Depends(get_current_user)):
    return _pro_view(user)


@router.post("/billing/pro/checkout")
async def pro_checkout(user: dict = Depends(get_current_user)):
    _require_stripe()
    if fees.is_pro(user):
        raise HTTPException(409, "You're already on uRezource Pro")
    try:
        price, cust = await _pro_price_id(), await _customer_id(user)
        s = await run_in_threadpool(lambda: stripe.checkout.Session.create(
            mode="subscription", customer=cust, line_items=[{"price": price, "quantity": 1}],
            success_url=f"{PUBLIC_APP_URL}/api/billing/return?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{PUBLIC_APP_URL}/(app)/(tabs)/profile",
            metadata={"user_id": user["id"], "kind": "pro"}, subscription_data={"metadata": {"user_id": user["id"]}},
        ))
    except stripe.error.StripeError as e:
        logger.warning(f"pro checkout failed: {e}")
        raise HTTPException(409, "Couldn't open the upgrade page. Please try again.")
    return {"url": s.url}


@router.post("/billing/pro/sync")
async def pro_sync(user: dict = Depends(get_current_user)):
    """Re-read the subscription from Stripe (after returning from the upgrade page)."""
    if STRIPE_CONFIGURED and user.get("stripe_customer_id"):
        try:
            subs = await run_in_threadpool(lambda: stripe.Subscription.list(customer=user["stripe_customer_id"], status="all", limit=5))
        except stripe.error.StripeError as e:
            logger.warning(f"pro sync failed: {e}")
            raise HTTPException(409, "Couldn't check your Pro status right now. Please try again.")
        live = [s for s in subs.data if s.status in ("active", "trialing", "past_due")]
        if live or subs.data:
            await apply_subscription(live[0] if live else subs.data[0])
    return _pro_view(await db.users.find_one({"id": user["id"]}))


@router.post("/billing/pro/cancel")
async def pro_cancel(resume: bool = False, user: dict = Depends(get_current_user)):
    """Cancel at the end of the paid month (or undo that)."""
    _require_stripe()
    sid = user.get("stripe_subscription_id")
    if not sid:
        raise HTTPException(404, "You don't have a Pro subscription")
    try:
        sub = await run_in_threadpool(lambda: stripe.Subscription.modify(sid, cancel_at_period_end=not resume))
    except stripe.error.StripeError as e:
        logger.warning(f"pro cancel failed: {e}")
        raise HTTPException(409, "Couldn't update your Pro subscription right now. Please try again.")
    await apply_subscription(sub)
    return _pro_view(await db.users.find_one({"id": user["id"]}))


# ---------------------------------------------------------------- listing boosts
def boost_active(listing: dict) -> bool:
    bu = listing.get("boosted_until")
    return bool(bu and as_utc(bu) > now())


async def apply_boost(boost_id: str) -> bool:
    b = await db.boosts.find_one_and_update({"id": boost_id, "status": "pending"}, {"$set": {"status": "paid", "paid_at": now()}})
    if not b:
        return False
    listing = await db.listings.find_one({"id": b["listing_id"]}) or {}
    start = as_utc(listing["boosted_until"]) if boost_active(listing) else now()  # buying again extends the boost
    until = start + timedelta(days=BOOST_DAYS)
    await db.listings.update_one({"id": b["listing_id"]}, {"$set": {"is_boosted": True, "boosted_until": until}})
    await db.boosts.update_one({"id": boost_id}, {"$set": {"boosted_until": until}})
    return True


@router.post("/listings/{listing_id}/boost")
async def boost_listing(listing_id: str, body: PayModeIn = PayModeIn(), user: dict = Depends(get_current_user)):
    _require_stripe()
    listing = await db.listings.find_one({"id": listing_id, "provider_id": user["id"]})
    if not listing:
        raise HTTPException(404, "Listing not found")
    if listing.get("status") != "active":
        raise HTTPException(409, "Only live listings can be boosted")
    bid = make_id()
    meta = {"kind": "boost", "boost_id": bid, "listing_id": listing_id, "user_id": user["id"]}
    doc = {"id": bid, "listing_id": listing_id, "user_id": user["id"], "amount_cents": BOOST_PRICE_CENTS, "status": "pending", "created_at": now()}
    try:
        if body.mode == "sheet":
            cust, extra = await sheet_customer(user)
            pi = await run_in_threadpool(lambda: stripe.PaymentIntent.create(
                amount=BOOST_PRICE_CENTS, currency="cad", automatic_payment_methods={"enabled": True},
                description=f"7-day boost — {listing['title']}"[:250], metadata=meta, **cust))
            await db.boosts.insert_one({**doc, "stripe_payment_intent_id": pi.id})
            return {"client_secret": pi.client_secret, "boost_id": bid, **extra}
        cust = await checkout_customer(user)
        s = await run_in_threadpool(lambda: stripe.checkout.Session.create(
            mode="payment", metadata=meta, payment_intent_data={"metadata": meta},
            line_items=[{"price_data": {"currency": "cad", "product_data": {"name": f"7-day boost — {listing['title']}"[:250]},
                                        "unit_amount": BOOST_PRICE_CENTS}, "quantity": 1}],
            success_url=f"{PUBLIC_APP_URL}/api/billing/return?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{PUBLIC_APP_URL}/(app)/my-listings", **cust))
        await db.boosts.insert_one({**doc, "stripe_session_id": s.id})
        return {"url": s.url, "boost_id": bid}
    except stripe.error.StripeError as e:
        logger.warning(f"boost payment failed: {e}")
        raise HTTPException(409, "Couldn't start the boost payment. Please try again.")


@router.post("/boosts/{boost_id}/sync")
async def sync_boost(boost_id: str, user: dict = Depends(get_current_user)):
    b = await db.boosts.find_one({"id": boost_id, "user_id": user["id"]})
    if not b:
        raise HTTPException(404, "Boost not found")
    if b["status"] == "pending" and STRIPE_CONFIGURED:
        if b.get("stripe_payment_intent_id"):
            pi = await run_in_threadpool(lambda: stripe.PaymentIntent.retrieve(b["stripe_payment_intent_id"]))
            if pi.status == "succeeded":
                await apply_boost(boost_id)
        elif b.get("stripe_session_id"):
            s = await run_in_threadpool(lambda: stripe.checkout.Session.retrieve(b["stripe_session_id"]))
            if s.payment_status == "paid":
                await apply_boost(boost_id)
    listing = await db.listings.find_one({"id": b["listing_id"]}, {"_id": 0}) or {}
    return {"status": (await db.boosts.find_one({"id": boost_id}))["status"], "boosted_until": listing.get("boosted_until")}


async def _window_stats(listing_id: str, start: datetime, end: datetime) -> dict:
    days = []
    d = start.date()
    while d <= end.date():
        days.append(d.isoformat())
        d += timedelta(days=1)
    views = 0
    async for v in db.listing_views.find({"listing_id": listing_id, "day": {"$in": days}}):
        views += int(v.get("views", 0))
    rng = {"$gte": start, "$lt": end}
    return {"views": views,
            "saves": await db.favorites.count_documents({"listing_id": listing_id, "created_at": rng}),
            "requests": await db.bookings.count_documents({"listing_id": listing_id, "created_at": rng}),
            "paid": await db.bookings.count_documents({"listing_id": listing_id, "created_at": rng, "payment_status": {"$in": ["paid", "partially_refunded"]}})}


@router.get("/listings/{listing_id}/boost-results")
async def boost_results(listing_id: str, user: dict = Depends(get_current_user)):
    """For each paid boost: views, saves and booking requests during the boost vs the same number of days before it."""
    if not await db.listings.find_one({"id": listing_id, "provider_id": user["id"]}):
        raise HTTPException(404, "Listing not found")
    boosts = await db.boosts.find({"listing_id": listing_id, "status": "paid"}, {"_id": 0}).sort("paid_at", -1).to_list(10)
    out = []
    for b in boosts:
        start = as_utc(b["paid_at"])
        end_full = as_utc(b.get("boosted_until")) if b.get("boosted_until") else start + timedelta(days=BOOST_DAYS)
        end = min(end_full, now())
        span = max(end - start, timedelta(hours=1))
        during, before = await _window_stats(listing_id, start, end), await _window_stats(listing_id, start - span, start)
        out.append({"id": b["id"], "started_at": start, "ends_at": end_full, "active": end_full > now(),
                    "days": round(span.total_seconds() / 86400, 1), "during": during, "before": before})
    return {"listing_id": listing_id, "boosts": out}


# ---------------------------------------------------------------- return page + webhook
@router.get("/billing/return")
async def billing_return(session_id: str = ""):
    """Stripe's hosted page sends people here; confirm the payment, then go back into the app."""
    dest = f"{PUBLIC_APP_URL}/(app)/(tabs)/profile"
    if session_id.startswith("cs_") and STRIPE_CONFIGURED:
        try:
            s = await run_in_threadpool(lambda: stripe.checkout.Session.retrieve(session_id, expand=["subscription"]))
            await _apply_session(s)
            if (s.metadata or {}).get("kind") == "boost":
                dest = f"{PUBLIC_APP_URL}/(app)/my-listings?boosted=1"
            else:
                dest += "?pro=1"
        except stripe.error.StripeError as e:
            logger.warning(f"billing return failed: {e}")
    return RedirectResponse(dest)


async def _apply_session(s) -> None:
    meta = s.get("metadata") or {}
    if meta.get("kind") == "pro" and s.get("subscription"):
        sub = s["subscription"]
        if isinstance(sub, str):
            sub = await run_in_threadpool(lambda: stripe.Subscription.retrieve(sub))
        await apply_subscription(sub)
    elif meta.get("kind") == "boost" and s.get("payment_status") == "paid":
        await apply_boost(meta.get("boost_id", ""))


async def handle_billing_event(et: str, obj) -> None:
    try:
        if et == "checkout.session.completed":
            await _apply_session(obj)
        elif et == "payment_intent.succeeded" and (obj.get("metadata") or {}).get("kind") == "boost":
            await apply_boost(obj["metadata"].get("boost_id", ""))
        elif et in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
            await apply_subscription(obj)
        elif et == "invoice.payment_failed" and obj.get("subscription"):
            sid = obj["subscription"]
            await apply_subscription(await run_in_threadpool(lambda: stripe.Subscription.retrieve(sid)))
    except Exception as e:
        logger.warning(f"billing webhook {et} failed: {e}")
