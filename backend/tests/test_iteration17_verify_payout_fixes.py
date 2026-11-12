"""Iteration 17: retest of iteration-16 fixes — pending phone / verified-only uniqueness, school email uniqueness,
verify status resume fields, verify/start IP limit, tips on awaiting_bank, automatic pay of waiting shares
(_sweep_waiting / refresh_payout_ready / account.updated webhook). Stripe is faked in-process; sends kept low."""
from __future__ import annotations

import hashlib
import os
import random
import sys
import uuid
from types import SimpleNamespace

import pytest
import requests

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, "/app/backend")
import test_iteration14_security_promo_limits as t14  # noqa: E402

API, H, in_proc = t14.API, t14.H, t14.in_proc
SUF = uuid.uuid4().hex[:6]
MADE = {"users": [], "bookings": []}
STATE: dict = {}


def _phone():
    return f"416555{random.randint(1000, 9999)}"


def _signup(tag, phone=None, email=None):
    body = {"email": email or f"TEST_it17_{tag}_{SUF}@mail.utoronto.ca", "password": "Test1234!", "display_name": "Testy Seventeen"}
    if phone:
        body["phone"] = phone
    r = requests.post(f"{API}/auth/signup", json=body, timeout=30)
    if r.status_code == 200:
        MADE["users"].append(r.json()["user"]["id"])
    return r


def _user(uid):
    async def go(db, bk, promos):
        return await db.users.find_one({"id": uid}, {"_id": 0})
    return in_proc(go)


@pytest.fixture(scope="module", autouse=True)
def cleanup17():
    yield

    async def go(db, bk, promos):
        await db.bookings.delete_many({"id": {"$in": MADE["bookings"]}})
        await db.notifications.delete_many({"meta.booking_id": {"$in": MADE["bookings"]}})
        await db.signup_codes.delete_many({"user_id": {"$in": MADE["users"]}})
        await db.notifications.delete_many({"user_id": {"$in": MADE["users"]}})
        await db.users.delete_many({"id": {"$in": MADE["users"]}})
        await db.stripe_events.delete_many({"id": {"$regex": "^evt_test_it17"}})
    in_proc(go)


# ---------------------------------------------------------------- Fix 2: pending phone + verified-only uniqueness
class TestPendingPhone:
    def test_signup_stores_pending_phone(self):
        ph = _phone()
        STATE["phone"] = ph
        r = _signup("a", phone=ph)
        assert r.status_code == 200, r.text
        STATE["a_tok"], STATE["a_id"] = r.json()["access_token"], r.json()["user"]["id"]
        u = _user(STATE["a_id"])
        assert u.get("pending_phone") == "+1" + ph
        assert not u.get("phone"), "phone must not be set before verification"
        assert u["contact_verified"] is False

    def test_same_phone_second_unverified_signup_allowed(self):
        r = _signup("b", phone=STATE["phone"])
        assert r.status_code == 200, f"unverified account squatted phone: {r.text}"
        STATE["b_tok"], STATE["b_id"] = r.json()["access_token"], r.json()["user"]["id"]

    def test_status_prefills_pending_phone(self):
        s = requests.get(f"{API}/auth/verify/status", headers=H(STATE["a_tok"]), timeout=20).json()
        assert s["phone"] == "+1" + STATE["phone"] and s["needs_verification"] is True and s["code_sent"] is False

    def test_start_then_status_resume_fields(self):
        r = requests.post(f"{API}/auth/verify/start", headers=H(STATE["a_tok"]),
                          json={"school_email": f"TEST_it17_a_{SUF}@mail.utoronto.ca", "phone": STATE["phone"], "channel": "email"}, timeout=40)
        assert r.status_code == 200, r.text
        assert r.json()["sent_to"] == f"test_it17_a_{SUF}@mail.utoronto.ca"
        s = requests.get(f"{API}/auth/verify/status", headers=H(STATE["a_tok"]), timeout=20).json()
        assert s["code_sent"] is True and s["channel"] == "email" and 50 <= s["resend_in"] <= 60
        assert s["school_email"] == f"test_it17_a_{SUF}@mail.utoronto.ca"

    def test_b_starts_before_a_verifies(self):
        r = requests.post(f"{API}/auth/verify/start", headers=H(STATE["b_tok"]),
                          json={"school_email": f"TEST_it17_b_{SUF}@mail.utoronto.ca", "phone": STATE["phone"], "channel": "email"}, timeout=40)
        assert r.status_code == 200, r.text

    def test_check_saves_phone(self):
        async def go(db, bk, promos):
            await db.signup_codes.update_one({"user_id": STATE["a_id"]}, {"$set": {"code_hash": hashlib.sha256(b"123456").hexdigest()}})
        in_proc(go)
        r = requests.post(f"{API}/auth/verify/check", headers=H(STATE["a_tok"]), json={"code": "123456"}, timeout=20)
        assert r.status_code == 200, r.text
        u = r.json()
        assert u["phone"] == "+1" + STATE["phone"] and u["contact_verified"] is True and u["needs_verification"] is False
        assert u["school_email"] == f"test_it17_a_{SUF}@mail.utoronto.ca"
        me = requests.get(f"{API}/auth/me", headers=H(STATE["a_tok"]), timeout=20).json()
        assert me["needs_verification"] is False

    def test_b_check_blocked_after_a_verified(self):
        async def go(db, bk, promos):
            await db.signup_codes.update_one({"user_id": STATE["b_id"]}, {"$set": {"code_hash": hashlib.sha256(b"123456").hexdigest()}})
        in_proc(go)
        r = requests.post(f"{API}/auth/verify/check", headers=H(STATE["b_tok"]), json={"code": "123456"}, timeout=20)
        assert r.status_code == 409 and "phone" in r.json()["detail"], r.text
        assert _user(STATE["b_id"])["contact_verified"] is False

    def test_signup_with_verified_phone_blocked(self):
        r = _signup("c", phone=STATE["phone"])
        assert r.status_code == 409 and "phone" in r.json()["detail"], r.text

    def test_school_email_unique_among_verified(self):
        r = _signup("d", phone=_phone())
        assert r.status_code == 200
        t = r.json()["access_token"]
        r2 = requests.post(f"{API}/auth/verify/start", headers=H(t),
                           json={"school_email": f"TEST_it17_a_{SUF}@mail.utoronto.ca", "phone": _phone(), "channel": "email"}, timeout=30)
        assert r2.status_code == 409 and r2.json()["detail"] == "That school email is already used by another account", r2.text


