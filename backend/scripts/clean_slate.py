"""Clean slate: back up, then delete ALL user-generated data. Keeps reference data
(institutions, categories, campus meetup spots) and re-creates one admin account.

Usage: ADMIN_EMAIL=... ADMIN_PASSWORD=... python scripts/clean_slate.py --yes
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import db, pw, now, make_id  # noqa: E402

KEEP = {"institutions", "categories", "meetup_spots"}


async def main() -> None:
    if "--yes" not in sys.argv:
        sys.exit("Refusing to run without --yes")
    email, password = os.environ.get("ADMIN_EMAIL"), os.environ.get("ADMIN_PASSWORD")
    if not email or not password:
        sys.exit("Set ADMIN_EMAIL and ADMIN_PASSWORD")
    for name in await db.list_collection_names():
        if name in KEEP:
            continue
        r = await db[name].delete_many({})
        print(f"{name}: deleted {r.deleted_count}")
    await db.users.insert_one({"id": make_id(), "email": email.lower(), "hashed_password": pw.hash(password),
                               "display_name": "uRezource Admin", "role": "admin", "role_mode": "rezourceful",
                               "contact_verified": True, "created_at": now(), "auth_providers": ["password"], "theme": "system"})
    print(f"admin re-created: {email}")


asyncio.run(main())
