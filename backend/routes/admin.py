"""Admin dashboard: stats, reports, users, unmatched AI demand, moderation queue."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core import db, now, require_admin
from services import create_notification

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
        "ai_unmatched": await db.ai_requests.count_documents({"matched": False}),
        "institutions": await db.institutions.count_documents({"active": True}),
        "held": (await db.listings.count_documents({"status": "held"}))
                + (await db.guides.count_documents({"status": "held"}))
                + (await db.reviews.count_documents({"status": "held"})),
    }


@router.get("/reports")
async def admin_reports(admin: dict = Depends(require_admin)):
    return await db.reports.find({}, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.post("/reports/{report_id}/resolve")
async def resolve_report(report_id: str, admin: dict = Depends(require_admin)):
    await db.reports.update_one({"id": report_id}, {"$set": {"status": "resolved", "resolved_at": now(), "resolved_by": admin["id"]}})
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
