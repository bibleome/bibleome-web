# -*- coding: utf-8 -*-
"""Bibleome App Auth Routes (Project 162, BAPP1).

Supports Web/PWA (HttpOnly + Secure cookies) and Capacitor iOS/Android
(Bearer access token + Keychain/Keystore refresh token) with a single backend:
  - POST /api/auth/google
  - POST /api/auth/apple
  - POST /api/auth/email/send-code
  - POST /api/auth/email/verify-code
  - POST /api/auth/refresh
  - POST /api/auth/logout
  - GET  /api/auth/me

LF-1 invariant: every endpoint sets include_in_schema=False so public
openapi.json remains strictly read-only.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import time
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Callable

import jwt
import pymysql
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

router = APIRouter(tags=["app-auth"])

DB_CFG = dict(
    host=os.environ.get("BIBLEOME_DB_HOST", "127.0.0.1"),
    user=os.environ.get("BIBLEOME_DB_USER", "bibleome"),
    password=os.environ.get("BIBLEOME_DB_PASS", ""),
    database=os.environ.get("BIBLEOME_DB_NAME", "bibleome"),
    charset="utf8mb4",
    autocommit=True,
    cursorclass=pymysql.cursors.DictCursor,
)

ACCESS_TTL_S = 3600           # 1 hour
REFRESH_TTL_S = 86400 * 30    # 30 days
OTP_TTL_S = 600               # 10 minutes
OTP_MAX_PER_WINDOW = 3
OTP_MAX_ATTEMPTS = 5

COOKIE_ACCESS = "bib_access"
COOKIE_REFRESH = "bib_refresh"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
APPLE_JWKS_URL = "https://appleid.apple.com/auth/keys"
_JWK_CLIENTS: dict[str, jwt.PyJWKClient] = {}


def _get_jwt_secret() -> str:
    env = os.environ.get("BIBLEOME_JWT_SECRET", "").strip()
    if env:
        return env
    secret_path = Path(
        os.environ.get("BIBLEOME_JWT_SECRET_FILE", "/var/www/bibleome.com/api/.jwt_secret")
    )
    if secret_path.is_file():
        val = secret_path.read_text(encoding="utf-8").strip()
        if len(val) >= 32:
            return val
    val = secrets.token_hex(48)
    try:
        secret_path.parent.mkdir(parents=True, exist_ok=True)
        secret_path.write_text(val, encoding="utf-8")
        os.chmod(secret_path, 0o600)
    except OSError:
        pass
    return val


def get_db_conn() -> pymysql.connections.Connection:
    return pymysql.connect(**DB_CFG)


def _sha256(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def _utcnow() -> dt.datetime:
    return dt.datetime.utcnow().replace(microsecond=0)


def _issue_access_token(user_id: int, email: str | None) -> str:
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "email": email or "",
        "iat": now,
        "exp": now + ACCESS_TTL_S,
        "typ": "access",
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        data = jwt.decode(token, _get_jwt_secret(), algorithms=["HS256"])
        if data.get("typ") != "access" or not data.get("sub"):
            raise HTTPException(401, "Invalid token type")
        return data
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Access token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid access token")


def extract_access_token(request: Request) -> str | None:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        tok = auth[7:].strip()
        if tok:
            return tok
    cookie_tok = request.cookies.get(COOKIE_ACCESS)
    return cookie_tok.strip() if cookie_tok else None


def require_auth_user(request: Request) -> dict[str, Any]:
    tok = extract_access_token(request)
    if not tok:
        raise HTTPException(401, "Authentication required")
    claims = decode_access_token(tok)
    uid = int(claims["sub"])
    conn = get_db_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT user_id, email, display_name, lang, created_at, last_login_at "
                "FROM users WHERE user_id=%s",
                (uid,),
            )
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(401, "Account no longer exists")
    return row


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str, secure: bool = True) -> None:
    response.set_cookie(
        COOKIE_ACCESS,
        access_token,
        max_age=ACCESS_TTL_S,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        COOKIE_REFRESH,
        refresh_token,
        max_age=REFRESH_TTL_S,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/api/auth",
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(COOKIE_ACCESS, path="/")
    response.delete_cookie(COOKIE_REFRESH, path="/api/auth")


def _jwk_client(url: str) -> jwt.PyJWKClient:
    if url not in _JWK_CLIENTS:
        _JWK_CLIENTS[url] = jwt.PyJWKClient(url, cache_keys=True)
    return _JWK_CLIENTS[url]


def verify_google_id_token(id_token: str) -> dict[str, Any]:
    client_ids = [
        c.strip() for c in os.environ.get("BIBLEOME_GOOGLE_CLIENT_IDS", "").split(",") if c.strip()
    ]
    try:
        signing_key = _jwk_client(GOOGLE_JWKS_URL).get_signing_key_from_jwt(id_token)
        opts = {"verify_aud": bool(client_ids)}
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=client_ids if client_ids else None,
            options=opts,
        )
    except Exception as exc:
        raise HTTPException(401, f"Google token verification failed: {exc}")
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(401, "Invalid Google token issuer")
    sub = str(claims.get("sub") or "").strip()
    if not sub:
        raise HTTPException(401, "Missing Google subject")
    return {
        "sub": sub,
        "email": (claims.get("email") or "").strip().lower() or None,
        "name": (claims.get("name") or "").strip()[:120],
    }


def verify_apple_id_token(id_token: str) -> dict[str, Any]:
    client_ids = [
        c.strip() for c in os.environ.get("BIBLEOME_APPLE_CLIENT_IDS", "com.bibleome.app").split(",") if c.strip()
    ]
    try:
        signing_key = _jwk_client(APPLE_JWKS_URL).get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=client_ids,
            issuer="https://appleid.apple.com",
        )
    except Exception as exc:
        raise HTTPException(401, f"Apple token verification failed: {exc}")
    sub = str(claims.get("sub") or "").strip()
    if not sub:
        raise HTTPException(401, "Missing Apple subject")
    return {
        "sub": sub,
        "email": (claims.get("email") or "").strip().lower() or None,
        "name": "",
    }


def send_email_otp(email: str, code: str, lang: str = "zh-HK") -> bool:
    host = os.environ.get("BIBLEOME_SMTP_HOST", "").strip()
    if not host:
        return False
    port = int(os.environ.get("BIBLEOME_SMTP_PORT", "587"))
    user = os.environ.get("BIBLEOME_SMTP_USER", "").strip()
    pw = os.environ.get("BIBLEOME_SMTP_PASS", "").strip()
    sender = os.environ.get("BIBLEOME_SMTP_FROM", user or "noreply@bibleome.com")

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = email
    if lang.startswith("zh"):
        msg["Subject"] = f"Bibleome 登入驗證碼：{code}"
        msg.set_content(
            f"你的 Bibleome 登入驗證碼為：{code}\n\n"
            "驗證碼於 10 分鐘內有效。如非本人操作，請忽略此郵件。\n"
        )
    else:
        msg["Subject"] = f"Your Bibleome sign-in code: {code}"
        msg.set_content(
            f"Your Bibleome verification code is: {code}\n\n"
            "This code expires in 10 minutes. If you did not request it, you may safely ignore this email.\n"
        )
    with smtplib.SMTP(host, port, timeout=15) as smtp:
        if port == 587:
            smtp.starttls()
        if user and pw:
            smtp.login(user, pw)
        smtp.send_message(msg)
    return True


def _upsert_user_and_session(
    provider: str,
    provider_sub: str,
    email: str | None,
    display_name: str,
    lang: str,
    device_info: str,
) -> dict[str, Any]:
    now = _utcnow()
    clean_lang = "en" if (lang or "").lower().startswith("en") else "zh-HK"
    conn = get_db_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT u.user_id, u.email, u.display_name, u.lang "
                "FROM user_identities ui JOIN users u ON u.user_id=ui.user_id "
                "WHERE ui.provider=%s AND ui.provider_sub=%s",
                (provider, provider_sub),
            )
            user = cur.fetchone()

            if not user and email:
                cur.execute(
                    "SELECT user_id, email, display_name, lang FROM users WHERE email=%s",
                    (email,),
                )
                user = cur.fetchone()
                if user:
                    cur.execute(
                        "INSERT IGNORE INTO user_identities (user_id, provider, provider_sub, provider_email) "
                        "VALUES (%s, %s, %s, %s)",
                        (user["user_id"], provider, provider_sub, email),
                    )

            if not user:
                name_val = (display_name or (email.split("@")[0] if email else "Reader"))[:120]
                cur.execute(
                    "INSERT INTO users (email, display_name, lang, last_login_at) VALUES (%s, %s, %s, %s)",
                    (email, name_val, clean_lang, now),
                )
                uid = cur.lastrowid
                cur.execute(
                    "INSERT INTO user_identities (user_id, provider, provider_sub, provider_email) "
                    "VALUES (%s, %s, %s, %s)",
                    (uid, provider, provider_sub, email),
                )
                user = {"user_id": uid, "email": email, "display_name": name_val, "lang": clean_lang}
            else:
                cur.execute(
                    "UPDATE users SET last_login_at=%s WHERE user_id=%s",
                    (now, user["user_id"]),
                )

            refresh_raw = secrets.token_urlsafe(48)
            expires = now + dt.timedelta(seconds=REFRESH_TTL_S)
            cur.execute(
                "INSERT INTO user_sessions (user_id, refresh_token_hash, device_info, expires_at) "
                "VALUES (%s, %s, %s, %s)",
                (user["user_id"], _sha256(refresh_raw), (device_info or "")[:255], expires),
            )
    finally:
        conn.close()

    access_tok = _issue_access_token(int(user["user_id"]), user.get("email"))
    return {
        "ok": True,
        "access_token": access_tok,
        "refresh_token": refresh_raw,
        "expires_in": ACCESS_TTL_S,
        "user": {
            "user_id": int(user["user_id"]),
            "email": user.get("email"),
            "display_name": user.get("display_name") or "",
            "lang": user.get("lang") or "zh-HK",
        },
    }


class OAuthLoginBody(BaseModel):
    id_token: str = Field(..., min_length=10)
    display_name: str = ""
    lang: str = "zh-HK"
    device_info: str = ""


class EmailSendBody(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    lang: str = "zh-HK"


class EmailVerifyBody(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    code: str = Field(..., min_length=6, max_length=6)
    lang: str = "zh-HK"
    device_info: str = ""


class RefreshBody(BaseModel):
    refresh_token: str = ""
    device_info: str = ""


def _is_secure_request(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").lower()
    return proto == "https"


@router.post("/api/auth/google", include_in_schema=False)
def auth_google(body: OAuthLoginBody, request: Request, response: Response) -> dict[str, Any]:
    info = verify_google_id_token(body.id_token)
    res = _upsert_user_and_session(
        provider="google",
        provider_sub=info["sub"],
        email=info.get("email"),
        display_name=body.display_name or info.get("name") or "",
        lang=body.lang,
        device_info=body.device_info or request.headers.get("user-agent", ""),
    )
    _set_auth_cookies(response, res["access_token"], res["refresh_token"], secure=_is_secure_request(request))
    return res


@router.post("/api/auth/apple", include_in_schema=False)
def auth_apple(body: OAuthLoginBody, request: Request, response: Response) -> dict[str, Any]:
    info = verify_apple_id_token(body.id_token)
    res = _upsert_user_and_session(
        provider="apple",
        provider_sub=info["sub"],
        email=info.get("email"),
        display_name=body.display_name or info.get("name") or "",
        lang=body.lang,
        device_info=body.device_info or request.headers.get("user-agent", ""),
    )
    _set_auth_cookies(response, res["access_token"], res["refresh_token"], secure=_is_secure_request(request))
    return res


@router.post("/api/auth/email/send-code", include_in_schema=False)
def auth_email_send_code(body: EmailSendBody) -> dict[str, Any]:
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "Invalid email address")

    now = _utcnow()
    window_start = now - dt.timedelta(seconds=OTP_TTL_S)
    code = f"{secrets.randbelow(1_000_000):06d}"
    code_hash = _sha256(f"{email}:{code}")
    expires = now + dt.timedelta(seconds=OTP_TTL_S)

    conn = get_db_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS cnt FROM user_email_codes WHERE email=%s AND created_at >= %s",
                (email, window_start),
            )
            cnt = int((cur.fetchone() or {}).get("cnt") or 0)
            if cnt >= OTP_MAX_PER_WINDOW:
                raise HTTPException(429, "Too many verification codes requested; please wait 10 minutes.")
            cur.execute(
                "INSERT INTO user_email_codes (email, code_hash, expires_at) VALUES (%s, %s, %s)",
                (email, code_hash, expires),
            )
    finally:
        conn.close()

    delivered = send_email_otp(email, code, lang=body.lang)
    return {
        "ok": True,
        "delivered": delivered,
        "expires_in": OTP_TTL_S,
        "note": "Verification code sent." if delivered else "SMTP not configured on server; set BIBLEOME_SMTP_HOST.",
    }


@router.post("/api/auth/email/verify-code", include_in_schema=False)
def auth_email_verify_code(body: EmailVerifyBody, request: Request, response: Response) -> dict[str, Any]:
    email = body.email.strip().lower()
    code = body.code.strip()
    if not EMAIL_RE.match(email) or not code.isdigit() or len(code) != 6:
        raise HTTPException(400, "Invalid email or 6-digit code")

    now = _utcnow()
    expected_hash = _sha256(f"{email}:{code}")
    conn = get_db_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT code_id, code_hash, attempts, expires_at, used_at "
                "FROM user_email_codes WHERE email=%s AND used_at IS NULL "
                "ORDER BY code_id DESC LIMIT 1",
                (email,),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(401, "Invalid or expired verification code")
            if row["expires_at"] < now:
                raise HTTPException(401, "Verification code expired")
            if int(row["attempts"]) >= OTP_MAX_ATTEMPTS:
                raise HTTPException(429, "Too many wrong attempts; request a new code")

            if not hmac.compare_digest(row["code_hash"], expected_hash):
                cur.execute(
                    "UPDATE user_email_codes SET attempts=attempts+1 WHERE code_id=%s",
                    (row["code_id"],),
                )
                raise HTTPException(401, "Incorrect verification code")

            cur.execute(
                "UPDATE user_email_codes SET used_at=%s WHERE code_id=%s",
                (now, row["code_id"]),
            )
    finally:
        conn.close()

    res = _upsert_user_and_session(
        provider="email",
        provider_sub=email,
        email=email,
        display_name="",
        lang=body.lang,
        device_info=body.device_info or request.headers.get("user-agent", ""),
    )
    _set_auth_cookies(response, res["access_token"], res["refresh_token"], secure=_is_secure_request(request))
    return res


@router.post("/api/auth/refresh", include_in_schema=False)
def auth_refresh(body: RefreshBody, request: Request, response: Response) -> dict[str, Any]:
    raw_ref = (body.refresh_token or request.cookies.get(COOKIE_REFRESH) or "").strip()
    if not raw_ref:
        raise HTTPException(401, "Refresh token required")

    now = _utcnow()
    ref_hash = _sha256(raw_ref)
    new_ref = secrets.token_urlsafe(48)
    new_expires = now + dt.timedelta(seconds=REFRESH_TTL_S)

    conn = get_db_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT s.session_id, s.user_id, s.expires_at, s.revoked_at, u.email, u.display_name, u.lang "
                "FROM user_sessions s JOIN users u ON u.user_id=s.user_id "
                "WHERE s.refresh_token_hash=%s",
                (ref_hash,),
            )
            row = cur.fetchone()
            if not row or row["revoked_at"] is not None or row["expires_at"] < now:
                raise HTTPException(401, "Invalid or expired refresh token")

            # Rotate refresh token on every use
            cur.execute("UPDATE user_sessions SET revoked_at=%s WHERE session_id=%s", (now, row["session_id"]))
            cur.execute(
                "INSERT INTO user_sessions (user_id, refresh_token_hash, device_info, expires_at) "
                "VALUES (%s, %s, %s, %s)",
                (
                    row["user_id"],
                    _sha256(new_ref),
                    (body.device_info or request.headers.get("user-agent", ""))[:255],
                    new_expires,
                ),
            )
    finally:
        conn.close()

    access_tok = _issue_access_token(int(row["user_id"]), row.get("email"))
    _set_auth_cookies(response, access_tok, new_ref, secure=_is_secure_request(request))
    return {
        "ok": True,
        "access_token": access_tok,
        "refresh_token": new_ref,
        "expires_in": ACCESS_TTL_S,
        "user": {
            "user_id": int(row["user_id"]),
            "email": row.get("email"),
            "display_name": row.get("display_name") or "",
            "lang": row.get("lang") or "zh-HK",
        },
    }


@router.post("/api/auth/logout", include_in_schema=False)
def auth_logout(body: RefreshBody, request: Request, response: Response) -> dict[str, Any]:
    raw_ref = (body.refresh_token or request.cookies.get(COOKIE_REFRESH) or "").strip()
    if raw_ref:
        conn = get_db_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE user_sessions SET revoked_at=%s WHERE refresh_token_hash=%s",
                    (_utcnow(), _sha256(raw_ref)),
                )
        finally:
            conn.close()
    clear_auth_cookies(response)
    return {"ok": True}


@router.get("/api/auth/me", include_in_schema=False)
def auth_me(request: Request) -> dict[str, Any]:
    tok = extract_access_token(request)
    if not tok:
        return {"authenticated": False, "user": None}
    try:
        user = require_auth_user(request)
    except HTTPException:
        return {"authenticated": False, "user": None}
    return {
        "authenticated": True,
        "user": {
            "user_id": int(user["user_id"]),
            "email": user.get("email"),
            "display_name": user.get("display_name") or "",
            "lang": user.get("lang") or "zh-HK",
        },
    }
