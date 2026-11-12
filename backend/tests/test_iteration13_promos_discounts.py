"""Iteration 13 — promo codes (admin CRUD), first-booking discount, discount quote endpoint,
checkout line-item math (in-process w/ Stripe mocked), _mark_paid promo uses, fee breakdown + revenue/CSV."""
from __future__ import annotations

import asyncio
import csv
import io
import os
import sys
import uuid

import pytest
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
import fees  # noqa: E402

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = {"email": "admin@urezource.ca", "password": "Admin1234!"}
SARA = {"email": "sara@urezource.ca", "password": "Demo1234!"}
CALC = "270b2ac1-f527-46d6-8202-b10da829d9bf"   # $25 by maya (v3 cut 20% = 500)
MCAT = "f3862934-f9dd-4894-bb1f-65195a6e1d8c"   # $45 by maya (v3 cut 900)
SUF = uuid.uuid4().hex[:6].upper()
CREATED = {"promos": [], "bookings": [], "users": []}


def H(t):
    return {"Authorization": f"Bearer {t}"}


def in_proc(coro_fn):
    """Run against the backend modules in-process (fresh motor client per loop)."""
    async def wrap():
        import importlib
        import core
        from motor.motor_asyncio import AsyncIOMotorClient
        import routes.promos as promos
        import routes.bookings as bk
        import services  # noqa: F401
        new = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        for m in list(sys.modules.values()):
            if getattr(m, "db", None) is not None and type(getattr(m, "db")).__name__ == "AsyncIOMotorDatabase":
                m.db = new
        return await coro_fn(new, bk, promos)
    return asyncio.run(wrap())


@pytest.fixture(scope="module")
def tok():
    out = {}
    for k, c in (("admin", ADMIN), ("sara", SARA)):
        r = requests.post(f"{API}/auth/login", json=c, timeout=30)
        if r.status_code != 200:
            pytest.skip(f"login failed {c['email']} {r.status_code}")
        out[k] = r.json()["access_token"]
    email = f"test_it13_{SUF.lower()}@example.com"
    r = requests.post(f"{API}/auth/signup", json={"email": email, "password": "Test1234!", "display_name": "TEST it13"}, timeout=30)
    assert r.status_code == 200, r.text
    out["new"] = r.json()["access_token"]
    out["new_id"] = r.json()["user"]["id"]
    CREATED["users"].append(out["new_id"])
    return out


def _slot(listing, i=0):
    d = requests.get(f"{API}/listings/{listing}/slots?days=14", timeout=30).json()
    slots = [s["at"] for day in d["days"] for s in day["slots"] if s["available"]]
    return slots[-1 - i]


def _book(t, listing, i=0):
    r = requests.post(f"{API}/bookings", headers=H(t), json={"listing_id": listing, "scheduled_at": _slot(listing, i)}, timeout=30)
    assert r.status_code == 200, r.text
    CREATED["bookings"].append(r.json()["id"])
    return r.json()


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    async def go(db, bk, promos):
        await db.promo_codes.delete_many({"code": {"$regex": "^TEST"}})
        await db.bookings.delete_many({"id": {"$in": CREATED["bookings"]}})
        await db.notifications.delete_many({"booking_id": {"$in": CREATED["bookings"]}})
        await db.users.delete_many({"id": {"$in": CREATED["users"]}})
    in_proc(go)


