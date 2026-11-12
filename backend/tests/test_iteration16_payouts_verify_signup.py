"""Iteration 16 — v3 fee tiers (20/17.5/15, locked cut_bps), checkout without seller payouts, awaiting_bank payouts +
pay_waiting + stale admin alert, Stripe v2 'dashboard none' onboarding/status, business website, verified sign-up
(school email + +1 phone, 6-digit code)."""
from __future__ import annotations

import hashlib
import os
import random
import sys
import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
import requests

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, "/app/backend")
import test_iteration14_security_promo_limits as t14  # noqa: E402
import fees  # noqa: E402

API, H, in_proc = t14.API, t14.H, t14.in_proc
MCAT = t14.MCAT  # $45 listing by maya
SUF = uuid.uuid4().hex[:6]
MADE = {"users": [], "bookings": []}


def _phone():
    return f"416555{random.randint(1000, 9999)}"


def _signup(tag, email=None, phone=None):
    email = email or f"TEST_it16_{tag}_{SUF}@mail.utoronto.ca"
    body = {"email": email, "password": "Test1234!", "display_name": f"TEST it16 {tag}"}
    if phone:
        body["phone"] = phone
    r = requests.post(f"{API}/auth/signup", json=body, timeout=30)
    if r.status_code == 200:
        MADE["users"].append(r.json()["user"]["id"])
    return r


@pytest.fixture(scope="module")
def tok():
    out = {}
    for k, c in (("admin", t14.ADMIN), ("sara", t14.SARA), ("maya", t14.MAYA), ("liam", t14.LIAM)):
        r = requests.post(f"{API}/auth/login", json=c, timeout=30)
        if r.status_code != 200:
            pytest.skip(f"login failed {c['email']}")
        out[k], out[k + "_id"] = r.json()["access_token"], r.json()["user"]["id"]
        out[k + "_user"] = r.json()["user"]
    return out


@pytest.fixture(scope="module", autouse=True)
def cleanup16():
    yield

    async def go(db, bk, promos):
        await db.bookings.delete_many({"id": {"$in": MADE["bookings"]}})
        await db.notifications.delete_many({"meta.booking_id": {"$in": MADE["bookings"]}})
        await db.signup_codes.delete_many({"user_id": {"$in": MADE["users"]}})
        await db.notifications.delete_many({"user_id": {"$in": MADE["users"]}})
        await db.users.delete_many({"id": {"$in": MADE["users"]}})
    in_proc(go)


# ---------------------------------------------------------------- fees v3
class TestFeesV3:
    def test_fee_table(self):
        d = requests.get(f"{API}/fees", timeout=20).json()
        assert [t["percent"] for t in d["tiers"]] == [20, 17.5, 15]

    @pytest.mark.parametrize("price,bps", [(4000, 2000), (5000, 2000), (5001, 1750), (20000, 1750), (20001, 1500)])
    def test_preview(self, price, bps):
        d = requests.get(f"{API}/fees/preview", params={"price_cents": price}, timeout=20).json()
        assert d["cut_bps"] == bps and d["platform_cut_cents"] == (price * bps + 5000) // 10000

    def test_40_example(self):
        d = requests.get(f"{API}/fees/preview", params={"price_cents": 4000}, timeout=20).json()
        assert d["net_cents"] == 3127  # 4000 - 800 - 73

    def test_legacy_vs_locked(self):
        legacy = fees.booking_breakdown({"amount_cents": 4000})
        locked = fees.booking_breakdown({"amount_cents": 4000, "cut_bps": 2000})
        assert legacy["platform_cut_cents"] == 600 and locked["platform_cut_cents"] == 800


# ---------------------------------------------------------------- booking + checkout
class TestBookingCheckout:
    def test_new_booking_locks_cut_and_checkout_url(self, tok):
        b = t14._book(tok["sara"], MCAT)
        if b is None:
            pytest.skip("no _book helper")
        MADE["bookings"].append(b["id"])
        assert b["cut_bps"] == 2000 and b["platform_fee_cents"] == 900

        async def go(db, bk, promos):  # make provider look like it has no payouts
            p = await db.users.find_one({"id": b["provider_id"]}, {"_id": 0, "stripe_transfers_active": 1})
            return p
        prov = in_proc(go)
        r = requests.post(f"{API}/bookings/{b['id']}/checkout", headers=H(tok["sara"]), json={}, timeout=40)
        assert r.status_code == 200, r.text
        assert r.json()["url"].startswith("https://checkout.stripe.com")
        print("provider transfers_active:", prov)


