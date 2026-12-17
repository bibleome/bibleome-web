#!/usr/bin/env python3
"""Project 159 (BH2.3): Idempotent N-Language Hashtag Schema Seed & Index Rebuilder (0 GPU).

Safe operations ONLY (NO DELETE FROM / DROP TABLE / TRUNCATE):
  1. Ensures the 4 normalized N-language MySQL tables exist (zero _en/_zh hardcoded columns).
  2. Upserts all canonical slugs & labels[lang] from hashtag_vocab.json (supports adding Nth language anytime).
  3. Scans active passage_ai rows containing JSON `hashtags` and upserts oia_passage_hashtags + i18n.
  4. Recalculates oia_hashtags.passage_count accurately across active passages.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any

import pymysql

sys.path.insert(0, "./server01claw-bibleome/packs/bibleome")
from bibleomecore.hashtags import load_hashtag_vocab, normalize_hashtags_list

DDL_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS oia_hashtags (
        slug VARCHAR(64) NOT NULL PRIMARY KEY,
        category VARCHAR(48) NOT NULL DEFAULT 'open',
        is_canonical TINYINT(1) NOT NULL DEFAULT 0,
        aliases_json JSON NULL,
        passage_count INT NOT NULL DEFAULT 0,
        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX idx_cat_count (category, passage_count),
        INDEX idx_canon_count (is_canonical, passage_count)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS oia_hashtag_labels (
        slug VARCHAR(64) NOT NULL,
        lang VARCHAR(16) NOT NULL,
        label VARCHAR(120) NOT NULL,
        description VARCHAR(255) NULL,
        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        PRIMARY KEY (slug, lang),
        INDEX idx_lang_label (lang, label)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS oia_passage_hashtags (
        passage_id INT NOT NULL,
        prompt_ver SMALLINT NOT NULL DEFAULT 10,
        slug VARCHAR(64) NOT NULL,
        source ENUM('application','insight','both') NOT NULL DEFAULT 'both',
        weight FLOAT NOT NULL DEFAULT 1.0,
        active TINYINT(1) NOT NULL DEFAULT 1,
        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        PRIMARY KEY (passage_id, prompt_ver, slug),
        INDEX idx_slug_active (slug, active, source, passage_id),
        INDEX idx_pid_active (passage_id, active)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS oia_passage_hashtag_i18n (
        passage_id INT NOT NULL,
        prompt_ver SMALLINT NOT NULL DEFAULT 10,
        slug VARCHAR(64) NOT NULL,
        lang VARCHAR(16) NOT NULL,
        label VARCHAR(120) NOT NULL DEFAULT '',
        why VARCHAR(500) NOT NULL DEFAULT '',
        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        PRIMARY KEY (passage_id, prompt_ver, slug, lang),
        INDEX idx_slug_lang (slug, lang)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
]


def get_conn():
    return pymysql.connect(
        host="localhost",
        user=os.environ.get("BIBLEOME_DB_USER", "bibleome"),
        password=r"${BIBLEOME_DB_PASS}",
        database="bibleome",
        charset="utf8mb4",
        autocommit=False,
    )


def ensure_tables_and_seed(conn) -> tuple[int, int]:
    vb = load_hashtag_vocab()
    n_tags = 0
    n_labels = 0
    with conn.cursor() as cur:
        for ddl in DDL_STATEMENTS:
            cur.execute(ddl)
        for slug, rec in vb["tags_by_slug"].items():
            cur.execute(
                """
                INSERT INTO oia_hashtags (slug, category, is_canonical, aliases_json)
                VALUES (%s, %s, 1, %s)
                ON DUPLICATE KEY UPDATE
                  category = VALUES(category),
                  is_canonical = 1,
                  aliases_json = VALUES(aliases_json)
                """,
                (slug, rec["category"], json.dumps(rec["aliases"], ensure_ascii=False)),
            )
            n_tags += 1
            for lang_code, lbl in (rec.get("labels") or {}).items():
                if not lbl:
                    continue
                cur.execute(
                    """
                    INSERT INTO oia_hashtag_labels (slug, lang, label)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE label = VALUES(label)
                    """,
                    (slug, lang_code, str(lbl)[:120]),
                )
                n_labels += 1
    conn.commit()
    return n_tags, n_labels


def upsert_passage_hashtags_cur(
    cur,
    passage_id: int,
    prompt_ver: int,
    lang: str,
    raw_hashtags: Any,
    *,
    vocab: dict[str, Any] | None = None,
) -> int:
    """Idempotently upsert normalized N-language hashtags for one (passage_id, prompt_ver, lang)."""
    norm = normalize_hashtags_list(raw_hashtags, lang=lang, drop_blacklisted=True, vocab=vocab)
    if not norm:
        return 0
    # Mark prior tags on this (passage_id, prompt_ver) inactive before activating current set (safe, zero DELETE!)
    cur.execute(
        "UPDATE oia_passage_hashtags SET active=0 WHERE passage_id=%s AND prompt_ver=%s",
        (int(passage_id), int(prompt_ver)),
    )
    for item in norm:
        slug = item["slug"]
        cat = item["category"]
        is_canon = 1 if item["is_canonical"] else 0
        src = item["source"]
        lbl = str(item.get("label") or "")[:120]
        why = str(item.get("why") or "")[:500]
        cur.execute(
            """
            INSERT INTO oia_hashtags (slug, category, is_canonical)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE
              category = IF(is_canonical=1, category, VALUES(category))
            """,
            (slug, cat, is_canon),
        )
        if lbl:
            cur.execute(
                """
                INSERT INTO oia_hashtag_labels (slug, lang, label)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  label = IF(VALUES(label) <> '', VALUES(label), label)
                """,
                (slug, lang, lbl),
            )
        cur.execute(
            """
            INSERT INTO oia_passage_hashtags (passage_id, prompt_ver, slug, source, weight, active)
            VALUES (%s, %s, %s, %s, 1.0, 1)
            ON DUPLICATE KEY UPDATE
              source = VALUES(source),
              active = 1
            """,
            (int(passage_id), int(prompt_ver), slug, src),
        )
        cur.execute(
            """
            INSERT INTO oia_passage_hashtag_i18n (passage_id, prompt_ver, slug, lang, label, why)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
              label = IF(VALUES(label) <> '', VALUES(label), label),
              why = IF(VALUES(why) <> '', VALUES(why), why)
            """,
            (int(passage_id), int(prompt_ver), slug, lang, lbl, why),
        )
    return len(norm)


def refresh_passage_counts(conn) -> int:
    """Recalculate oia_hashtags.passage_count = distinct active passages per slug."""
    with conn.cursor() as cur:
        cur.execute("UPDATE oia_hashtags SET passage_count = 0")
        cur.execute(
            """
            UPDATE oia_hashtags h
            JOIN (
                SELECT slug, COUNT(DISTINCT passage_id) AS cnt
                FROM oia_passage_hashtags
                WHERE active = 1
                GROUP BY slug
            ) c ON h.slug = c.slug
            SET h.passage_count = c.cnt
            """
        )
        cur.execute("SELECT COUNT(*) FROM oia_hashtags WHERE passage_count > 0")
        active_tags = int(cur.fetchone()[0])
    conn.commit()
    return active_tags


def rebuild_from_passage_ai(conn) -> tuple[int, int]:
    vb = load_hashtag_vocab()
    n_rows = 0
    n_links = 0
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT passage_id, prompt_ver, lang, content
            FROM passage_ai
            WHERE kind='interpret' AND retired=0
            ORDER BY passage_id, prompt_ver ASC
            """
        )
        rows = cur.fetchall()
        for pid, pver, lang, content in rows:
            if not content:
                continue
            try:
                obj = json.loads(content) if isinstance(content, str) else content
            except Exception:
                continue
            ht = obj.get("hashtags") if isinstance(obj, dict) else None
            if isinstance(ht, list) and ht:
                cnt = upsert_passage_hashtags_cur(cur, pid, pver, lang, ht, vocab=vb)
                if cnt:
                    n_rows += 1
                    n_links += cnt
    conn.commit()
    return n_rows, n_links


def main() -> int:
    ap = argparse.ArgumentParser(description="Seed N-lang hashtag tables and rebuild index from passage_ai.")
    ap.add_argument("--seed-only", action="store_true", help="Only create tables and upsert hashtag_vocab.json")
    args = ap.parse_args()
    t0 = time.time()
    conn = get_conn()
    try:
        n_tags, n_labels = ensure_tables_and_seed(conn)
        n_rows, n_links = (0, 0) if args.seed_only else rebuild_from_passage_ai(conn)
        active_tags = refresh_passage_counts(conn)
        print(
            json.dumps(
                {
                    "ok": True,
                    "seeded_canonical_tags": n_tags,
                    "seeded_labels": n_labels,
                    "scanned_oia_rows_with_hashtags": n_rows,
                    "upserted_links": n_links,
                    "active_tags_with_passages": active_tags,
                    "elapsed_s": round(time.time() - t0, 2),
                },
                ensure_ascii=False,
            )
        )
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
