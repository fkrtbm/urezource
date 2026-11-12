"""Iteration 18: fee model v4 (category rates, 3% buyer service fee, rental protection), payout gating of listings
(pending_payouts drafts), destination charges (payment sheet / checkout / paid_by_intent / release / refund),
uRezource Pro billing and listing boosts. Real Stripe test key for Checkout/PI creation; destination calls faked in-process."""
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
MADE = {"users": [], "listings": [], "bookings": [], "boosts": []}
S: dict = {}


def _signup(tag):
    r = requests.post(f"{API}/auth/signup", json={"email": f"test_it18_{tag}_{SUF}@mail.utoronto.ca", "password": "Test1234!",
                                                  "display_name": f"TEST it18 {tag}"}, timeout=30)
    assert r.status_code == 200, r.text
    uid = r.json()["user"]["id"]
    MADE["users"].append(uid)

    async def go(db, bk, promos):  # aged + verified so new-account limits don't interfere
        await db.users.update_one({"id": uid}, {"$set": {"created_at": bk.now() - timedelta(days=60), "verified_school": True, "contact_verified": True},
                                                  "$unset": {"stripe_account_id": "", "stripe_dashboard_none": "", "stripe_transfers_active": ""}})
    in_proc(go)
    return r.json()["access_token"], uid


def _set_ready(uid, ready=True):
    async def go(db, bk, promos):
        await db.users.update_one({"id": uid}, {"$set": {"stripe_account_id": f"acct_fake_{SUF}", "stripe_dashboard_none": True,
                                                        "stripe_transfers_active": ready}})
    in_proc(go)


def _listing(tok, price, ltype="service", title="Calc tutoring"):
    r = requests.post(f"{API}/listings", headers=H(tok), json={"title": f"TEST_it18 {title} {SUF}", "description": "Test listing for fees v4",
                                                               "category_slug": "tutoring", "listing_type": ltype, "price_cents": price}, timeout=30)
    if r.status_code == 200:
        MADE["listings"].append(r.json()["id"])
    return r


def _book(tok, lid, **extra):
    r = requests.post(f"{API}/bookings", headers=H(tok), json={"listing_id": lid, "notes": "TEST_it18", **extra}, timeout=30)
    if r.status_code == 200:
        MADE["bookings"].append(r.json()["id"])
    return r


@pytest.fixture(scope="module", autouse=True)
def setup18():
    S["sel_tok"], S["sel"] = _signup("seller")
    S["buy_tok"], S["buy"] = _signup("buyer")
    yield

    async def go(db, bk, promos):
        await db.bookings.delete_many({"id": {"$in": MADE["bookings"]}})
        await db.listings.delete_many({"id": {"$in": MADE["listings"]}})
        await db.boosts.delete_many({"listing_id": {"$in": MADE["listings"]}})
        await db.notifications.delete_many({"user_id": {"$in": MADE["users"]}})
        await db.signup_codes.delete_many({"user_id": {"$in": MADE["users"]}})
        await db.users.delete_many({"id": {"$in": MADE["users"]}})
    in_proc(go)


