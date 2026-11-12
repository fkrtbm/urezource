"""Iteration 19: retest of fixes after iteration 18 — discount_cap v4, payments config pk, 409 payment/Pro errors,
boosted listings in the feed, pending_payouts visibility, destination-charge release → manual payouts (Stripe faked in-process)."""
from __future__ import annotations

import os
import sys
import uuid
from datetime import timedelta

import pytest
import requests

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, "/app/backend")
import test_iteration14_security_promo_limits as t14  # noqa: E402

API, H, in_proc = t14.API, t14.H, t14.in_proc
SUF = uuid.uuid4().hex[:6]
MADE = {"users": [], "listings": [], "bookings": [], "payouts": []}
S: dict = {}


def _signup(tag):
    r = requests.post(f"{API}/auth/signup", json={"email": f"test_it19_{tag}_{SUF}@mail.utoronto.ca", "password": "Test1234!",
                                                  "display_name": f"TEST it19 {tag}"}, timeout=30)
    assert r.status_code == 200, r.text
    uid = r.json()["user"]["id"]
    MADE["users"].append(uid)

    async def go(db, bk, promos):
        await db.users.update_one({"id": uid}, {"$set": {"created_at": bk.now() - timedelta(days=60), "verified_school": True, "contact_verified": True},
                                                  "$unset": {"stripe_account_id": "", "stripe_dashboard_none": "", "stripe_transfers_active": ""}})
    in_proc(go)
    return r.json()["access_token"], uid


def _set_ready(uid, ready=True):
    async def go(db, bk, promos):
        await db.users.update_one({"id": uid}, {"$set": {"stripe_account_id": f"acct_fake_{SUF}", "stripe_dashboard_none": True,
                                                        "stripe_transfers_active": ready}})
    in_proc(go)


def _listing(tok, price, ltype="service", title="Calc"):
    r = requests.post(f"{API}/listings", headers=H(tok), json={"title": f"TEST_it19 {title} {SUF}", "description": "Test listing iteration 19",
                                                               "category_slug": "tutoring", "listing_type": ltype, "price_cents": price}, timeout=30)
    if r.status_code == 200:
        MADE["listings"].append(r.json()["id"])
    return r


@pytest.fixture(scope="module", autouse=True)
def setup19():
    S["sel_tok"], S["sel"] = _signup("seller")
    S["buy_tok"], S["buy"] = _signup("buyer")
    r = requests.post(f"{API}/auth/login", json=t14.ADMIN, timeout=30)
    S["adm_tok"] = r.json().get("access_token") if r.status_code == 200 else None
    yield

    async def go(db, bk, promos):
        await db.bookings.delete_many({"id": {"$in": MADE["bookings"]}})
        await db.listings.delete_many({"id": {"$in": MADE["listings"]}})
        await db.payouts.delete_many({"id": {"$in": MADE["payouts"]}})
        await db.payouts.delete_many({"user_id": {"$in": MADE["users"]}})
        await db.notifications.delete_many({"user_id": {"$in": MADE["users"]}})
        await db.signup_codes.delete_many({"user_id": {"$in": MADE["users"]}})
        await db.users.delete_many({"id": {"$in": MADE["users"]}})
    in_proc(go)


# ---------------------------------------------------------------- fees.discount_cap v4
class TestDiscountCap:
    def test_service_50_cap_721(self):
        import fees
        b = {"amount_cents": 5000, **fees.v4_fees(5000, "service")}
        assert fees.discount_cap(b) == 721  # 150+750 − (5150*2.9%+30 = 179)

    def test_rental_includes_protection(self):
        import fees
        b = {"amount_cents": 2000, **fees.v4_fees(2000, "rental")}  # fee 300 + prot 150 − proc(2210)=94
        assert fees.discount_cap(b) == 300 + 150 - fees.processing_fee(2000 + 60 + 150)


# ---------------------------------------------------------------- payments config
class TestPaymentsConfig:
    def test_pk_test(self):
        d = requests.get(f"{API}/payments/config", timeout=20).json()
        assert d["publishable_key"].startswith("pk_test_") and d["configured"] is True