# ---------------------------------------------------------------- admin promo CRUD
class TestAdminPromos:
    def test_create_list_patch(self, tok):
        r = requests.post(f"{API}/admin/promo-codes", headers=H(tok["admin"]), json={"code": f" test{SUF}p ", "kind": "percent", "value": 1}, timeout=30)
        assert r.status_code == 200, r.text
        p = r.json()
        assert p["code"] == f"TEST{SUF}P" and p["active"] is True and p["uses"] == 0 and "_id" not in p
        rows = requests.get(f"{API}/admin/promo-codes", headers=H(tok["admin"]), timeout=30).json()
        assert any(x["id"] == p["id"] for x in rows)
        codes = {x["code"] for x in rows}
        assert {"WELCOME15", "FIVEOFF"} <= codes
        r = requests.patch(f"{API}/admin/promo-codes/{p['id']}", headers=H(tok["admin"]), json={"active": False}, timeout=30)
        assert r.status_code == 200 and r.json()["active"] is False
        rows = requests.get(f"{API}/admin/promo-codes", headers=H(tok["admin"]), timeout=30).json()
        assert [x for x in rows if x["id"] == p["id"]][0]["active"] is False
        assert requests.patch(f"{API}/admin/promo-codes/nope", headers=H(tok["admin"]), json={"active": True}, timeout=30).status_code == 404

    def test_duplicate_case_insensitive(self, tok):
        c = f"TEST{SUF}D"
        assert requests.post(f"{API}/admin/promo-codes", headers=H(tok["admin"]), json={"code": c, "kind": "fixed", "value": 100}, timeout=30).status_code == 200
        r = requests.post(f"{API}/admin/promo-codes", headers=H(tok["admin"]), json={"code": c.lower(), "kind": "percent", "value": 5}, timeout=30)
        assert r.status_code == 409

    @pytest.mark.parametrize("body", [
        {"code": "AB", "kind": "percent", "value": 10},
        {"code": "TEST-12", "kind": "percent", "value": 10},
        {"code": "T" * 21, "kind": "percent", "value": 10},
        {"code": "TESTPCT0", "kind": "percent", "value": 0},
        {"code": "TESTPCT101", "kind": "percent", "value": 101},
        {"code": "TESTFIX0", "kind": "fixed", "value": 0},
        {"code": "TESTFIXBIG", "kind": "fixed", "value": 100001},
    ])
    def test_validation_400(self, tok, body):
        r = requests.post(f"{API}/admin/promo-codes", headers=H(tok["admin"]), json=body, timeout=30)
        assert r.status_code == 400, r.text

    def test_bad_kind_422(self, tok):
        r = requests.post(f"{API}/admin/promo-codes", headers=H(tok["admin"]), json={"code": "TESTKIND", "kind": "bogo", "value": 5}, timeout=30)
        assert r.status_code == 422

    def test_non_admin_403(self, tok):
        h = H(tok["sara"])
        assert requests.get(f"{API}/admin/promo-codes", headers=h, timeout=30).status_code == 403
        assert requests.post(f"{API}/admin/promo-codes", headers=h, json={"code": "TESTNOPE", "kind": "percent", "value": 5}, timeout=30).status_code == 403
        assert requests.patch(f"{API}/admin/promo-codes/x", headers=h, json={"active": False}, timeout=30).status_code == 403


