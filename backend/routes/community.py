"""Community & misc: catalog, public profiles, notifications, reports, support, leaderboard, push, student verification, uploads, AI match."""
from __future__ import annotations

import fees

import random
from datetime import timedelta

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import Response
from fastapi.concurrency import run_in_threadpool

from core import db, logger, now, as_utc, make_id, strip_id, public_user, get_current_user, get_optional_user, safe_regex, APP_NAME, private_file_url, valid_file_sig, rate_limit
from routes.guides import public_guide
from institutions_seed import PROVINCES
from models import SupportIn, RegisterPushIn, SendCodeIn, VerifyCodeIn, AIRequestIn
from services import (
    send_email, verification_code_email, register_push_upstream, put_object_sync, get_object_sync, parse_query_with_llm,
)

router = APIRouter(tags=["community"])


# ---------------------------------------------------------------- catalog
@router.get("/institutions")
async def list_institutions(q: str = "", province: str = "", limit: int = 100):
    query: dict = {"active": True}
    if province:
        query["province"] = province
    if q.strip():
        query["name"] = {"$regex": safe_regex(q), "$options": "i"}
    return await db.institutions.find(query, {"_id": 0}).limit(limit).to_list(limit)


@router.get("/provinces")
async def list_provinces():
    return [{"code": c, "name": n} for c, n in PROVINCES]


@router.get("/categories")
async def list_categories():
    return await db.categories.find({"enabled": True}, {"_id": 0}).to_list(200)


# ---------------------------------------------------------------- public profiles
@router.get("/users/{user_id}")
async def get_public_profile(user_id: str):
    u = await db.users.find_one({"id": user_id})
    if not u or u.get("status") == "deleted":
        raise HTTPException(404, "User not found")
    listings = await db.listings.find({"provider_id": user_id, "status": "active"}, {"_id": 0}).sort("created_at", -1).to_list(50)
    guides = [public_guide(g) for g in await db.guides.find({"status": "published", "$or": [{"author_id": user_id}, {"co_authors.id": user_id}]}, {"_id": 0}).sort("created_at", -1).to_list(50)]
    reviews = await db.reviews.find({"provider_id": user_id, "status": "published"}, {"_id": 0}).sort("created_at", -1).to_list(20)
    agg = await db.reviews.aggregate([{"$match": {"provider_id": user_id, "status": "published"}},
                                      {"$group": {"_id": None, "avg": {"$avg": "$rating"}, "n": {"$sum": 1}}}]).to_list(1)
    completed = await db.bookings.count_documents({"provider_id": user_id, "status": {"$in": ["completed", "reviewed"]}})
    return {
        **public_user(u), "is_pro": fees.is_pro(u), "listings": listings, "guides": guides, "reviews": reviews,
        "stats": {"rating_avg": round(agg[0]["avg"], 2) if agg else 0.0, "rating_count": agg[0]["n"] if agg else 0,
                  "listings": len(listings), "guides": len(guides), "completed_bookings": completed,
                  "reply_minutes": u.get("reply_minutes") if (u.get("reply_count") or 0) >= 3 else None},
    }


# ---------------------------------------------------------------- notifications
@router.get("/notifications")
async def list_notifications(user: dict = Depends(get_current_user), limit: int = 50):
    return await db.notifications.find({"user_id": user["id"]}, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)


@router.get("/notifications/unread-count")
async def unread_count(user: dict = Depends(get_current_user)):
    n = await db.notifications.count_documents({"user_id": user["id"], "read": False})
    m = await db.messages.count_documents({"to_user_id": user["id"], "read": False})
    return {"count": n, "messages": m}


@router.post("/notifications/read-all")
async def read_all(user: dict = Depends(get_current_user)):
    await db.notifications.update_many({"user_id": user["id"], "read": False}, {"$set": {"read": True}})
    return {"ok": True}


@router.post("/notifications/{nid}/read")
async def read_one(nid: str, user: dict = Depends(get_current_user)):
    await db.notifications.update_one({"id": nid, "user_id": user["id"]}, {"$set": {"read": True}})
    return {"ok": True}


# ---------------------------------------------------------------- support
@router.post("/support")
async def support(body: SupportIn, user: dict = Depends(get_current_user)):
    doc = {"id": make_id(), "user_id": user["id"], "user_email": user["email"],
           "subject": body.subject, "message": body.message, "status": "open", "created_at": now()}
    await db.support_tickets.insert_one(doc)
    return {"ok": True, "id": doc["id"]}


