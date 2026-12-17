"""Core config, DB connector, 0% GPU CPU bge-m3 embedder, Grok CLI wrapper, and zh-HK sanitizer."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import pymysql

# Default LAN / local config (overridable via env vars)
DB_HOST = os.environ.get("BIBLEOME_DB_HOST", "127.0.0.1")
DB_USER = os.environ.get("BIBLEOME_DB_USER", "bibleome")
DB_PASS = os.environ.get("BIBLEOME_DB_PASS", "")
DB_NAME = os.environ.get("BIBLEOME_DB_NAME", "bibleome")

OLLAMA_EMBED_URL = os.environ.get("BIBLEOME_OLLAMA", "http://127.0.0.1:11434/api/embed")
GROK_BIN = os.environ.get("BIBLEOME_GROK_BIN", "./.grok/bin/grok")
GROK_HOME = os.environ.get("BIBLEOME_GROK_HOME", "/home/paul")
GROK_MODEL = os.environ.get("BIBLEOME_GROK_MODEL", "grok-4.7-build-fast")

DEFAULT_EMB_PATHS = [
    os.environ.get("BIBLEOME_OIA_EMB_PATH", ""),
    "/var/www/bibleome.com/vectors/oia_meaning_embs.npz",
    "./bibleome-motifs/out/oia_meaning_embs.npz",
]

DEFAULT_PASSAGE_EMB_DIRS = [
    os.environ.get("BIBLEOME_VECTORS", ""),
    "/var/www/bibleome.com/vectors",
    "./pipelines/bibleome_answer/out",
]

DEFAULT_MODERN_EMB_PATHS = [
    os.environ.get("BIBLEOME_MODERN_EMB_PATH", ""),
    "/var/www/bibleome.com/vectors/modern_oia_embs.npz",
    "./pipelines/bibleome_answer/out/modern_oia_embs.npz",
]

_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_STRONG_RE = re.compile(r"\b([HG])0*(\d{1,5})\b", re.I)

# Lazy singleton caches
_OIA_EMB_CACHE: tuple[np.ndarray, np.ndarray] | None = None
_PASSAGE_EMB_CACHE: tuple[list[dict[str, Any]], np.ndarray] | None = None
_MODERN_EMB_CACHE: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None
_S2T_CONV = None


def get_db():
    """Get a PyMySQL connection (reuses app.db() when mounted inside PrimaryHost bibleome-api)."""
    if "app" in sys.modules and hasattr(sys.modules["app"], "db"):
        return sys.modules["app"].db()
    return pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASS,
        database=DB_NAME,
        charset="utf8mb4",
        autocommit=True,
    )


def norm_lang(lang: str | None) -> str:
    s = str(lang or "zh-HK").strip().lower()
    return "en" if s.startswith("en") else "zh-HK"


def norm_strong(code: str) -> str | None:
    m = re.match(r"^([HG])0*(\d{1,5})$", str(code or "").strip(), re.I)
    if not m:
        return None
    return f"{m.group(1).upper()}{int(m.group(2))}"


def has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text or ""))


def clean_en(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s{2,}", " ", _CJK_RE.sub("", str(text))).strip()


def sanitize_zh_hk(text: str | None) -> str:
    """Convert any accidental Simplified Chinese / mainland variants to HK Traditional Chinese."""
    if not text:
        return ""
    s = str(text)
    # Try PrimaryHost zh_trad_guard if importable
    for p in ("/var/www/bibleome.com/api", "./bibleome-motifs/scripts"):
        if p not in sys.path and os.path.isdir(p):
            sys.path.insert(0, p)
    try:
        import zh_trad_guard  # type: ignore
        return zh_trad_guard.enforce_traditional(s)
    except Exception:
        pass
    try:
        from motif_checker import sanitize_zh_hk as _m_san  # type: ignore
        return _m_san(s)
    except Exception:
        pass
    global _S2T_CONV
    try:
        if _S2T_CONV is None:
            import opencc  # type: ignore
            _S2T_CONV = opencc.OpenCC("s2hk")
        s = _S2T_CONV.convert(s)
    except Exception:
        pass
    # Essential HK variant fixes
    for bad, good in (
        ("裏", "裡"), ("爲", "為"), ("啓", "啟"), ("衆", "眾"),
        ("羣", "群"), ("敎", "教"), ("眞", "真"), ("着", "著"),
    ):
        s = s.replace(bad, good)
    return s


def normalize_query(raw: str) -> str:
    """Canonicalize query for exact cache matching."""
    s = unicodedata.normalize("NFKC", str(raw or "")).strip()
    s = re.sub(r"\s+", " ", s)
    # Strip trailing question punctuation for matching consistency
    s_clean = re.sub(r"[？?！!。\.]+$", "", s).strip()
    if has_cjk(s_clean):
        s_clean = sanitize_zh_hk(s_clean)
    return s_clean.lower()


def make_slug(raw: str, lang: str = "zh-HK") -> str:
    norm = normalize_query(raw)
    ascii_part = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")[:48]
    h = hashlib.sha256(f"{lang}:{norm}".encode("utf-8")).hexdigest()[:10]
    return f"{ascii_part}-{h}" if ascii_part else f"q-{h}"


def embed_texts(texts: list[str], timeout: int = 30) -> list[list[float]]:
    """Pure-CPU bge-m3 embeddings (num_gpu=0, 0% GPU)."""
    if not texts:
        return []
    payload = json.dumps({
        "model": "bge-m3",
        "input": texts,
        "options": {"num_gpu": 0},
    }).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_EMBED_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    embs = data.get("embeddings") or []
    return embs


def load_oia_embeddings() -> tuple[np.ndarray, np.ndarray]:
    """Load cached normalized OIA meaning embeddings (pids, L2-normed float32 matrix)."""
    global _OIA_EMB_CACHE
    if _OIA_EMB_CACHE is not None:
        return _OIA_EMB_CACHE
    for p in DEFAULT_EMB_PATHS:
        if p and os.path.isfile(p):
            d = np.load(p)
            pids = d["pids"].astype(np.int32)
            vecs = d["vecs"].astype(np.float32)
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            vecs = vecs / norms
            _OIA_EMB_CACHE = (pids, vecs)
            return _OIA_EMB_CACHE
    return np.array([], dtype=np.int32), np.zeros((0, 1024), dtype=np.float32)


def load_passage_embeddings(con=None) -> tuple[np.ndarray, np.ndarray]:
    """Load whole-Bible 5,883 algo3 passage embeddings (aligned 1:1 with ORDER BY passage_id)."""
    global _PASSAGE_EMB_CACHE
    if _PASSAGE_EMB_CACHE is not None:
        return _PASSAGE_EMB_CACHE
    for d in DEFAULT_PASSAGE_EMB_DIRS:
        if not d:
            continue
        emb_p = os.path.join(d, "passage_emb.npy")
        if os.path.isfile(emb_p):
            vecs = np.load(emb_p).astype(np.float32)
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            vecs = vecs / norms
            close_con = False
            if con is None:
                con = get_db()
                close_con = True
            try:
                with con.cursor() as cur:
                    cur.execute("SELECT passage_id FROM passages WHERE method='algo3' ORDER BY passage_id")
                    pids = np.array([int(r[0]) for r in cur.fetchall()], dtype=np.int32)
            finally:
                if close_con:
                    con.close()
            if pids.size == vecs.shape[0]:
                _PASSAGE_EMB_CACHE = (pids, vecs)
                return _PASSAGE_EMB_CACHE
    return np.array([], dtype=np.int32), np.zeros((0, 1024), dtype=np.float32)


def load_modern_oia_embeddings() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Load cached normalized Modern OIA unit embeddings (unit_ids, langs, L2-normed float32 matrix)."""
    global _MODERN_EMB_CACHE
    if _MODERN_EMB_CACHE is not None:
        return _MODERN_EMB_CACHE
    for p in DEFAULT_MODERN_EMB_PATHS:
        if p and os.path.isfile(p):
            d = np.load(p)
            uids = d["unit_ids"]
            langs = d["langs"]
            vecs = d["vecs"].astype(np.float32)
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            vecs = vecs / norms
            _MODERN_EMB_CACHE = (uids, langs, vecs)
            return _MODERN_EMB_CACHE
    return np.array([]), np.array([]), np.zeros((0, 1024), dtype=np.float32)


