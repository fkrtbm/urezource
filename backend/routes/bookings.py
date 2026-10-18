"""Bookings lifecycle + Stripe Connect (onboarding, checkout, refunds, webhook)."""
from __future__ import annotations

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.concurrency import run_in_threadpool

from core import (
    db, logger, now, make_id, strip_id, get_current_user,
    PLATFORM_FEE_BPS, PUBLIC_APP_URL, STRIPE_CONFIGURED, STRIPE_WEBHOOK_SECRET,
)
from models import BookingIn
from services import create_notification

router = APIRouter(tags=["bookings"])

OPEN_STATES = ("pending", "confirmed")


async def _booking_for(booking_id: str, user: dict) -> dict:
    booking = await db.bookings.find_one({"id": booking_id})
    if not booking or user["id"] not in (booking["provider_id"], booking["customer_id"]):
        raise HTTPException(404, "Booking not found")
    return booking


@router.post("/bookings")
async def create_booking(body: BookingIn, user: dict = Depends(get_current_user)):
    listing = await db.listings.find_one({"id": body.listing_id, "status": "active"})
    if not listing:
        raise HTTPException(404, "Listing not found")
    if listing["provider_id"] == user["id"]:
        raise HTTPException(400, "Cannot book your own listing")
    amount = int(listing["price_cents"])
    fee = (amount * PLATFORM_FEE_BPS) // 10000
    bid = make_id()
    doc = {
        "id": bid, "listing_id": body.listing_id, "listing_title": listing["title"],
        "customer_id": user["id"], "customer_name": user["display_name"],
        "provider_id": listing["provider_id"], "provider_name": listing["provider_name"],
        "amount_cents": amount, "platform_fee_cents": fee, "currency": listing["currency"],
        "status": "pending", "payment_status": "unpaid",
        "scheduled_at": body.scheduled_at, "notes": body.notes or "", "created_at": now(),
    }
    await db.bookings.insert_one(doc)
    await create_notification(
        user_id=listing["provider_id"], kind="booking", title="New booking request",
        body=f"{user['display_name']} wants to book \"{listing['title']}\"",
        link=f"/(app)/booking/{bid}", meta={"booking_id": bid, "listing_id": body.listing_id},
    )
    return strip_id(doc)


