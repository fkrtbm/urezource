"""Seed/cleanup for iteration 19 UI checks. python tests/seed_iter19_ui.py seed|clean  (ids kept in /tmp/seed19.json)"""
import json
import os
import sys
import uuid
from datetime import timedelta

import requests

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, "/app/backend")
import test_iteration14_security_promo_limits as t14  # noqa: E402

API, H, in_proc = t14.API, t14.H, t14.in_proc
F = "/tmp/seed19.json"


def signup(tag, suf):
    email = f"test_it19ui_{tag}_{suf}@mail.utoronto.ca"
    r = requests.post(f"{API}/auth/signup", json={"email": email, "password": "Test1234!", "display_name": f"TEST it19 {tag}"}, timeout=30)
    r.raise_for_status()
    uid = r.json()["user"]["id"]

    async def go(db, bk, promos):
        await db.users.update_one({"id": uid}, {"$set": {"created_at": bk.now() - timedelta(days=60), "verified_school": True, "contact_verified": True},
                                                  "$unset": {"stripe_account_id": "", "stripe_dashboard_none": "", "stripe_transfers_active": ""}})
    in_proc(go)
    return email, uid, r.json()["access_token"]


def listing(tok, price, ltype, title):
    r = requests.post(f"{API}/listings", headers=H(tok), json={"title": f"TEST_it19 {title}", "description": "UI test listing iteration 19",
                                                               "category_slug": "tutoring", "listing_type": ltype, "price_cents": price}, timeout=30)
    r.raise_for_status()
    return r.json()


def seed():
    suf = uuid.uuid4().hex[:6]
    se, sid, stok = signup("seller", suf)
    be, bid, btok = signup("buyer", suf)
    draft = listing(stok, 3000, "service", "Draft pending")

    async def ready(db, bk, promos):
        await db.users.update_one({"id": sid}, {"$set": {"stripe_account_id": f"acct_fake_{suf}", "stripe_dashboard_none": True, "stripe_transfers_active": True}})
    in_proc(ready)
    svc = listing(stok, 5000, "service", "Service 50")
    rent = listing(stok, 2000, "rental", "Rental 20")

    async def avail(db, bk, promos):
        await db.listings.update_many({"id": {"$in": [svc["id"], rent["id"]]}}, {"$set": {"availability": None}})
    in_proc(avail)
    bk_ = requests.post(f"{API}/bookings", headers=H(btok), json={"listing_id": svc["id"], "notes": "TEST_it19"}, timeout=30)
    out = {"seller": se, "seller_id": sid, "buyer": be, "buyer_id": bid, "draft": draft["id"], "draft_status": draft["status"],
           "svc": svc["id"], "svc_status": svc["status"], "rent": rent["id"], "booking": bk_.json().get("id") if bk_.ok else None, "book_err": None if bk_.ok else bk_.text}
    json.dump(out, open(F, "w"))
    print(json.dumps(out))


def clean():
    d = json.load(open(F))
    uids = [d["seller_id"], d["buyer_id"]]

    async def go(db, bk, promos):
        lids = [x["id"] async for x in db.listings.find({"provider_id": {"$in": uids}}, {"id": 1})]
        print("bookings", (await db.bookings.delete_many({"$or": [{"provider_id": {"$in": uids}}, {"customer_id": {"$in": uids}}]})).deleted_count)
        print("boosts", (await db.boosts.delete_many({"listing_id": {"$in": lids}})).deleted_count)
        print("listings", (await db.listings.delete_many({"id": {"$in": lids}})).deleted_count)
        for c in ("notifications", "signup_codes", "sessions", "refresh_tokens", "payouts", "promo_redemptions", "discount_holds"):
            await db[c].delete_many({"user_id": {"$in": uids}})
        print("users", (await db.users.delete_many({"id": {"$in": uids}})).deleted_count)
    in_proc(go)


if __name__ == "__main__":
    seed() if sys.argv[1] == "seed" else clean()
