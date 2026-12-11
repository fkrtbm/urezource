"""Admin dashboard: stats, reports, users, unmatched AI demand, moderation queue."""
from __future__ import annotations

import fees

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core import db, now, require_admin, private_file_url
from models import DisputeResolveIn, ReportActionIn, MeetupSpotIn
from services import create_notification
from trust import meetup_spots, add_spot

router = APIRouter(prefix="/admin", tags=["admin"])


class ModerationDecision(BaseModel):
    action: Literal["approve", "remove"]


@router.get("/stats")
async def admin_stats(admin: dict = Depends(require_admin)):
    return {
        "users": await db.users.count_documents({"status": {"$ne": "deleted"}}),
        "listings": await db.listings.count_documents({"status": "active"}),
        "bookings": await db.bookings.count_documents({}),
        "reports_open": await db.reports.count_documents({"status": "open"}),
        "disputes_open": await db.disputes.count_documents({"status": "open"}),
        "flagged_users": await db.users.count_documents({"flagged": True}),
        "ai_unmatched": await db.ai_requests.count_documents({"matched": False}),
        "institutions": await db.institutions.count_documents({"active": True}),
        "held": (await db.listings.count_documents({"status": "held"}))
                + (await db.guides.count_documents({"status": "held"}))
                + (await db.reviews.count_documents({"status": "held"})),
    }


