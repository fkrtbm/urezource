"""
Iteration 4 — Group Guides backend tests
Covers: POST /api/guides with co_author_emails, POST /api/guides/{id}/co-authors,
DELETE /api/guides/{id}/co-authors/{co_id}, GET /api/guides, GET /api/guides/{id},
and co-author notification receipt. Also smokes auth/listings/categories regression.
"""
import os
import pytest
import requests

BASE = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://student-marketplace-81.preview.emergentagent.com").rstrip("/")
API = f"{BASE}/api"


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=20)
    assert r.status_code == 200, f"login {email}: {r.status_code} {r.text[:200]}"
    return r.json()["access_token"], r.json()["user"]


def H(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def maya():
    tok, user = _login("maya@urezource.ca", "Demo1234!")
    return tok, user


@pytest.fixture(scope="module")
def liam():
    tok, user = _login("liam@urezource.ca", "Demo1234!")
    return tok, user


@pytest.fixture(scope="module")
def sara():
    tok, user = _login("sara@urezource.ca", "Demo1234!")
    return tok, user


# ---------------- Regression smoke ----------------
class TestSmoke:
    def test_login_maya(self, maya):
        tok, u = maya
        assert tok and u["email"] == "maya@urezource.ca"

    def test_list_listings(self):
        r = requests.get(f"{API}/listings", timeout=20)
        assert r.status_code == 200
        assert isinstance(r.json(), list)
        assert len(r.json()) > 0

    def test_list_categories(self):
        r = requests.get(f"{API}/categories", timeout=20)
        assert r.status_code == 200
        cats = r.json()
        assert isinstance(cats, list) and len(cats) > 0
        assert all("slug" in c for c in cats)


# ---------------- Group Guides create ----------------
class TestGroupGuideCreate:
    guide_id = None

    def test_create_guide_with_co_author_emails(self, maya, liam):
        maya_tok, _ = maya
        _, liam_user = liam
        payload = {
            "title": "TEST_iter4 Group Guide",
            "body": "A group guide authored by Maya and Liam about surviving midterms.",
            "tags": ["TEST", "group"],
            "co_author_emails": ["liam@urezource.ca", "doesnotexist@example.com"],
        }
        r = requests.post(f"{API}/guides", json=payload, headers=H(maya_tok), timeout=20)
        assert r.status_code in (200, 201), r.text
        g = r.json()
        assert g["title"] == payload["title"]
        assert "co_authors" in g
        emails = [c["email"] for c in g["co_authors"]]
        # Only liam should resolve; unknown email is silently dropped
        assert "liam@urezource.ca" in emails
        assert "doesnotexist@example.com" not in emails
        assert len(g["co_authors"]) == 1
        assert g["co_authors"][0]["id"] == liam_user["id"]
        TestGroupGuideCreate.guide_id = g["id"]

    def test_list_guides_includes_group_guide(self):
        gid = TestGroupGuideCreate.guide_id
        assert gid, "create test must run first"
        r = requests.get(f"{API}/guides", timeout=20)
        assert r.status_code == 200
        found = next((g for g in r.json() if g["id"] == gid), None)
        assert found is not None, "created group guide missing from /api/guides"
        assert len(found.get("co_authors", [])) == 1

    def test_get_guide_increments_views_and_has_co_authors(self):
        gid = TestGroupGuideCreate.guide_id
        r1 = requests.get(f"{API}/guides/{gid}", timeout=20)
        assert r1.status_code == 200
        v1 = r1.json().get("views", 0)
        r2 = requests.get(f"{API}/guides/{gid}", timeout=20)
        assert r2.status_code == 200
        v2 = r2.json().get("views", 0)
        assert v2 == v1 + 1, f"views should increment: {v1} -> {v2}"
        assert len(r2.json().get("co_authors", [])) == 1


# ---------------- Co-author add/remove ----------------
class TestCoAuthorMutations:
    def test_add_co_author_non_author_forbidden(self, sara):
        gid = TestGroupGuideCreate.guide_id
        sara_tok, _ = sara
        r = requests.post(f"{API}/guides/{gid}/co-authors", json={"guide_id": gid, "email": "sara@urezource.ca"}, headers=H(sara_tok), timeout=20)
        assert r.status_code == 403, f"expected 403 non-author, got {r.status_code}"

    def test_add_co_author_unknown_email_404(self, maya):
        gid = TestGroupGuideCreate.guide_id
        maya_tok, _ = maya
        r = requests.post(f"{API}/guides/{gid}/co-authors", json={"guide_id": gid, "email": "nouser@urezource.ca"}, headers=H(maya_tok), timeout=20)
        assert r.status_code == 404, f"expected 404 unknown email, got {r.status_code}"

    def test_add_co_author_own_email_400(self, maya):
        gid = TestGroupGuideCreate.guide_id
        maya_tok, _ = maya
        r = requests.post(f"{API}/guides/{gid}/co-authors", json={"guide_id": gid, "email": "maya@urezource.ca"}, headers=H(maya_tok), timeout=20)
        assert r.status_code == 400, f"expected 400 own email, got {r.status_code}"

    def test_add_co_author_duplicate_409(self, maya):
        gid = TestGroupGuideCreate.guide_id
        maya_tok, _ = maya
        r = requests.post(f"{API}/guides/{gid}/co-authors", json={"guide_id": gid, "email": "liam@urezource.ca"}, headers=H(maya_tok), timeout=20)
        assert r.status_code == 409, f"expected 409 duplicate, got {r.status_code}"

    def test_remove_co_author_unrelated_user_forbidden(self, sara, liam):
        gid = TestGroupGuideCreate.guide_id
        sara_tok, _ = sara
        _, liam_user = liam
        r = requests.delete(f"{API}/guides/{gid}/co-authors/{liam_user['id']}", headers=H(sara_tok), timeout=20)
        assert r.status_code == 403, f"expected 403 unrelated remove, got {r.status_code}"

    def test_co_author_can_remove_self(self, liam, maya):
        gid = TestGroupGuideCreate.guide_id
        liam_tok, liam_user = liam
        r = requests.delete(f"{API}/guides/{gid}/co-authors/{liam_user['id']}", headers=H(liam_tok), timeout=20)
        assert r.status_code == 200, r.text
        # Confirm removed via GET
        g = requests.get(f"{API}/guides/{gid}", timeout=20).json()
        assert all(c["id"] != liam_user["id"] for c in g.get("co_authors", []))

        # Re-add via primary author for subsequent test
        maya_tok, _ = maya
        r2 = requests.post(f"{API}/guides/{gid}/co-authors", json={"guide_id": gid, "email": "liam@urezource.ca"}, headers=H(maya_tok), timeout=20)
        assert r2.status_code == 200

    def test_primary_author_can_remove(self, maya, liam):
        gid = TestGroupGuideCreate.guide_id
        maya_tok, _ = maya
        _, liam_user = liam
        r = requests.delete(f"{API}/guides/{gid}/co-authors/{liam_user['id']}", headers=H(maya_tok), timeout=20)
        assert r.status_code == 200, r.text
        g = requests.get(f"{API}/guides/{gid}", timeout=20).json()
        assert all(c["id"] != liam_user["id"] for c in g.get("co_authors", []))


# ---------------- Notification receipt ----------------
class TestCoAuthorNotification:
    """
    create_notification() is gated by user prefs. For kind="marketing" the recipient
    needs notify_marketing=True. Default seeded value is False, so this test first
    enables marketing on liam, re-adds him as co-author, and then verifies the notif.
    """

    def test_liam_receives_co_author_notification(self, maya, liam):
        gid = TestGroupGuideCreate.guide_id
        maya_tok, _ = maya
        liam_tok, liam_user = liam

        # Record pre-state and enable marketing opt-in
        pre_me = requests.get(f"{API}/auth/me", headers=H(liam_tok), timeout=20).json()
        prev_marketing = pre_me.get("notify_marketing", False)
        requests.patch(f"{API}/auth/me", headers=H(liam_tok), json={"notify_marketing": True}, timeout=20)

        try:
            # Add liam again -> should create notification (marketing kind)
            r = requests.post(f"{API}/guides/{gid}/co-authors", json={"guide_id": gid, "email": "liam@urezource.ca"}, headers=H(maya_tok), timeout=20)
            assert r.status_code == 200, r.text

            # Fetch liam notifications
            n = requests.get(f"{API}/notifications", headers=H(liam_tok), timeout=20)
            assert n.status_code == 200
            items = n.json()
            # Expect at least one notif referencing this guide
            match = [x for x in items if (x.get("meta") or {}).get("guide_id") == gid]
            assert match, f"liam should have a co-author notification for guide {gid}; got {len(items)} total"
            top = match[0]
            assert "co-author" in top.get("title", "").lower() or "co-author" in top.get("body", "").lower()
        finally:
            # Restore
            requests.patch(f"{API}/auth/me", headers=H(liam_tok), json={"notify_marketing": prev_marketing}, timeout=20)
            # Cleanup: remove liam co-author
            requests.delete(f"{API}/guides/{gid}/co-authors/{liam_user['id']}", headers=H(maya_tok), timeout=20)
