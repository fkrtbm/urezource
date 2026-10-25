"""Guides (incl. group co-authoring, search, tags, bookmarks)."""
from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from core import db, logger, now, make_id, strip_id, get_current_user, get_optional_user, safe_regex
from models import GuideIn, GuideInviteIn
from moderation import moderate_listing, suggest_guide_tags
from services import create_notification
from trust import blocked_ids, listing_asks_offapp, guard_text

router = APIRouter(tags=["guides"])


def _co(u: dict) -> dict:
    return {"id": u["id"], "email": u["email"], "display_name": u["display_name"], "avatar_url": u.get("avatar_url")}


def public_guide(g: dict, viewer_id: Optional[str] = None) -> dict:
    """Co-author emails are private: only the primary author (who manages co-authors) sees them."""
    if g and g.get("author_id") != viewer_id:
        g["co_authors"] = [{k: v for k, v in c.items() if k != "email"} for c in (g.get("co_authors") or [])]
    return g


@router.get("/guides")
async def list_guides(q: str = "", tag: str = "", institution_id: str = "", author_id: str = "", limit: int = 50,
                      viewer: Optional[dict] = Depends(get_optional_user)):
    query: dict = {"status": "published"}
    if viewer:
        hidden = await blocked_ids(viewer["id"])
        if hidden:
            query["author_id"] = {"$nin": list(hidden)}
    if tag:
        query["tags"] = tag.strip().lower()[:40]
    if institution_id:
        query["institution_id"] = institution_id
    if author_id:
        query["$or"] = [{"author_id": author_id}, {"co_authors.id": author_id}]
    if q.strip():
        rx = safe_regex(q)
        query["$and"] = [{"$or": [{"title": {"$regex": rx, "$options": "i"}}, {"body": {"$regex": rx, "$options": "i"}}, {"tags": {"$regex": rx, "$options": "i"}}]}]
    rows = await db.guides.find(query, {"_id": 0}).sort("created_at", -1).limit(min(limit, 100)).to_list(100)
    return [public_guide(g) for g in rows]


@router.get("/guides/tags")
async def guide_tags(limit: int = 20):
    pipeline = [{"$match": {"status": "published"}}, {"$unwind": "$tags"},
                {"$group": {"_id": "$tags", "count": {"$sum": 1}}}, {"$sort": {"count": -1, "_id": 1}}, {"$limit": limit}]
    rows = await db.guides.aggregate(pipeline).to_list(limit)
    return [{"tag": r["_id"], "count": r["count"]} for r in rows]


