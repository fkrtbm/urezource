"""
Iteration 3 tests: Notifications, Leaderboard, Support, Settings preferences.
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://student-marketplace-81.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

DEMO_PW = "Demo1234!"


def _login(email: str, password: str = DEMO_PW) -> str:
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    return r.json()["access_token"]


def _auth(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="session")
def tokens():
    return {
        "maya": _login("maya@urezource.ca"),
        "sara": _login("sara@urezource.ca"),
        "liam": _login("liam@urezource.ca"),
    }


@pytest.fixture(scope="session")
def users(tokens):
    out = {}
    for k, t in tokens.items():
        r = requests.get(f"{API}/auth/me", headers=_auth(t), timeout=30)
        assert r.status_code == 200
        out[k] = r.json()
    return out


# --- 1. Notification endpoints (list, unread-count, mark read, mark all read) ---
class TestNotificationEndpoints:
    def test_list_notifications_requires_auth(self):
        r = requests.get(f"{API}/notifications", timeout=30)
        assert r.status_code in (401, 403)

    def test_unread_count_returns_int(self, tokens):
        r = requests.get(f"{API}/notifications/unread-count", headers=_auth(tokens["maya"]), timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert "count" in body and isinstance(body["count"], int) and body["count"] >= 0

    def test_list_notifications_returns_array(self, tokens):
        r = requests.get(f"{API}/notifications", headers=_auth(tokens["maya"]), timeout=30)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_read_all(self, tokens):
        # Ensure Maya has at least one notification by creating a booking first
        r = requests.get(f"{API}/notifications/read-all", headers=_auth(tokens["maya"]), timeout=30)
        # read-all uses POST
        r = requests.post(f"{API}/notifications/read-all", headers=_auth(tokens["maya"]), timeout=30)
        assert r.status_code == 200
        assert r.json().get("ok") is True
        r2 = requests.get(f"{API}/notifications/unread-count", headers=_auth(tokens["maya"]), timeout=30)
        assert r2.status_code == 200
        assert r2.json()["count"] == 0


# --- 2. Booking creates notification for provider ---
class TestBookingCreatesNotification:
    def test_booking_notif_for_provider(self, tokens, users):
        # Ensure Maya wants booking notifications
        r0 = requests.patch(f"{API}/auth/me", headers=_auth(tokens["maya"]),
                            json={"notify_bookings": True}, timeout=30)
        assert r0.status_code == 200

        # Clear existing
        requests.post(f"{API}/notifications/read-all", headers=_auth(tokens["maya"]), timeout=30)
        before = requests.get(f"{API}/notifications/unread-count", headers=_auth(tokens["maya"])).json()["count"]
        assert before == 0

        # Find one of Maya's listings
        r = requests.get(f"{API}/listings", params={"limit": 50}, timeout=30)
        assert r.status_code == 200
        mayas = [l for l in r.json() if l["provider_id"] == users["maya"]["id"]]
        assert mayas, "Maya must have at least one active listing (seed data)"
        listing = mayas[0]

        # Sara books it
        r = requests.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                          json={"listing_id": listing["id"], "notes": "TEST_iter3 booking notif"}, timeout=30)
        assert r.status_code == 200, r.text
        booking = r.json()

        # Poll for notification (should be near-instant, but be safe)
        deadline = time.time() + 5
        found = None
        while time.time() < deadline:
            notifs = requests.get(f"{API}/notifications", headers=_auth(tokens["maya"])).json()
            found = next((n for n in notifs if n.get("meta", {}).get("booking_id") == booking["id"]), None)
            if found:
                break
            time.sleep(0.4)
        assert found, "expected a notification for the provider after booking"
        assert found["kind"] == "booking"
        assert found["title"] == "New booking request"
        assert found["link"] == f"/(app)/booking/{booking['id']}"
        assert found["read"] is False

        # unread count >= 1
        cnt = requests.get(f"{API}/notifications/unread-count", headers=_auth(tokens["maya"])).json()["count"]
        assert cnt >= 1

        # Mark just that one as read
        r = requests.post(f"{API}/notifications/{found['id']}/read", headers=_auth(tokens["maya"]))
        assert r.status_code == 200

        # Cancel the test booking
        requests.post(f"{API}/bookings/{booking['id']}/cancel", headers=_auth(tokens["sara"]))


# --- 3. Message creates notification ---
class TestMessageNotification:
    def test_message_notif_for_recipient(self, tokens, users):
        r0 = requests.patch(f"{API}/auth/me", headers=_auth(tokens["maya"]),
                            json={"notify_messages": True}, timeout=30)
        assert r0.status_code == 200
        requests.post(f"{API}/notifications/read-all", headers=_auth(tokens["maya"]))

        r = requests.post(f"{API}/messages", headers=_auth(tokens["sara"]),
                          json={"to_user_id": users["maya"]["id"], "text": "TEST_iter3 hello Maya!"}, timeout=30)
        assert r.status_code == 200, r.text

        time.sleep(1)
        notifs = requests.get(f"{API}/notifications", headers=_auth(tokens["maya"])).json()
        msg_notifs = [n for n in notifs if n["kind"] == "message" and "TEST_iter3" in (n.get("body") or "")]
        assert msg_notifs, "expected a message notification"
        assert msg_notifs[0]["link"].startswith("/(app)/conversation/")


# --- 4. Notification preferences honored ---
class TestNotificationPreferences:
    def test_disable_notify_bookings_suppresses_notif(self, tokens, users):
        # Turn off bookings notifications on Maya
        r = requests.patch(f"{API}/auth/me", headers=_auth(tokens["maya"]),
                           json={"notify_bookings": False}, timeout=30)
        assert r.status_code == 200
        assert r.json()["notify_bookings"] is False

        requests.post(f"{API}/notifications/read-all", headers=_auth(tokens["maya"]))
        before = requests.get(f"{API}/notifications/unread-count", headers=_auth(tokens["maya"])).json()["count"]
        assert before == 0

        # find a Maya listing
        listings = requests.get(f"{API}/listings", params={"limit": 50}).json()
        mayas = [l for l in listings if l["provider_id"] == users["maya"]["id"]]
        assert mayas
        listing = mayas[0]

        # Sara books
        r = requests.post(f"{API}/bookings", headers=_auth(tokens["sara"]),
                          json={"listing_id": listing["id"], "notes": "TEST_iter3 pref-off booking"}, timeout=30)
        assert r.status_code == 200
        booking = r.json()

        time.sleep(1)
        cnt = requests.get(f"{API}/notifications/unread-count", headers=_auth(tokens["maya"])).json()["count"]
        assert cnt == 0, "Should NOT create booking notification when notify_bookings=False"

        # cleanup
        requests.post(f"{API}/bookings/{booking['id']}/cancel", headers=_auth(tokens["sara"]))
        requests.patch(f"{API}/auth/me", headers=_auth(tokens["maya"]),
                       json={"notify_bookings": True}, timeout=30)

    def test_disable_notify_messages_suppresses_notif(self, tokens, users):
        r = requests.patch(f"{API}/auth/me", headers=_auth(tokens["maya"]),
                           json={"notify_messages": False}, timeout=30)
        assert r.status_code == 200

        requests.post(f"{API}/notifications/read-all", headers=_auth(tokens["maya"]))
        r = requests.post(f"{API}/messages", headers=_auth(tokens["sara"]),
                         json={"to_user_id": users["maya"]["id"], "text": "TEST_iter3 pref-off msg"}, timeout=30)
        assert r.status_code == 200
        time.sleep(1)
        cnt = requests.get(f"{API}/notifications/unread-count", headers=_auth(tokens["maya"])).json()["count"]
        assert cnt == 0, "Should NOT create message notification when notify_messages=False"

        requests.patch(f"{API}/auth/me", headers=_auth(tokens["maya"]),
                       json={"notify_messages": True}, timeout=30)


# --- 5. PATCH /auth/me persists all three toggles ---
class TestProfilePreferencesPersistence:
    def test_patch_all_toggles(self, tokens):
        r = requests.patch(f"{API}/auth/me", headers=_auth(tokens["liam"]),
                           json={"notify_bookings": False, "notify_messages": False, "notify_marketing": True},
                           timeout=30)
        assert r.status_code == 200
        me = r.json()
        assert me["notify_bookings"] is False
        assert me["notify_messages"] is False
        assert me["notify_marketing"] is True

        # GET verify persistence
        me2 = requests.get(f"{API}/auth/me", headers=_auth(tokens["liam"])).json()
        assert me2["notify_bookings"] is False
        assert me2["notify_messages"] is False
        assert me2["notify_marketing"] is True

        # reset
        requests.patch(f"{API}/auth/me", headers=_auth(tokens["liam"]),
                       json={"notify_bookings": True, "notify_messages": True, "notify_marketing": False},
                       timeout=30)


# --- 6. Leaderboard ---
class TestLeaderboard:
    def test_leaderboard_shape(self):
        r = requests.get(f"{API}/leaderboard", timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        if not data:
            pytest.skip("no leaderboard entries — seed reviews missing")
        top = data[0]
        for k in ("rank", "provider_id", "provider_name", "avg_rating", "total_reviews",
                  "listing_count", "verified_school", "avatar_url", "institution_name", "score"):
            assert k in top, f"missing key {k} in leaderboard entry"
        assert top["rank"] == 1
        # ranks in order
        for i, entry in enumerate(data):
            assert entry["rank"] == i + 1

    def test_leaderboard_filtered_by_institution(self, users):
        uoft_id = users["maya"]["institution_id"]
        assert uoft_id, "Maya must have an institution_id in seed"
        r = requests.get(f"{API}/leaderboard", params={"institution_id": uoft_id}, timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        for entry in data:
            assert entry["institution_id"] == uoft_id


# --- 7. Support ticket ---
class TestSupport:
    def test_support_requires_auth(self):
        r = requests.post(f"{API}/support", json={"subject": "x", "message": "y"}, timeout=30)
        assert r.status_code in (401, 403)

    def test_support_creates_ticket(self, tokens):
        r = requests.post(f"{API}/support", headers=_auth(tokens["sara"]),
                          json={"subject": "TEST_iter3 support subject", "message": "TEST_iter3 support body"},
                          timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert body.get("ok") is True
        assert "id" in body and isinstance(body["id"], str) and body["id"]