# ---------------------------------------------------------------- discount quote
class TestDiscountQuote:
    def test_first_booking_capped_25(self, tok):
        b = _book(tok["new"], CALC)
        q = requests.get(f"{API}/bookings/{b['id']}/discount", headers=H(tok["new"]), timeout=30).json()
        assert q == {"discount_cents": 500, "source": "first_booking", "label": "First booking discount", "code": None, "capped": False, "first_booking": True}  # v3: $25 cut=500 >= $5

    def test_first_booking_45_and_promos(self, tok):
        b = _book(tok["new"], MCAT)
        h = H(tok["new"])
        q = requests.get(f"{API}/bookings/{b['id']}/discount", headers=h, timeout=30).json()
        assert q["discount_cents"] == 500 and q["source"] == "first_booking" and q["capped"] is False
        q = requests.get(f"{API}/bookings/{b['id']}/discount?code=welcome15", headers=h, timeout=30).json()
        assert q["discount_cents"] == 675 and q["source"] == "promo" and q["code"] == "WELCOME15" and q["capped"] is False
        # 1% promo (45c) loses to $5 first booking (no stacking)
        requests.post(f"{API}/admin/promo-codes", headers=H(tok["admin"]), json={"code": f"TEST{SUF}ONE", "kind": "percent", "value": 1}, timeout=30)
        q = requests.get(f"{API}/bookings/{b['id']}/discount?code=TEST{SUF}ONE", headers=h, timeout=30).json()
        assert q["discount_cents"] == 500 and q["source"] == "first_booking"

    def test_invalid_and_inactive_404(self, tok):
        b = _book(tok["new"], CALC, 1)
        h = H(tok["new"])
        assert requests.get(f"{API}/bookings/{b['id']}/discount?code=NOPE{SUF}", headers=h, timeout=30).status_code == 404
        p = requests.post(f"{API}/admin/promo-codes", headers=H(tok["admin"]), json={"code": f"TEST{SUF}OFF", "kind": "fixed", "value": 200}, timeout=30).json()
        requests.patch(f"{API}/admin/promo-codes/{p['id']}", headers=H(tok["admin"]), json={"active": False}, timeout=30)
        assert requests.get(f"{API}/bookings/{b['id']}/discount?code=TEST{SUF}OFF", headers=h, timeout=30).status_code == 404
        # other user's booking -> 404
        assert requests.get(f"{API}/bookings/{b['id']}/discount", headers=H(tok["sara"]), timeout=30).status_code == 404

    def test_returning_customer_no_auto(self, tok):
        b = _book(tok["sara"], MCAT, 2)
        q = requests.get(f"{API}/bookings/{b['id']}/discount", headers=H(tok["sara"]), timeout=30).json()
        assert q["discount_cents"] == 0 and q["source"] is None and q["first_booking"] is False
        q = requests.get(f"{API}/bookings/{b['id']}/discount?code=FIVEOFF", headers=H(tok["sara"]), timeout=30).json()
        assert q["discount_cents"] == 500 and q["source"] == "promo"

    def test_ten_dollar_cap_150(self, tok):
        b = _book(tok["new"], CALC, 2)

        async def go(db, bk, promos):
            await db.bookings.update_one({"id": b["id"]}, {"$set": {"amount_cents": 1000}})
        in_proc(go)
        q = requests.get(f"{API}/bookings/{b['id']}/discount", headers=H(tok["new"]), timeout=30).json()
        assert q["discount_cents"] == 200 and q["capped"] is True and fees.platform_cut(1000) == 200  # v3 20%

    def test_checkout_http_payout_guard(self, tok):
        b = _book(tok["new"], CALC, 3)
        r = requests.post(f"{API}/bookings/{b['id']}/checkout", headers=H(tok["new"]), json={"tip_cents": 0, "promo_code": "WELCOME15"}, timeout=60)
        assert r.status_code in (200, 409), r.text
        print("checkout http:", r.status_code, r.text[:160])