# ---------------------------------------------------------------- listing visibility
class TestListingVisibility:
    def test_pending_payouts_visibility(self):
        r = _listing(S["sel_tok"], 3000, title="Draft")
        assert r.status_code == 200 and r.json()["status"] == "pending_payouts", r.text
        lid = r.json()["id"]
        assert requests.get(f"{API}/listings/{lid}", timeout=20).status_code == 404
        assert requests.get(f"{API}/listings/{lid}", headers=H(S["buy_tok"]), timeout=20).status_code == 404
        own = requests.get(f"{API}/listings/{lid}", headers=H(S["sel_tok"]), timeout=20)
        assert own.status_code == 200 and own.json()["id"] == lid
        if S["adm_tok"]:
            assert requests.get(f"{API}/listings/{lid}", headers=H(S["adm_tok"]), timeout=20).status_code == 200

    def test_old_boosted_listing_in_feed(self):
        _set_ready(S["sel"])
        r = _listing(S["sel_tok"], 2500, title="OldBoosted")
        assert r.status_code == 200 and r.json()["status"] == "active", r.text
        lid_b = r.json()["id"]
        r2 = _listing(S["sel_tok"], 2500, title="OldPlain")
        lid_p = r2.json()["id"]
        filler = [str(uuid.uuid4()) for _ in range(305)]
        MADE["listings"].extend(filler)

        async def go(db, bk, promos):
            base = await db.listings.find_one({"id": lid_p}, {"_id": 0})
            old = bk.now() - timedelta(days=3650)
            await db.listings.update_one({"id": lid_b}, {"$set": {"created_at": old, "boosted_until": bk.now() + timedelta(days=3), "is_boosted": True}})
            await db.listings.update_one({"id": lid_p}, {"$set": {"created_at": old}})
            await db.listings.insert_many([{**base, "id": f, "title": f"TEST_it19 filler {i}", "created_at": bk.now() - timedelta(minutes=i)}
                                           for i, f in enumerate(filler)])
        in_proc(go)
        ids = [x["id"] for x in requests.get(f"{API}/listings", params={"limit": 100}, timeout=40).json()]
        assert lid_b in ids
        assert lid_p not in ids  # proves the 300 cut applies
        _set_ready(S["sel"], False)

        async def rm(db, bk, promos):
            await db.listings.delete_many({"id": {"$in": filler}})
        in_proc(rm)


# ---------------------------------------------------------------- Stripe error codes
class TestStripeErrorCodes:
    def test_payment_start_409(self):
        _set_ready(S["sel"])
        r = _listing(S["sel_tok"], 4000, title="Pay409")
        lid = r.json()["id"]

        async def avail(db, bk, promos):
            await db.listings.update_one({"id": lid}, {"$set": {"availability": None, "slot_minutes": None}})
        in_proc(avail)
        b = requests.post(f"{API}/bookings", headers=H(S["buy_tok"]), json={"listing_id": lid, "notes": "TEST_it19"}, timeout=30)
        if b.status_code != 200:
            pytest.skip(f"booking not created: {b.text}")
        MADE["bookings"].append(b.json()["id"])
        S["bid"] = b.json()["id"]
        for ep in ("payment-sheet", "checkout"):
            p = requests.post(f"{API}/bookings/{S['bid']}/{ep}", headers=H(S["buy_tok"]), json={}, timeout=40)
            assert p.status_code == 409, (ep, p.status_code, p.text[:200])
            assert p.json()["detail"].startswith("Couldn't start payment"), p.text

    def test_pro_sync_and_cancel_409(self):
        async def go(db, bk, promos):
            await db.users.update_one({"id": S["buy"]}, {"$set": {"stripe_customer_id": f"cus_fake_{SUF}", "stripe_subscription_id": f"sub_fake_{SUF}"}})
        in_proc(go)
        s = requests.post(f"{API}/billing/pro/sync", headers=H(S["buy_tok"]), timeout=30)
        assert s.status_code == 409 and "Pro status" in s.json()["detail"], s.text[:200]
        c = requests.post(f"{API}/billing/pro/cancel", headers=H(S["buy_tok"]), timeout=30)
        assert c.status_code == 409 and "Pro subscription" in c.json()["detail"], c.text[:200]


