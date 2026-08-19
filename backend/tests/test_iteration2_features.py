"""Iteration 2 tests: uploads, stripe connect (placeholder), verify code, share links."""
from __future__ import annotations

import io
import os
import time
import pytest
import requests
from PIL import Image
from pymongo import MongoClient

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://student-marketplace-81.preview.emergentagent.com").rstrip("/")
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "urezource_db")


@pytest.fixture(scope="module")
def maya_token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "maya@urezource.ca", "password": "Demo1234!"}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def sara_token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "sara@urezource.ca", "password": "Demo1234!"}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def maya_user(maya_token):
    r = requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {maya_token}"}, timeout=30)
    assert r.status_code == 200
    return r.json()


def _make_png_bytes(size=(64, 64), color=(200, 100, 50)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


# --- Uploads ---
class TestUploads:
    def test_upload_requires_auth(self):
        png = _make_png_bytes()
        r = requests.post(f"{BASE_URL}/api/uploads", files={"file": ("t.png", png, "image/png")}, timeout=60)
        assert r.status_code in (401, 403), r.text

    def test_upload_and_retrieve(self, maya_token):
        png = _make_png_bytes(color=(10, 20, 30))
        r = requests.post(
            f"{BASE_URL}/api/uploads",
            files={"file": ("TEST_photo.png", png, "image/png")},
            headers={"Authorization": f"Bearer {maya_token}"},
            timeout=120,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert "id" in data and "url" in data
        assert data["url"] == f"/api/files/{data['id']}"

        # fetch bytes
        r2 = requests.get(f"{BASE_URL}{data['url']}", timeout=60)
        assert r2.status_code == 200
        assert r2.headers.get("content-type", "").startswith("image/")
        assert len(r2.content) > 0

    def test_upload_unsupported_type(self, maya_token):
        r = requests.post(
            f"{BASE_URL}/api/uploads",
            files={"file": ("t.txt", b"hello", "text/plain")},
            headers={"Authorization": f"Bearer {maya_token}"},
            timeout=60,
        )
        assert r.status_code == 415, r.text

    def test_get_file_not_found(self):
        r = requests.get(f"{BASE_URL}/api/files/does-not-exist-id", timeout=30)
        assert r.status_code == 404


# --- Stripe Connect (degraded / placeholder) ---
class TestStripeConnectDegraded:
    def test_onboarding_returns_503_with_placeholder(self, maya_token):
        r = requests.post(
            f"{BASE_URL}/api/stripe/connect/onboarding",
            headers={"Authorization": f"Bearer {maya_token}"},
            timeout=30,
        )
        assert r.status_code == 503, r.text
        assert "stripe" in r.text.lower()

    def test_connect_status_configured_false(self, maya_token):
        r = requests.get(
            f"{BASE_URL}/api/stripe/connect/status",
            headers={"Authorization": f"Bearer {maya_token}"},
            timeout=30,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("configured") is False
        assert data.get("connected") is False

    def test_checkout_returns_503(self, sara_token, maya_user):
        # sara books one of maya's listings
        listings = requests.get(f"{BASE_URL}/api/listings", timeout=30).json()
        # pick a paid listing not owned by sara
        paid = next((l for l in listings if l["price_cents"] > 0 and l["provider_id"] == maya_user["id"]), None)
        assert paid, "expected at least one paid listing from maya"
        rb = requests.post(
            f"{BASE_URL}/api/bookings", json={"listing_id": paid["id"], "notes": "TEST checkout"},
            headers={"Authorization": f"Bearer {sara_token}"}, timeout=30,
        )
        assert rb.status_code == 200, rb.text
        booking = rb.json()

        rc = requests.post(
            f"{BASE_URL}/api/bookings/{booking['id']}/checkout",
            headers={"Authorization": f"Bearer {sara_token}"}, timeout=30,
        )
        assert rc.status_code == 503, rc.text

        # Mock pay fallback still works
        rp = requests.post(
            f"{BASE_URL}/api/bookings/{booking['id']}/pay",
            headers={"Authorization": f"Bearer {sara_token}"}, timeout=30,
        )
        assert rp.status_code == 200, rp.text
        assert rp.json().get("payment_status") == "paid"


# --- Verify code (school email) ---
class TestVerifyCode:
    def test_send_code_rejects_gmail(self, sara_token):
        r = requests.post(
            f"{BASE_URL}/api/verify/send-code",
            json={"school_email": "test@gmail.com"},
            headers={"Authorization": f"Bearer {sara_token}"},
            timeout=30,
        )
        assert r.status_code == 400, r.text

    def test_send_code_accepts_ca(self, sara_token):
        r = requests.post(
            f"{BASE_URL}/api/verify/send-code",
            json={"school_email": "delivered@resend.dev"},  # not .ca
            headers={"Authorization": f"Bearer {sara_token}"},
            timeout=60,
        )
        # resend.dev doesn't end in .ca or .edu, expect 400
        assert r.status_code == 400

        r2 = requests.post(
            f"{BASE_URL}/api/verify/send-code",
            json={"school_email": "TEST_verify@utoronto.ca"},
            headers={"Authorization": f"Bearer {sara_token}"},
            timeout=60,
        )
        # Emergent Resend may accept or reject unknown addresses; we accept 200 or 502
        assert r2.status_code in (200, 502), r2.text

    def test_confirm_flow_via_db(self, sara_token):
        # trigger send
        email = "TEST_confirm@utoronto.ca"
        rs = requests.post(
            f"{BASE_URL}/api/verify/send-code",
            json={"school_email": email},
            headers={"Authorization": f"Bearer {sara_token}"},
            timeout=60,
        )
        if rs.status_code != 200:
            pytest.skip(f"send-code returned {rs.status_code}; likely email delivery limitation")

        # Look up the code in DB (backend lowercases + strips the email)
        mc = MongoClient(MONGO_URL)
        rec = mc[DB_NAME].verify_codes.find_one({"school_email": email.lower().strip()})
        assert rec, f"verify_codes record missing for {email.lower()}"
        code = rec["code"]

        # Confirm
        rc = requests.post(
            f"{BASE_URL}/api/verify/confirm-code",
            json={"school_email": email, "code": code},
            headers={"Authorization": f"Bearer {sara_token}"},
            timeout=30,
        )
        assert rc.status_code == 200, rc.text
        assert rc.json().get("verified_school") is True

        # Wrong code path (request new, then bad code)
        rs2 = requests.post(
            f"{BASE_URL}/api/verify/send-code",
            json={"school_email": email},
            headers={"Authorization": f"Bearer {sara_token}"},
            timeout=60,
        )
        if rs2.status_code == 200:
            rw = requests.post(
                f"{BASE_URL}/api/verify/confirm-code",
                json={"school_email": email, "code": "000000"},
                headers={"Authorization": f"Bearer {sara_token}"},
                timeout=30,
            )
            assert rw.status_code == 400


# --- Share links + listing photos ---
class TestShareAndPhotos:
    def test_create_listing_with_photos(self, maya_token):
        # upload a photo
        png = _make_png_bytes(color=(80, 120, 60))
        up = requests.post(
            f"{BASE_URL}/api/uploads",
            files={"file": ("TEST_share.png", png, "image/png")},
            headers={"Authorization": f"Bearer {maya_token}"}, timeout=120,
        )
        assert up.status_code == 200, up.text
        photo_id = up.json()["id"]

        rl = requests.post(
            f"{BASE_URL}/api/listings",
            json={
                "title": "TEST_ListingWithPhoto",
                "description": "test listing with photo",
                "category_slug": "tutoring",
                "listing_type": "service",
                "price_cents": 1000,
                "currency": "cad",
                "photos": [photo_id],
                "location": "TEST",
                "availability": "TEST",
                "cancellation_policy": "flexible",
            },
            headers={"Authorization": f"Bearer {maya_token}"}, timeout=30,
        )
        assert rl.status_code == 200, rl.text
        listing = rl.json()
        assert listing["photos"] == [photo_id]

        # GET returns photos
        rg = requests.get(f"{BASE_URL}/api/listings/{listing['id']}", timeout=30)
        assert rg.status_code == 200
        assert rg.json()["photos"] == [photo_id]

        # share link
        rs = requests.get(f"{BASE_URL}/api/listings/{listing['id']}/share", timeout=30)
        assert rs.status_code == 200, rs.text
        data = rs.json()
        assert "url" in data and "deep_link" in data
        assert listing["id"] in data["deep_link"]

        # share HTML page
        rp = requests.get(f"{BASE_URL}/api/share/listing/{listing['id']}", timeout=30)
        assert rp.status_code == 200
        html = rp.text
        assert 'og:title' in html
        assert 'meta http-equiv="refresh"' in html
        assert "TEST_ListingWithPhoto" in html

        # cleanup
        requests.delete(
            f"{BASE_URL}/api/listings/{listing['id']}",
            headers={"Authorization": f"Bearer {maya_token}"}, timeout=30,
        )

    def test_share_missing_listing(self):
        r = requests.get(f"{BASE_URL}/api/listings/nonexistent-id/share", timeout=30)
        assert r.status_code == 404
        r2 = requests.get(f"{BASE_URL}/api/share/listing/nonexistent-id", timeout=30)
        assert r2.status_code == 404