@router.get("/reports")
async def admin_reports(status: str = "open", admin: dict = Depends(require_admin)):
    q = {} if status == "all" else {"status": status}
    return await db.reports.find(q, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.post("/reports/{report_id}/resolve")
async def resolve_report(report_id: str, body: ReportActionIn = ReportActionIn(action="dismiss"),
                         admin: dict = Depends(require_admin)):
    r = await db.reports.find_one({"id": report_id})
    if not r:
        raise HTTPException(404)
    if body.action == "remove_content" and r["target_type"] in ("listing", "guide", "review", "message"):
        coll = {"listing": db.listings, "guide": db.guides, "review": db.reviews, "message": db.messages}[r["target_type"]]
        await coll.update_one({"id": r["target_id"]}, {"$set": {"status": "removed", "removed_by": admin["id"], "removed_at": now()}})
        if r["target_type"] == "message":
            await db.messages.update_one({"id": r["target_id"]}, {"$set": {"text": "[removed by uRezource]"}})
        if r["target_type"] == "review":
            rev = await db.reviews.find_one({"id": r["target_id"]})
            if rev:
                from routes.listings import _recompute_rating
                await _recompute_rating(rev["listing_id"])
    if body.action == "suspend_user" and r.get("subject_user_id"):
        sid = r["subject_user_id"]
        target = await db.users.find_one({"id": sid})
        if target and target.get("role") != "admin":
            await db.users.update_one({"id": sid}, {"$set": {"status": "suspended", "suspended_at": now(), "suspended_by": admin["id"]},
                                                    "$inc": {"token_version": 1}})
            await db.listings.update_many({"provider_id": sid, "status": "active"}, {"$set": {"status": "paused"}})
    # resolve every open report on the same target
    await db.reports.update_many({"target_type": r["target_type"], "target_id": r["target_id"], "status": "open"},
                                 {"$set": {"status": "resolved", "action": body.action, "resolved_at": now(), "resolved_by": admin["id"]}})
    return {"ok": True, "action": body.action}


@router.get("/flagged-users")
async def flagged_users(admin: dict = Depends(require_admin)):
    return await db.users.find({"flagged": True}, {"_id": 0, "hashed_password": 0}).sort("flagged_at", -1).to_list(200)


@router.post("/users/{user_id}/unsuspend")
async def unsuspend(user_id: str, admin: dict = Depends(require_admin)):
    await db.users.update_one({"id": user_id}, {"$set": {"status": "active", "flagged": False}})
    return {"ok": True}


# ---------------------------------------------------------------- disputes
@router.get("/disputes")
async def list_disputes(status: str = "open", admin: dict = Depends(require_admin)):
    q = {} if status == "all" else {"status": status}
    rows = await db.disputes.find(q, {"_id": 0}).sort("created_at", -1).to_list(200)
    for d in rows:
        d["photo_urls"] = [private_file_url(p) for p in d.get("photos", [])]
    return rows


@router.post("/disputes/{dispute_id}/resolve")
async def resolve_dispute(dispute_id: str, body: DisputeResolveIn, admin: dict = Depends(require_admin)):
    from routes.bookings import release_funds, refund_funds, _provider_share, _total
    d = await db.disputes.find_one({"id": dispute_id, "status": "open"})
    if not d:
        raise HTTPException(404, "Dispute not found or already resolved")
    b = await db.bookings.find_one({"id": d["booking_id"]}, {"_id": 0})
    if not b or b.get("payout_status") not in ("disputed", "held"):
        raise HTTPException(409, "Funds are no longer held for this booking")
    outcome = ""
    if body.action == "release":
        await release_funds(b, admin["id"])
        outcome = "Payment was released to the provider."
    elif body.action == "refund_full":
        await refund_funds(b, None, admin["id"])
        await db.bookings.update_one({"id": b["id"]}, {"$set": {"payout_status": "refunded", "dispute_open": False, "status": "cancelled"}})
        outcome = "The customer was fully refunded."
    else:
        cents = int(body.refund_cents or 0)
        if cents <= 0 or cents >= _total(b):
            raise HTTPException(400, "Partial refund must be more than $0 and less than the total")
        refunded = await refund_funds(b, cents, admin["id"])
        if not fees.is_split(b):  # v2/v4 share already accounts for refunds via fees.booking_breakdown
            override = max(0, _provider_share(b) - refunded)
            await db.bookings.update_one({"id": b["id"]}, {"$set": {"payout_override_cents": override}})
        await release_funds(await db.bookings.find_one({"id": b["id"]}, {"_id": 0}), admin["id"])
        outcome = f"${refunded / 100:,.2f} was refunded to the customer and the rest released to the provider."
    await db.disputes.update_one({"id": dispute_id}, {"$set": {"status": "resolved", "action": body.action, "refund_cents": body.refund_cents,
                                                               "admin_note": body.note or "", "resolved_at": now(), "resolved_by": admin["id"]}})
    await db.bookings.update_one({"id": b["id"]}, {"$set": {"dispute_open": False},
                                                  "$push": {"timeline": {"step": "dispute_resolved", "at": now(), "by": admin["id"], "action": body.action}}})
    for uid in (b["customer_id"], b["provider_id"]):
        await create_notification(user_id=uid, kind="booking", title="Dispute resolved",
                                  body=f"\"{b['listing_title']}\": {outcome}", link=f"/(app)/booking/{b['id']}", meta={"booking_id": b["id"]})
    return {"ok": True, "outcome": outcome}


# ---------------------------------------------------------------- meetup spots
@router.get("/school-reviews")
async def school_reviews(admin: dict = Depends(require_admin)):
    """Unrecognised school domains with students waiting for their Verified Student badge."""
    groups: dict[str, dict] = {}
    async for u in db.users.find({"school_pending_review": True, "school_email_verified": True, "status": {"$ne": "deleted"}},
                                 {"_id": 0, "display_name": 1, "school_email": 1, "institution_name": 1}):
        domain = (u.get("school_email") or "").lower().split("@")[-1]
        if not domain:
            continue
        g = groups.setdefault(domain, {"domain": domain, "count": 0, "students": [], "schools": set()})
        g["count"] += 1
        if len(g["students"]) < 3:
            g["students"].append(u.get("display_name") or "Student")
        if u.get("institution_name"):
            g["schools"].add(u["institution_name"])
    out = [{**g, "schools": sorted(g["schools"])} for g in groups.values()]
    return sorted(out, key=lambda g: -g["count"])


@router.post("/school-reviews/{domain}/approve")
async def approve_school(domain: str, admin: dict = Depends(require_admin)):
    """Approves the whole school: everyone waiting gets the badge, and future students on this domain get it automatically."""
    domain = domain.lower().strip()
    await db.approved_school_domains.update_one({"domain": domain}, {"$setOnInsert": {"domain": domain, "approved_by": admin["id"], "approved_at": now()}}, upsert=True)
    approved = 0
    async for u in db.users.find({"school_pending_review": True, "school_email_verified": True}, {"_id": 0, "id": 1, "school_email": 1}):
        email = (u.get("school_email") or "").lower()
        if email.split("@")[-1] != domain:
            continue
        await db.users.update_one({"id": u["id"]}, {"$set": {"verified_school": True, "verified_school_email": email,
                                                              "verified_at": now(), "school_pending_review": False}})
        await db.listings.update_many({"provider_id": u["id"]}, {"$set": {"provider_verified": True}})
        await create_notification(user_id=u["id"], kind="verified", title="You're a Verified Student 🎉",
                                  body="Your school was approved — your badge is now on your profile.")
        approved += 1
    return {"ok": True, "domain": domain, "approved": approved}


@router.get("/meetup-spots")
async def admin_spots(institution_id: str, admin: dict = Depends(require_admin)):
    return await meetup_spots(institution_id)


@router.post("/meetup-spots")
async def admin_add_spot(body: MeetupSpotIn, admin: dict = Depends(require_admin)):
    if not await db.institutions.find_one({"id": body.institution_id}):
        raise HTTPException(404, "Institution not found")
    return await add_spot(body.institution_id, body.name.strip(), body.description.strip(), admin["id"])


@router.delete("/meetup-spots/{spot_id}")
async def admin_delete_spot(spot_id: str, admin: dict = Depends(require_admin)):
    await db.meetup_spots.delete_one({"id": spot_id})
    return {"ok": True}


@router.get("/users")
async def admin_users(admin: dict = Depends(require_admin)):
    return await db.users.find({}, {"_id": 0, "hashed_password": 0}).sort("created_at", -1).to_list(500)


@router.get("/ai-unmatched")
async def admin_ai_unmatched(admin: dict = Depends(require_admin)):
    return await db.ai_requests.find({"matched": False}, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.get("/moderation")
async def moderation_queue(admin: dict = Depends(require_admin)):
    """Everything Jev auto-held, newest first."""
    listings = await db.listings.find({"status": "held"}, {"_id": 0}).sort("created_at", -1).to_list(100)
    guides = await db.guides.find({"status": "held"}, {"_id": 0}).sort("created_at", -1).to_list(100)
    reviews = await db.reviews.find({"status": "held"}, {"_id": 0}).sort("created_at", -1).to_list(100)
    items = ([{"kind": "listing", **l} for l in listings] + [{"kind": "guide", **g} for g in guides]
             + [{"kind": "review", **r} for r in reviews])
    items.sort(key=lambda x: x["created_at"], reverse=True)
    return items


@router.post("/moderation/{kind}/{item_id}")
async def moderation_decide(kind: Literal["listing", "guide", "review"], item_id: str, body: ModerationDecision,
                            admin: dict = Depends(require_admin)):
    coll = {"listing": db.listings, "guide": db.guides, "review": db.reviews}[kind]
    item = await coll.find_one({"id": item_id})
    if not item:
        raise HTTPException(404)
    live = {"listing": "active", "guide": "published", "review": "published"}[kind]
    new_status = live if body.action == "approve" else "removed"
    await coll.update_one({"id": item_id}, {"$set": {"status": new_status, "reviewed_by": admin["id"], "reviewed_at": now()}})
    if kind == "listing" and new_status == "active":
        from routes.market import schedule_saved_search_alerts
        schedule_saved_search_alerts({**item, "status": "active"})
    if kind == "review":
        from routes.listings import _recompute_rating
        await _recompute_rating(item["listing_id"])
    owner = item.get("provider_id") or item.get("author_id") or item.get("reviewer_id")
    title = item.get("title") or "your review"
    if owner:
        await create_notification(
            user_id=owner, kind="guide" if kind == "guide" else "booking",
            title="Approved and live" if body.action == "approve" else "Removed after review",
            body=f'"{title}" ' + ("is now visible to everyone." if body.action == "approve" else "was removed because it breaks our community guidelines."),
            link=None, meta={"kind": kind, "id": item_id},
        )
    return {"ok": True, "status": new_status}