# ---------------------------------------------------------------- destination charge release → manual payout
class TestDestinationPayouts:
    def test_release_flush_and_manual_schedule(self):
        cap = {"payouts": [], "modify": []}

        async def go(db, bk, promos):
            pid, bid = S["sel"], str(uuid.uuid4())
            MADE["bookings"].append(bid)
            await db.users.update_one({"id": pid}, {"$set": {"stripe_account_id": f"acct_fake_{SUF}", "stripe_dashboard_none": True,
                                                            "stripe_transfers_active": True, "released_unpaid_cents": 0},
                                                   "$unset": {"payout_schedule_manual": ""}})
            await db.bookings.insert_one({"id": bid, "provider_id": pid, "customer_id": S["buy"], "listing_id": "x", "listing_title": "TEST_it19 dest",
                                          "status": "completed", "payment_status": "paid", "payout_status": "held", "amount_cents": 5000,
                                          "tip_cents": 0, "currency": "cad", "fee_model": "v4", "cut_bps": 1800, "buyer_fee_cents": 150,
                                          "seller_fee_cents": 750, "protection_cents": 0, "destination_charge": True,
                                          "stripe_charge_id": "ch_fake19", "history": [], "created_at": bk.now()})
            avail = {"v": 3000}
            o_bal, o_pay, o_mod, o_tr = bk.stripe.Balance.retrieve, bk.stripe.Payout.create, bk.stripe.Account.modify, bk.stripe.Transfer.create
            bk.stripe.Balance.retrieve = lambda **kw: type("B", (), {"available": [type("A", (), {"amount": avail["v"], "currency": "cad"})()]})()

            def pay(**kw):
                cap["payouts"].append(kw)
                return type("P", (), {"id": f"po_fake_{len(cap['payouts'])}", "status": "pending"})()
            bk.stripe.Payout.create = pay
            bk.stripe.Account.modify = lambda acct, **kw: cap["modify"].append((acct, kw))

            def no_tr(**kw):
                raise AssertionError("Transfer must not be created for destination charges")
            bk.stripe.Transfer.create = no_tr
            try:
                rel = await bk.release_funds(await db.bookings.find_one({"id": bid}, {"_id": 0}))
                cap["after1"] = (await db.users.find_one({"id": pid}))["released_unpaid_cents"]
                avail["v"] = 10000
                cap["flush2"] = await bk.flush_payouts(pid)
                cap["after2"] = (await db.users.find_one({"id": pid}))["released_unpaid_cents"]
                u = await db.users.find_one({"id": pid})
                await bk.ensure_manual_payouts(u)
                u = await db.users.find_one({"id": pid})
                cap["flag"] = u.get("payout_schedule_manual")
                await bk.ensure_manual_payouts(u)
            finally:
                bk.stripe.Balance.retrieve, bk.stripe.Payout.create, bk.stripe.Account.modify, bk.stripe.Transfer.create = o_bal, o_pay, o_mod, o_tr
                await db.users.update_one({"id": pid}, {"$set": {"stripe_transfers_active": False}})
            return rel
        rel = in_proc(go)
        assert rel["payout_status"] == "paid_out" and rel["payout_cents"] == 4250
        assert cap["payouts"][0]["amount"] == 3000 and cap["payouts"][0]["stripe_account"] == f"acct_fake_{SUF}"
        assert cap["after1"] == 1250
        assert cap["flush2"] == 1250 and cap["payouts"][1]["amount"] == 1250 and cap["after2"] == 0
        assert len(cap["modify"]) == 1 and cap["modify"][0][1]["settings"]["payouts"]["schedule"]["interval"] == "manual"
        assert cap["flag"] is True