@router.get("/bookings")
async def list_bookings(role: str = "customer", user: dict = Depends(get_current_user)):
    query = {"provider_id": user["id"]} if role == "provider" else {"customer_id": user["id"]}
    return await db.bookings.find(query, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.get("/bookings/{booking_id}")
async def get_booking(booking_id: str, user: dict = Depends(get_current_user)):
    return strip_id(await _booking_for(booking_id, user))


@router.post("/bookings/{booking_id}/pay")
async def mock_pay_booking(booking_id: str, user: dict = Depends(get_current_user)):
    """Demo payment path — only available while real Stripe keys are NOT configured."""
    if STRIPE_CONFIGURED:
        raise HTTPException(410, "Demo payments are disabled. Use checkout.")
    booking = await db.bookings.find_one({"id": booking_id, "customer_id": user["id"]})
    if not booking:
        raise HTTPException(404)
    if booking["status"] == "cancelled":
        raise HTTPException(409, "Booking was cancelled")
    await db.bookings.update_one({"id": booking_id}, {"$set": {"payment_status": "paid", "status": "confirmed", "paid_at": now()}})
    await create_notification(
        user_id=booking["provider_id"], kind="booking", title="Booking confirmed",
        body=f"{booking['customer_name']} paid for \"{booking['listing_title']}\"",
        link=f"/(app)/booking/{booking_id}", meta={"booking_id": booking_id},
    )
    return await db.bookings.find_one({"id": booking_id}, {"_id": 0})


@router.post("/bookings/{booking_id}/complete")
async def complete_booking(booking_id: str, user: dict = Depends(get_current_user)):
    booking = await _booking_for(booking_id, user)
    if booking["status"] != "confirmed":
        raise HTTPException(409, "Only confirmed bookings can be completed")
    await db.bookings.update_one({"id": booking_id}, {"$set": {"status": "completed", "completed_at": now()}})
    other = booking["customer_id"] if user["id"] == booking["provider_id"] else booking["provider_id"]
    await create_notification(
        user_id=other, kind="booking", title="Booking completed",
        body=f"\"{booking['listing_title']}\" was marked complete." + (" Leave a review!" if other == booking["customer_id"] else ""),
        link=f"/(app)/booking/{booking_id}", meta={"booking_id": booking_id},
    )
    return await db.bookings.find_one({"id": booking_id}, {"_id": 0})


@router.post("/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: str, user: dict = Depends(get_current_user)):
    """Cancel an open booking. Paid bookings are refunded (Stripe refund incl. fee + transfer reversal)."""
    booking = await _booking_for(booking_id, user)
    if booking["status"] not in OPEN_STATES:
        raise HTTPException(409, f"Cannot cancel a {booking['status']} booking")
    updates = {"status": "cancelled", "cancelled_at": now(), "cancelled_by": user["id"]}
    if booking["payment_status"] == "paid":
        pi = booking.get("stripe_payment_intent_id")
        if pi and STRIPE_CONFIGURED:
            try:
                refund = await run_in_threadpool(lambda: stripe.Refund.create(
                    payment_intent=pi, refund_application_fee=True, reverse_transfer=True,
                    metadata={"booking_id": booking_id},
                ))
                updates["stripe_refund_id"] = refund.id
            except stripe.error.StripeError as e:
                raise HTTPException(502, f"Refund failed: {e.user_message or str(e)}")
        updates["payment_status"] = "refunded"
        updates["refunded_at"] = now()
    await db.bookings.update_one({"id": booking_id}, {"$set": updates})
    other = booking["customer_id"] if user["id"] == booking["provider_id"] else booking["provider_id"]
    refunded = updates.get("payment_status") == "refunded"
    await create_notification(
        user_id=other, kind="booking", title="Booking cancelled",
        body=f"{user['display_name']} cancelled \"{booking['listing_title']}\"." + (" Payment has been refunded." if refunded else ""),
        link=f"/(app)/booking/{booking_id}", meta={"booking_id": booking_id},
    )
    return await db.bookings.find_one({"id": booking_id}, {"_id": 0})


# ---------------------------------------------------------------- Stripe Connect
def _require_stripe():
    if not STRIPE_CONFIGURED:
        raise HTTPException(503, "Stripe not configured. Provide a real Stripe test key in backend/.env (STRIPE_API_KEY).")


@router.post("/stripe/connect/onboarding")
async def connect_onboarding(user: dict = Depends(get_current_user)):
    _require_stripe()
    try:
        account_id = user.get("stripe_account_id")
        if not account_id:
            account = await run_in_threadpool(lambda: stripe.Account.create(
                type="express",
                capabilities={"card_payments": {"requested": True}, "transfers": {"requested": True}},
                metadata={"user_id": user["id"]},
            ))
            account_id = account.id
            await db.users.update_one({"id": user["id"]}, {"$set": {"stripe_account_id": account_id}})
        link = await run_in_threadpool(lambda: stripe.AccountLink.create(
            account=account_id, type="account_onboarding",
            refresh_url=f"{PUBLIC_APP_URL}/api/stripe/connect/refresh?uid={user['id']}",
            return_url=f"{PUBLIC_APP_URL}/api/stripe/connect/return?uid={user['id']}",
        ))
        return {"url": link.url, "stripe_account_id": account_id}
    except stripe.error.AuthenticationError:
        raise HTTPException(503, "Stripe API key is invalid. Please provide a real sk_test_... key in backend/.env")
    except stripe.error.StripeError as e:
        raise HTTPException(502, f"Stripe error: {e.user_message or str(e)}")


@router.get("/stripe/connect/refresh")
async def connect_refresh(uid: str):
    u = await db.users.find_one({"id": uid})
    if not u or not u.get("stripe_account_id"):
        raise HTTPException(404)
    link = await run_in_threadpool(lambda: stripe.AccountLink.create(
        account=u["stripe_account_id"], type="account_onboarding",
        refresh_url=f"{PUBLIC_APP_URL}/api/stripe/connect/refresh?uid={uid}",
        return_url=f"{PUBLIC_APP_URL}/api/stripe/connect/return?uid={uid}",
    ))
    return RedirectResponse(link.url)


@router.get("/stripe/connect/return")
async def connect_return(uid: str):
    return RedirectResponse(f"{PUBLIC_APP_URL}/(app)/(tabs)/profile?stripe=connected")


@router.get("/stripe/connect/status")
async def connect_status(user: dict = Depends(get_current_user)):
    account_id = user.get("stripe_account_id")
    if not account_id or not STRIPE_CONFIGURED:
        return {"connected": False, "onboarded": False, "charges_enabled": False, "payouts_enabled": False, "configured": STRIPE_CONFIGURED}
    try:
        account = await run_in_threadpool(lambda: stripe.Account.retrieve(account_id))
    except stripe.error.StripeError:
        return {"connected": False, "onboarded": False, "configured": True}
    status_data = {
        "connected": True, "account_id": account.id,
        "details_submitted": bool(account.details_submitted),
        "charges_enabled": bool(account.charges_enabled),
        "payouts_enabled": bool(account.payouts_enabled),
        "onboarded": bool(account.details_submitted and account.charges_enabled),
        "configured": True,
    }
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "stripe_details_submitted": status_data["details_submitted"],
        "stripe_charges_enabled": status_data["charges_enabled"],
        "stripe_payouts_enabled": status_data["payouts_enabled"],
    }})
    return status_data