# ---------------------------------------------------------------- Fix 6: verify/start IP limit (introspection + unit)
class TestVerifyStartLimit:
    def test_route_has_rate_limit_20_per_hour(self):
        import routes.verify_signup as vs
        route = [r for r in vs.router.routes if r.path.endswith("/start")][0]
        deps = route.dependencies
        assert deps, "no route-level dependencies on /verify/start"
        cl = deps[0].dependency.__closure__
        vals = sorted(c.cell_contents for c in cl if isinstance(c.cell_contents, int))
        assert vals == [20, 3600], vals

    def test_client_key_trusts_leftmost_xff(self):
        import core
        req = SimpleNamespace(headers={"x-forwarded-for": "1.2.3.4, 10.0.0.9"}, client=None, url=SimpleNamespace(path="/api/auth/verify/start"))
        print("client_key ->", core.client_key(req))
        assert core.client_key(req).endswith(":1.2.3.4")  # documents behaviour (spoofable if ingress appends)


# ---------------------------------------------------------------- Fix 3 + 4: awaiting_bank tips & automatic pay (Stripe faked)
def _wait_booking(bid, prov_id, cust_id, cents=4000):
    return {"id": bid, "listing_title": "TEST_it17_wait", "amount_cents": cents, "tip_cents": 0, "cut_bps": 2000,
            "fee_model": "v2", "platform_fee_cents": 800, "payment_status": "paid", "payout_status": "awaiting_bank",
            "payout_cents": 3127, "status": "completed", "customer_id": cust_id, "provider_id": prov_id,
            "provider_name": "Testy", "customer_name": "Sara", "currency": "cad", "stripe_charge_id": "ch_test_fake", "timeline": []}


