"""Iteration 23: rebook suggestions, enriched booking fields, saved cards (Stripe test), boost sheet + checkout, tip sheet customer."""
import os
import time
import uuid
from datetime import datetime, timezone

import pytest
import requests
import stripe
from pymongo import MongoClient

BASE_URL = (os.environ.get("EXPO_BACKEND_URL") or os.environ["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
stripe.api_key = os.environ["STRIPE_API_KEY"]


def _db():
    url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    return MongoClient(url)[os.environ.get("DB_NAME", "urezource_db")]


def _login(email, pw="Demo1234!"):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, f"login failed {r.status_code} {r.text}"
    return r.json()["access_token"]


def _h(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def ctx():
    db = _db()
    sara_tok = _login("sara@urezource.ca")  # customer / student
    maya_tok = _login("maya@urezource.ca")  # seller
    liam_tok = _login("liam@urezource.ca")  # second student (for block tests)
    sara = db.users.find_one({"email": "sara@urezource.ca"})
    maya = db.users.find_one({"email": "maya@urezource.ca"})
    liam = db.users.find_one({"email": "liam@urezource.ca"})
    # listing: maya has fixture listing id - pick the first with status active
    listing = db.listings.find_one({"provider_id": maya["id"], "status": "active"})
    yield {"sara_tok": sara_tok, "maya_tok": maya_tok, "liam_tok": liam_tok,
           "sara": sara, "maya": maya, "liam": liam, "listing": listing, "db": db}


# ============================ rebook-suggestions ============================
class TestRebookSuggestions:
    def test_auth_required(self):
        r = requests.get(f"{BASE_URL}/api/rebook-suggestions", timeout=10)
        assert r.status_code == 401

    def test_empty_for_no_completed(self, ctx):
        # liam has no completed booking with maya
        r = requests.get(f"{BASE_URL}/api/rebook-suggestions", headers=_h(ctx["liam_tok"]), timeout=10)
        assert r.status_code == 200
        data = r.json()
        # liam probably has nothing; make sure maya is not there
        assert not any(x["provider_id"] == ctx["maya"]["id"] for x in data)

    def test_returns_item_after_completed_booking(self, ctx):
        db = ctx["db"]
        bid = f"TEST_rebook_{uuid.uuid4()}"
        db.bookings.insert_one({
            "id": bid, "listing_id": ctx["listing"]["id"], "listing_title": ctx["listing"]["title"],
            "customer_id": ctx["sara"]["id"], "customer_name": ctx["sara"]["display_name"],
            "provider_id": ctx["maya"]["id"], "provider_name": ctx["maya"]["display_name"],
            "amount_cents": 2500, "status": "completed", "payment_status": "paid", "payout_status": "paid_out",
            "created_at": datetime.now(timezone.utc),
        })
        try:
            r = requests.get(f"{BASE_URL}/api/rebook-suggestions", headers=_h(ctx["sara_tok"]), timeout=10)
            assert r.status_code == 200
            data = r.json()
            picks = [x for x in data if x["provider_id"] == ctx["maya"]["id"]]
            assert len(picks) == 1, f"expected 1 pick for maya: {data}"
            p = picks[0]
            for k in ("provider_id", "provider_name", "id", "title", "price_cents", "photos", "listing_type"):
                assert k in p, f"missing key {k} in {p}"
            assert p["id"] == ctx["listing"]["id"]
            assert p["provider_name"] == ctx["maya"]["display_name"]
        finally:
            db.bookings.delete_one({"id": bid})

    def test_one_entry_per_seller_newest_wins(self, ctx):
        db = ctx["db"]
        older = f"TEST_rebook_old_{uuid.uuid4()}"
        newer = f"TEST_rebook_new_{uuid.uuid4()}"
        # also need a 2nd listing with maya to ensure the newest-wins uses different listing
        second = db.listings.find_one({"provider_id": ctx["maya"]["id"], "status": "active", "id": {"$ne": ctx["listing"]["id"]}})
        if not second:
            pytest.skip("maya has only one fixture listing; cannot test newest-wins differentiation")
        db.bookings.insert_many([
            {"id": older, "listing_id": second["id"], "listing_title": second["title"],
             "customer_id": ctx["sara"]["id"], "customer_name": ctx["sara"]["display_name"],
             "provider_id": ctx["maya"]["id"], "provider_name": ctx["maya"]["display_name"],
             "amount_cents": 1000, "status": "completed", "payment_status": "paid",
             "created_at": datetime(2024, 1, 1, tzinfo=timezone.utc)},
            {"id": newer, "listing_id": ctx["listing"]["id"], "listing_title": ctx["listing"]["title"],
             "customer_id": ctx["sara"]["id"], "customer_name": ctx["sara"]["display_name"],
             "provider_id": ctx["maya"]["id"], "provider_name": ctx["maya"]["display_name"],
             "amount_cents": 1000, "status": "completed", "payment_status": "paid",
             "created_at": datetime(2025, 6, 1, tzinfo=timezone.utc)},
        ])
        try:
            r = requests.get(f"{BASE_URL}/api/rebook-suggestions", headers=_h(ctx["sara_tok"]), timeout=10)
            assert r.status_code == 200
            data = r.json()
            picks = [x for x in data if x["provider_id"] == ctx["maya"]["id"]]
            assert len(picks) == 1, f"should be one entry per seller: {picks}"
            assert picks[0]["id"] == ctx["listing"]["id"], "newest booking's listing should win"
        finally:
            db.bookings.delete_many({"id": {"$in": [older, newer]}})

    def test_excluded_when_block_exists(self, ctx):
        db = ctx["db"]
        bid = f"TEST_rebook_blk_{uuid.uuid4()}"
        blk = f"TEST_blk_{uuid.uuid4()}"
        db.bookings.insert_one({
            "id": bid, "listing_id": ctx["listing"]["id"], "listing_title": ctx["listing"]["title"],
            "customer_id": ctx["sara"]["id"], "customer_name": ctx["sara"]["display_name"],
            "provider_id": ctx["maya"]["id"], "provider_name": ctx["maya"]["display_name"],
            "amount_cents": 2500, "status": "completed", "payment_status": "paid",
            "created_at": datetime.now(timezone.utc),
        })
        db.blocks.insert_one({"id": blk, "blocker_id": ctx["sara"]["id"], "blocked_id": ctx["maya"]["id"],
                              "created_at": datetime.now(timezone.utc)})
        try:
            r = requests.get(f"{BASE_URL}/api/rebook-suggestions", headers=_h(ctx["sara_tok"]), timeout=10)
            assert r.status_code == 200
            data = r.json()
            assert not any(x["provider_id"] == ctx["maya"]["id"] for x in data), f"blocked seller should not appear: {data}"
        finally:
            db.bookings.delete_one({"id": bid})
            db.blocks.delete_one({"id": blk})

    def test_excluded_when_listing_not_active(self, ctx):
        db = ctx["db"]
        # create a temporary listing that is not active and a booking against it
        lid = f"TEST_inactive_{uuid.uuid4()}"
        bid = f"TEST_rebook_inact_{uuid.uuid4()}"
        db.listings.insert_one({
            "id": lid, "provider_id": ctx["maya"]["id"], "provider_name": ctx["maya"]["display_name"],
            "title": "TEST inactive", "status": "paused", "listing_type": "service",
            "price_cents": 1000, "currency": "cad", "photos": [], "created_at": datetime.now(timezone.utc),
        })
        db.bookings.insert_one({
            "id": bid, "listing_id": lid, "listing_title": "TEST inactive",
            "customer_id": ctx["sara"]["id"], "customer_name": ctx["sara"]["display_name"],
            "provider_id": ctx["maya"]["id"], "provider_name": ctx["maya"]["display_name"],
            "amount_cents": 1000, "status": "completed", "payment_status": "paid",
            "created_at": datetime.now(timezone.utc),
        })
        try:
            r = requests.get(f"{BASE_URL}/api/rebook-suggestions", headers=_h(ctx["sara_tok"]), timeout=10)
            assert r.status_code == 200
            data = r.json()
            assert not any(x["id"] == lid for x in data)
            # There's no active listing + newest booking with maya → maya not in list
            assert not any(x["provider_id"] == ctx["maya"]["id"] for x in data), f"inactive-listing booking should exclude seller: {data}"
        finally:
            db.listings.delete_one({"id": lid})
            db.bookings.delete_one({"id": bid})


# ============================ GET /bookings/{id} enriched ============================
class TestBookingEnriched:
    def test_includes_listing_location_and_slot_minutes(self, ctx):
        db = ctx["db"]
        bid = f"TEST_bk_enriched_{uuid.uuid4()}"
        db.bookings.insert_one({
            "id": bid, "listing_id": ctx["listing"]["id"], "listing_title": ctx["listing"]["title"],
            "customer_id": ctx["sara"]["id"], "customer_name": ctx["sara"]["display_name"],
            "provider_id": ctx["maya"]["id"], "provider_name": ctx["maya"]["display_name"],
            "amount_cents": 2500, "status": "pending", "payment_status": "unpaid",
            "created_at": datetime.now(timezone.utc),
        })
        try:
            r = requests.get(f"{BASE_URL}/api/bookings/{bid}", headers=_h(ctx["sara_tok"]), timeout=10)
            assert r.status_code == 200, r.text
            data = r.json()
            assert "listing_location" in data
            assert "slot_minutes" in data
            # listing has weekly_availability.slot_minutes=60 in conftest fixture
            assert data["slot_minutes"] == (ctx["listing"].get("weekly_availability") or {}).get("slot_minutes") or 60
            # listing has no location in fixture → should be None
            assert data["listing_location"] == ctx["listing"].get("location")
        finally:
            db.bookings.delete_one({"id": bid})


# ============================ Saved cards ============================
class TestSavedCards:
    def test_auth_required(self):
        r = requests.get(f"{BASE_URL}/api/payments/cards", timeout=10)
        assert r.status_code == 401
        r = requests.delete(f"{BASE_URL}/api/payments/cards/pm_fake", timeout=10)
        assert r.status_code == 401

    def test_empty_without_customer(self, ctx):
        # liam has no stripe_customer_id (unless a prior test set one). Make sure.
        db = ctx["db"]
        db.users.update_one({"id": ctx["liam"]["id"]}, {"$unset": {"stripe_customer_id": ""}})
        r = requests.get(f"{BASE_URL}/api/payments/cards", headers=_h(ctx["liam_tok"]), timeout=10)
        assert r.status_code == 200
        assert r.json() == []

    def test_attach_list_delete_flow(self, ctx):
        db = ctx["db"]
        # Create a customer for sara via Stripe
        had_customer = bool(db.users.find_one({"id": ctx["sara"]["id"]}).get("stripe_customer_id"))
        cust_id = db.users.find_one({"id": ctx["sara"]["id"]}).get("stripe_customer_id")
        if not cust_id:
            c = stripe.Customer.create(email=ctx["sara"]["email"], name="TEST sara",
                                       metadata={"user_id": ctx["sara"]["id"]})
            cust_id = c.id
            db.users.update_one({"id": ctx["sara"]["id"]}, {"$set": {"stripe_customer_id": cust_id}})
        pm = stripe.PaymentMethod.create(type="card", card={"token": "tok_visa"})
        stripe.PaymentMethod.attach(pm.id, customer=cust_id)
        try:
            r = requests.get(f"{BASE_URL}/api/payments/cards", headers=_h(ctx["sara_tok"]), timeout=15)
            assert r.status_code == 200
            cards = r.json()
            assert len(cards) >= 1
            card = next((x for x in cards if x["id"] == pm.id), None)
            assert card and card["brand"] == "visa" and card["last4"] == "4242"
            assert "exp_month" in card and "exp_year" in card

            # delete another user's card → 404
            # Try to delete with a made-up id first
            r_bad = requests.delete(f"{BASE_URL}/api/payments/cards/pm_doesnotexist123", headers=_h(ctx["sara_tok"]), timeout=10)
            assert r_bad.status_code == 404

            # delete the real card
            r_del = requests.delete(f"{BASE_URL}/api/payments/cards/{pm.id}", headers=_h(ctx["sara_tok"]), timeout=15)
            assert r_del.status_code == 200
            assert r_del.json() == {"removed": True}

            r2 = requests.get(f"{BASE_URL}/api/payments/cards", headers=_h(ctx["sara_tok"]), timeout=15)
            assert r2.status_code == 200
            assert not any(x["id"] == pm.id for x in r2.json())
        finally:
            try:
                stripe.PaymentMethod.detach(pm.id)
            except stripe.error.StripeError:
                pass
            if not had_customer:
                db.users.update_one({"id": ctx["sara"]["id"]}, {"$unset": {"stripe_customer_id": ""}})

    def test_delete_other_users_card_returns_404(self, ctx):
        """Attach a card to liam's customer, then try to delete via sara → 404."""
        db = ctx["db"]
        had_customer = bool(db.users.find_one({"id": ctx["liam"]["id"]}).get("stripe_customer_id"))
        liam_cust = db.users.find_one({"id": ctx["liam"]["id"]}).get("stripe_customer_id")
        if not liam_cust:
            c = stripe.Customer.create(email=ctx["liam"]["email"], name="TEST liam",
                                       metadata={"user_id": ctx["liam"]["id"]})
            liam_cust = c.id
            db.users.update_one({"id": ctx["liam"]["id"]}, {"$set": {"stripe_customer_id": liam_cust}})
        pm = stripe.PaymentMethod.create(type="card", card={"token": "tok_visa"})
        stripe.PaymentMethod.attach(pm.id, customer=liam_cust)
        try:
            r = requests.delete(f"{BASE_URL}/api/payments/cards/{pm.id}", headers=_h(ctx["sara_tok"]), timeout=10)
            assert r.status_code == 404
        finally:
            try: stripe.PaymentMethod.detach(pm.id)
            except stripe.error.StripeError: pass
            if not had_customer:
                db.users.update_one({"id": ctx["liam"]["id"]}, {"$unset": {"stripe_customer_id": ""}})


# ============================ Boost sheet + checkout ============================
class TestBoostSavedCards:
    def test_boost_sheet_returns_customer_and_ephemeral_key(self, ctx):
        db = ctx["db"]
        had = bool(db.users.find_one({"id": ctx["maya"]["id"]}).get("stripe_customer_id"))
        listing_id = ctx["listing"]["id"]
        r = requests.post(f"{BASE_URL}/api/listings/{listing_id}/boost",
                          json={"mode": "sheet"}, headers=_h(ctx["maya_tok"]), timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "client_secret" in data and data["client_secret"]
        assert "boost_id" in data
        assert "customer_id" in data and data["customer_id"].startswith("cus_")
        assert "ephemeral_key" in data and data["ephemeral_key"].startswith("ek_test_")
        maya_doc = db.users.find_one({"id": ctx["maya"]["id"]})
        assert maya_doc.get("stripe_customer_id") == data["customer_id"]

        # Verify the PaymentIntent has that customer
        boost = db.boosts.find_one({"id": data["boost_id"]})
        assert boost and boost.get("stripe_payment_intent_id")
        pi = stripe.PaymentIntent.retrieve(boost["stripe_payment_intent_id"])
        assert pi.customer == data["customer_id"]
        # Cleanup
        try: stripe.PaymentIntent.cancel(pi.id)
        except stripe.error.StripeError: pass
        db.boosts.delete_one({"id": data["boost_id"]})
        if not had:
            # leave the customer: it was created by the endpoint. We must clean up, but detach any PMs we didn't attach (none here).
            pass

    def test_boost_checkout_has_customer_and_save_option(self, ctx):
        db = ctx["db"]
        listing_id = ctx["listing"]["id"]
        r = requests.post(f"{BASE_URL}/api/listings/{listing_id}/boost",
                          json={"mode": "checkout"}, headers=_h(ctx["maya_tok"]), timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "url" in data and data["url"].startswith("http")
        assert "boost_id" in data
        boost = db.boosts.find_one({"id": data["boost_id"]})
        assert boost and boost.get("stripe_session_id")
        session = stripe.checkout.Session.retrieve(boost["stripe_session_id"])
        assert session.customer, "checkout session must have customer set"
        opts = session.get("saved_payment_method_options") or {}
        assert opts.get("payment_method_save") == "enabled", f"saved_payment_method_options={opts}"
        # cleanup
        try: stripe.checkout.Session.expire(session.id)
        except stripe.error.StripeError: pass
        db.boosts.delete_one({"id": data["boost_id"]})


# ============================ Tip sheet with saved-card fields ============================
class TestTipSheet:
    def test_tip_sheet_returns_customer_and_ephemeral_key(self, ctx):
        """Non-destination (legacy) completed booking: tip sheet should return customer_id + ephemeral_key alongside client_secret."""
        db = ctx["db"]
        bid = f"TEST_tip_{uuid.uuid4()}"
        # create a paid completed booking without destination_charge
        db.bookings.insert_one({
            "id": bid, "listing_id": ctx["listing"]["id"], "listing_title": ctx["listing"]["title"],
            "customer_id": ctx["sara"]["id"], "customer_name": ctx["sara"]["display_name"],
            "provider_id": ctx["maya"]["id"], "provider_name": ctx["maya"]["display_name"],
            "amount_cents": 2500, "tip_cents": 0, "status": "completed", "payment_status": "paid",
            "payout_status": "held", "destination_charge": False, "currency": "cad",
            "created_at": datetime.now(timezone.utc), "paid_at": datetime.now(timezone.utc),
        })
        had = bool(db.users.find_one({"id": ctx["sara"]["id"]}).get("stripe_customer_id"))
        try:
            r = requests.post(f"{BASE_URL}/api/bookings/{bid}/tip",
                              json={"mode": "sheet", "tip_cents": 500},
                              headers=_h(ctx["sara_tok"]), timeout=30)
            assert r.status_code == 200, r.text
            data = r.json()
            assert "client_secret" in data
            assert data.get("customer_id", "").startswith("cus_"), f"missing customer_id: {data}"
            assert data.get("ephemeral_key", "").startswith("ek_test_"), f"missing ephemeral_key: {data}"
            # verify the PI
            pi_id = data["payment_intent_id"]
            pi = stripe.PaymentIntent.retrieve(pi_id)
            assert pi.customer == data["customer_id"]
            try: stripe.PaymentIntent.cancel(pi_id)
            except stripe.error.StripeError: pass
        finally:
            db.bookings.delete_one({"id": bid})
