"""Iteration 20: public legal pages, App Store reviewer demo (sample listings + no-charge bookings),
school-specific promo codes + promo reports, boost results for sellers."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient

BASE = os.environ.get("EXPO_PUBLIC_BACKEND_URL").rstrip("/")
API = f"{BASE}/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
SUF = uuid.uuid4().hex[:6].upper()
REVIEWER = ("reviewer@urezource.ca", "Review337d14ea!")
ADMIN = ("admin@urezource.ca", "Admin1234!")
NOW = lambda: datetime.now(timezone.utc)  # noqa: E731


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def tok():
    return {"rev": login(*REVIEWER), "admin": login(*ADMIN), "maya": login("maya@urezource.ca", "Demo1234!"),
            "liam": login("liam@urezource.ca", "Demo1234!"), "sara": login("sara@urezource.ca", "Demo1234!")}


@pytest.fixture(scope="module")
def samples():
    seller = DB.users.find_one({"email": "sample.seller@urezource.ca"})
    assert seller, "sample seller missing"
    rows = list(DB.listings.find({"provider_id": seller["id"]}, {"_id": 0}))
    return rows


# ---------------------------------------------------------------- legal pages
class TestLegal:
    @pytest.mark.parametrize("page", ["privacy", "terms"])
    def test_public_html(self, page):
        r = requests.get(f"{API}/legal/{page}", timeout=30)
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")
        t = r.text
        assert "fkrtbmbusiness@gmail.com" in t
        assert ".example" not in t
        if page == "terms":
            for s in ("20%", "18%", "15%", "8%", "3%", "$1.50", "$7.99", "$2.99"):
                assert s in t, f"terms missing {s}"

    def test_contact(self):
        r = requests.get(f"{API}/legal/contact", timeout=30)
        assert r.status_code == 200
        assert "fkrtbmbusiness@gmail.com" in r.text


# ---------------------------------------------------------------- reviewer demo
class TestReviewer:
    def test_three_samples_seeded(self, samples):
        assert len(samples) == 3
        assert all(s["status"] == "reviewer_demo" for s in samples)
        assert DB.users.count_documents({"email": "reviewer@urezource.ca"}) == 1
        assert DB.users.count_documents({"email": "sample.seller@urezource.ca"}) == 1

    def _feed_ids(self, headers=None):
        r = requests.get(f"{API}/listings", headers=headers or {}, params={"limit": 100}, timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        items = d if isinstance(d, list) else d.get("items") or d.get("listings") or []
        return {x["id"] for x in items}

    def test_feed_visibility(self, tok, samples):
        sid = {s["id"] for s in samples}
        assert sid <= self._feed_ids(tok["rev"]), "reviewer feed missing samples"
        assert not sid & self._feed_ids(), "anonymous sees samples"
        assert not sid & self._feed_ids(tok["admin"]), "admin feed shows samples"
        assert not sid & self._feed_ids(tok["liam"]), "normal user sees samples"

    def test_detail_visibility(self, tok, samples):
        s = samples[0]["id"]
        assert requests.get(f"{API}/listings/{s}", timeout=30).status_code == 404
        assert requests.get(f"{API}/listings/{s}", headers=tok["liam"], timeout=30).status_code == 404
        assert requests.get(f"{API}/listings/{s}", headers=tok["admin"], timeout=30).status_code == 200
        r = requests.get(f"{API}/listings/{s}", headers=tok["rev"], timeout=30)
        assert r.status_code == 200 and r.json()["id"] == s

    def test_normal_user_cannot_book(self, tok, samples):
        r = requests.post(f"{API}/bookings", headers=tok["liam"], json={"listing_id": samples[0]["id"]}, timeout=30)
        assert r.status_code == 404

    @pytest.mark.parametrize("ltype,pay", [("service", "payment-sheet"), ("rental", "checkout"), ("guide", "payment-sheet")])
    def test_reviewer_book_and_pay(self, tok, samples, ltype, pay):
        s = next(x for x in samples if x["listing_type"] == ltype)
        body = {"listing_id": s["id"]}
        if ltype == "service" and (s.get("weekly_availability") or {}).get("days"):
            # the slots endpoint must work for the reviewer (the app's slot picker uses it)
            sl = requests.get(f"{API}/listings/{s['id']}/slots", headers=tok["rev"], timeout=30)
            assert sl.status_code == 200, f"reviewer can't load slots for sample service: {sl.status_code} {sl.text}"
            free = [x["at"] for d in sl.json()["days"] for x in d["slots"] if x["available"]]
            body["scheduled_at"] = free[-1]
        if ltype == "rental":
            assert requests.get(f"{API}/listings/{s['id']}/slots", headers=tok["rev"], timeout=30).status_code == 200
            st = (NOW() + timedelta(days=400 + hash(SUF) % 300)).date()
            r = requests.post(f"{API}/bookings", headers=tok["rev"], json=body, timeout=30)
            assert r.status_code == 400, "rental without dates should be 400"
            body.update(start_date=st.isoformat(), end_date=(st + timedelta(days=2)).isoformat())
        r = requests.post(f"{API}/bookings", headers=tok["rev"], json=body, timeout=30)
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["status"] == "accepted" and b["reviewer_demo"] is True
        r = requests.post(f"{API}/bookings/{b['id']}/{pay}", headers=tok["rev"], json={}, timeout=30)
        assert r.status_code == 200, r.text
        assert r.json().get("demo") is True
        d = DB.bookings.find_one({"id": b["id"]})
        assert d["payment_status"] == "paid" and d["status"] == "confirmed"
        assert not d.get("stripe_pending_pi") and not d.get("stripe_checkout_session_id")
        # second call is idempotent
        r2 = requests.post(f"{API}/bookings/{b['id']}/{pay}", headers=tok["rev"], json={}, timeout=30)
        assert r2.status_code == 200 and r2.json().get("demo") is True

    @pytest.mark.parametrize("ltype", ["service", "rental"])
    def test_reviewer_book_without_slots_endpoint(self, tok, samples, ltype):
        """Same flow, but the slot is computed locally (works around the /slots 404 to check the rest of the flow)."""
        from zoneinfo import ZoneInfo
        s = next(x for x in samples if x["listing_type"] == ltype)
        body = {"listing_id": s["id"]}
        day = datetime.now(ZoneInfo("America/Toronto")).date() + timedelta(days=7 + hash(SUF) % 5)
        while day.weekday() not in (0, 1, 2, 3, 4, 5):
            day += timedelta(days=1)
        if ltype == "service":
            body["scheduled_at"] = f"{day.isoformat()}T{10 + hash(SUF) % 7:02d}:00"
        else:
            body.update(start_date=(day + timedelta(days=500)).isoformat(), end_date=(day + timedelta(days=502)).isoformat())
        r = requests.post(f"{API}/bookings", headers=tok["rev"], json=body, timeout=30)
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["status"] == "accepted" and b["reviewer_demo"] is True
        r = requests.post(f"{API}/bookings/{b['id']}/payment-sheet", headers=tok["rev"], json={}, timeout=30)
        assert r.status_code == 200 and r.json().get("demo") is True
        assert DB.bookings.find_one({"id": b["id"]})["payment_status"] == "paid"


# ---------------------------------------------------------------- school promos
@pytest.fixture(scope="module")
def promo_ctx(tok):
    uoft = DB.institutions.find_one({"name": "University of Toronto"})
    made = {"promos": [], "bookings": []}
    yield {"uoft": uoft, "made": made}
    for pid in made["promos"]:
        DB.promo_codes.delete_one({"id": pid})
    for bid in made["bookings"]:
        DB.bookings.delete_one({"id": bid})


def _unpaid_booking(customer_email, made, amount=5000, **extra):
    u = DB.users.find_one({"email": customer_email})
    bid = str(uuid.uuid4())
    DB.bookings.insert_one({"id": bid, "listing_id": "x", "listing_title": f"TEST_it20 {SUF}", "customer_id": u["id"],
                            "customer_name": u["display_name"], "provider_id": "p", "provider_name": "P", "amount_cents": amount,
                            "fee_model": "v4", "buyer_fee_cents": 150, "seller_fee_cents": 1000, "protection_cents": 150,
                            "status": "accepted", "payment_status": "unpaid", "created_at": NOW(), **extra})
    made["bookings"].append(bid)
    return bid, u


class TestSchoolPromos:
    def test_invalid_school_400(self, tok):
        r = requests.post(f"{API}/admin/promo-codes", headers=tok["admin"],
                          json={"code": f"BAD{SUF}", "kind": "percent", "value": 10, "institution_ids": ["nope"]}, timeout=30)
        assert r.status_code == 400

    def test_non_admin_403(self, tok):
        r = requests.post(f"{API}/admin/promo-codes", headers=tok["liam"], json={"code": f"X{SUF}", "kind": "percent", "value": 10}, timeout=30)
        assert r.status_code == 403
        assert requests.get(f"{API}/admin/promo-codes/whatever/report", headers=tok["liam"], timeout=30).status_code == 403

    def test_school_only_code_flow(self, tok, promo_ctx):
        made, uoft = promo_ctx["made"], promo_ctx["uoft"]
        code = f"UT{SUF}"
        r = requests.post(f"{API}/admin/promo-codes", headers=tok["admin"],
                          json={"code": code, "kind": "percent", "value": 10, "institution_ids": [uoft["id"]]}, timeout=30)
        assert r.status_code == 200, r.text
        p = r.json()
        made["promos"].append(p["id"])
        assert p["institution_names"] == ["University of Toronto"]
        # McGill student blocked
        bl, _ = _unpaid_booking("liam@urezource.ca", made)
        r = requests.get(f"{API}/bookings/{bl}/discount", headers=tok["liam"], params={"code": code}, timeout=30)
        assert r.status_code == 409 and "only for students at University of Toronto" in r.text
        # UofT student OK
        bs, _ = _unpaid_booking("sara@urezource.ca", made)
        r = requests.get(f"{API}/bookings/{bs}/discount", headers=tok["sara"], params={"code": code}, timeout=30)
        assert r.status_code == 200, r.text
        # clear the school limit → McGill now passes
        r = requests.patch(f"{API}/admin/promo-codes/{p['id']}", headers=tok["admin"], json={"institution_ids": []}, timeout=30)
        assert r.status_code == 200 and not r.json().get("institution_ids")
        r = requests.get(f"{API}/bookings/{bl}/discount", headers=tok["liam"], params={"code": code}, timeout=30)
        assert r.status_code == 200, r.text

    def test_report_math(self, tok, promo_ctx):
        made = promo_ctx["made"]
        r = requests.post(f"{API}/admin/promo-codes", headers=tok["admin"], json={"code": f"RP{SUF}", "kind": "fixed", "value": 500}, timeout=30)
        assert r.status_code == 200
        pid = r.json()["id"]
        made["promos"].append(pid)
        r = requests.get(f"{API}/admin/promo-codes/{pid}/report", headers=tok["admin"], timeout=30)
        assert r.status_code == 200 and r.json()["uses"] == 0 and r.json()["avg_booking_cents"] == 0
        paid = dict(promo_code_id=pid, payment_status="paid", discount_source="promo")
        _unpaid_booking("sara@urezource.ca", made, 4000, **paid, discount_cents=500, paid_at=NOW() - timedelta(hours=3))
        _unpaid_booking("sara@urezource.ca", made, 6000, **paid, discount_cents=500, paid_at=NOW() - timedelta(hours=2))
        _unpaid_booking("liam@urezource.ca", made, 2000, **{**paid, "payment_status": "refunded"}, discount_cents=300,
                        refunded_cents=2000, paid_at=NOW() - timedelta(hours=1))
        _unpaid_booking("liam@urezource.ca", made, 9999, promo_code_id=pid, discount_cents=500)  # unpaid: excluded
        d = requests.get(f"{API}/admin/promo-codes/{pid}/report", headers=tok["admin"], timeout=30).json()
        assert d["uses"] == 3 and d["students"] == 2
        assert d["discount_cents"] == 1300 and d["booking_cents"] == 12000 and d["avg_booking_cents"] == 4000
        assert d["refunded_uses"] == 1
        bs = {s["school"]: s for s in d["by_school"]}
        assert bs["University of Toronto"]["uses"] == 2 and bs["University of Toronto"]["booking_cents"] == 10000
        assert bs["McGill University"]["uses"] == 1 and bs["McGill University"]["discount_cents"] == 300
        assert len(d["recent"]) == 3 and d["recent"][0]["amount_cents"] == 2000
        assert requests.get(f"{API}/admin/promo-codes/nope/report", headers=tok["admin"], timeout=30).status_code == 404


# ---------------------------------------------------------------- boost results
class TestBoostResults:
    def test_views_and_boost_results(self, tok):
        maya = DB.users.find_one({"email": "maya@urezource.ca"})
        lid = str(uuid.uuid4())
        DB.listings.insert_one({"id": lid, "provider_id": maya["id"], "provider_name": "Maya", "title": f"TEST_it20 boost {SUF}",
                                "listing_type": "service", "category_slug": "tutoring", "price_cents": 2000, "currency": "cad",
                                "status": "active", "photos": [], "created_at": NOW() - timedelta(days=30)})
        try:
            today = NOW().date().isoformat()
            requests.get(f"{API}/listings/{lid}", headers=tok["maya"], timeout=30)  # owner: not counted
            assert DB.listing_views.find_one({"listing_id": lid}) is None
            requests.get(f"{API}/listings/{lid}", headers=tok["liam"], timeout=30)
            requests.get(f"{API}/listings/{lid}", headers=tok["sara"], timeout=30)
            assert DB.listing_views.find_one({"listing_id": lid, "day": today})["views"] == 2
            # owner-only
            assert requests.get(f"{API}/listings/{lid}/boost-results", headers=tok["liam"], timeout=30).status_code == 404
            r = requests.get(f"{API}/listings/{lid}/boost-results", headers=tok["maya"], timeout=30)
            assert r.status_code == 200 and r.json()["boosts"] == []
            # seed a paid boost 2 days ago, +5 days remaining
            start = NOW() - timedelta(days=2)
            DB.boosts.insert_one({"id": f"TEST_{SUF}", "listing_id": lid, "user_id": maya["id"], "status": "paid",
                                  "paid_at": start, "boosted_until": NOW() + timedelta(days=5)})
            DB.listing_views.update_one({"listing_id": lid, "day": (NOW() - timedelta(days=1)).date().isoformat()}, {"$set": {"views": 5}}, upsert=True)
            DB.listing_views.update_one({"listing_id": lid, "day": (NOW() - timedelta(days=3)).date().isoformat()}, {"$set": {"views": 4}}, upsert=True)
            DB.favorites.insert_many([{"id": f"TEST_f{i}_{SUF}", "user_id": f"u{i}", "listing_id": lid, "created_at": NOW() - timedelta(days=d)}
                                      for i, d in enumerate([1, 1.5, 3])])
            DB.bookings.insert_many([
                {"id": f"TEST_b1_{SUF}", "listing_id": lid, "payment_status": "paid", "created_at": NOW() - timedelta(days=1)},
                {"id": f"TEST_b2_{SUF}", "listing_id": lid, "payment_status": "unpaid", "created_at": NOW() - timedelta(days=1)},
                {"id": f"TEST_b3_{SUF}", "listing_id": lid, "payment_status": "paid", "created_at": NOW() - timedelta(days=3)}])
            d = requests.get(f"{API}/listings/{lid}/boost-results", headers=tok["maya"], timeout=30).json()
            assert len(d["boosts"]) == 1
            b = d["boosts"][0]
            assert b["active"] is True
            assert b["during"] == {"views": 7, "saves": 2, "requests": 2, "paid": 1}, b["during"]
            assert b["before"]["saves"] == 1 and b["before"]["requests"] == 1 and b["before"]["paid"] == 1, b["before"]
            assert b["before"]["views"] >= 4, b["before"]
        finally:
            DB.listings.delete_one({"id": lid})
            DB.listing_views.delete_many({"listing_id": lid})
            DB.boosts.delete_many({"listing_id": lid})
            DB.favorites.delete_many({"listing_id": lid})
            DB.bookings.delete_many({"listing_id": lid})
