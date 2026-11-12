"""Iteration 12b — retest of iteration_11 fixes: refund-aware fee breakdown, cumulative refunds,
America/Toronto time for admin revenue (today/month/csv) and booking slots."""
from __future__ import annotations

import asyncio
import csv
import io
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

import fees  # noqa: E402

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
TZ = ZoneInfo("America/Toronto")
ADMIN = {"email": "admin@urezource.ca", "password": "Admin1234!"}
SARA = {"email": "sara@urezource.ca", "password": "Demo1234!"}
TAG = f"TEST_it12b_{uuid.uuid4().hex[:6]}"


def _db():
    return AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def run(coro_fn):
    async def wrap():
        return await coro_fn(_db())
    return asyncio.run(wrap())


@pytest.fixture(scope="module")
def tok():
    out = {}
    for k, c in (("admin", ADMIN), ("sara", SARA)):
        r = requests.post(f"{API}/auth/login", json=c, timeout=30)
        if r.status_code != 200:
            pytest.skip(f"login failed {c['email']} {r.status_code}")
        out[k] = r.json()["access_token"]
    return out


def H(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield

    async def c(db):
        await db.bookings.delete_many({"listing_title": {"$regex": f"^{TAG}"}})
        await db.listings.delete_many({"title": {"$regex": f"^{TAG}"}})
    run(c)


# ---------- fees.booking_breakdown (unit)
class TestBookingBreakdown:
    def test_no_refund_matches_breakdown(self):
        b = {"amount_cents": 10000, "tip_cents": 500}
        assert fees.booking_breakdown(b) == fees.breakdown(10000, 500, bps=1200)  # legacy (no cut_bps) -> v2 rate
        assert fees.booking_breakdown({**b, "cut_bps": 1750}) == fees.breakdown(10000, 500)  # v3 locked rate

    def test_partial_refund_recalculates_cut_on_kept(self):
        bd = fees.booking_breakdown({"amount_cents": 10000, "tip_cents": 0, "refunded_cents": 4000})
        assert bd["price_cents"] == 6000 and bd["platform_cut_cents"] == 720  # 12% tier on $60

    def test_refund_beyond_price_eats_tip(self):
        bd = fees.booking_breakdown({"amount_cents": 1000, "tip_cents": 500, "refunded_cents": 1200})
        assert bd["price_cents"] == 0 and bd["tip_cents"] == 300 and bd["platform_cut_cents"] == 0

    def test_cumulative_refunds_equal_single_refund(self):
        a = fees.booking_breakdown({"amount_cents": 8000, "refunded_cents": 1000 + 2000})
        b = fees.booking_breakdown({"amount_cents": 8000, "refunded_cents": 3000})
        assert a == b and a["price_cents"] == 5000


# ---------- refund_funds accumulation (DB, no Stripe PI so no Stripe call)
class TestRefundAccumulation:
    def test_two_partial_refunds_accumulate_then_full(self):
        async def go(db):
            import core
            core.db = db  # bind to this loop
            import routes.bookings as rb
            rb.db = db
            bid = str(uuid.uuid4())
            await db.bookings.insert_one({"id": bid, "listing_title": f"{TAG}_refund", "amount_cents": 5000, "tip_cents": 0,
                                          "fee_model": "v2", "platform_fee_cents": 750, "payment_status": "paid",
                                          "payout_status": "held", "customer_id": "x", "provider_id": "y", "timeline": []})
            b = await db.bookings.find_one({"id": bid}, {"_id": 0})
            r1 = await rb.refund_funds(b, 1000, "test")
            b = await db.bookings.find_one({"id": bid}, {"_id": 0})
            s1 = (b["refunded_cents"], b["payment_status"])
            r2 = await rb.refund_funds(b, 1500, "test")
            b = await db.bookings.find_one({"id": bid}, {"_id": 0})
            s2 = (b["refunded_cents"], b["payment_status"], rb._provider_share(b))
            r3 = await rb.refund_funds(b, None, "test")
            b = await db.bookings.find_one({"id": bid}, {"_id": 0})
            s3 = (b["refunded_cents"], b["payment_status"])
            return r1, s1, r2, s2, r3, s3
        r1, s1, r2, s2, r3, s3 = run(go)
        assert (r1, s1) == (1000, (1000, "partially_refunded"))
        assert r2 == 1500 and s2[:2] == (2500, "partially_refunded")
        assert s2[2] == fees.breakdown(5000, 0, 2500, bps=1500)["net_cents"]  # legacy booking keeps v2 15%
        assert (r3, s3) == (2500, (5000, "refunded"))


# ---------- admin revenue Toronto time
class TestAdminRevenueToronto:
    def _insert(self, paid_at, amount, refunded=0):
        bid = str(uuid.uuid4())

        async def go(db):
            await db.bookings.insert_one({"id": bid, "listing_title": f"{TAG}_rev", "amount_cents": amount, "tip_cents": 0,
                                          "refunded_cents": refunded, "fee_model": "v2",
                                          "payment_status": "partially_refunded" if refunded else "paid",
                                          "payout_status": "paid_out", "paid_at": paid_at})
        run(go)
        return bid

    def test_revenue_today_month_and_refund_aware(self, tok):
        before = requests.get(f"{API}/admin/revenue", headers=H(tok["admin"]), timeout=30).json()
        self._insert(datetime.now(timezone.utc), 1000)            # cut 150
        self._insert(datetime.now(timezone.utc), 10000, 4000)     # kept 6000 -> cut 720
        after = requests.get(f"{API}/admin/revenue", headers=H(tok["admin"]), timeout=30).json()
        assert after["all_time"] - before["all_time"] == 870
        assert after["month"] - before["month"] == 870
        assert after["today"] - before["today"] == 870

    def test_csv_month_filter_uses_toronto(self, tok):
        # 2025-12-01 03:00 UTC == 2025-11-30 22:00 Toronto
        bid = self._insert(datetime(2025, 12, 1, 3, 0, tzinfo=timezone.utc), 2000)
        nov = requests.get(f"{API}/admin/revenue.csv", params={"month": "2025-11"}, headers=H(tok["admin"]), timeout=30)
        dec = requests.get(f"{API}/admin/revenue.csv", params={"month": "2025-12"}, headers=H(tok["admin"]), timeout=30)
        assert nov.status_code == 200 and "text/csv" in nov.headers["content-type"]
        assert bid in nov.text and bid not in dec.text
        row = next(r for r in csv.reader(io.StringIO(nov.text)) if r and r[0] == bid)
        assert row[1].startswith("2025-11-30T22:00") and row[1].endswith("-05:00")

    def test_csv_refund_aware_row(self, tok):
        bid = self._insert(datetime.now(timezone.utc), 10000, 4000)
        r = requests.get(f"{API}/admin/revenue.csv", headers=H(tok["admin"]), timeout=30)
        row = next(x for x in csv.reader(io.StringIO(r.text)) if x and x[0] == bid)
        assert float(row[3]) == 60.0 and float(row[6]) == 7.2

    def test_revenue_requires_admin(self, tok):
        assert requests.get(f"{API}/admin/revenue", headers=H(tok["sara"]), timeout=30).status_code == 403


# ---------- slots/booking Toronto time
class TestSlotsToronto:
    @pytest.fixture(scope="class")
    def listing(self):
        lid = str(uuid.uuid4())

        async def go(db):
            src = await db.listings.find_one({"title": "MCAT Tutoring — 99th percentile", "status": "active"}, {"_id": 0})
            doc = {**src, "id": lid, "title": f"{TAG}_slots", "price_cents": 2000, "packages": [], "questions": [],
                   "weekly_availability": {"days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59", "slot_minutes": 30}}
            await db.listings.insert_one(doc)
        run(go)
        return lid

    def test_slots_use_toronto_today_and_cutoff(self, listing):
        r = requests.get(f"{API}/listings/{listing}/slots", timeout=30)
        assert r.status_code == 200
        data = r.json()
        local_now = datetime.now(TZ)
        assert data["days"][0]["date"] == local_now.strftime("%Y-%m-%d")
        cutoff = local_now.strftime("%Y-%m-%dT%H:%M")
        for s in data["days"][0]["slots"]:
            assert s["available"] == (s["at"] > cutoff), s

    def test_book_slot_between_toronto_and_utc_now(self, listing, tok):
        """A slot 1h ahead in Toronto (but 'past' in UTC wall-clock) must be bookable."""
        t = datetime.now(TZ) + timedelta(hours=1)
        t = t.replace(minute=0 if t.minute < 30 else 30) + timedelta(minutes=30)
        slot = t.strftime("%Y-%m-%dT%H:%M")
        r = requests.post(f"{API}/bookings", json={"listing_id": listing, "scheduled_at": slot}, headers=H(tok["sara"]), timeout=30)
        assert r.status_code == 200, r.text
        assert r.json()["scheduled_at"] == slot

    def test_past_toronto_slot_rejected(self, listing, tok):
        t = datetime.now(TZ) - timedelta(hours=1)
        slot = t.replace(minute=0).strftime("%Y-%m-%dT%H:%M")
        r = requests.post(f"{API}/bookings", json={"listing_id": listing, "scheduled_at": slot}, headers=H(tok["sara"]), timeout=30)
        assert r.status_code == 400