# ---------------------------------------------------------------- fees v4 math
class TestFeesV4:
    @pytest.mark.parametrize("ltype,pro,buyer,seller,prot,total,net,app", [
        ("service", False, 150, 750, 0, 5150, 4250, 900),
        ("rental", False, 150, 600, 150, 5300, 4400, 900),
        ("guide", False, 150, 850, 0, 5150, 4150, 1000),
        ("service", True, 150, 250, 0, 5150, 4750, 400),
        ("rental", True, 150, 250, 150, 5300, 4750, 550),
    ])
    def test_preview(self, ltype, pro, buyer, seller, prot, total, net, app):
        r = requests.get(f"{API}/fees/preview", params={"price_cents": 5000, "listing_type": ltype, "pro": str(pro).lower()}, timeout=20)
        assert r.status_code == 200
        d = r.json()
        assert (d["buyer_fee_cents"], d["seller_fee_cents"], d["protection_cents"], d["total_cents"], d["net_cents"], d["application_fee_cents"]) \
            == (buyer, seller, prot, total, net, app), d
        assert d["fee_model"] == "v4"

    def test_discount_cap_and_free(self):
        import fees
        q = fees.v4_quote(5000, "service", discount_cents=5000)
        assert q["discount_cents"] == 900 and q["application_fee_cents"] == 0 and q["net_cents"] == 4250
        # cap keeps uRezource above Stripe processing: 900 fee − (2.9% × 5150 + 30¢ = 179) = 721
        assert fees.discount_cap({"fee_model": "v4", "buyer_fee_cents": 150, "seller_fee_cents": 750, "amount_cents": 5000}) == 721
        f = fees.v4_quote(0, "rental")
        assert f["protection_cents"] == 0 and f["total_cents"] == 0

    def test_fee_table(self):
        d = requests.get(f"{API}/fees", timeout=20).json()
        assert {c["listing_type"]: c["percent"] for c in d["categories"]} == {"guide": 20, "service": 18, "rental": 15}
        assert d["pro_percent"] == 8 and d["buyer_percent"] == 3 and d["protection_cents"] == 150


# ---------------------------------------------------------------- listing gating
class TestListingGating:
    def test_unready_paid_listing_is_draft_hidden(self):
        r = _listing(S["sel_tok"], 5000)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "pending_payouts"
        S["draft1"] = r.json()["id"]
        feed = requests.get(f"{API}/listings", params={"q": f"it18 Calc tutoring {SUF}"}, timeout=20).json()
        assert S["draft1"] not in [x["id"] for x in feed]
        mine = requests.get(f"{API}/my/listings", headers=H(S["sel_tok"]), timeout=20).json()
        assert any(x["id"] == S["draft1"] and x["status"] == "pending_payouts" for x in mine)

    def test_fourth_draft_403_free_active(self):
        for i in range(2):
            assert _listing(S["sel_tok"], 3000 + i, title=f"Draft{i}").json()["status"] == "pending_payouts"
        r = _listing(S["sel_tok"], 4000, title="Draft4")
        assert r.status_code == 403, r.text
        free = _listing(S["sel_tok"], 0, title="Free help")
        assert free.status_code == 200 and free.json()["status"] == "active"

    def test_patch_cannot_force_active(self):
        r = requests.patch(f"{API}/listings/{S['draft1']}", headers=H(S["sel_tok"]), json={"status": "active"}, timeout=20)
        assert r.status_code == 200 and r.json()["status"] == "pending_payouts"

    def test_book_unready_seller_409(self):
        # force a live listing for an unready seller (e.g. payouts got disabled before sync ran)
        async def go(db, bk, promos):
            await db.listings.update_one({"id": S["draft1"]}, {"$set": {"status": "active"}})
        in_proc(go)
        r = _book(S["buy_tok"], S["draft1"])
        assert r.status_code == 409, r.text

    def test_ready_sync_publishes_drafts(self):
        _set_ready(S["sel"])

        async def go(db, bk, promos):
            await db.listings.update_one({"id": S["draft1"]}, {"$set": {"status": "pending_payouts"}})
            from routes.listings import sync_listing_visibility
            await sync_listing_visibility(S["sel"], True)
            return await db.listings.count_documents({"provider_id": S["sel"], "status": "pending_payouts"})
        assert in_proc(go) == 0
        feed = requests.get(f"{API}/listings", params={"q": f"it18 Calc tutoring {SUF}"}, timeout=20).json()
        assert S["draft1"] in [x["id"] for x in feed]


