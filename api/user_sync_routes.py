# -*- coding: utf-8 -*-
"""Bibleome App User Sync & Account Deletion Routes (Project 162, BAPP1).

Endpoints (all include_in_schema=False to preserve LF-1 read-only OpenAPI):
  - GET    /api/user/sync             (fetch notes + bookmarks, optional ?since_ms=)
  - PUT    /api/user/sync             (LWW merge local guest data with cloud)
  - POST   /api/user/sync             (CORS-friendly alias for Capacitor apps)
  - DELETE /api/user/account          (App Store & Play Store required deletion)
  - POST   /api/user/account/delete   (CORS-friendly alias for Capacitor apps)
"""
from __future__ import annotations

import json
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

import auth_routes as ar

router = APIRouter(tags=["app-user-sync"])


class NoteItem(BaseModel):
    client_key: str = Field(..., min_length=1, max_length=128)
    book_no: int | None = None
    chapter: int | None = None
    v_start: int | None = None
    passage_id: int | None = None
    content: str = ""
    deleted: bool = False
    updated_at_ms: int = Field(..., ge=0)


class BookmarkItem(BaseModel):
    client_key: str = Field(..., min_length=1, max_length=128)
    kind: str = "bookmark"
    book_no: int | None = None
    chapter: int | None = None
    v_start: int | None = None
    passage_id: int | None = None
    meta: dict[str, Any] | None = None
    deleted: bool = False
    updated_at_ms: int = Field(..., ge=0)


class SyncBody(BaseModel):
    notes: list[NoteItem] = Field(default_factory=list)
    bookmarks: list[BookmarkItem] = Field(default_factory=list)
    lang: str | None = None
    display_name: str | None = None


class DeleteAccountBody(BaseModel):
    confirm: str = ""


def _fetch_user_state(user_id: int, since_ms: int = 0) -> dict[str, Any]:
    conn = ar.get_db_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT client_key, book_no, chapter, v_start, passage_id, content, deleted, updated_at_ms "
                "FROM user_notes WHERE user_id=%s AND updated_at_ms > %s ORDER BY updated_at_ms DESC",
                (user_id, since_ms),
            )
            notes = []
            for r in cur.fetchall():
                notes.append({
                    "client_key": r["client_key"],
                    "book_no": r["book_no"],
                    "chapter": r["chapter"],
                    "v_start": r["v_start"],
                    "passage_id": r["passage_id"],
                    "content": r["content"],
                    "deleted": bool(r["deleted"]),
                    "updated_at_ms": int(r["updated_at_ms"]),
                })

            cur.execute(
                "SELECT client_key, kind, book_no, chapter, v_start, passage_id, meta_json, deleted, updated_at_ms "
                "FROM user_bookmarks WHERE user_id=%s AND updated_at_ms > %s ORDER BY updated_at_ms DESC",
                (user_id, since_ms),
            )
            bookmarks = []
            for r in cur.fetchall():
                meta = None
                if r.get("meta_json"):
                    try:
                        meta = json.loads(r["meta_json"])
                    except Exception:
                        meta = None
                bookmarks.append({
                    "client_key": r["client_key"],
                    "kind": r["kind"],
                    "book_no": r["book_no"],
                    "chapter": r["chapter"],
                    "v_start": r["v_start"],
                    "passage_id": r["passage_id"],
                    "meta": meta,
                    "deleted": bool(r["deleted"]),
                    "updated_at_ms": int(r["updated_at_ms"]),
                })
    finally:
        conn.close()

    return {
        "ok": True,
        "server_time_ms": int(time.time() * 1000),
        "notes": notes,
        "bookmarks": bookmarks,
    }