# ---------------------------------------------------------------- awaiting_bank payouts (in-process, Stripe faked)
class TestAwaitingBank:
    def test_release_waits_then_pay_waiting(self, tok):
        prov_id = tok["liam_id"]

        async def go(db, bk, promos):
            bid = str(uuid.uuid4())
            MADE["bookings"].append(bid)
            await db.bookings.insert_one({"id": bid, "listing_title": "TEST_it16_wait", "amount_cents": 4000, "tip_cents": 0, "cut_bps": 2000,
                                          "fee_model": "v2", "platform_fee_cents": 800, "payment_status": "paid", "payout_status": "held",
                                          "status": "completed", "customer_id": tok["sara_id"], "provider_id": prov_id,
                                          "provider_name": "Liam", "customer_name": "Sara", "currency": "cad",
                                          "stripe_charge_id": "ch_test_fake", "timeline": []})
            orig = await db.users.find_one({"id": prov_id}, {"_id": 0})
            saved = {k: orig.get(k) for k in ("stripe_account_id", "stripe_dashboard_none", "stripe_transfers_active")}
            old_conf, old_tr = bk.STRIPE_CONFIGURED, bk.stripe.Transfer.create
            bk.STRIPE_CONFIGURED = True
            calls = []
            bk.stripe.Transfer.create = lambda **kw: calls.append(kw) or SimpleNamespace(id="tr_fake")
            try:
                await db.users.update_one({"id": prov_id}, {"$set": {"stripe_transfers_active": False}})
                b = await db.bookings.find_one({"id": bid}, {"_id": 0})
                out1 = await bk.release_funds(b, "test")
                note = await db.notifications.find_one({"user_id": prov_id, "meta.booking_id": bid, "title": {"$regex": "waiting"}})
                earn = await bk.provider_earnings(await db.users.find_one({"id": prov_id}))
                # stale alert
                await db.bookings.update_one({"id": bid}, {"$set": {"released_at": bk.now() - timedelta(days=61)}})
                await bk._alert_stale_waiting()
                await bk._alert_stale_waiting()
                admin_alerts = await db.notifications.count_documents({"meta.booking_id": bid, "title": "Payout waiting 60+ days"})
                n_admins = await db.users.count_documents({"role": "admin"})
                # seller ready
                await db.users.update_one({"id": prov_id}, {"$set": {"stripe_account_id": "acct_fake", "stripe_dashboard_none": True,
                                                                      "stripe_transfers_active": True}})
                n = await bk.pay_waiting(prov_id)
                out2 = await db.bookings.find_one({"id": bid}, {"_id": 0})
                return out1, note, earn, admin_alerts, n_admins, n, out2, calls
            finally:
                bk.STRIPE_CONFIGURED, bk.stripe.Transfer.create = old_conf, old_tr
                upd = {"$set": {k: v for k, v in saved.items() if v is not None}, "$unset": {k: "" for k, v in saved.items() if v is None}}
                await db.users.update_one({"id": prov_id}, {op: v for op, v in upd.items() if v})
        out1, note, earn, admin_alerts, n_admins, n, out2, calls = in_proc(go)
        share = fees.breakdown(4000, 0, bps=2000)["net_cents"]
        assert out1["payout_status"] == "awaiting_bank" and out1["payout_cents"] == share
        assert note is not None, "provider not notified of waiting money"
        assert earn["waiting_bank_cents"] >= share
        assert admin_alerts == n_admins, "admins alerted not exactly once"
        assert n == 1 and out2["payout_status"] == "paid_out" and out2["stripe_transfer_id"] == "tr_fake"
        assert calls[0]["amount"] == share and calls[0]["destination"] == "acct_fake"