class TestAwaitingBankAuto:
    def _seller(self, db, acct):
        uid = str(uuid.uuid4())
        MADE["users"].append(uid)
        return uid, db.users.insert_one({"id": uid, "email": f"TEST_it17_s_{uid[:6]}@mail.utoronto.ca", "display_name": "Testy Seller",
                                          "role": "user", "stripe_account_id": acct, "stripe_dashboard_none": True,
                                          "stripe_transfers_active": False, "contact_verified": True})

    def test_tip_on_awaiting_bank_adds_payout(self):
        async def go(db, bk, promos):
            uid, ins = self._seller(db, "acct_it17_tip")
            await ins
            bid = str(uuid.uuid4()); MADE["bookings"].append(bid)
            await db.bookings.insert_one(_wait_booking(bid, uid, "cust_x"))
            b = await db.bookings.find_one({"id": bid}, {"_id": 0})
            await bk._apply_tip(b, 500, None, "cust_x")
            return await db.bookings.find_one({"id": bid}, {"_id": 0})
        out = in_proc(go)
        assert out["tip_cents"] == 500 and out["payout_cents"] == 3627 and out["payout_status"] == "awaiting_bank"

    def test_sweep_pays_when_active_and_waits_when_not(self):
        async def go(db, bk, promos):
            ready, ins1 = self._seller(db, "acct_it17_ready"); await ins1
            notready, ins2 = self._seller(db, "acct_it17_notready"); await ins2
            b1, b2 = str(uuid.uuid4()), str(uuid.uuid4()); MADE["bookings"] += [b1, b2]
            await db.bookings.insert_many([_wait_booking(b1, ready, "cust_x"), _wait_booking(b2, notready, "cust_x")])
            old = bk.STRIPE_CONFIGURED, bk.stripe.Transfer.create, bk._account_state
            calls = []

            def fake_state(acct):
                if acct == "acct_it17_ready":
                    return {"active": True, "transfers_status": "active", "requirements_due": 0}
                if acct == "acct_it17_notready":
                    return {"active": False, "transfers_status": "pending", "requirements_due": 2}
                raise bk.stripe.error.StripeError("not a test account")  # never touch real sellers
            bk.STRIPE_CONFIGURED = True
            bk.stripe.Transfer.create = lambda **kw: calls.append(kw) or SimpleNamespace(id="tr_it17")
            bk._account_state = fake_state
            try:
                await bk._sweep_waiting()
            finally:
                bk.STRIPE_CONFIGURED, bk.stripe.Transfer.create, bk._account_state = old
            return (await db.bookings.find_one({"id": b1}, {"_id": 0}), await db.bookings.find_one({"id": b2}, {"_id": 0}),
                    await db.users.find_one({"id": ready}, {"_id": 0}), calls)
        o1, o2, u, calls = in_proc(go)
        assert o1["payout_status"] == "paid_out" and o1["stripe_transfer_id"] == "tr_it17"
        assert u["stripe_transfers_active"] is True
        assert o2["payout_status"] == "awaiting_bank"
        assert [c["destination"] for c in calls] == ["acct_it17_ready"]

    def test_account_updated_webhook_pays_waiting(self):
        async def go(db, bk, promos):
            uid, ins = self._seller(db, "acct_it17_wh"); await ins
            bid = str(uuid.uuid4()); MADE["bookings"].append(bid)
            await db.bookings.insert_one(_wait_booking(bid, uid, "cust_x"))
            event = {"id": f"evt_test_it17_{SUF}", "type": "account.updated",
                     "data": {"object": {"id": "acct_it17_wh", "details_submitted": True, "charges_enabled": False, "payouts_enabled": True}}}
            old = bk.STRIPE_CONFIGURED, bk.stripe.Transfer.create, bk._account_state, bk.STRIPE_WEBHOOK_SECRET, bk.stripe.Webhook.construct_event
            bk.STRIPE_CONFIGURED, bk.STRIPE_WEBHOOK_SECRET = True, "whsec_it17"
            bk.stripe.Transfer.create = lambda **kw: SimpleNamespace(id="tr_it17_wh")
            bk._account_state = lambda a: {"active": a == "acct_it17_wh", "transfers_status": "active", "requirements_due": 0}
            bk.stripe.Webhook.construct_event = lambda p, s, k: event

            async def body():
                return b"{}"
            try:
                res = await bk.stripe_webhook(SimpleNamespace(body=body, headers={"stripe-signature": "t=1,v1=x"}))
            finally:
                (bk.STRIPE_CONFIGURED, bk.stripe.Transfer.create, bk._account_state, bk.STRIPE_WEBHOOK_SECRET,
                 bk.stripe.Webhook.construct_event) = old
            return res, await db.bookings.find_one({"id": bid}, {"_id": 0}), await db.users.find_one({"id": uid}, {"_id": 0})
        res, b, u = in_proc(go)
        assert res["received"] is True
        assert b["payout_status"] == "paid_out" and b["stripe_transfer_id"] == "tr_it17_wh"
        assert u["stripe_transfers_active"] is True and u["stripe_details_submitted"] is True