def _merge_sync(user: dict[str, Any], body: SyncBody) -> dict[str, Any]:
    uid = int(user["user_id"])
    merged_notes = 0
    merged_bookmarks = 0
    conn = ar.get_db_conn()
    try:
        with conn.cursor() as cur:
            if body.lang in ("zh-HK", "en") or body.display_name is not None:
                new_lang = body.lang if body.lang in ("zh-HK", "en") else user.get("lang", "zh-HK")
                new_name = (
                    body.display_name.strip()[:120]
                    if body.display_name is not None
                    else (user.get("display_name") or "")
                )
                cur.execute(
                    "UPDATE users SET lang=%s, display_name=%s WHERE user_id=%s",
                    (new_lang, new_name, uid),
                )

            for n in body.notes[:500]:
                # Last-Write-Wins merge: only overwrite if incoming updated_at_ms >= stored
                cur.execute(
                    "INSERT INTO user_notes "
                    "(user_id, client_key, book_no, chapter, v_start, passage_id, content, deleted, updated_at_ms) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE "
                    "  book_no = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(book_no), book_no), "
                    "  chapter = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(chapter), chapter), "
                    "  v_start = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(v_start), v_start), "
                    "  passage_id = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(passage_id), passage_id), "
                    "  content = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(content), content), "
                    "  deleted = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(deleted), deleted), "
                    "  updated_at_ms = GREATEST(updated_at_ms, VALUES(updated_at_ms))",
                    (
                        uid,
                        n.client_key,
                        n.book_no,
                        n.chapter,
                        n.v_start,
                        n.passage_id,
                        n.content[:20000],
                        1 if n.deleted else 0,
                        n.updated_at_ms,
                    ),
                )
                merged_notes += 1

            for b in body.bookmarks[:500]:
                kind = b.kind if b.kind in ("bookmark", "progress", "highlight") else "bookmark"
                meta_s = json.dumps(b.meta, ensure_ascii=False)[:4000] if b.meta is not None else None
                cur.execute(
                    "INSERT INTO user_bookmarks "
                    "(user_id, client_key, kind, book_no, chapter, v_start, passage_id, meta_json, deleted, updated_at_ms) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE "
                    "  kind = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(kind), kind), "
                    "  book_no = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(book_no), book_no), "
                    "  chapter = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(chapter), chapter), "
                    "  v_start = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(v_start), v_start), "
                    "  passage_id = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(passage_id), passage_id), "
                    "  meta_json = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(meta_json), meta_json), "
                    "  deleted = IF(VALUES(updated_at_ms) >= updated_at_ms, VALUES(deleted), deleted), "
                    "  updated_at_ms = GREATEST(updated_at_ms, VALUES(updated_at_ms))",
                    (
                        uid,
                        b.client_key,
                        kind,
                        b.book_no,
                        b.chapter,
                        b.v_start,
                        b.passage_id,
                        meta_s,
                        1 if b.deleted else 0,
                        b.updated_at_ms,
                    ),
                )
                merged_bookmarks += 1
    finally:
        conn.close()

    state = _fetch_user_state(uid, since_ms=0)
    state["merged_notes"] = merged_notes
    state["merged_bookmarks"] = merged_bookmarks
    return state


def _purge_account(user: dict[str, Any], response: Response) -> dict[str, Any]:
    uid = int(user["user_id"])
    email = user.get("email")
    conn = ar.get_db_conn()
    try:
        with conn.cursor() as cur:
            if email:
                cur.execute("DELETE FROM user_email_codes WHERE email=%s", (email,))
            # ON DELETE CASCADE removes user_identities, user_sessions, user_notes, user_bookmarks
            cur.execute("DELETE FROM users WHERE user_id=%s", (uid,))
    finally:
        conn.close()
    ar.clear_auth_cookies(response)
    return {"ok": True, "deleted_user_id": uid}


@router.get("/api/user/sync", include_in_schema=False)
def get_user_sync(request: Request, since_ms: int = Query(0, ge=0)) -> dict[str, Any]:
    user = ar.require_auth_user(request)
    return _fetch_user_state(int(user["user_id"]), since_ms=since_ms)


@router.put("/api/user/sync", include_in_schema=False)
@router.post("/api/user/sync", include_in_schema=False)
def put_user_sync(body: SyncBody, request: Request) -> dict[str, Any]:
    user = ar.require_auth_user(request)
    return _merge_sync(user, body)


@router.delete("/api/user/account", include_in_schema=False)
def delete_user_account(request: Request, response: Response, confirm: str = Query("DELETE")) -> dict[str, Any]:
    if confirm != "DELETE":
        raise HTTPException(400, "Pass confirm=DELETE to permanently delete your account")
    user = ar.require_auth_user(request)
    return _purge_account(user, response)


@router.post("/api/user/account/delete", include_in_schema=False)
def post_delete_user_account(body: DeleteAccountBody, request: Request, response: Response) -> dict[str, Any]:
    if body.confirm != "DELETE":
        raise HTTPException(400, "Body must contain {\"confirm\": \"DELETE\"}")
    user = ar.require_auth_user(request)
    return _purge_account(user, response)