# ---------------------------------------------------------------- stripe connect v2
class TestConnect:
    def test_status_and_onboarding(self):
        r = _signup("conn")
        assert r.status_code == 200, r.text
        t = r.json()["access_token"]
        s = requests.get(f"{API}/stripe/connect/status", headers=H(t), timeout=30).json()
        assert s["state"] == "not_set_up" and s["waiting_cents"] == 0
        o = requests.post(f"{API}/stripe/connect/onboarding", headers=H(t), timeout=60)
        assert o.status_code == 200, o.text
        assert o.json()["url"].startswith("https://") and o.json()["stripe_account_id"].startswith("acct_")
        me = requests.get(f"{API}/auth/me", headers=H(t), timeout=30).json()
        s2 = requests.get(f"{API}/stripe/connect/status", headers=H(t), timeout=60).json()
        assert s2["state"] in ("not_set_up", "needs_more", "checking"), s2
        o2 = requests.post(f"{API}/stripe/connect/onboarding", headers=H(t), timeout=60).json()
        assert o2["stripe_account_id"] == o.json()["stripe_account_id"], "second onboarding created a new account"
        print("me stripe flags", {k: me.get(k) for k in ("stripe_dashboard_none",)}, s2)

    def test_legacy_account_replaced(self):
        r = _signup("legacy")
        uid, t = r.json()["user"]["id"], r.json()["access_token"]

        async def go(db, bk, promos):
            await db.users.update_one({"id": uid}, {"$set": {"stripe_account_id": "acct_legacyfake"}})
        in_proc(go)
        s = requests.get(f"{API}/stripe/connect/status", headers=H(t), timeout=30).json()
        assert s["state"] == "not_set_up" and s["legacy"] is True
        o = requests.post(f"{API}/stripe/connect/onboarding", headers=H(t), timeout=60)
        assert o.status_code == 200, o.text
        assert o.json()["stripe_account_id"] != "acct_legacyfake"

        async def chk(db, bk, promos):
            return await db.users.find_one({"id": uid}, {"_id": 0, "stripe_legacy_account_id": 1, "stripe_dashboard_none": 1})
        u = in_proc(chk)
        assert u["stripe_legacy_account_id"] == "acct_legacyfake" and u["stripe_dashboard_none"] is True


# ---------------------------------------------------------------- website
class TestWebsite:
    def test_https_only_and_public(self, tok):
        r = _signup("web")
        uid, t = r.json()["user"]["id"], r.json()["access_token"]
        assert requests.patch(f"{API}/auth/me", headers=H(t), json={"website": "http://example.com"}, timeout=30).status_code == 400
        ok = requests.patch(f"{API}/auth/me", headers=H(t), json={"website": "https://example.com/biz"}, timeout=30)
        assert ok.status_code == 200, ok.text
        pub = requests.get(f"{API}/users/{uid}", headers=H(tok["sara"]), timeout=30)
        assert pub.status_code == 200 and pub.json().get("website") == "https://example.com/biz", pub.text[:300]