def extract_json_object(raw: str) -> dict[str, Any]:
    s = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*(\{[\s\S]*\})\s*```", s)
    if m:
        s = m.group(1).strip()
    else:
        i0 = s.find("{")
        i1 = s.rfind("}")
        if i0 >= 0 and i1 > i0:
            s = s[i0 : i1 + 1]
    obj = json.loads(s)
    if not isinstance(obj, dict):
        raise ValueError("Root JSON must be an object")
    return obj


def call_grok(
    prompt: str,
    *,
    model: str = GROK_MODEL,
    timeout: int = 180,
    reasoning_effort: str = "low",
) -> str:
    """Headless 0% GPU Grok CLI invocation (streaming-json, web search disabled)."""
    env = dict(os.environ)
    env["HOME"] = GROK_HOME
    cmd = [
        GROK_BIN,
        "-p",
        prompt,
        "--output-format",
        "streaming-json",
        "--cwd",
        "/tmp",
        "--permission-mode",
        "bypassPermissions",
        "--disable-web-search",
        "--model",
        model,
        "--reasoning-effort",
        reasoning_effort,
    ]
    res = subprocess.run(
        cmd,
        cwd="/tmp",
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    parts: list[str] = []
    for ln in (res.stdout or "").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            ev = json.loads(ln)
            if ev.get("type") == "text" and ev.get("data"):
                parts.append(str(ev["data"]))
        except Exception:
            continue
    out = "".join(parts).strip()
    if res.returncode != 0 and not out:
        raise RuntimeError(f"Grok CLI failed (rc={res.returncode}): {(res.stderr or res.stdout)[:400]}")
    if not out:
        raise RuntimeError(f"Grok CLI returned empty output (rc={res.returncode})")
    return out


def genre_of(book_no: int) -> str:
    if 1 <= book_no <= 5:
        return "Pentateuch"
    if 6 <= book_no <= 17:
        return "History"
    if 18 <= book_no <= 22:
        return "Wisdom/Poetry"
    if 23 <= book_no <= 39:
        return "Prophets"
    if 40 <= book_no <= 43:
        return "Gospels"
    if book_no == 44:
        return "Acts"
    if 45 <= book_no <= 65:
        return "Epistles"
    return "Revelation"


GENRE_ZH = {
    "Pentateuch": "摩西五經",
    "History": "歷史書",
    "Wisdom/Poetry": "智慧詩歌書",
    "Prophets": "先知書",
    "Gospels": "福音書",
    "Acts": "使徒行傳",
    "Epistles": "新約書信",
    "Revelation": "啟示錄",
}
