"""One-off: remove docs left by a pytest run that was killed before conftest teardown (by ObjectId time).
Usage: python tests/cleanup_killed_run.py [--apply]"""
import os
import sys
from datetime import timedelta

from bson import ObjectId
from pymongo import MongoClient

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
maya = db.users.find_one({"email": "maya@urezource.ca"})
if not maya:
    sys.exit("no leftover fixture user")
start = maya["_id"].generation_time - timedelta(seconds=20)
cut = ObjectId.from_datetime(start)
print("cutoff", start)
keep_emails = {"admin@urezource.ca", "reviewer@urezource.ca", "sample.seller@urezource.ca"}
for c in db.list_collection_names():
    q = {"_id": {"$gte": cut, "$type": "objectId"}}
    n = db[c].count_documents(q)
    if c == "users":
        bad = list(db.users.find({**q, "email": {"$in": list(keep_emails)}}, {"email": 1}))
        assert not bad, bad
    if n:
        print(c, n)
        if "--apply" in sys.argv:
            db[c].delete_many(q)