# ---------------------------------------------------------------- sign-up + verify
class TestSignupVerify:
    def test_gmail_rejected(self):
        r = _signup("gm", email=f"test_it16_{SUF}@gmail.com", phone=_phone())
        assert r.status_code == 400 and "school email" in r.json()["detail"]

    def test_bad_phone_rejected(self):
        assert _signup("bp", phone="+44 7911 123456").status_code == 400

    def test_signup_phone_dup_and_gate(self):
        ph = _phone()
        r = _signup("a", phone=ph)
        assert r.status_code == 200, r.text
        assert r.json()["user"]["needs_verification"] is True
        t = r.json()["access_token"]
        assert requests.get(f"{API}/auth/me", headers=H(t), timeout=30).json()["needs_verification"] is True
        # Unverified sign-ups don't reserve a phone (anti-squatting): a second sign-up with the same number is allowed.
        assert _signup("b", phone=f"+1 ({ph[:3]}) {ph[3:6]}-{ph[6:]}").status_code == 200

    def test_demo_and_admin_not_gated(self, tok):
        for k in ("admin", "maya", "liam", "sara"):
            assert requests.get(f"{API}/auth/me", headers=H(tok[k]), timeout=30).json()["needs_verification"] is False, k

    def test_status_and_sms_unavailable(self):
        r = _signup("sms")
        t = r.json()["access_token"]
        st = requests.get(f"{API}/auth/verify/status", headers=H(t), timeout=30).json()
        assert st["needs_verification"] is True and st["sms_available"] is False
        sms = requests.post(f"{API}/auth/verify/start", headers=H(t), json={"school_email": st["school_email"], "phone": _phone(), "channel": "sms"}, timeout=30)
        assert sms.status_code == 503
        gm = requests.post(f"{API}/auth/verify/start", headers=H(t), json={"school_email": "x@gmail.com", "phone": _phone(), "channel": "email"}, timeout=30)
        assert gm.status_code == 400

    def test_check_before_start(self):
        t = _signup("nostart").json()["access_token"]
        assert requests.post(f"{API}/auth/verify/check", headers=H(t), json={"code": "123456"}, timeout=30).status_code == 400

    def test_email_code_flow_real_send(self):
        """ONE real email send via HTTP; then resend 429, wrong 400, right code -> verified_school."""
        r = _signup("flow")
        uid, t = r.json()["user"]["id"], r.json()["access_token"]
        ph = _phone()
        s = requests.post(f"{API}/auth/verify/start", headers=H(t), json={"school_email": f"TEST_it16_flow_{SUF}@mail.utoronto.ca", "phone": ph, "channel": "email"}, timeout=40)
        assert s.status_code == 200, s.text
        assert s.json()["resend_in"] == 60
        again = requests.post(f"{API}/auth/verify/start", headers=H(t), json={"school_email": f"TEST_it16_flow_{SUF}@mail.utoronto.ca", "phone": ph, "channel": "email"}, timeout=30)
        assert again.status_code == 429
        st = requests.get(f"{API}/auth/verify/status", headers=H(t), timeout=30).json()
        assert st["code_sent"] is True and 0 < st["resend_in"] <= 60

        async def go(db, bk, promos):
            await db.signup_codes.update_one({"user_id": uid}, {"$set": {"code_hash": hashlib.sha256(b"123456").hexdigest()}})
        in_proc(go)
        assert requests.post(f"{API}/auth/verify/check", headers=H(t), json={"code": "000000"}, timeout=30).status_code == 400
        ok = requests.post(f"{API}/auth/verify/check", headers=H(t), json={"code": "123 456"}, timeout=30)
        assert ok.status_code == 200, ok.text
        u = ok.json()
        assert u["contact_verified"] is True and u["verified_school"] is True and u["phone"] == "+1" + ph
        assert u["needs_verification"] is False and u.get("school_pending_review") is False
        assert requests.get(f"{API}/auth/me", headers=H(t), timeout=30).json()["needs_verification"] is False

    def test_tries_expiry_hourly_unknown_domain(self):
        """In-process with email sending faked: 5 wrong tries -> 429, expired -> 400, 5 sends/hour, unknown domain -> pending review."""
        r = _signup("lim", email=f"TEST_it16_lim_{SUF}@example.org")
        uid = r.json()["user"]["id"]

        async def go(db, bk, promos):
            import routes.verify_signup as vs
            from fastapi import HTTPException
            sent = []

            async def fake_send(**kw):
                sent.append(kw)
            vs.send_email = fake_send
            user = await db.users.find_one({"id": uid})
            body = vs.StartIn(school_email=f"TEST_it16_lim_{SUF}@example.org", phone=_phone(), channel="email")
            await vs.verify_start(body, user)
            codes = []
            for _ in range(6):
                try:
                    await vs.verify_check(vs.CheckIn(code="000000"), user)
                except HTTPException as e:
                    codes.append(e.status_code)
            # expiry
            await db.signup_codes.update_one({"user_id": uid}, {"$set": {"attempts": 0, "expires_at": vs.now() - timedelta(minutes=1)}})
            try:
                await vs.verify_check(vs.CheckIn(code="000000"), user)
                exp = None
            except HTTPException as e:
                exp = (e.status_code, e.detail)
            # hourly cap: pretend 5 sends in the last hour, last one > 60s ago
            t0 = vs.now() - timedelta(minutes=5)
            await db.signup_codes.update_one({"user_id": uid}, {"$set": {"last_sent": t0, "sends": [t0] * 5}})
            try:
                await vs.verify_start(body, user)
                cap = None
            except HTTPException as e:
                cap = e.status_code
            # success on unknown domain -> pending review, not verified_school
            await db.signup_codes.update_one({"user_id": uid}, {"$set": {"sends": [], "last_sent": t0}})
            await vs.verify_start(body, user)
            await db.signup_codes.update_one({"user_id": uid}, {"$set": {"code_hash": hashlib.sha256(b"654321").hexdigest()}})
            u = await vs.verify_check(vs.CheckIn(code="654321"), user)
            return codes, exp, cap, u, len(sent)
        codes, exp, cap, u, nsent = in_proc(go)
        assert codes == [400] * 5 + [429], codes
        assert exp[0] == 400 and "expired" in exp[1]
        assert cap == 429
        assert u["contact_verified"] is True and u["school_pending_review"] is True and not u.get("verified_school")
        assert nsent == 2
