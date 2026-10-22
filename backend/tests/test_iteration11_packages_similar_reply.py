"""Iteration 11 — Packages + Questions, Similar Listings, Reply-Time Badges.

Covers:
  - POST/PATCH /api/listings with packages[] and questions[]
  - POST /api/bookings honours packages (price, 400 if missing tier), questions (400 if blank)
  - Offer booking bypasses package requirement and offer price wins
  - GET /api/listings/{id}/similar excludes self/own/blocked
  - Reply-time badge: after 3+ replies, provider_reply_minutes + stats.reply_minutes populated
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://student-marketplace-81.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

CRED = {
    "maya": ("maya@urezource.ca", "Demo1234!"),
    "sara": ("sara@urezource.ca", "Demo1234!"),
    "liam": ("liam@urezource.ca", "Demo1234!"),
}


def _login(email: str, password: str) -> dict:
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=20)
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    data = r.json()
    tok = data.get("access_token") or data.get("token")
    assert tok, f"no token in {data}"
    return {"token": tok, "user": data["user"], "headers": {"Authorization": f"Bearer {tok}"}}


@pytest.fixture(scope="module")
def users():
    return {k: _login(*v) for k, v in CRED.items()}


@pytest.fixture(scope="module")
def created_ids():
    bag = {"listings": [], "bookings": [], "offers": []}
    yield bag
    # Best-effort cleanup via Mongo
    try:
        from pymongo import MongoClient
        c = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
        db = c[os.environ.get("DB_NAME", "urezource_db")]
        if bag["listings"]:
            db.listings.delete_many({"id": {"$in": bag["listings"]}})
        if bag["bookings"]:
            db.bookings.delete_many({"id": {"$in": bag["bookings"]}})
        if bag["offers"]:
            db.offers.delete_many({"id": {"$in": bag["offers"]}})
    except Exception as e:
        print("cleanup failed:", e)


# ---------- Packages + Questions on listings ----------

class TestPackagesAndQuestions:

    def test_create_listing_with_packages_and_questions(self, users, created_ids):
        maya = users["maya"]
        payload = {
            "title": "TEST_iter11 Tutoring Session",
            "description": "TEST_iter11 — package + question tutoring listing.",
            "category_slug": "tutoring",
            "listing_type": "service",
            "price_cents": 3000,
            "currency": "cad",
            "packages": [
                {"tier": "basic", "name": "30 min", "price_cents": 2000, "description": "Quick help"},
                {"tier": "standard", "name": "1 hour", "price_cents": 4000, "description": "Full session"},
                {"tier": "premium", "name": "2 hours", "price_cents": 6000, "description": "Deep dive"},
            ],
            "questions": ["What subject?", "What's your current level?"],
        }
        r = requests.post(f"{API}/listings", json=payload, headers=maya["headers"], timeout=20)
        assert r.status_code == 200, r.text
        doc = r.json()
        assert len(doc["packages"]) == 3
        assert {p["tier"] for p in doc["packages"]} == {"basic", "standard", "premium"}
        assert doc["questions"] == ["What subject?", "What's your current level?"]
        created_ids["listings"].append(doc["id"])
        created_ids["listing_with_pkgs"] = doc["id"]

    def test_patch_listing_updates_packages_and_questions(self, users, created_ids):
        maya = users["maya"]
        lid = created_ids["listing_with_pkgs"]
        patch = {
            "packages": [
                {"tier": "basic", "name": "15 min", "price_cents": 1500, "description": "short"},
                {"tier": "premium", "name": "3 hours", "price_cents": 8000, "description": "max"},
            ],
            "questions": ["New Q1?", "New Q2?", "New Q3?"],
        }
        r = requests.patch(f"{API}/listings/{lid}", json=patch, headers=maya["headers"], timeout=20)
        assert r.status_code == 200, r.text
        doc = r.json()
        assert len(doc["packages"]) == 2
        assert doc["questions"] == ["New Q1?", "New Q2?", "New Q3?"]

        # Restore for subsequent tests
        restore = {
            "packages": [
                {"tier": "basic", "name": "30 min", "price_cents": 2000, "description": "Quick help"},
                {"tier": "standard", "name": "1 hour", "price_cents": 4000, "description": "Full session"},
                {"tier": "premium", "name": "2 hours", "price_cents": 6000, "description": "Deep dive"},
            ],
            "questions": ["What subject?", "What's your current level?"],
        }
        r2 = requests.patch(f"{API}/listings/{lid}", json=restore, headers=maya["headers"], timeout=20)
        assert r2.status_code == 200

    def test_booking_without_package_tier_is_400(self, users, created_ids):
        sara = users["sara"]
        lid = created_ids["listing_with_pkgs"]
        r = requests.post(f"{API}/bookings",
                          json={"listing_id": lid,
                                "answers": ["Math", "First year"]},
                          headers=sara["headers"], timeout=20)
        assert r.status_code == 400, r.text
        assert "package" in r.text.lower()

    def test_booking_with_blank_answers_is_400(self, users, created_ids):
        sara = users["sara"]
        lid = created_ids["listing_with_pkgs"]
        r = requests.post(f"{API}/bookings",
                          json={"listing_id": lid, "package_tier": "basic", "answers": ["", "   "]},
                          headers=sara["headers"], timeout=20)
        assert r.status_code == 400, r.text
        assert "answer" in r.text.lower() or "question" in r.text.lower()

    def test_booking_with_missing_answers_is_400(self, users, created_ids):
        sara = users["sara"]
        lid = created_ids["listing_with_pkgs"]
        r = requests.post(f"{API}/bookings",
                          json={"listing_id": lid, "package_tier": "basic"},
                          headers=sara["headers"], timeout=20)
        assert r.status_code == 400, r.text

    def test_booking_with_premium_package_and_answers_saves_everything(self, users, created_ids):
        sara = users["sara"]
        lid = created_ids["listing_with_pkgs"]
        r = requests.post(f"{API}/bookings",
                          json={"listing_id": lid,
                                "package_tier": "premium",
                                "answers": ["Calculus", "Second year"]},
                          headers=sara["headers"], timeout=20)
        assert r.status_code == 200, r.text
        b = r.json()
        created_ids["bookings"].append(b["id"])
        assert b["amount_cents"] == 6000, f"expected premium price 6000, got {b['amount_cents']}"
        assert b.get("package", {}).get("tier") == "premium"
        assert b.get("package", {}).get("price_cents") == 6000
        ans = b.get("answers") or []
        assert len(ans) == 2
        assert ans[0]["question"] == "What subject?" and ans[0]["answer"] == "Calculus"
        assert ans[1]["question"] == "What's your current level?" and ans[1]["answer"] == "Second year"

        # GET persistence check
        g = requests.get(f"{API}/bookings/{b['id']}", headers=sara["headers"], timeout=20)
        assert g.status_code == 200
        gb = g.json()
        assert gb["amount_cents"] == 6000
        assert gb["package"]["tier"] == "premium"
        assert len(gb["answers"]) == 2


# ---------- Offer bypasses packages and price wins ----------

class TestOfferBypassesPackage:

    def test_accepted_offer_price_wins_over_package(self, users, created_ids):
        maya = users["maya"]
        liam = users["liam"]
        # Create a dedicated listing with packages but no availability
        payload = {
            "title": "TEST_iter11 Offer+Pkg Listing",
            "description": "TEST_iter11 offer vs pkg",
            "category_slug": "tutoring",
            "listing_type": "service",
            "price_cents": 5000,
            "currency": "cad",
            "packages": [
                {"tier": "basic", "name": "A", "price_cents": 2500, "description": ""},
                {"tier": "premium", "name": "C", "price_cents": 7000, "description": ""},
            ],
            "questions": [],
        }
        r = requests.post(f"{API}/listings", json=payload, headers=maya["headers"], timeout=20)
        assert r.status_code == 200, r.text
        lid = r.json()["id"]
        created_ids["listings"].append(lid)

        # Liam offers $20, Maya accepts
        r = requests.post(f"{API}/listings/{lid}/offers", json={"amount_cents": 2000, "message": "TEST_iter11"},
                          headers=liam["headers"], timeout=20)
        assert r.status_code == 200, r.text
        offer_id = r.json()["id"]
        created_ids["offers"].append(offer_id)

        r = requests.post(f"{API}/offers/{offer_id}/accept", headers=maya["headers"], timeout=20)
        assert r.status_code == 200, r.text

        # Book with offer_id WITHOUT package_tier
        r = requests.post(f"{API}/bookings",
                          json={"listing_id": lid, "offer_id": offer_id},
                          headers=liam["headers"], timeout=20)
        assert r.status_code == 200, f"expected offer booking without package to succeed: {r.text}"
        b = r.json()
        created_ids["bookings"].append(b["id"])
        assert b["amount_cents"] == 2000, f"offer price should win: {b['amount_cents']}"
        assert b.get("offer_id") == offer_id


# ---------- Similar listings ----------

class TestSimilarListings:

    def test_similar_excludes_self_and_same_provider(self, users, created_ids):
        maya = users["maya"]
        sara = users["sara"]
        # Maya makes two listings in same category
        base_payload = {
            "description": "TEST_iter11 similar base",
            "category_slug": "tutoring",
            "listing_type": "service",
            "price_cents": 1000,
            "currency": "cad",
        }
        a = requests.post(f"{API}/listings", json={**base_payload, "title": "TEST_iter11 Maya A"},
                          headers=maya["headers"], timeout=20).json()
        b = requests.post(f"{API}/listings", json={**base_payload, "title": "TEST_iter11 Maya B"},
                          headers=maya["headers"], timeout=20).json()
        s = requests.post(f"{API}/listings", json={**base_payload, "title": "TEST_iter11 Sara X"},
                          headers=sara["headers"], timeout=20).json()
        created_ids["listings"].extend([a["id"], b["id"], s["id"]])

        r = requests.get(f"{API}/listings/{a['id']}/similar?limit=8", timeout=20)
        assert r.status_code == 200, r.text
        rows = r.json()
        ids = [l["id"] for l in rows]
        # self excluded
        assert a["id"] not in ids
        # same provider excluded (Maya's other listing)
        assert b["id"] not in ids, f"Maya's own other listing should be excluded, got {ids}"
        # Sara's listing in same category should appear
        assert s["id"] in ids, f"Expected Sara's listing in similar results. Got {ids}"
        # Length within limit
        assert len(rows) <= 8

    def test_similar_404_for_missing(self):
        r = requests.get(f"{API}/listings/nope-not-real/similar", timeout=20)
        assert r.status_code == 404


# ---------- Reply time badge ----------

class TestReplyTimeBadge:

    def _send(self, sender_h: dict, to_id: str, text: str, listing_id: str = None) -> dict:
        payload = {"to_user_id": to_id, "text": text}
        if listing_id:
            payload["listing_id"] = listing_id
        r = requests.post(f"{API}/messages", json=payload, headers=sender_h, timeout=20)
        assert r.status_code == 200, r.text
        return r.json()

    def test_reply_time_populates_after_three_replies(self, users, created_ids):
        maya = users["maya"]
        sara = users["sara"]

        # Reset Maya's reply samples so this test is deterministic
        try:
            from pymongo import MongoClient
            c = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
            db = c[os.environ.get("DB_NAME", "urezource_db")]
            db.users.update_one({"id": maya["user"]["id"]},
                                {"$unset": {"reply_samples": "", "reply_minutes": "", "reply_count": ""}})
        except Exception as e:
            pytest.skip(f"mongo reset failed: {e}")

        # Sara → Maya, Maya replies — repeated 3 times
        for i in range(3):
            self._send(sara["headers"], maya["user"]["id"], f"TEST_iter11 Sara ping {i}")
            time.sleep(0.3)
            self._send(maya["headers"], sara["user"]["id"], f"TEST_iter11 Maya reply {i}")
            time.sleep(0.2)

        # Create a listing by Maya and check provider_reply_minutes present
        r = requests.post(f"{API}/listings", json={
            "title": "TEST_iter11 Reply Badge Listing",
            "description": "TEST_iter11 reply badge",
            "category_slug": "tutoring",
            "listing_type": "service",
            "price_cents": 1500,
            "currency": "cad",
        }, headers=maya["headers"], timeout=20)
        assert r.status_code == 200, r.text
        lid = r.json()["id"]
        created_ids["listings"].append(lid)

        g = requests.get(f"{API}/listings/{lid}", timeout=20)
        assert g.status_code == 200
        doc = g.json()
        assert "provider_reply_minutes" in doc
        assert doc["provider_reply_minutes"] is not None, (
            f"After 3 replies, provider_reply_minutes should be populated, got {doc.get('provider_reply_minutes')}")
        assert isinstance(doc["provider_reply_minutes"], (int, float))

        # Public user profile stats.reply_minutes should also be populated
        u = requests.get(f"{API}/users/{maya['user']['id']}", timeout=20)
        assert u.status_code == 200
        prof = u.json()
        assert prof["stats"]["reply_minutes"] is not None, (
            f"Expected stats.reply_minutes populated, got {prof['stats']['reply_minutes']}")

    def test_reply_minutes_null_before_three_replies(self, users):
        liam = users["liam"]
        # Fresh user with no reply samples: reset first
        try:
            from pymongo import MongoClient
            c = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
            db = c[os.environ.get("DB_NAME", "urezource_db")]
            db.users.update_one({"id": liam["user"]["id"]},
                                {"$unset": {"reply_samples": "", "reply_minutes": "", "reply_count": ""}})
        except Exception as e:
            pytest.skip(f"mongo reset failed: {e}")

        u = requests.get(f"{API}/users/{liam['user']['id']}", timeout=20)
        assert u.status_code == 200
        prof = u.json()
        assert prof["stats"]["reply_minutes"] is None


# ---------- Regression smoke: offers flow still works ----------

class TestRegressionSmoke:

    def test_offers_endpoint_is_reachable(self, users):
        r = requests.get(f"{API}/offers", headers=users["sara"]["headers"], timeout=20)
        assert r.status_code == 200
        data = r.json()
        assert "sent" in data or isinstance(data, (list, dict))
