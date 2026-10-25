"""
uRezource backend API tests.
Covers: auth, institutions, categories, listings, favorites,
bookings (create/pay/complete), reviews, messages, guides,
reports, AI match, admin endpoints.
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://student-marketplace-81.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

DEMO_EMAIL = "maya@urezource.ca"
DEMO_PASS = "Demo1234!"
ADMIN_EMAIL = "admin@urezource.ca"
ADMIN_PASS = "Admin1234!"
SARA_EMAIL = "sara@urezource.ca"
SARA_PASS = "Demo1234!"


# ---------------- Fixtures ----------------
@pytest.fixture(scope="session")
def s():
    ses = requests.Session()
    ses.headers.update({"Content-Type": "application/json"})
    return ses


def _login(s, email, password):
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text[:200]}"
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def maya_token(s):
    return _login(s, DEMO_EMAIL, DEMO_PASS)


@pytest.fixture(scope="session")
def sara_token(s):
    return _login(s, SARA_EMAIL, SARA_PASS)


@pytest.fixture(scope="session")
def admin_token(s):
    return _login(s, ADMIN_EMAIL, ADMIN_PASS)


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


# ---------------- Auth ----------------
class TestAuth:
    def test_signup_new_user(self, s):
        email = f"test_{uuid.uuid4().hex[:8]}@urezource.ca"
        r = s.post(f"{API}/auth/signup", json={"email": email, "password": "Test1234!", "display_name": "Test User"})
        assert r.status_code in (200, 201), r.text
        data = r.json()
        assert "access_token" in data
        assert data["user"]["email"] == email

    def test_login_demo(self, s):
        r = s.post(f"{API}/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASS})
        assert r.status_code == 200
        assert "access_token" in r.json()

    def test_login_wrong_password(self, s):
        r = s.post(f"{API}/auth/login", json={"email": DEMO_EMAIL, "password": "wrong"})
        assert r.status_code in (400, 401)

    def test_me(self, s, maya_token):
        r = s.get(f"{API}/auth/me", headers=H(maya_token))
        assert r.status_code == 200
        u = r.json()
        assert u["email"] == DEMO_EMAIL
        assert u.get("institution_id"), "maya should have institution_id set"

    def test_me_unauth(self, s):
        r = s.get(f"{API}/auth/me")
        assert r.status_code in (401, 403)

    def test_patch_me(self, s, maya_token):
        r = s.patch(f"{API}/auth/me", headers=H(maya_token), json={"role_mode": "rezourcing"})
        assert r.status_code == 200
        assert r.json().get("role_mode") == "rezourcing"


# ---------------- Reference data ----------------
class TestReference:
    def test_provinces(self, s):
        r = s.get(f"{API}/provinces")
        assert r.status_code == 200
        assert isinstance(r.json(), list) and len(r.json()) > 5

    def test_categories(self, s):
        r = s.get(f"{API}/categories")
        assert r.status_code == 200
        cats = r.json()
        assert len(cats) > 0
        assert all("slug" in c for c in cats)

    def test_institutions_search(self, s):
        r = s.get(f"{API}/institutions", params={"q": "toronto"})
        assert r.status_code == 200
        assert isinstance(r.json(), list) and len(r.json()) > 0

    def test_institutions_province(self, s):
        r = s.get(f"{API}/institutions", params={"province": "ON"})
        assert r.status_code == 200
        insts = r.json()
        assert len(insts) > 0
        assert all(i.get("province") == "ON" for i in insts)


# ---------------- Listings ----------------
class TestListings:
    def test_list_listings(self, s):
        r = s.get(f"{API}/listings")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_list_with_filter(self, s):
        r = s.get(f"{API}/listings", params={"q": "photo"})
        assert r.status_code == 200

    def test_create_and_get(self, s, maya_token):
        cats = s.get(f"{API}/categories").json()
        cat_slug = cats[0]["slug"]
        payload = {
            "title": "TEST_Listing",
            "description": "Test listing description for pytest",
            "category_slug": cat_slug,
            "listing_type": "service",
            "price_cents": 2500,
            "currency": "CAD",
        }
        r = s.post(f"{API}/listings", json=payload, headers=H(maya_token))
        assert r.status_code in (200, 201), r.text
        lst = r.json()
        lid = lst["id"]
        # GET
        g = s.get(f"{API}/listings/{lid}")
        assert g.status_code == 200
        assert g.json()["title"] == "TEST_Listing"
        # PATCH (note: server requires full ListingIn schema on PATCH — see report)
        p = s.patch(f"{API}/listings/{lid}", json={**payload, "title": "TEST_Listing_Updated"}, headers=H(maya_token))
        assert p.status_code == 200
        # my listings
        m = s.get(f"{API}/my/listings", headers=H(maya_token))
        assert m.status_code == 200
        assert any(x["id"] == lid for x in m.json())
        # DELETE
        d = s.delete(f"{API}/listings/{lid}", headers=H(maya_token))
        assert d.status_code in (200, 204)


# ---------------- Favorites ----------------
class TestFavorites:
    def test_toggle_favorite(self, s, sara_token):
        listings = s.get(f"{API}/listings").json()
        if not listings:
            pytest.skip("no listings seeded")
        lid = listings[0]["id"]
        r1 = s.post(f"{API}/favorites/{lid}", headers=H(sara_token))
        assert r1.status_code in (200, 201)
        favs = s.get(f"{API}/favorites", headers=H(sara_token)).json()
        assert isinstance(favs, list)
        # toggle off
        s.post(f"{API}/favorites/{lid}", headers=H(sara_token))


def _booking_body(s, listing, notes):
    """Bookings now need an open time slot (services with weekly_availability) or dates (rentals)."""
    from datetime import date, timedelta
    body = {"listing_id": listing["id"], "notes": notes}
    if listing.get("listing_type") == "rental":
        d = date.today() + timedelta(days=400)
        body.update(start_date=d.isoformat(), end_date=(d + timedelta(days=1)).isoformat())
        return body
    sl = s.get(f"{API}/listings/{listing['id']}/slots", params={"days": 14}).json()
    for day in sl.get("days", []):
        for x in day["slots"]:
            if x["available"]:
                body["scheduled_at"] = x["at"]
                return body
    return body


def _bookable(listings, uid):
    return next((l for l in listings if l.get("provider_id") != uid and not l.get("packages") and not l.get("questions")
                 and l.get("listing_type") != "rental"), None)


# ---------------- Bookings + Reviews ----------------
class TestBookings:
    def test_booking_flow(self, s, maya_token, sara_token):
        # find a listing NOT owned by sara
        listings = s.get(f"{API}/listings").json()
        # get sara id
        sara_me = s.get(f"{API}/auth/me", headers=H(sara_token)).json()
        candidate = _bookable(listings, sara_me["id"])
        if not candidate:
            pytest.skip("no bookable listing")
        lid = candidate["id"]

        b = s.post(f"{API}/bookings", json=_booking_body(s, candidate, "TEST"), headers=H(sara_token))
        assert b.status_code in (200, 201), b.text
        bid = b.json()["id"]

        # customer list
        cl = s.get(f"{API}/bookings", params={"role": "customer"}, headers=H(sara_token))
        assert cl.status_code == 200
        assert any(x["id"] == bid for x in cl.json())

        # pay (mock)
        p = s.post(f"{API}/bookings/{bid}/pay", headers=H(sara_token))
        if p.status_code == 410:  # real Stripe test mode: demo pay disabled, checkout required
            s.post(f"{API}/bookings/{bid}/cancel", headers=H(sara_token))
            pytest.skip("demo pay disabled (Stripe test mode)")
        assert p.status_code == 200, p.text
        assert p.json().get("status") in ("paid", "confirmed")

        # complete (provider action)
        c = s.post(f"{API}/bookings/{bid}/complete", headers=H(maya_token))
        assert c.status_code == 200, c.text

        # review
        rv = s.post(f"{API}/reviews", json={"booking_id": bid, "rating": 5, "comment": "TEST great"}, headers=H(sara_token))
        assert rv.status_code in (200, 201), rv.text

        rvl = s.get(f"{API}/listings/{lid}/reviews")
        assert rvl.status_code == 200

    def test_booking_cancel(self, s, sara_token):
        listings = s.get(f"{API}/listings").json()
        sara_me = s.get(f"{API}/auth/me", headers=H(sara_token)).json()
        candidate = _bookable(listings, sara_me["id"])
        if not candidate:
            pytest.skip("no bookable listing")
        b = s.post(f"{API}/bookings", json=_booking_body(s, candidate, "TEST cancel"), headers=H(sara_token))
        assert b.status_code in (200, 201)
        bid = b.json()["id"]
        c = s.post(f"{API}/bookings/{bid}/cancel", headers=H(sara_token))
        assert c.status_code == 200


# ---------------- Messages ----------------
class TestMessages:
    def test_send_and_list(self, s, sara_token, maya_token):
        maya_me = s.get(f"{API}/auth/me", headers=H(maya_token)).json()
        r = s.post(f"{API}/messages", json={"to_user_id": maya_me["id"], "text": "TEST hi"}, headers=H(sara_token))
        assert r.status_code in (200, 201), r.text
        convos = s.get(f"{API}/conversations", headers=H(sara_token))
        assert convos.status_code == 200
        clist = convos.json()
        if clist:
            cid = clist[0]["id"]
            m = s.get(f"{API}/conversations/{cid}/messages", headers=H(sara_token))
            assert m.status_code == 200


# ---------------- Guides ----------------
class TestGuides:
    def test_list_guides(self, s):
        r = s.get(f"{API}/guides")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_get_guide(self, s):
        gs = s.get(f"{API}/guides").json()
        if not gs:
            pytest.skip("no guides")
        r = s.get(f"{API}/guides/{gs[0]['id']}")
        assert r.status_code == 200

    def test_create_guide(self, s, maya_token):
        r = s.post(f"{API}/guides", json={"title": "TEST guide", "body": "TEST body content", "tags": ["test"]}, headers=H(maya_token))
        assert r.status_code in (200, 201), r.text


# ---------------- Reports ----------------
class TestReports:
    def test_create_report(self, s, sara_token):
        listings = s.get(f"{API}/listings").json()
        if not listings:
            pytest.skip("no listings")
        r = s.post(f"{API}/reports", json={"target_type": "listing", "target_id": listings[0]["id"], "reason": "TEST"}, headers=H(sara_token))
        assert r.status_code in (200, 201), r.text


# ---------------- AI ----------------
class TestAI:
    def test_ai_match(self, s, sara_token):
        r = s.post(f"{API}/ai/match", json={"query": "I need affordable grad photos next weekend near U of T"}, headers=H(sara_token), timeout=60)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "matches" in data
        assert "intent" in data or "parsed" in data or "parsed_intent" in data


# ---------------- Admin ----------------
class TestAdmin:
    def test_admin_stats(self, s, admin_token):
        r = s.get(f"{API}/admin/stats", headers=H(admin_token))
        assert r.status_code == 200

    def test_admin_users(self, s, admin_token):
        r = s.get(f"{API}/admin/users", headers=H(admin_token))
        assert r.status_code == 200

    def test_admin_reports(self, s, admin_token):
        r = s.get(f"{API}/admin/reports", headers=H(admin_token))
        assert r.status_code == 200

    def test_admin_ai_unmatched(self, s, admin_token):
        r = s.get(f"{API}/admin/ai-unmatched", headers=H(admin_token))
        assert r.status_code == 200

    def test_admin_forbidden_for_user(self, s, sara_token):
        r = s.get(f"{API}/admin/stats", headers=H(sara_token))
        assert r.status_code in (401, 403)