# ---------------------------------------------------------------- bookings / destination charges
class TestDestinationCharges:
    def test_ready_booking_v4_fields(self):
        r = _book(S["buy_tok"], S["draft1"])
        assert r.status_code == 200, r.text
        b = r.json()
        S["bid"] = b["id"]
        assert (b["fee_model"], b["cut_bps"], b["buyer_fee_cents"], b["seller_fee_cents"], b["protection_cents"]) == ("v4", 1800, 150, 750, 0)

    def test_payment_sheet_real_stripe_fake_acct_502(self):
        r = requests.post(f"{API}/bookings/{S['bid']}/payment-sheet", headers=H(S["buy_tok"]), json={}, timeout=40)
        assert r.status_code == 409, r.text  # Stripe rejects acct_fake destination; must not 500

    def test_sheet_and_checkout_params_inprocess(self):
        cap = {}

        async def go(db, bk, promos):
            from models import PayIn
            user = await db.users.find_one({"id": S["buy"]})
            orig_pi, orig_cs = bk.stripe.PaymentIntent.create, bk.stripe.checkout.Session.create
            bk.stripe.PaymentIntent.create = lambda **kw: cap.setdefault("pi", kw) and type("PI", (), {"id": "pi_fake18", "client_secret": "pi_fake18_secret"})()
            bk.stripe.checkout.Session.create = lambda **kw: cap.setdefault("cs", kw) and type("CS", (), {"id": "cs_fake18", "url": "https://checkout.stripe.com/x"})()
            try:
                out1 = await bk.create_payment_sheet(S["bid"], PayIn(), user)
                await db.bookings.update_one({"id": S["bid"]}, {"$set": {"stripe_pending_pi": None}})
                out2 = await bk.create_stripe_checkout(S["bid"], PayIn(tip_cents=200), user)
            finally:
                bk.stripe.PaymentIntent.create, bk.stripe.checkout.Session.create = orig_pi, orig_cs
                await db.bookings.update_one({"id": S["bid"]}, {"$set": {"stripe_checkout_session_id": None}})
            return out1, out2
        out1, out2 = in_proc(go)
        disc = int(cap["pi"]["metadata"]["discount_cents"])  # first-booking discount comes out of uRezource's fee
        assert disc <= 900 and out1["total_cents"] == 5150 - disc and cap["pi"]["amount"] == 5150 - disc
        assert cap["pi"]["transfer_data"]["destination"] == f"acct_fake_{SUF}" and cap["pi"]["application_fee_amount"] == 900 - disc
        S["disc"] = disc
        pid = cap["cs"]["payment_intent_data"]
        assert pid["transfer_data"]["destination"] == f"acct_fake_{SUF}" and pid["application_fee_amount"] == 900 - disc
        assert sum(i["price_data"]["unit_amount"] for i in cap["cs"]["line_items"]) == 5350 - disc  # 5000 + 150 + tip 200
        assert pid["application_fee_amount"] + 4250 + 200 == 5350 - disc  # seller gets price - seller fee + tip

    def test_paid_by_intent_release_refund(self):
        cap = {"transfer": 0}

        async def go(db, bk, promos):
            await db.bookings.update_one({"id": S["bid"]}, {"$set": {"stripe_pending_pi": "pi_fake18"}})
            orig_rcpt = bk.send_booking_receipt

            async def noop(*a, **k):
                return None
            bk.send_booking_receipt = noop
            pi = {"id": "pi_fake18", "status": "succeeded", "latest_charge": "ch_fake18", "transfer_data": {"destination": f"acct_fake_{SUF}"},
                  "metadata": {"booking_id": S["bid"], "kind": "booking", "tip_cents": "0", "discount_cents": "0"}}
            o_tr, o_rf = bk.stripe.Transfer.create, bk.stripe.Refund.create

            def tr(**kw):
                cap["transfer"] += 1
                return type("T", (), {"id": "tr_x"})()
            bk.stripe.Transfer.create = tr
            bk.stripe.Refund.create = lambda **kw: cap.setdefault("refund", kw) and type("R", (), {"id": "re_fake"})()
            try:
                await bk._paid_by_intent(pi, None)
                paid = await db.bookings.find_one({"id": S["bid"]}, {"_id": 0})
                rel = await bk.release_funds(paid)
                await bk.refund_funds(rel, 1000)
            finally:
                bk.send_booking_receipt, bk.stripe.Transfer.create, bk.stripe.Refund.create = orig_rcpt, o_tr, o_rf
            return paid, rel
        paid, rel = in_proc(go)
        assert paid["payment_status"] == "paid" and paid["destination_charge"] is True
        assert rel["payout_status"] == "paid_out" and cap["transfer"] == 0 and rel["payout_cents"] == 4250
        assert cap["refund"]["reverse_transfer"] is True and cap["refund"]["refund_application_fee"] is True


