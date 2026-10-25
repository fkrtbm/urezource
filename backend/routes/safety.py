"""Trust & safety: reports, blocks, campus meetup spots."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from core import db, now, make_id, get_current_user
from models import ReportIn, BlockIn
from services import create_notification
from trust import maybe_auto_flag, meetup_spots, guard_text

router = APIRouter(tags=["safety"])

_REPORT_TARGETS = {
    "listing": ("listings", "provider_id", "title"),
    "guide": ("guides", "author_id", "title"),
    "review": ("reviews", "reviewer_id", "comment"),
    "message": ("messages", "from_user_id", "text"),
    "user": ("users", "id", "display_name"),
}


@router.post("/reports")
async def create_report(body: ReportIn, user: dict = Depends(get_current_user)):
    await guard_text(user["id"], "report", body.details)
    coll, owner_field, label_field = _REPORT_TARGETS[body.target_type]
    target = await db[coll].find_one({"id": body.target_id})
    if not target:
        raise HTTPException(404, "Item not found")
    subject = target.get(owner_field)
    if subject == user["id"]:
        raise HTTPException(400, "You can't report yourself")
    if await db.reports.find_one({"reporter_id": user["id"], "target_type": body.target_type,
                                  "target_id": body.target_id, "status": "open"}):
        return {"ok": True, "duplicate": True}
    doc = {"id": make_id(), "reporter_id": user["id"], "reporter_name": user["display_name"],
           **body.model_dump(), "subject_user_id": subject,
           "target_label": str(target.get(label_field) or "")[:160], "status": "open", "created_at": now()}
    await db.reports.insert_one(doc)
    if subject and await maybe_auto_flag(subject):
        async for a in db.users.find({"role": "admin"}, {"_id": 0, "id": 1}):
            await create_notification(user_id=a["id"], kind="admin", title="Account auto-flagged",
                                      body="A user received 3+ reports from different people this week.",
                                      link="/(app)/admin", meta={"user_id": subject})
    return {"ok": True, "id": doc["id"]}


@router.get("/blocks")
async def my_blocks(user: dict = Depends(get_current_user)):
    rows = await db.blocks.find({"blocker_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return rows


@router.post("/blocks")
async def block_user(body: BlockIn, user: dict = Depends(get_current_user)):
    if body.user_id == user["id"]:
        raise HTTPException(400, "You can't block yourself")
    other = await db.users.find_one({"id": body.user_id})
    if not other:
        raise HTTPException(404, "User not found")
    await db.blocks.update_one(
        {"blocker_id": user["id"], "blocked_id": body.user_id},
        {"$setOnInsert": {"id": make_id(), "blocker_id": user["id"], "blocked_id": body.user_id,
                          "blocked_name": other["display_name"], "created_at": now()}},
        upsert=True,
    )
    return {"ok": True, "blocked": True}


@router.delete("/blocks/{user_id}")
async def unblock_user(user_id: str, user: dict = Depends(get_current_user)):
    await db.blocks.delete_one({"blocker_id": user["id"], "blocked_id": user_id})
    return {"ok": True, "blocked": False}


@router.get("/blocks/status/{user_id}")
async def block_status(user_id: str, user: dict = Depends(get_current_user)):
    return {"blocked": bool(await db.blocks.find_one({"blocker_id": user["id"], "blocked_id": user_id}))}


@router.get("/meetup-spots")
async def list_meetup_spots(institution_id: str = "", user: dict = Depends(get_current_user)):
    return await meetup_spots(institution_id or user.get("institution_id"))
