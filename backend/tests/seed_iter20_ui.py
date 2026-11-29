"""Iteration 20 UI seed: one paid booking on the TESTUI20 promo + two admin-owned TEST listings (one with a paid boost).
python tests/seed_iter20_ui.py [--clean]"""
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

from pymongo import MongoClient

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
now = datetime.now(timezone.utc)
IDS = {"b": "TEST_it20_ui_booking", "l1": "TEST_it20_ui_listing_boosted", "l2": "TEST_it20_ui_listing_plain", "boost": "TEST_it20_ui_boost"}
if "--clean" in sys.argv:
    db.bookings.delete_many({"id": IDS["b"]})
    db.listings.delete_many({"id": {"$in": [IDS["l1"], IDS["l2"]]}})
    db.boosts.delete_many({"id": IDS["boost"]})
    db.listing_views.delete_many({"listing_id": {"$in": [IDS["l1"], IDS["l2"]]}})
    db.promo_codes.delete_many({"code": "TESTUI20"})
    print("cleaned")
    sys.exit()
admin = db.users.find_one({"email": "admin@urezource.ca"})
rev = db.users.find_one({"email": "reviewer@urezource.ca"})
p = db.promo_codes.find_one({"code": "TESTUI20"})
db.bookings.insert_one({"id": IDS["b"], "listing_id": "x", "listing_title": "TEST_it20 promo UI", "customer_id": rev["id"],
                        "customer_name": "R", "provider_id": "p", "provider_name": "P", "amount_cents": 5000, "discount_cents": 500,
                        "promo_code_id": p["id"], "discount_source": "promo", "payment_status": "paid", "status": "confirmed",
                        "paid_at": now, "created_at": now})
for lid, title in ((IDS["l1"], "TEST_it20 boosted listing"), (IDS["l2"], "TEST_it20 plain listing")):
    db.listings.insert_one({"id": lid, "provider_id": admin["id"], "provider_name": admin.get("display_name", "Admin"), "title": title,
                            "description": "TEST", "listing_type": "service", "category_slug": "tutoring", "price_cents": 2000,
                            "currency": "cad", "status": "active", "photos": [], "packages": [], "questions": [],
                            "created_at": now - timedelta(days=20), "is_boosted": lid == IDS["l1"],
                            "boosted_until": now + timedelta(days=5) if lid == IDS["l1"] else None})
db.boosts.insert_one({"id": IDS["boost"], "listing_id": IDS["l1"], "user_id": admin["id"], "status": "paid",
                      "paid_at": now - timedelta(days=2), "boosted_until": now + timedelta(days=5)})
db.listing_views.insert_one({"listing_id": IDS["l1"], "day": (now - timedelta(days=1)).date().isoformat(), "views": 12})
db.listing_views.insert_one({"listing_id": IDS["l1"], "day": (now - timedelta(days=3)).date().isoformat(), "views": 4})
print("seeded")