# ---------------------------------------------------------------- Pro + boosts
class TestProAndBoosts:
    def test_pro_status_free_and_checkout_url(self):
        d = requests.get(f"{API}/billing/pro", headers=H(S["sel_tok"]), timeout=20).json()
        assert d["tier"] == "free" and d["is_pro"] is False and d["price_cents"] == 799
        r = requests.post(f"{API}/billing/pro/checkout", headers=H(S["sel_tok"]), timeout=40)
        assert r.status_code == 200, r.text
        assert r.json()["url"].startswith("https://checkout.stripe.com/")

    def test_apply_subscription_pro_rate(self):
        async def go(db, bk, promos):
            from routes.billing import apply_subscription
            await apply_subscription({"id": "sub_fake18", "status": "active", "metadata": {"user_id": S["sel"]}, "current_period_end": 1900000000})
            return await db.listings.count_documents({"provider_id": S["sel"], "provider_pro": False})
        assert in_proc(go) == 0
        assert requests.get(f"{API}/billing/pro", headers=H(S["sel_tok"]), timeout=20).json()["is_pro"] is True
        assert requests.get(f"{API}/users/{S['sel']}", timeout=20).json()["is_pro"] is True
        r = _book(S["buy_tok"], S["draft1"])
        assert r.status_code == 200 and r.json()["cut_bps"] == 800 and r.json()["seller_fee_cents"] == 250

    def test_boost_checkout_and_sheet(self):
        r = requests.post(f"{API}/listings/{S['draft1']}/boost", headers=H(S["sel_tok"]), json={"mode": "checkout"}, timeout=40)
        assert r.status_code == 200, r.text
        assert r.json()["url"].startswith("https://checkout.stripe.com/")
        r2 = requests.post(f"{API}/listings/{S['draft1']}/boost", headers=H(S["sel_tok"]), json={"mode": "sheet"}, timeout=40)
        assert r2.status_code == 200 and r2.json()["client_secret"].startswith("pi_")
        S["boost_ids"] = [r.json()["boost_id"], r2.json()["boost_id"]]
        s = requests.post(f"{API}/boosts/{S['boost_ids'][1]}/sync", headers=H(S["sel_tok"]), timeout=30)
        assert s.status_code == 200 and s.json()["status"] == "pending"

    def test_apply_boost_extends_and_feed_order(self):
        async def go(db, bk, promos):
            from routes.billing import apply_boost
            assert await apply_boost(S["boost_ids"][0])
            l1 = await db.listings.find_one({"id": S["draft1"]})
            assert await apply_boost(S["boost_ids"][1])
            l2 = await db.listings.find_one({"id": S["draft1"]})
            assert not await apply_boost(S["boost_ids"][1])  # idempotent
            return bk.as_utc(l1["boosted_until"]), bk.as_utc(l2["boosted_until"]), bk.now()
        u1, u2, t = in_proc(go)
        assert timedelta(days=6, hours=23) < u1 - t <= timedelta(days=7) and abs((u2 - u1) - timedelta(days=7)) < timedelta(seconds=5)
        feed = requests.get(f"{API}/listings", params={"limit": 100}, timeout=20).json()
        assert feed[0]["id"] == S["draft1"] and feed[0]["is_boosted"] is True
        flags = [(x["is_boosted"], bool(x.get("provider_pro")), bool(x.get("provider_verified"))) for x in feed]
        assert flags == sorted(flags, reverse=True)

    def test_boost_pending_listing_409(self):
        async def go(db, bk, promos):
            await db.listings.update_one({"id": MADE["listings"][1]}, {"$set": {"status": "pending_payouts"}})
        in_proc(go)
        r = requests.post(f"{API}/listings/{MADE['listings'][1]}/boost", headers=H(S["sel_tok"]), json={"mode": "checkout"}, timeout=30)
        assert r.status_code == 409