@router.post("/bookings/{booking_id}/checkout")
async def create_stripe_checkout(booking_id: str, user: dict = Depends(get_current_user)):
    _require_stripe()
    booking = await db.bookings.find_one({"id": booking_id, "customer_id": user["id"]})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking["payment_status"] == "paid":
        raise HTTPException(409, "Already paid")
    if booking["status"] == "cancelled":
        raise HTTPException(409, "Booking was cancelled")
    provider = await db.users.find_one({"id": booking["provider_id"]})
    account_id = provider.get("stripe_account_id") if provider else None
    if not account_id:
        raise HTTPException(409, "Provider has not connected Stripe. Ask them to complete payout setup.")
    account = await run_in_threadpool(lambda: stripe.Account.retrieve(account_id))
    if not account.charges_enabled:
        raise HTTPException(409, "Provider onboarding is incomplete")

    amount, fee = int(booking["amount_cents"]), int(booking["platform_fee_cents"])
    if booking.get("stripe_checkout_session_id"):
        try:
            old = await run_in_threadpool(lambda: stripe.checkout.Session.retrieve(booking["stripe_checkout_session_id"]))
            if old.status == "open":
                return {"url": old.url, "session_id": old.id}
        except Exception:
            pass
    session = await run_in_threadpool(lambda: stripe.checkout.Session.create(
        mode="payment",
        line_items=[{"price_data": {"currency": booking.get("currency", "cad"),
                                    "product_data": {"name": booking["listing_title"]},
                                    "unit_amount": amount + fee}, "quantity": 1}],
        success_url=f"{PUBLIC_APP_URL}/(app)/booking/{booking_id}?paid=1",
        cancel_url=f"{PUBLIC_APP_URL}/(app)/booking/{booking_id}?cancelled=1",
        metadata={"booking_id": booking_id},
        payment_intent_data={"application_fee_amount": fee, "transfer_data": {"destination": account_id}},
    ))
    await db.bookings.update_one({"id": booking_id}, {"$set": {"stripe_checkout_session_id": session.id}})
    return {"url": session.url, "session_id": session.id}


@router.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    payload = await request.body()
    sig = request.headers.get("stripe-signature")
    if not STRIPE_WEBHOOK_SECRET or STRIPE_WEBHOOK_SECRET == "whsec_placeholder":
        # Never trust unsigned payment events. Configure STRIPE_WEBHOOK_SECRET from the Stripe dashboard.
        logger.warning("stripe webhook received but STRIPE_WEBHOOK_SECRET is not configured — rejected")
        raise HTTPException(503, "Webhook signing secret not configured")
    try:
        event = stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
    except Exception:
        raise HTTPException(400, "Invalid webhook signature")

    eid = event.get("id")
    if eid:
        if await db.stripe_events.find_one({"id": eid}):
            return {"received": True, "duplicate": True}
        await db.stripe_events.insert_one({"id": eid, "type": event.get("type"), "at": now()})

    et = event.get("type")
    obj = event.get("data", {}).get("object", {})
    if et == "checkout.session.completed" and obj.get("payment_status") == "paid":
        bid = obj.get("metadata", {}).get("booking_id")
        if bid:
            await db.bookings.update_one({"id": bid}, {"$set": {
                "payment_status": "paid", "status": "confirmed", "paid_at": now(),
                "stripe_payment_intent_id": obj.get("payment_intent"),
            }})
            b = await db.bookings.find_one({"id": bid})
            if b:
                await create_notification(
                    user_id=b["provider_id"], kind="booking", title="Booking confirmed",
                    body=f"{b['customer_name']} paid for \"{b['listing_title']}\"",
                    link=f"/(app)/booking/{bid}", meta={"booking_id": bid},
                )
    elif et == "account.updated":
        await db.users.update_one({"stripe_account_id": obj.get("id")}, {"$set": {
            "stripe_details_submitted": bool(obj.get("details_submitted")),
            "stripe_charges_enabled": bool(obj.get("charges_enabled")),
            "stripe_payouts_enabled": bool(obj.get("payouts_enabled")),
        }})
    return {"received": True}