# ---------------------------------------------------------------- checkout math + mark paid (in-process, Stripe mocked)
class TestCheckoutAndPaid:
    def test_checkout_line_items_and_mark_paid(self, tok):
        b = _book(tok["new"], MCAT, 4)
        promo = requests.post(f"{API}/admin/promo-codes", headers=H(tok["admin"]), json={"code": f"TEST{SUF}SIX", "kind": "fixed", "value": 600}, timeout=30).json()
        rev0 = requests.get(f"{API}/admin/revenue", headers=H(tok["admin"]), timeout=30).json()
        captured = {}

        class S:
            id, url = "cs_test_fake", "https://checkout.stripe.com/c/pay/cs_test_fake"

        async def go(db, bk, promos):
            bk._account_state = lambda acc: {"active": True}
            bk.stripe.checkout.Session.create = lambda **kw: captured.update(kw) or S()
            await db.users.update_one({"id": b["provider_id"]}, {"$set": {"_t13": 1}})
            prov = await db.users.find_one({"id": b["provider_id"]})
            if not prov.get("stripe_account_id"):
                pytest.skip("provider has no stripe account id")
            await db.users.update_one({"id": b["provider_id"]}, {"$unset": {"_t13": ""}})
            user = await db.users.find_one({"id": tok["new_id"]})
            out = await bk.create_stripe_checkout(b["id"], bk.PayIn(tip_cents=300, promo_code=f"test{SUF}six"), user)
            doc = await db.bookings.find_one({"id": b["id"]})
            await bk._mark_paid(b["id"], user["id"], {"tip_cents": 300})
            paid = await db.bookings.find_one({"id": b["id"]})
            p = await db.promo_codes.find_one({"id": promo["id"]})
            return out, doc, paid, p, bk._total(paid), bk._provider_share(paid)
        out, doc, paid, p, total, share = in_proc(go)
        items = captured["line_items"]
        assert out["url"].startswith("https://checkout.stripe.com")
        assert items[0]["price_data"]["unit_amount"] == 4500 - 600 and items[1]["price_data"]["unit_amount"] == 300
        assert doc["discount_cents"] == 600 and doc["discount_source"] == "promo" and doc["promo_code"] == f"TEST{SUF}SIX"
        assert doc["discount_label"] == f"Promo TEST{SUF}SIX" and doc["promo_code_id"] == promo["id"]
        assert p["uses"] == 1
        assert total == 4500 - 600 + 300
        nodisc = fees.breakdown(4500, 300)
        # KNOWN (reported): provider net rises a few cents because processing is computed on the discounted charge
        assert share >= nodisc["net_cents"], "provider must never lose money from a discount"
        print("provider share with discount", share, "without", nodisc["net_cents"])
        bd = fees.booking_breakdown(paid)
        assert bd["discount_cents"] == 600
        assert bd["platform_net_cents"] == bd["platform_cut_cents"] - 600 - bd["platform_processing_cents"]
        # revenue
        rev1 = requests.get(f"{API}/admin/revenue", headers=H(tok["admin"]), timeout=30).json()
        assert rev1["discounts_cents"] - rev0["discounts_cents"] == 600
        assert rev1["all_time"] - rev0["all_time"] == 900 - 600  # v3 20% of $45
        assert rev1["net_cents"] - rev0["net_cents"] == bd["platform_net_cents"]
        # CSV
        r = requests.get(f"{API}/admin/revenue.csv", headers=H(tok["admin"]), timeout=30)
        rows = list(csv.DictReader(io.StringIO(r.text)))
        row = [x for x in rows if x["booking_id"] == b["id"]][0]
        assert float(row["discount"]) == 6.0 and row["discount_source"] == "promo"
        # customer no longer first-booking eligible
        b2 = _book(tok["new"], CALC, 5)
        q = requests.get(f"{API}/bookings/{b2['id']}/discount", headers=H(tok["new"]), timeout=30).json()
        assert q["first_booking"] is False and q["discount_cents"] == 0
        # paid booking -> 409 on quote
        assert requests.get(f"{API}/bookings/{b['id']}/discount", headers=H(tok["new"]), timeout=30).status_code == 409
        # booking detail exposes discount fields
        d = requests.get(f"{API}/bookings/{b['id']}", headers=H(tok["new"]), timeout=30).json()
        assert d["discount_cents"] == 600 and d.get("discount_label")


class TestFeesUnit:
    def test_breakdown_discount(self):
        a, d = fees.breakdown(2500, 0), fees.breakdown(2500, 0, None, 375)
        assert a["net_cents"] == d["net_cents"] and d["discount_cents"] == 375
        assert d["processing_cents"] == fees.processing_fee(2125)
        assert d["platform_net_cents"] == 500 - 375 - d["platform_processing_cents"]  # v3 cut 500

    def test_full_refund_zero_discount(self):
        bd = fees.booking_breakdown({"amount_cents": 2500, "discount_cents": 375, "refunded_cents": 2125})
        assert bd["price_cents"] == 0 and bd["discount_cents"] == 0 and bd["platform_net_cents"] == 0

    def test_partial_refund_discount_vs_cut(self):
        bd = fees.booking_breakdown({"amount_cents": 2500, "discount_cents": 375, "refunded_cents": 1000})
        print("partial refund bd:", bd)
        assert bd["discount_cents"] <= bd["platform_cut_cents"], "discount exceeds recalculated cut after partial refund"