@router.get("/guides/bookmarks")
async def my_bookmarks(user: dict = Depends(get_current_user)):
    rows = await db.guide_bookmarks.find({"user_id": user["id"]}, {"_id": 0, "guide_id": 1}).to_list(500)
    ids = [r["guide_id"] for r in rows]
    guides = await db.guides.find({"id": {"$in": ids}, "status": "published"}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return {"ids": ids, "guides": [public_guide(g, user["id"]) for g in guides]}


@router.post("/guides/suggest-tags")
async def guide_suggest_tags(body: dict, user: dict = Depends(get_current_user)):
    text = f"{body.get('title', '')}\n{body.get('body', '')}".strip()
    if len(text) < 20:
        return {"tags": [], "ai": False}
    return await suggest_guide_tags(text)


@router.get("/guides/{guide_id}")
async def get_guide(guide_id: str, viewer: Optional[dict] = Depends(get_optional_user)):
    doc = await db.guides.find_one({"id": guide_id, "status": {"$ne": "deleted"}}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Guide not found")
    await db.guides.update_one({"id": guide_id}, {"$inc": {"views": 1}})
    return public_guide(doc, viewer["id"] if viewer else None)


@router.post("/guides")
async def create_guide(body: GuideIn, user: dict = Depends(get_current_user)):
    await guard_text(user["id"], "guide", body.title, body.body)
    co_authors = []
    for e in body.co_author_emails or []:
        em = str(e).lower().strip()
        if em == user["email"]:
            continue
        co = await db.users.find_one({"email": em, "status": {"$ne": "deleted"}})
        if co and not any(c["id"] == co["id"] for c in co_authors):
            co_authors.append(_co(co))
    guide_data = body.model_dump()
    guide_data.pop("co_author_emails", None)
    guide_data["tags"] = [t.strip().lower().lstrip("#") for t in guide_data["tags"] if t.strip()][:10]
    doc = {
        "id": make_id(), "author_id": user["id"], "author_name": user["display_name"],
        "author_avatar_url": user.get("avatar_url"), "co_authors": co_authors,
        "institution_id": user.get("institution_id"), "institution_name": user.get("institution_name"),
        **guide_data, "status": "published", "views": 0, "bookmarks": 0, "created_at": now(),
    }
    doc.update(await moderate_listing(f"{body.title}\n{body.body}", doc["id"], "guide", user["id"]))
    if listing_asks_offapp(f"{body.title}\n{body.body}"):
        doc.update({"status": "held", "held_reason": "off_platform_payment", "offapp_flag": True})
    await db.guides.insert_one(doc)
    for co in co_authors:
        await create_notification(
            user_id=co["id"], kind="guide", title=f"{user['display_name']} added you as co-author",
            body=f'"{body.title}" — you both get credit on uRezource.',
            link=f"/(app)/guide/{doc['id']}", meta={"guide_id": doc["id"]},
        )
    if doc["status"] == "published" and doc.get("institution_id"):
        asyncio.create_task(_notify_school(doc, {user["id"], *(c["id"] for c in co_authors)}))
    return strip_id(doc)


async def _notify_school(guide: dict, skip: set) -> None:
    """Tell classmates at the same school about a new guide (respects notify_guides)."""
    try:
        cursor = db.users.find(
            {"institution_id": guide["institution_id"], "status": {"$ne": "deleted"},
             "notify_guides": {"$ne": False}, "id": {"$nin": list(skip)}},
            {"_id": 0, "id": 1},
        ).limit(500)
        async for u in cursor:
            await create_notification(
                user_id=u["id"], kind="school_guide",
                title=f"New guide at {guide.get('institution_name') or 'your school'}",
                body=f'{guide["author_name"]} posted "{guide["title"][:80]}"',
                link=f"/(app)/guide/{guide['id']}", meta={"guide_id": guide["id"]},
            )
    except Exception as e:
        logger.warning(f"school guide fan-out failed: {e}")


@router.delete("/guides/{guide_id}")
async def delete_guide(guide_id: str, user: dict = Depends(get_current_user)):
    guide = await db.guides.find_one({"id": guide_id})
    if not guide:
        raise HTTPException(404)
    if guide["author_id"] != user["id"] and user.get("role") != "admin":
        raise HTTPException(403, "Only the primary author can delete this guide")
    await db.guides.update_one({"id": guide_id}, {"$set": {"status": "deleted", "deleted_at": now()}})
    await db.guide_bookmarks.delete_many({"guide_id": guide_id})
    return {"ok": True}


@router.post("/guides/{guide_id}/bookmark")
async def toggle_bookmark(guide_id: str, user: dict = Depends(get_current_user)):
    if not await db.guides.find_one({"id": guide_id, "status": "published"}):
        raise HTTPException(404)
    existing = await db.guide_bookmarks.find_one({"user_id": user["id"], "guide_id": guide_id})
    if existing:
        await db.guide_bookmarks.delete_one({"_id": existing["_id"]})
        await db.guides.update_one({"id": guide_id}, {"$inc": {"bookmarks": -1}})
        return {"bookmarked": False}
    await db.guide_bookmarks.insert_one({"id": make_id(), "user_id": user["id"], "guide_id": guide_id, "created_at": now()})
    await db.guides.update_one({"id": guide_id}, {"$inc": {"bookmarks": 1}})
    return {"bookmarked": True}


@router.post("/guides/{guide_id}/co-authors")
async def add_co_author(guide_id: str, body: GuideInviteIn, user: dict = Depends(get_current_user)):
    guide = await db.guides.find_one({"id": guide_id})
    if not guide:
        raise HTTPException(404)
    if guide["author_id"] != user["id"]:
        raise HTTPException(403, "Only the primary author can add co-authors")
    em = str(body.email).lower().strip()
    if em == user["email"]:
        raise HTTPException(400, "You are already the author")
    co = await db.users.find_one({"email": em, "status": {"$ne": "deleted"}})
    if not co:
        raise HTTPException(404, "No uRezource user with that email")
    existing = guide.get("co_authors", []) or []
    if any(c["id"] == co["id"] for c in existing):
        raise HTTPException(409, "Already a co-author")
    existing.append(_co(co))
    await db.guides.update_one({"id": guide_id}, {"$set": {"co_authors": existing}})
    await create_notification(
        user_id=co["id"], kind="guide", title=f"{user['display_name']} added you as co-author",
        body=f'"{guide["title"]}" — you both get credit.', link=f"/(app)/guide/{guide_id}", meta={"guide_id": guide_id},
    )
    return {"ok": True, "co_authors": existing}


@router.delete("/guides/{guide_id}/co-authors/{co_id}")
async def remove_co_author(guide_id: str, co_id: str, user: dict = Depends(get_current_user)):
    guide = await db.guides.find_one({"id": guide_id})
    if not guide:
        raise HTTPException(404)
    if guide["author_id"] != user["id"] and co_id != user["id"]:
        raise HTTPException(403)
    remaining = [c for c in (guide.get("co_authors") or []) if c["id"] != co_id]
    await db.guides.update_one({"id": guide_id}, {"$set": {"co_authors": remaining}})
    return {"ok": True, "co_authors": public_guide({"author_id": guide["author_id"], "co_authors": remaining}, user["id"])["co_authors"]}
