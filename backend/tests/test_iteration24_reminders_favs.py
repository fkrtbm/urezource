"""Iteration 24 — booking reminder banner + favourite-seller ranking on /listings.

Covers:
  • GET /api/booking-reminders: auth gate, empty, confirmed/in_progress today/tomorrow (campus TZ),
    exclusion of past/2+ day future and non-confirmed states, fields, sort, max 3, start_date (rental),
    provider-side returns customer name.
  • GET /api/listings 'from_favorite' flag + ordering after favouriting the seller via
    POST /api/favorites/providers/{B}. Un-favouriting restores order.

Every document created here is removed by id in teardown; fixture rows are left untouched.
"""
import os
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import requests
from pymongo import MongoClient

BASE_URL = (os.environ.get("EXPO_BACKEND_URL") or os.environ["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
LOCAL_TZ = ZoneInfo("America/Toronto")


def _db():
    url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    return MongoClient(url)[os.environ.get("DB_NAME", "urezource_db")]


def _login(email, pw="Demo1234!"):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, f"login failed {r.status_code} {r.text}"
    return r.json()["access_token"]


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def _today_local():
    return datetime.now(LOCAL_TZ).date()


@pytest.fixture(scope="module")
def ctx():
    db = _db()
    sara_tok = _login("sara@urezource.ca")
    maya_tok = _login("maya@urezource.ca")
    liam_tok = _login("liam@urezource.ca")
    sara = db.users.find_one({"email": "sara@urezource.ca"})
    maya = db.users.find_one({"email": "maya@urezource.ca"})
    liam = db.users.find_one({"email": "liam@urezource.ca"})
    listing = db.listings.find_one({"provider_id": maya["id"], "status": "active"})
    created = {"bookings": [], "listings": [], "users": [], "favorites": []}
    yield {"sara_tok": sara_tok, "maya_tok": maya_tok, "liam_tok": liam_tok,
           "sara": sara, "maya": maya, "liam": liam, "listing": listing, "db": db, "created": created}
    # teardown — only docs we inserted, by id
    if created["bookings"]:
        db.bookings.delete_many({"id": {"$in": created["bookings"]}})
    if created["listings"]:
        db.listings.delete_many({"id": {"$in": created["listings"]}})
    if created["favorites"]:
        db.favorite_providers.delete_many({"id": {"$in": created["favorites"]}})
    if created["users"]:
        db.users.delete_many({"id": {"$in": created["users"]}})


def _mk_booking(ctx, *, customer, provider, listing_id=None, listing_title="TEST_reminder", status="confirmed",
                scheduled_at=None, start_date=None, end_date=None, location_on_listing=None):
    bid = f"TEST_rem_{uuid.uuid4()}"
    doc = {
        "id": bid, "listing_id": listing_id or ctx["listing"]["id"], "listing_title": listing_title,
        "customer_id": customer["id"], "customer_name": customer["display_name"],
        "provider_id": provider["id"], "provider_name": provider["display_name"],
        "amount_cents": 2500, "status": status, "payment_status": "paid", "payout_status": "held",
        "created_at": datetime.now(timezone.utc),
    }
    if scheduled_at is not None:
        doc["scheduled_at"] = scheduled_at
    if start_date is not None:
        doc["start_date"] = start_date
    if end_date is not None:
        doc["end_date"] = end_date
    ctx["db"].bookings.insert_one(doc)
    ctx["created"]["bookings"].append(bid)
    return bid


# ============================ booking-reminders ============================
class TestBookingReminders:
    @pytest.fixture(autouse=True)
    def _clear_test_bookings(self, ctx):
        """Each reminder test exercises the max-3 / sort rules, so start with no TEST bookings."""
        if ctx["created"]["bookings"]:
            ctx["db"].bookings.delete_many({"id": {"$in": ctx["created"]["bookings"]}})
            ctx["created"]["bookings"].clear()
        yield

    def test_auth_required(self):
        r = requests.get(f"{BASE_URL}/api/booking-reminders", timeout=10)
        assert r.status_code == 401

    def test_empty_when_no_bookings(self, ctx):
        # liam has no bookings
        r = requests.get(f"{BASE_URL}/api/booking-reminders", headers=_h(ctx["liam_tok"]), timeout=10)
        assert r.status_code == 200
        assert r.json() == []

    def test_today_tomorrow_confirmed_only(self, ctx):
        today = _today_local()
        tomorrow = today + timedelta(days=1)
        day2 = today + timedelta(days=2)
        yesterday = today - timedelta(days=1)

        # today — service with scheduled_at (earliest time)
        b_today = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                              listing_title="TEST_today_service",
                              scheduled_at=f"{today.isoformat()}T09:00", status="confirmed")
        # tomorrow — in_progress
        b_tomorrow = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                                 listing_title="TEST_tomorrow_in_progress",
                                 scheduled_at=f"{tomorrow.isoformat()}T15:00", status="in_progress")
        # day2 — must be excluded
        b_day2 = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                             listing_title="TEST_day2_excluded",
                             scheduled_at=f"{day2.isoformat()}T10:00", status="confirmed")
        # yesterday — past, excluded
        b_past = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                             listing_title="TEST_past",
                             scheduled_at=f"{yesterday.isoformat()}T10:00", status="confirmed")
        # pending — excluded
        b_pending = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                                listing_title="TEST_pending",
                                scheduled_at=f"{today.isoformat()}T18:00", status="pending")
        # cancelled — excluded
        b_cancelled = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                                  listing_title="TEST_cancelled",
                                  scheduled_at=f"{today.isoformat()}T19:00", status="cancelled")
        # completed — excluded
        b_completed = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                                  listing_title="TEST_completed",
                                  scheduled_at=f"{today.isoformat()}T20:00", status="completed")

        r = requests.get(f"{BASE_URL}/api/booking-reminders", headers=_h(ctx["sara_tok"]), timeout=10)
        assert r.status_code == 200, r.text
        rows = r.json()
        ids = [x["id"] for x in rows]

        # only our two in-window confirmed/in_progress bookings should show
        assert b_today in ids and b_tomorrow in ids
        for excluded in (b_day2, b_past, b_pending, b_cancelled, b_completed):
            assert excluded not in ids, f"{excluded} should not be in reminders"

        # fields
        row_today = next(x for x in rows if x["id"] == b_today)
        for k in ("id", "title", "scheduled_at", "start_date", "is_today", "with_name", "location"):
            assert k in row_today, f"missing field {k} in {row_today}"
        assert row_today["is_today"] is True
        assert row_today["title"] == "TEST_today_service"
        assert row_today["with_name"] == ctx["maya"]["display_name"]  # customer sees provider
        # location comes from listing.location (fixture listing has none → None)
        assert row_today["location"] == (ctx["listing"].get("location"))

        row_tomorrow = next(x for x in rows if x["id"] == b_tomorrow)
        assert row_tomorrow["is_today"] is False

        # sorted soonest first (today before tomorrow)
        for a, b in zip(rows, rows[1:]):
            ak = a.get("scheduled_at") or a.get("start_date") or ""
            bk = b.get("scheduled_at") or b.get("start_date") or ""
            assert ak <= bk, f"not sorted: {ak} vs {bk}"

    def test_max_three(self, ctx):
        today = _today_local()
        bids = []
        for h in (6, 7, 8, 9):  # 4 reminders queued for today
            bids.append(_mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                                    listing_title=f"TEST_maxthree_{h}",
                                    scheduled_at=f"{today.isoformat()}T{h:02d}:00",
                                    status="confirmed"))
        r = requests.get(f"{BASE_URL}/api/booking-reminders", headers=_h(ctx["sara_tok"]), timeout=10)
        assert r.status_code == 200
        rows = r.json()
        assert len(rows) <= 3, f"expected max 3, got {len(rows)}"

    def test_rental_start_date(self, ctx):
        today = _today_local()
        tomorrow = today + timedelta(days=1)
        day2 = today + timedelta(days=2)
        b_tomorrow = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                                 listing_title="TEST_rental_tomorrow", status="confirmed",
                                 start_date=tomorrow.isoformat(), end_date=(tomorrow + timedelta(days=3)).isoformat())
        b_day2 = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                             listing_title="TEST_rental_day2_excl", status="confirmed",
                             start_date=day2.isoformat(), end_date=(day2 + timedelta(days=3)).isoformat())
        r = requests.get(f"{BASE_URL}/api/booking-reminders", headers=_h(ctx["sara_tok"]), timeout=10)
        assert r.status_code == 200
        ids = [x["id"] for x in r.json()]
        assert b_tomorrow in ids
        assert b_day2 not in ids

    def test_provider_side_with_name_is_customer(self, ctx):
        today = _today_local()
        bid = _mk_booking(ctx, customer=ctx["sara"], provider=ctx["maya"],
                          listing_title="TEST_provider_view",
                          scheduled_at=f"{today.isoformat()}T11:30", status="confirmed")
        r = requests.get(f"{BASE_URL}/api/booking-reminders", headers=_h(ctx["maya_tok"]), timeout=10)
        assert r.status_code == 200
        row = next((x for x in r.json() if x["id"] == bid), None)
        assert row is not None
        assert row["with_name"] == ctx["sara"]["display_name"]


