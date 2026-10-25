"""Helper: insert/remove a TEST_ $1 paid v2 booking so admin Net revenue goes negative (-$0.02). usage: seed_neg_rev.py add|rm"""
import asyncio
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


async def main(op):
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    if op == "add":
        await db.bookings.insert_one({"id": "TEST_negrev", "listing_title": "TEST_negrev", "amount_cents": 100, "tip_cents": 0,
                                      "fee_model": "v2", "payment_status": "paid", "payout_status": "paid_out",
                                      "paid_at": datetime.now(timezone.utc)})
    else:
        await db.bookings.delete_many({"id": "TEST_negrev"})

asyncio.run(main(sys.argv[1]))
