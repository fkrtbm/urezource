"""UI seed for iteration 18: a payout-ready Pro seller (FAKE acct) with a boosted rental + a service listing, a verified buyer
and a pending rental booking. Usage: python seed_iter18_ui.py seed|clean  (ids kept in /tmp/seed18.json; clean deletes only those)."""
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import requests
from pwdlib import PasswordHash
from pymongo import MongoClient

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
F = "/tmp/seed18.json"
SUF = uuid.uuid4().hex[:5]


def user(tag, ready):
    uid = str(uuid.uuid4())
    email = f"test_ui18_{tag}_{SUF}@mail.utoronto.ca"
    inst = db.institutions.find_one({"name": "University of Toronto"}) or {}
    db.users.insert_one({"id": uid, "email": email, "hashed_password": PasswordHash.recommended().hash("Test1234!"),
                         "display_name": f"TEST {tag.title()}", "role": "user", "role_mode": "rezourcing" if ready else "rezourcer",
                         "institution_id": inst.get("id"), "institution_name": inst.get("name"), "school_email": email,
                         "contact_verified": True, "verified_school": True, "verified_school_email": email, "auth_providers": ["password"],
                         "created_at": datetime.now(timezone.utc) - timedelta(days=60), "theme": "system",
                         **({"stripe_account_id": "acct_fake_ui18", "stripe_dashboard_none": True, "stripe_transfers_active": True,
                             "subscription_tier": "pro", "subscription_status": "active"} if ready else {})})
    return uid, email


def seed():
    sid, semail = user("seller", True)
    bid_, bemail = user("buyer", False)
    tok = lambda e: requests.post(f"{API}/auth/login", json={"email": e, "password": "Test1234!"}, timeout=30).json()["access_token"]
    st, bt = tok(semail), tok(bemail)
    H = lambda t: {"Authorization": f"Bearer {t}"}
    mk = lambda body: requests.post(f"{API}/listings", headers=H(st), json={"description": "TEST_ui18 listing", "category_slug": "tutoring", **body}, timeout=30).json()
    rental = mk({"title": f"TEST_ui18 Camera rental {SUF}", "listing_type": "rental", "price_cents": 5000})
    service = mk({"title": f"TEST_ui18 Essay review {SUF}", "listing_type": "service", "price_cents": 5000})
    db.listings.update_one({"id": rental["id"]}, {"$set": {"boosted_until": datetime.now(timezone.utc) + timedelta(days=7), "is_boosted": True}})
    d0 = (datetime.now(timezone.utc) + timedelta(days=3)).date()
    bk = requests.post(f"{API}/bookings", headers=H(bt), json={"listing_id": rental["id"], "start_date": str(d0), "end_date": str(d0 + timedelta(days=1))}, timeout=30)
    print("booking", bk.status_code, bk.text[:300])
    out = {"users": [sid, bid_], "seller_email": semail, "buyer_email": bemail, "listings": [rental["id"], service["id"]],
           "rental_status": rental.get("status"), "bookings": [bk.json().get("id")] if bk.status_code == 200 else []}
    json.dump(out, open(F, "w"))
    print(json.dumps(out))


def clean():
    d = json.load(open(F))
    extra_users = [u["id"] for u in db.users.find({"email": {"$in": d.get("extra_emails", [])}})]
    uids = d["users"] + extra_users
    lids = d["listings"] + [l["id"] for l in db.listings.find({"provider_id": {"$in": uids}})]
    bids = d["bookings"] + [b["id"] for b in db.bookings.find({"$or": [{"customer_id": {"$in": uids}}, {"provider_id": {"$in": uids}}]})]
    for c, q in (("bookings", {"id": {"$in": bids}}), ("listings", {"id": {"$in": lids}}), ("boosts", {"listing_id": {"$in": lids}}),
                 ("notifications", {"user_id": {"$in": uids}}), ("signup_codes", {"user_id": {"$in": uids}}),
                 ("favorites", {"user_id": {"$in": uids}}), ("users", {"id": {"$in": uids}})):
        print(c, db[c].delete_many(q).deleted_count)


if __name__ == "__main__":
    seed() if sys.argv[1] == "seed" else clean()