# ============================ listings: favourite-seller ranking ============================
class TestFavoriteSellerRanking:
    def _ensure_unfav(self, ctx, provider_id):
        # defensive: remove any existing favorite between sara and this provider
        ctx["db"].favorite_providers.delete_many({"user_id": ctx["sara"]["id"], "provider_id": provider_id})

    def test_from_favorite_flag_and_ordering(self, ctx):
        db = ctx["db"]
        # Create seller B (plain, un-verified, un-boosted); seller P as Pro; and a plain seller Q.
        now = datetime.now(timezone.utc)
        b_id, p_id, q_id = f"TEST_sellerB_{uuid.uuid4()}", f"TEST_sellerP_{uuid.uuid4()}", f"TEST_sellerQ_{uuid.uuid4()}"
        ctx["created"]["users"].extend([b_id, p_id, q_id])
        for sid, name, pro, verified in ((b_id, "TEST_SellerB", False, False),
                                         (p_id, "TEST_SellerP_Pro", True, True),
                                         (q_id, "TEST_SellerQ", False, False)):
            db.users.insert_one({"id": sid, "email": f"{sid}@test.local", "display_name": name,
                                 "role": "user", "created_at": now, "contact_verified": True,
                                 "verified_school": verified, "stripe_account_id": "acct_fake", "stripe_dashboard_none": True,
                                 "stripe_transfers_active": True, "payout_schedule_manual": True,
                                 "pro_status": "pro" if pro else None})
        # listings — active, different categories so no interference
        lb, lp, lq = f"TEST_lB_{uuid.uuid4()}", f"TEST_lP_{uuid.uuid4()}", f"TEST_lQ_{uuid.uuid4()}"
        ctx["created"]["listings"].extend([lb, lp, lq])
        base = {"status": "active", "listing_type": "service", "currency": "cad", "photos": [], "packages": [],
                "questions": [], "category_slug": "tutoring", "rating_avg": 0.0, "rating_count": 0,
                "is_boosted": False, "boosted_until": None, "price_cents": 1500,
                "description": "TEST iteration24 ranking listing"}
        db.listings.insert_many([
            {"id": lb, "provider_id": b_id, "provider_name": "TEST_SellerB", "provider_verified": False,
             "provider_pro": False, "title": "TEST_B_listing", "created_at": now, **base},
            {"id": lp, "provider_id": p_id, "provider_name": "TEST_SellerP_Pro", "provider_verified": True,
             "provider_pro": True, "title": "TEST_P_listing", "created_at": now, **base},
            {"id": lq, "provider_id": q_id, "provider_name": "TEST_SellerQ", "provider_verified": False,
             "provider_pro": False, "title": "TEST_Q_listing", "created_at": now, **base},
        ])

        # Anonymous: from_favorite must be false, plus no favourite effect
        r = requests.get(f"{BASE_URL}/api/listings?limit=100", timeout=10)
        assert r.status_code == 200
        rows = r.json()
        anon_by_id = {x["id"]: x for x in rows}
        for lid in (lb, lp, lq):
            assert lid in anon_by_id, f"{lid} missing from anon /listings"
            assert anon_by_id[lid].get("from_favorite") is False

        self._ensure_unfav(ctx, b_id)

        # Logged-in sara BEFORE favouriting: all three have from_favorite=false; Pro ranks above plain B/Q
        r = requests.get(f"{BASE_URL}/api/listings?limit=100", headers=_h(ctx["sara_tok"]), timeout=10)
        assert r.status_code == 200
        rows = r.json()
        for row in rows:
            if row["id"] in (lb, lp, lq):
                assert row["from_favorite"] is False
        ids = [x["id"] for x in rows]
        # Before fav: Pro P ranks above plain B among non-boosted
        assert ids.index(lp) < ids.index(lb), "Pro seller should rank above plain seller before favouriting"

        # Favourite seller B via API
        r = requests.post(f"{BASE_URL}/api/favorites/providers/{b_id}", headers=_h(ctx["sara_tok"]), timeout=10)
        assert r.status_code == 200, r.text

        # After fav: B is from_favorite=true and ranks ABOVE Pro P (which has only provider_pro)
        r = requests.get(f"{BASE_URL}/api/listings?limit=100", headers=_h(ctx["sara_tok"]), timeout=10)
        assert r.status_code == 200
        rows = r.json()
        by_id = {x["id"]: x for x in rows}
        assert by_id[lb]["from_favorite"] is True
        assert by_id[lp]["from_favorite"] is False
        assert by_id[lq]["from_favorite"] is False
        ids = [x["id"] for x in rows]
        assert ids.index(lb) < ids.index(lp), "Favourite seller should rank above Pro seller"
        assert ids.index(lb) < ids.index(lq), "Favourite seller should rank above plain seller"

        # Un-favourite: order restored, from_favorite=false
        r = requests.post(f"{BASE_URL}/api/favorites/providers/{b_id}", headers=_h(ctx["sara_tok"]), timeout=10)
        assert r.status_code == 200
        r = requests.get(f"{BASE_URL}/api/listings?limit=100", headers=_h(ctx["sara_tok"]), timeout=10)
        assert r.status_code == 200
        rows = r.json()
        by_id = {x["id"]: x for x in rows}
        assert by_id[lb]["from_favorite"] is False
        ids = [x["id"] for x in rows]
        assert ids.index(lp) < ids.index(lb), "After un-favouriting, Pro P ranks above plain B again"

    def test_favourite_still_after_boosted(self, ctx):
        """A boosted listing of some seller must rank above a favourite-seller's non-boosted listing."""
        db = ctx["db"]
        now = datetime.now(timezone.utc)
        fav_id, boost_id = f"TEST_favS_{uuid.uuid4()}", f"TEST_boostS_{uuid.uuid4()}"
        ctx["created"]["users"].extend([fav_id, boost_id])
        for sid, name in ((fav_id, "TEST_FavSeller"), (boost_id, "TEST_BoostedSeller")):
            db.users.insert_one({"id": sid, "email": f"{sid}@test.local", "display_name": name,
                                 "role": "user", "created_at": now, "contact_verified": True,
                                 "stripe_account_id": "acct_fake", "stripe_dashboard_none": True,
                                 "stripe_transfers_active": True, "payout_schedule_manual": True})
        lfav, lboost = f"TEST_lfav_{uuid.uuid4()}", f"TEST_lboost_{uuid.uuid4()}"
        ctx["created"]["listings"].extend([lfav, lboost])
        base = {"status": "active", "listing_type": "service", "currency": "cad", "photos": [], "packages": [],
                "questions": [], "category_slug": "tutoring", "rating_avg": 0.0, "rating_count": 0,
                "price_cents": 1500, "description": "TEST ranking"}
        db.listings.insert_many([
            {"id": lfav, "provider_id": fav_id, "provider_name": "TEST_FavSeller", "provider_verified": False,
             "provider_pro": False, "title": "TEST_fav_listing", "created_at": now,
             "is_boosted": False, "boosted_until": None, **base},
            {"id": lboost, "provider_id": boost_id, "provider_name": "TEST_BoostedSeller", "provider_verified": False,
             "provider_pro": False, "title": "TEST_boost_listing", "created_at": now,
             "is_boosted": True, "boosted_until": now + timedelta(days=5), **base},
        ])
        # ensure favourite exists
        db.favorite_providers.delete_many({"user_id": ctx["sara"]["id"], "provider_id": fav_id})
        r = requests.post(f"{BASE_URL}/api/favorites/providers/{fav_id}", headers=_h(ctx["sara_tok"]), timeout=10)
        assert r.status_code == 200

        try:
            r = requests.get(f"{BASE_URL}/api/listings?limit=100", headers=_h(ctx["sara_tok"]), timeout=10)
            assert r.status_code == 200
            rows = r.json()
            ids = [x["id"] for x in rows]
            assert ids.index(lboost) < ids.index(lfav), "Boosted listing must still rank above favourite seller's listing"
            fav_row = next(x for x in rows if x["id"] == lfav)
            boost_row = next(x for x in rows if x["id"] == lboost)
            assert fav_row["from_favorite"] is True
            # boosted row — the seller is NOT favourited, so from_favorite=false
            assert boost_row["from_favorite"] is False
            assert boost_row["is_boosted"] is True
        finally:
            requests.post(f"{BASE_URL}/api/favorites/providers/{fav_id}", headers=_h(ctx["sara_tok"]), timeout=10)