# ---------------------------------------------------------------- leaderboard
@router.get("/leaderboard")
async def leaderboard(institution_id: str = "", limit: int = 20):
    match: dict = {"status": "active", "rating_count": {"$gt": 0}}
    if institution_id:
        match["institution_id"] = institution_id
    pipeline = [
        {"$match": match},
        {"$group": {"_id": "$provider_id", "provider_name": {"$first": "$provider_name"},
                    "institution_id": {"$first": "$institution_id"}, "institution_name": {"$first": "$institution_name"},
                    "avg_rating": {"$avg": "$rating_avg"}, "total_reviews": {"$sum": "$rating_count"}, "listing_count": {"$sum": 1}}},
        {"$addFields": {"score": {"$multiply": ["$avg_rating", {"$ln": {"$add": ["$total_reviews", 1]}}]}}},
        {"$sort": {"score": -1, "avg_rating": -1}}, {"$limit": limit},
    ]
    top = await db.listings.aggregate(pipeline).to_list(limit)
    users = {u["id"]: u for u in await db.users.find({"id": {"$in": [t["_id"] for t in top]}}, {"_id": 0, "hashed_password": 0}).to_list(200)}
    return [{
        "rank": i + 1, "provider_id": t["_id"], "provider_name": t["provider_name"],
        "institution_id": t.get("institution_id"), "institution_name": t.get("institution_name"),
        "avatar_url": users.get(t["_id"], {}).get("avatar_url"), "verified_school": users.get(t["_id"], {}).get("verified_school", False),
        "avg_rating": round(t["avg_rating"], 2), "total_reviews": t["total_reviews"], "listing_count": t["listing_count"], "score": round(t["score"], 3),
    } for i, t in enumerate(top)]


# ---------------------------------------------------------------- push
@router.post("/register-push", status_code=201)
async def register_push(body: RegisterPushIn, user: dict = Depends(get_current_user)):
    if body.user_id != user["id"]:
        raise HTTPException(403, "user_id mismatch")
    await db.push_tokens.update_one(
        {"user_id": user["id"], "device_token": body.device_token},
        {"$set": {"user_id": user["id"], "platform": body.platform, "device_token": body.device_token, "updated_at": now()}},
        upsert=True,
    )
    await register_push_upstream(body.user_id, body.platform, body.device_token)
    return {"status": "registered"}


# ---------------------------------------------------------------- verified student
KNOWN_SCHOOL_DOMAINS = {
    "utoronto.ca", "mail.utoronto.ca", "mcgill.ca", "mail.mcgill.ca", "ubc.ca", "student.ubc.ca", "queensu.ca",
    "uwaterloo.ca", "yorku.ca", "concordia.ca", "uottawa.ca", "ualberta.ca", "umanitoba.ca", "dal.ca", "sfu.ca",
    "torontomu.ca", "ryerson.ca", "carleton.ca", "ucalgary.ca", "usask.ca", "uvic.ca", "uwo.ca", "mcmaster.ca",
    "smu.ca", "acadiau.ca", "unb.ca", "mun.ca", "upei.ca", "algonquincollege.com", "senecapolytechnic.ca", "humber.ca",
    "georgebrown.ca", "sheridancollege.ca", "conestogac.on.ca", "polymtl.ca", "hec.ca", "usherbrooke.ca", "ulaval.ca",
    "umontreal.ca", "uqam.ca",
}


@router.post("/verify/send-code", dependencies=[rate_limit(10, 3600)])
async def send_school_code(body: SendCodeIn, user: dict = Depends(get_current_user)):
    email = body.school_email.lower().strip()
    prev = await db.verify_codes.find_one({"user_id": user["id"]})
    if prev and prev.get("created_at") and (now() - as_utc(prev["created_at"])).total_seconds() < 60:
        raise HTTPException(429, "Please wait a minute before asking for another code")
    from routes.verify_signup import school_domain_status, assert_school_email_free
    school_domain_status(email)  # rejects personal mail; unrecognised schools go to the admin review queue
    if user.get("school_email_verified") and email == (user.get("school_email") or "").lower():
        raise HTTPException(400, "That's already your confirmed school email")
    if await db.users.find_one({"verified_school_email": email, "id": {"$ne": user["id"]}}):
        raise HTTPException(409, "That school email is already used by another account")
    await assert_school_email_free(email, user["id"])
    code = f"{random.randint(100000, 999999)}"
    subject, html = verification_code_email(user["display_name"], code)
    try:
        await send_email(to=email, subject=subject, html=html)
    except Exception as e:
        logger.error(f"verify code email failed: {e}")
        raise HTTPException(502, "Couldn't send email. Please try again later.")
    await db.verify_codes.update_one({"user_id": user["id"]}, {"$set": {
        "user_id": user["id"], "school_email": email, "code": code,
        "expires_at": now() + timedelta(minutes=15), "created_at": now(), "attempts": 0,
    }}, upsert=True)
    return {"ok": True, "email": email}


