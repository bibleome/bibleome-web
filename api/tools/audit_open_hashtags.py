#!/usr/bin/env python3
"""Project 159 (BH5.3): Weekly Open-Tag Audit & N-Language Missing-Label Checker (0 GPU).

Outputs a clean JSON/text report for weekly governance:
  1. Overall coverage: tagged active OIA passages vs total active OIA passages.
  2. High-frequency open (non-canonical) tags ready for promotion into hashtag_vocab.json.
  3. Zero-blacklist & zero-CJK-in-EN integrity check.
  4. N-language translation readiness: for any target `--check-lang` (e.g. ja, ko, es), lists slugs missing labels.
"""

from __future__ import annotations
import os

import argparse
import json
import re
import sys

import pymysql

sys.path.insert(0, "./server01claw-bibleome/packs/bibleome")
from bibleomecore.hashtags import is_blacklisted_slug, load_hashtag_vocab

_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit OIA situation hashtags, open-tag promotion candidates, and N-lang gaps.")
    ap.add_argument("--min-open-count", type=int, default=3, help="Min passage count to nominate an open tag for promotion.")
    ap.add_argument("--check-lang", default="", help="Optional Nth language code (e.g. ja, ko, es) to check missing labels.")
    args = ap.parse_args()

    vb = load_hashtag_vocab()
    conn = pymysql.connect(
        host="localhost", user=os.environ.get("BIBLEOME_DB_USER", "bibleome"), password=r"${BIBLEOME_DB_PASS}", database="bibleome", charset="utf8mb4"
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(DISTINCT passage_id) FROM passage_ai WHERE kind='interpret' AND retired=0")
            total_oia = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(DISTINCT passage_id) FROM oia_passage_hashtags WHERE active=1")
            tagged_oia = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM oia_passage_hashtags WHERE active=1")
            total_links = int(cur.fetchone()[0])
            cur.execute("SELECT slug, passage_count FROM oia_hashtags WHERE passage_count > 0 ORDER BY passage_count DESC")
            active_rows = cur.fetchall()
            blacklisted_hits = [sl for sl, _ in active_rows if is_blacklisted_slug(sl, vocab=vb)]

            cur.execute("SELECT slug, label FROM oia_hashtag_labels WHERE lang='en'")
            cjk_in_en_labels = [sl for sl, lb in cur.fetchall() if _CJK_RE.search(lb or "")]
            cur.execute("SELECT passage_id, slug, why FROM oia_passage_hashtag_i18n WHERE lang='en'")
            cjk_in_en_why = [(pid, sl) for pid, sl, wy in cur.fetchall() if _CJK_RE.search(wy or "")]

            cur.execute(
                """
                SELECT h.slug, h.passage_count,
                       MAX(CASE WHEN l.lang='en' THEN l.label END) AS en_lbl,
                       MAX(CASE WHEN l.lang='zh-HK' THEN l.label END) AS zh_lbl
                FROM oia_hashtags h
                LEFT JOIN oia_hashtag_labels l ON h.slug = l.slug
                WHERE h.is_canonical = 0 AND h.passage_count >= %s
                GROUP BY h.slug, h.passage_count
                ORDER BY h.passage_count DESC, h.slug ASC
                LIMIT 30
                """,
                (args.min_open_count,),
            )
            open_candidates = [
                {"slug": sl, "passage_count": int(cnt), "en": en_l or "", "zh-HK": zh_l or ""}
                for sl, cnt, en_l, zh_l in cur.fetchall()
            ]

            missing_for_lang: list[str] = []
            if args.check_lang:
                cur.execute("SELECT slug FROM oia_hashtag_labels WHERE lang=%s AND label <> ''", (args.check_lang,))
                have = {r[0] for r in cur.fetchall()}
                missing_for_lang = sorted(sl for sl in vb["tags_by_slug"].keys() if sl not in have)

        report = {
            "total_active_oia_passages": total_oia,
            "tagged_oia_passages": tagged_oia,
            "coverage_pct": round(100.0 * tagged_oia / max(1, total_oia), 2),
            "total_active_links": total_links,
            "active_distinct_tags": len(active_rows),
            "top_10_tags": [{"slug": sl, "passages": int(cnt)} for sl, cnt in active_rows[:10]],
            "blacklisted_violations": blacklisted_hits,
            "cjk_in_en_labels": len(cjk_in_en_labels),
            "cjk_in_en_why": len(cjk_in_en_why),
            "open_tag_promotion_candidates": open_candidates,
        }
        if args.check_lang:
            report["missing_labels_for_lang"] = {
                "lang": args.check_lang,
                "missing_count": len(missing_for_lang),
                "sample": missing_for_lang[:15],
            }
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