@router.post("/verify/confirm-code")
async def confirm_school_code(body: VerifyCodeIn, user: dict = Depends(get_current_user)):
    rec = await db.verify_codes.find_one({"user_id": user["id"]})
    if not rec:
        raise HTTPException(400, "No verification code was requested")
    if rec.get("attempts", 0) >= 5:
        raise HTTPException(429, "Too many attempts. Request a new code.")
    exp = as_utc(rec.get("expires_at"))
    if exp and exp < now():
        raise HTTPException(400, "Code expired. Request a new one.")
    await db.verify_codes.update_one({"user_id": user["id"]}, {"$inc": {"attempts": 1}})
    if rec["code"] != body.code.strip() or rec["school_email"] != body.school_email.lower().strip():
        raise HTTPException(400, "Invalid code")
    from routes.verify_signup import domain_known
    # Also used for school transfers: the old badge stays until the new email is confirmed here.
    sets = {"school_email": rec["school_email"], "school_email_verified": True}
    if await domain_known(rec["school_email"]):
        sets.update(verified_school=True, verified_school_email=rec["school_email"], verified_at=now(), school_pending_review=False)
        await db.listings.update_many({"provider_id": user["id"]}, {"$set": {"provider_verified": True}})
    else:
        sets["school_pending_review"] = True
    await db.users.update_one({"id": user["id"]}, {"$set": sets})
    await db.verify_codes.delete_one({"user_id": user["id"]})
    return strip_id(dict(await db.users.find_one({"id": user["id"]})))


# ---------------------------------------------------------------- uploads
@router.post("/uploads")
async def upload_file(file: UploadFile = File(...), purpose: str = Query("public"), user: dict = Depends(get_current_user)):
    """purpose=dispute|chat uploads are private from the start (only the uploader, then the booking/chat parties, and admins)."""
    if purpose not in ("public", "dispute", "chat"):
        raise HTTPException(400, "Unknown upload purpose")
    contents = await file.read()
    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(413, "File too large (max 10MB)")
    ext = (file.filename or "").rsplit(".", 1)[-1].lower() or "bin"
    if ext not in ("jpg", "jpeg", "png", "webp", "gif", "heic"):
        raise HTTPException(415, "Unsupported file type")
    file_id = make_id()
    obj_path = f"{APP_NAME}/uploads/{user['id']}/{file_id}.{ext}"
    try:
        result = await run_in_threadpool(put_object_sync, obj_path, contents, file.content_type or "application/octet-stream")
    except Exception as e:
        logger.error(f"upload failed: {e}")
        raise HTTPException(502, "Upload failed")
    await db.uploads.insert_one({
        "id": file_id, "owner_id": user["id"], "storage_path": result["path"],
        "content_type": file.content_type or "application/octet-stream",
        "size": result.get("size", len(contents)), "created_at": now(),
        "private": purpose != "public", "purpose": purpose, "allowed_user_ids": [user["id"]],
    })
    return {"id": file_id, "url": private_file_url(file_id) if purpose != "public" else f"/api/files/{file_id}"}


@router.get("/files/{file_id}")
async def get_file(file_id: str, exp: Optional[int] = None, sig: Optional[str] = None,
                   viewer: Optional[dict] = Depends(get_optional_user)):
    upload = await db.uploads.find_one({"id": file_id})
    if not upload:
        raise HTTPException(404, "File not found")
    private = bool(upload.get("private"))
    if private and not valid_file_sig(file_id, exp, sig):
        allowed = viewer and (viewer.get("role") == "admin" or viewer["id"] in (upload.get("allowed_user_ids") or []))
        if not allowed:
            raise HTTPException(404, "File not found")  # never confirm a private file exists
    try:
        content, ctype = await run_in_threadpool(get_object_sync, upload["storage_path"])
    except Exception as e:
        logger.error(f"file fetch failed: {e}")
        raise HTTPException(502, "Fetch failed")
    return Response(content=content, media_type=upload.get("content_type") or ctype,
                    headers={"Cache-Control": "private, max-age=3600" if private else "public, max-age=86400"})


# ---------------------------------------------------------------- AI request matching
@router.post("/ai/match")
async def ai_match(body: AIRequestIn, user: dict = Depends(get_current_user)):
    parsed = await parse_query_with_llm(body.query)
    match_query: dict = {"status": "active"}
    if parsed.get("listing_type"):
        match_query["listing_type"] = parsed["listing_type"]
    if parsed.get("category_slug"):
        match_query["category_slug"] = parsed["category_slug"]
    keywords = [safe_regex(str(k), 40) for k in (parsed.get("keywords") or []) if str(k).strip()][:8]
    if keywords:
        kw = " ".join(keywords)
        match_query["$or"] = [{"title": {"$regex": kw, "$options": "i"}}, {"description": {"$regex": kw, "$options": "i"}}]
    matches = await db.listings.find(match_query, {"_id": 0}).limit(20).to_list(20)
    if not matches and keywords:
        kw = "|".join(keywords)
        matches = await db.listings.find({"status": "active", "$or": [
            {"title": {"$regex": kw, "$options": "i"}}, {"description": {"$regex": kw, "$options": "i"}}]}, {"_id": 0}).limit(20).to_list(20)
    await db.ai_requests.insert_one({"id": make_id(), "user_id": user["id"], "query": body.query, "parsed": parsed,
                                     "match_count": len(matches), "matched": bool(matches), "created_at": now()})
    return {"parsed": parsed, "matches": matches, "unmatched": not matches}
