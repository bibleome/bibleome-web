"""Stage 0 (Normalization & Semantic Cache) + Stage 1 (4-Type Query Router & Dual-Track Seed Resolver)."""
from __future__ import annotations

import json
import re
from typing import Any

import numpy as np

from .config import (
    call_grok,
    embed_texts,
    extract_json_object,
    norm_lang,
    norm_strong,
    normalize_query,
)

# High-precision curated concept-to-Strong's seeds (STRICTLY >=2 Chinese chars to prevent single-char collisions!)
CONCEPT_SEEDS: list[dict[str, Any]] = [
    {
        "keys": ["智慧", "wisdom", "wise", "聰明", "chokmah", "sophia", "愚昧"],
        "strongs": ["H2451", "H2450", "H2449", "H2452", "G4678", "G4680", "G4679", "G5428", "G5429"],
        "label_zh": "智慧", "label_en": "Wisdom",
    },
    {
        "keys": ["公義", "正義", "righteous", "righteousness", "justice", "稱義", "justified", "justification"],
        "strongs": ["H6666", "H6664", "H6662", "H4941", "G1343", "G1342", "G1344", "G2920"],
        "label_zh": "公義與稱義", "label_en": "Righteousness & Justice",
    },
    {
        "keys": ["信與不信", "不信配偶", "同負一軛", "談戀愛", "拍拖", "通婚", "結親", "interfaith", "unequally yoked", "unbelieving spouse", "intermarriage"],
        "strongs": ["G2086", "G571", "H2859", "G1060", "H6148"],
        "label_zh": "信與不信・通婚與同負一軛", "label_en": "Interfaith Dating, Marriage & Unequal Yoke",
    },
    {
        "keys": ["因信稱義", "信心與行為", "憑信心", "憑行為", "信心", "相信", "因信", "信靠", "faith alone", "faith and works", "faith", "pistis"],
        "strongs": ["H539", "H530", "G4102", "G4100", "G2041"],
        "label_zh": "信心與行為", "label_en": "Faith & Works",
    },
    {
        "keys": ["安息", "安息日", "sabbath", "rest", "shabbat"],
        "strongs": ["H7676", "H7673", "H5117", "H4496", "G4521", "G2663", "G373", "G4520"],
        "label_zh": "安息與安息日", "label_en": "Sabbath & Rest",
    },
    {
        "keys": ["寄居", "客旅", "外人", "流亡", "sojourner", "exile", "stranger", "pilgrim", "foreigner"],
        "strongs": ["H1616", "H4033", "H1481", "H8453", "G3941", "G3927", "G3940", "G3939"],
        "label_zh": "寄居與客旅", "label_en": "Sojourner & Exile",
    },
    {
        "keys": ["慈愛", "恩典", "立約", "盟約", "hesed", "chesed", "grace", "covenant", "mercy", "faithfulness"],
        "strongs": ["H2617", "H2580", "H1285", "H7356", "G5485", "G1656", "G1242"],
        "label_zh": "慈愛、恩典與盟約", "label_en": "Covenant Faithfulness & Grace",
    },
    {
        "keys": ["後悔", "改變", "悔改", "repent", "relent", "unchanging", "nacham"],
        "strongs": ["H5162", "H7725", "G3340", "G3341", "G3338"],
        "label_zh": "後悔與回轉", "label_en": "Relenting & Repentance",
    },
    {
        "keys": ["律法", "誡命", "torah", "law", "commandment", "nomos"],
        "strongs": ["H8451", "H4687", "H2706", "G3551", "G1785"],
        "label_zh": "律法與誡命", "label_en": "Torah & Law",
    },
    {
        "keys": ["以眼還眼", "仇敵", "報復", "報應", "寬恕", "原諒", "饒恕", "forgive", "forgiveness", "enemy", "retaliation", "lex talionis"],
        "strongs": ["H5358", "H5545", "H341", "G859", "G863", "G2190", "G1557"],
        "label_zh": "公義報應與饒恕仇敵", "label_en": "Retaliation, Enemies & Forgiveness",
    },
    {
        "keys": ["主權", "預定", "自由意志", "責任", "揀選", "sovereignty", "free will", "predestination", "responsibility", "election"],
        "strongs": ["H977", "H3045", "H2388", "G4309", "G1586", "G2307"],
        "label_zh": "神的主權與人的責任", "label_en": "Divine Sovereignty & Human Responsibility",
    },
    {
        "keys": ["苦難", "受苦", "痛苦", "惡人", "suffering", "pain", "affliction", "evil", "theodicy"],
        "strongs": ["H6040", "H6869", "H7451", "H7563", "G3804", "G3958", "G2347"],
        "label_zh": "苦難與公義質問", "label_en": "Suffering & Theodicy",
    },
    {
        "keys": ["焦慮", "憂慮", "恐懼", "懼怕", "失眠", "不確定", "anxiety", "worry", "fear", "peace", "平安"],
        "strongs": ["H1674", "H3372", "H7965", "G3308", "G3309", "G5401", "G1515"],
        "label_zh": "焦慮、恐懼與平安", "label_en": "Anxiety, Fear & Peace",
    },
    {
        "keys": ["職場", "工作", "上司", "欺壓", "壓迫", "權力", "領袖", "workplace", "labor", "oppression", "abusive", "leadership"],
        "strongs": ["H4399", "H5656", "H6231", "H6233", "G2041", "G2873", "G1849", "G2961"],
        "label_zh": "工作、權力與欺壓", "label_en": "Work, Authority & Oppression",
    },
    {
        "keys": ["金錢", "財富", "債務", "貧窮", "經濟", "貪婪", "money", "wealth", "debt", "poverty", "scarcity", "stewardship"],
        "strongs": ["H3701", "H6239", "H7326", "H5392", "G5536", "G4149", "G4434", "G3126"],
        "label_zh": "金錢、債務與管家", "label_en": "Money, Debt & Stewardship",
    },
    {
        "keys": ["父母", "照顧", "孝敬", "家庭", "年老", "背叛", "parents", "caregiver", "aging", "family", "betrayal"],
        "strongs": ["H1", "H517", "H3513", "H898", "G3962", "G3384", "G5091", "G3860"],
        "label_zh": "家庭、孝道與關係界線", "label_en": "Family, Caregiving & Betrayal",
    },
    {
        "keys": ["逾越節", "羔羊", "救贖", "出埃及", "passover", "lamb", "redemption", "exodus"],
        "strongs": ["H6453", "H7716", "H1350", "H6299", "G3957", "G286", "G629"],
        "label_zh": "逾越節與救贖", "label_en": "Passover & Redemption",
    },
    {
        "keys": ["聖靈", "神的靈", "spirit", "holy spirit", "ruach", "pneuma"],
        "strongs": ["H7307", "G4151"],
        "label_zh": "聖靈", "label_en": "Spirit",
    },
    {
        "keys": ["愛心", "神愛", "彼此相愛", "仁愛", "love", "agape"],
        "strongs": ["H157", "H2617", "G26", "G25", "G5368"],
        "label_zh": "愛", "label_en": "Love",
    },
    {
        "keys": ["盼望", "復活", "永生", "hope", "resurrection", "eternal life"],
        "strongs": ["H8615", "H6960", "G1680", "G386", "G2222"],
        "label_zh": "盼望與復活", "label_en": "Hope & Resurrection",
    },
    {
        "keys": ["禱告", "祈禱", "祈求", "prayer", "pray"],
        "strongs": ["H8605", "H6419", "G4335", "G4336"],
        "label_zh": "禱告", "label_en": "Prayer",
    },
]

# Common Chinese & English book abbreviations -> book_no
BOOK_ALIASES: dict[str, int] = {
    "創": 1, "創世記": 1, "gen": 1, "genesis": 1,
    "出": 2, "出埃及記": 2, "ex": 2, "exod": 2, "exodus": 2,
    "利": 3, "利未記": 3, "lev": 3, "leviticus": 3,
    "民": 4, "民數記": 4, "num": 4, "numbers": 4,
    "申": 5, "申命記": 5, "deut": 5, "deuteronomy": 5,
    "書": 6, "約書亞記": 6, "josh": 6, "joshua": 6,
    "士": 7, "士師記": 7, "judg": 7, "judges": 7,
    "得": 8, "路得記": 8, "ruth": 8,
    "撒上": 9, "撒母耳記上": 9, "1 sam": 9, "1sam": 9, "1 samuel": 9,
    "撒下": 10, "撒母耳記下": 10, "2 sam": 10, "2sam": 10, "2 samuel": 10,
    "王上": 11, "列王紀上": 11, "1 kings": 11, "1kgs": 11,
    "王下": 12, "列王紀下": 12, "2 kings": 12, "2kgs": 12,
    "代上": 13, "歷代志上": 13, "1 chr": 13, "1 chronicles": 13,
    "代下": 14, "歷代志下": 14, "2 chr": 14, "2 chronicles": 14,
    "拉": 15, "以斯拉記": 15, "ezra": 15,
    "尼": 16, "尼希米記": 16, "neh": 16, "nehemiah": 16,
    "斯": 17, "以斯帖記": 17, "esth": 17, "esther": 17,
    "伯": 18, "約伯記": 18, "job": 18,
    "詩": 19, "詩篇": 19, "ps": 19, "psa": 19, "psalm": 19, "psalms": 19,
    "箴": 20, "箴言": 20, "prov": 20, "proverbs": 20,
    "傳": 21, "傳道書": 21, "eccl": 21, "ecclesiastes": 21,
    "歌": 22, "雅歌": 22, "song": 22,
    "賽": 23, "以賽亞書": 23, "isa": 23, "isaiah": 23,
    "耶": 24, "耶利米書": 24, "jer": 24, "jeremiah": 24,
    "哀": 25, "耶利米哀歌": 25, "lam": 25, "lamentations": 25,
    "結": 26, "以西結書": 26, "ezek": 26, "ezekiel": 26,
    "但": 27, "但以理書": 27, "dan": 27, "daniel": 27,
    "何": 28, "何西阿書": 28, "hos": 28, "hosea": 28,
    "珥": 29, "約珥書": 29, "joel": 29,
    "摩": 30, "阿摩司書": 30, "amos": 30,
    "俄": 31, "俄巴底亞書": 31, "obad": 31, "obadiah": 31,
    "拿": 32, "約拿書": 32, "jonah": 32,
    "彌": 33, "彌迦書": 33, "mic": 33, "micah": 33,
    "鴻": 34, "那鴻書": 34, "nah": 34, "nahum": 34,
    "哈": 35, "哈巴谷書": 35, "hab": 35, "habakkuk": 35,
    "番": 36, "西番雅書": 36, "zeph": 36, "zephaniah": 36,
    "該": 37, "哈該書": 37, "hag": 37, "haggai": 37,
    "亞": 38, "撒迦利亞書": 38, "zech": 38, "zechariah": 38,
    "瑪": 39, "瑪拉基書": 39, "mal": 39, "malachi": 39,
    "太": 40, "馬太福音": 40, "matt": 40, "matthew": 40,
    "可": 41, "馬可福音": 41, "mark": 41,
    "路": 42, "路加福音": 42, "luke": 42,
    "約": 43, "約翰福音": 43, "john": 43,
    "徒": 44, "使徒行傳": 44, "acts": 44,
    "羅": 45, "羅馬書": 45, "rom": 45, "romans": 45,
    "林前": 46, "哥林多前書": 46, "1 cor": 46, "1cor": 46, "1 corinthians": 46,
    "林後": 47, "哥林多後書": 47, "2 cor": 47, "2cor": 47, "2 corinthians": 47,
    "加": 48, "加拉太書": 48, "gal": 48, "galatians": 48,
    "弗": 49, "以弗所書": 49, "eph": 49, "ephesians": 49,
    "腓": 50, "腓立比書": 50, "phil": 50, "philippians": 50,
    "西": 51, "歌羅西書": 51, "col": 51, "colossians": 51,
    "帖前": 52, "帖撒羅尼迦前書": 52, "1 thess": 52, "1 thessalonians": 52,
    "帖後": 53, "帖撒羅尼迦後書": 53, "2 thess": 53, "2 thessalonians": 53,
    "提前": 54, "提摩太前書": 54, "1 tim": 54, "1 timothy": 54,
    "提後": 55, "提摩太後書": 55, "2 tim": 55, "2 timothy": 55,
    "多": 56, "提多書": 56, "titus": 56,
    "門": 57, "腓利門書": 57, "phlm": 57, "philemon": 57,
    "來": 58, "希伯來書": 58, "heb": 58, "hebrews": 58,
    "雅": 59, "雅各書": 59, "jas": 59, "james": 59,
    "彼前": 60, "彼得前書": 60, "1 pet": 60, "1 peter": 60,
    "彼後": 61, "彼得後書": 61, "2 pet": 61, "2 peter": 61,
    "約一": 62, "約翰一書": 62, "1 john": 62,
    "約二": 63, "約翰二書": 63, "2 john": 63,
    "約三": 64, "約翰三書": 64, "3 john": 64,
    "猶": 65, "猶大書": 65, "jude": 65,
    "啟": 66, "啟示錄": 66, "rev": 66, "revelation": 66,
}

# Only use full names (>=2 zh chars or >=3 en chars) for unanchored mentions; short aliases need chapter number
_LONG_BOOK_NAMES = sorted(
    [(k, v) for k, v in BOOK_ALIASES.items() if len(k) >= 3 or (len(k) == 2 and ord(k[0]) > 127)],
    key=lambda x: -len(x[0]),
)
_SHORT_BOOK_NAMES = sorted(
    [(k, v) for k, v in BOOK_ALIASES.items() if k not in dict(_LONG_BOOK_NAMES)],
    key=lambda x: -len(x[0]),
)

_TENSION_PATTERNS = [
    r"還是|抑或|定係|抑或是|是否矛盾|是否衝突|衝突|矛盾|對立|不一致|兩者",
    r"一方面.*另一方面|既.*又.*為何|點解.*又|為何.*卻",
    r"\b(contradict|contradiction|conflict|versus|vs\.?|reconcile|abolished or|alone or|both .* and .* responsibility|sovereignty and human)\b",
]
_SITUATIONAL_PATTERNS = [
    r"職場|上司|欺壓|工作壓力|焦慮|失眠|抑鬱|憂鬱|背叛|傷害|原諒|界線|經濟壓力|債務|財務|理財|父母|照顧|年老|婚姻|戀愛|談戀愛|拍拖|通婚|結婚|配偶|伴侶|約會|婚前|離婚|同居|孤獨|倦怠|怎麼辦|怎麼回應|點算|如何面對|可否|可以.*嗎|應否|應該.*嗎|能不能|現代研究|現代經濟|心理學|輔導",
    r"\b(workplace|abusive leadership|anxiety|insomnia|burnout|caregiver|aging parents|betrayal|boundaries|debt|scarcity|modern research|modern economics|depression|mental health|divorce|parenting|dating|interfaith|marry|marriage|spouse|unequally yoked|ethics|how should|can a christian|should a christian|is it okay|how does the bible speak to|how does the bible address)\b",
]
_CONCEPT_PATTERNS = [
    r"什麼是|甚麼是|何謂|的意思|神學意義|所說的.*是什麼|點解叫|定義",
    r"\b(what is|what does .* mean|meaning of|biblical meaning|definition of)\b",
]


def _parse_book_refs(query: str) -> list[dict[str, Any]]:
    """Extract explicit book / chapter / verse references deterministically."""
    refs: list[dict[str, Any]] = []
    seen: set[tuple[int, int | None, int | None]] = set()
    q_low = query.lower()

    # 1. Check long book names with optional chapter/verse
    for name, bno in _LONG_BOOK_NAMES:
        is_en = name.isascii()
        pat = (rf"\b{re.escape(name)}\b" if is_en else re.escape(name)) + r"(?:\s*第?\s*(\d{1,3})\s*(?:章|[:：]\s*(\d{1,3})(?:\s*[-–~]\s*(\d{1,3}))?)?)?"
        for m in re.finditer(pat, q_low if is_en else query):
            ch = int(m.group(1)) if m.group(1) else None
            vs = int(m.group(2)) if m.group(2) else None
            ve = int(m.group(3)) if m.group(3) else None
            key = (bno, ch, vs)
            if key not in seen:
                seen.add(key)
                refs.append({"book_no": bno, "chapter": ch, "v_start": vs, "v_end": ve})

    # 2. Check short book aliases ONLY when followed immediately by chapter number (e.g. 羅8:1, 創15)
    for name, bno in _SHORT_BOOK_NAMES:
        is_en = name.isascii()
        pat = (rf"\b{re.escape(name)}\s+" if is_en else re.escape(name)) + r"(\d{1,3})(?:\s*[:：]\s*(\d{1,3})(?:\s*[-–~]\s*(\d{1,3}))?|\s*章)"
        for m in re.finditer(pat, q_low if is_en else query):
            ch = int(m.group(1))
            vs = int(m.group(2)) if m.group(2) else None
            ve = int(m.group(3)) if m.group(3) else None
            key = (bno, ch, vs)
            if key not in seen:
                seen.add(key)
                refs.append({"book_no": bno, "chapter": ch, "v_start": vs, "v_end": ve})

    return refs


def check_cache(
    con,
    query: str,
    lang: str,
    *,
    semantic_threshold: float = 0.94,
    query_vec: np.ndarray | None = None,
) -> dict[str, Any] | None:
    """Stage 0: Exact normalized cache + optional cosine semantic cache over verified qa_answers."""
    lang = norm_lang(lang)
    norm_q = normalize_query(query)
    with con.cursor() as cur:
        # 1. Exact normalized match
        cur.execute(
            """SELECT q.query_id, q.slug, q.raw_query, q.query_type,
                      a.answer_id, a.dossier_id, a.thesis_summary, a.answer_json,
                      a.answer_markdown, a.guard_report_json, a.critic_score, a.model_used,
                      d.dossier_json, d.coverage_json, d.oia_corpus_count
               FROM qa_queries q
               JOIN qa_answers a ON a.query_id = q.query_id AND a.lang = %s AND a.guard_passed = 1
               JOIN qa_dossiers d ON d.dossier_id = a.dossier_id
               WHERE q.normalized_query = %s AND q.lang = %s
               ORDER BY a.answer_id DESC LIMIT 1""",
            (lang, norm_q, lang),
        )
        row = cur.fetchone()
        if row:
            return _pack_cache_hit(row, hit_kind="exact", similarity=1.0)

        # 2. Semantic cache match if query_vec provided
        if query_vec is not None and query_vec.size > 0:
            cur.execute(
                """SELECT q.query_id, q.slug, q.raw_query, q.query_type,
                          a.answer_id, a.dossier_id, a.thesis_summary, a.answer_json,
                          a.answer_markdown, a.guard_report_json, a.critic_score, a.model_used,
                          d.dossier_json, d.coverage_json, d.oia_corpus_count,
                          q.embedding_json
                   FROM qa_queries q
                   JOIN qa_answers a ON a.query_id = q.query_id AND a.lang = %s AND a.guard_passed = 1
                   JOIN qa_dossiers d ON d.dossier_id = a.dossier_id
                   WHERE q.lang = %s AND q.embedding_json IS NOT NULL
                   ORDER BY a.answer_id DESC LIMIT 300""",
                (lang, lang),
            )
            best_sim = -1.0
            best_row = None
            qn = query_vec / (np.linalg.norm(query_vec) or 1.0)
            for r in cur.fetchall():
                try:
                    ev = np.array(json.loads(r[15]), dtype=np.float32)
                    en = ev / (np.linalg.norm(ev) or 1.0)
                    sim = float(np.dot(qn, en))
                    if sim > best_sim:
                        best_sim = sim
                        best_row = r[:15]
                except Exception:
                    continue
            if best_row is not None and best_sim >= semantic_threshold:
                return _pack_cache_hit(best_row, hit_kind="semantic", similarity=round(best_sim, 4))
    return None


def _pack_cache_hit(row: tuple, *, hit_kind: str, similarity: float) -> dict[str, Any]:
    return {
        "cache_hit": True,
        "cache_kind": hit_kind,
        "cache_similarity": similarity,
        "query_id": row[0],
        "slug": row[1],
        "raw_query": row[2],
        "query_type": row[3],
        "answer_id": row[4],
        "dossier_id": row[5],
        "thesis_summary": row[6],
        "answer": json.loads(row[7]) if row[7] else {},
        "answer_markdown": row[8] or "",
        "guard_report": json.loads(row[9]) if row[9] else {},
        "critic_score": row[10],
        "model_used": row[11],
        "dossier": json.loads(row[12]) if row[12] else {},
        "coverage_disclosure": json.loads(row[13]) if row[13] else {},
        "oia_corpus_count": row[14],
    }


def _validate_ids_in_db(con, plan: dict[str, Any]) -> dict[str, Any]:
    """Hard deterministic DB whitelist check: drop ANY strong/motif/book/hashtag not in MySQL."""
    with con.cursor() as cur:
        # Validate Strong's numbers
        raw_strongs = []
        for s in plan.get("strongs") or []:
            ns = norm_strong(s)
            if ns and ns not in raw_strongs:
                raw_strongs.append(ns)
        valid_strongs: list[str] = []
        if raw_strongs:
            ph = ",".join(["%s"] * len(raw_strongs))
            cur.execute(f"SELECT strong_no FROM lexicon WHERE strong_no IN ({ph})", raw_strongs)
            found = {r[0] for r in cur.fetchall()}
            valid_strongs = [s for s in raw_strongs if s in found]

        # Validate motif_ids
        raw_mids = [int(m) for m in (plan.get("motif_ids") or []) if str(m).isdigit()]
        valid_mids: list[int] = []
        if raw_mids:
            ph = ",".join(["%s"] * len(raw_mids))
            cur.execute(f"SELECT motif_id FROM canonical_motifs WHERE motif_id IN ({ph})", raw_mids)
            found = {int(r[0]) for r in cur.fetchall()}
            valid_mids = [m for m in raw_mids if m in found]

        # Validate hashtags
        raw_tags = [str(t).strip() for t in (plan.get("hashtags") or []) if str(t).strip()]
        valid_tags: list[str] = []
        if raw_tags:
            ph = ",".join(["%s"] * len(raw_tags))
            cur.execute(f"SELECT slug FROM oia_hashtags WHERE slug IN ({ph})", raw_tags)
            found = {r[0] for r in cur.fetchall()}
            valid_tags = [t for t in raw_tags if t in found]

        # Validate book_refs
        valid_refs = []
        for r in plan.get("book_refs") or []:
            bno = int(r.get("book_no") or 0)
            if 1 <= bno <= 66:
                valid_refs.append({
                    "book_no": bno,
                    "chapter": int(r["chapter"]) if r.get("chapter") else None,
                    "v_start": int(r["v_start"]) if r.get("v_start") else None,
                    "v_end": int(r["v_end"]) if r.get("v_end") else None,
                })

    plan["strongs"] = valid_strongs
    plan["motif_ids"] = valid_mids
    plan["hashtags"] = valid_tags
    plan["book_refs"] = valid_refs
    return plan


def _infer_strongs_via_prf(con, query: str, *, top_passages: int = 15, max_strongs: int = 8) -> list[str]:
    """Move 1 (0% GPU, 0 LLM): Pseudo-Relevance Feedback over ALL 5,883 Bible passages -> TF-IDF Strong's extraction."""
    import math
    from .semantic_retriever import semantic_search_passages

    sem = semantic_search_passages(query, con=con, top_oia=0, top_all_passages=top_passages)
    pids = [h["passage_id"] for h in (sem.get("passage_hits") or []) if h.get("passage_id")]
    if not pids:
        return []

    with con.cursor() as cur:
        ph = ",".join(["%s"] * len(pids))
        cur.execute(
            f"""SELECT w.strong_no, COUNT(*) AS tf, COUNT(DISTINCT p.passage_id) AS p_hits
                FROM passages p
                JOIN words w
                  ON w.book_no=p.book_no AND w.chapter=p.chapter AND w.verse BETWEEN p.v_start AND p.v_end
                WHERE p.passage_id IN ({ph}) AND w.strong_no IS NOT NULL AND w.strong_no != ''
                GROUP BY w.strong_no
                HAVING p_hits >= 2 OR tf >= 3
                ORDER BY tf DESC
                LIMIT 120""",
            pids,
        )
        rows = [(r[0], int(r[1]), int(r[2])) for r in cur.fetchall()]
        if not rows:
            return []
        cph = ",".join(["%s"] * len(rows))
        cur.execute(
            f"""SELECT strong_no, df FROM strong_word_families
                WHERE is_stopword=0 AND df >= 2 AND df <= 450 AND strong_no IN ({cph})""",
            [r[0] for r in rows],
        )
        df_map = {r[0]: int(r[1]) for r in cur.fetchall()}

    scored = []
    for sno, tf, phits in rows:
        if sno not in df_map:
            continue
        idf = math.log(31102.0 / (5.0 + df_map[sno]))
        scored.append((sno, (1.0 + math.log2(tf)) * (1.0 + 0.6 * phits) * idf))
    scored.sort(key=lambda x: -x[1])
    return [s for s, _ in scored[:max_strongs]]


def classify_and_plan(
    con,
    query: str,
    lang: str = "zh-HK",
    *,
    allow_llm: bool = False,
) -> dict[str, Any]:
    """Stage 1: 4-Type Query Classification + PRF (0 LLM) + Optional Grok QueryPlanner (MySQL-whitelisted)."""
    lang = norm_lang(lang)
    q = str(query or "").strip()
    q_low = q.lower()

    # 1. Extract explicit book/chapter/verse references & explicit Strong's codes
    book_refs = _parse_book_refs(q)
    explicit_strongs: list[str] = []
    for m in re.finditer(r"\b([HG])0*(\d{1,5})\b", q, re.I):
        ns = f"{m.group(1).upper()}{int(m.group(2))}"
        if ns not in explicit_strongs:
            explicit_strongs.append(ns)

    # 2. Match curated concept Strong's lexicon (only unambiguous >=2-char keys)
    matched_strongs: list[str] = list(explicit_strongs)
    matched_concepts: list[str] = []
    for entry in CONCEPT_SEEDS:
        for kw in entry["keys"]:
            if (kw.isascii() and re.search(rf"\b{re.escape(kw.lower())}\b", q_low)) or (not kw.isascii() and kw in q):
                matched_concepts.append(entry["label_en"])
                for s in entry["strongs"]:
                    if s not in matched_strongs:
                        matched_strongs.append(s)
                break

    # 3. Classify query_type deterministically
    is_tension = any(re.search(p, q_low if p.isascii() else q) for p in _TENSION_PATTERNS)
    is_situational = any(re.search(p, q_low if p.isascii() else q) for p in _SITUATIONAL_PATTERNS)
    is_concept = any(re.search(p, q_low if p.isascii() else q) for p in _CONCEPT_PATTERNS)

    if book_refs and not is_tension:
        query_type = "passage_history"
    elif is_situational:
        query_type = "situational"
    elif is_tension:
        query_type = "tension"
    elif is_concept or matched_strongs:
        query_type = "concept"
    else:
        query_type = "concept"

    # 4. Extract keywords & DB hashtags
    motif_ids: list[int] = []
    hashtags: list[str] = []
    keywords_en: list[str] = []
    keywords_zh: list[str] = []
    search_phrases: list[str] = []

    for tok in re.findall(r"[A-Za-z]{3,}", q_low):
        if tok not in {"what", "does", "the", "bible", "say", "about", "how", "why", "and", "for", "with", "from", "that", "this", "are", "is", "was", "were", "into", "their", "they", "according", "scripture"}:
            if tok not in keywords_en:
                keywords_en.append(tok)
    for tok in re.findall(r"[\u4e00-\u9fff]{2,4}", q):
        if tok not in {"什麼是", "甚麼是", "什麼", "甚麼", "聖經", "如何", "怎麼", "面對", "是否", "可以", "可否", "矛盾", "衝突", "背景", "意義", "核心", "問題", "我們", "基督徒", "現代", "研究", "對話", "以及", "還是", "或者"}:
            if tok not in keywords_zh:
                keywords_zh.append(tok)

    used_llm_router = False
    used_prf = False

    # 5. Move 2: Stage 1 Grok QueryPlanner for natural-language questions (when allow_llm=True & no explicit Strong's/book_refs)
    # Translates ANY modern/situational/ethical/topical question into precise Strong's + biblical search phrases,
    # then hard-validates EVERY ID against live MySQL (0% fabricated IDs)!
    if allow_llm and not explicit_strongs and (not book_refs or is_situational or is_tension):
        try:
            prompt = (
                "You are a precision biblical philology & retrieval query planner (Stage 1 ONLY — do NOT answer the question).\n"
                "Translate the user's natural-language question into exact biblical search seeds.\n"
                f"User Question: {q}\n\n"
                "Rules:\n"
                "1. Focus strictly on the TRUE substantive topic (do NOT get fooled by surface substring puns like '行為' in '性行為').\n"
                "2. Provide 4 to 8 most specific Hebrew (H####) and Greek (G####) Strong's numbers directly about this exact topic (prefer high-specificity biblical roots over generic words).\n"
                "3. Provide 2-3 concise Traditional Chinese biblical search phrases (using CUV Bible vocabulary, e.g. '遠避淫行 婚姻人人都當尊重 不可姦淫') AND 2-3 concise English biblical/academic phrases.\n"
                "4. Leave `book_refs` empty unless the user explicitly asked about a specific book or chapter.\n\n"
                "Return ONLY valid JSON:\n"
                "{\n"
                '  "query_type": "concept" | "tension" | "situational" | "passage_history",\n'
                '  "strongs": ["G4202", "H2181"],\n'
                '  "search_phrases_zh": ["..."],\n'
                '  "search_phrases_en": ["..."]\n'
                "}"
            )
            raw = call_grok(prompt, timeout=45, reasoning_effort="low")
            llm_plan = extract_json_object(raw)
            llm_strongs = []
            for s in llm_plan.get("strongs") or []:
                ns = norm_strong(s)
                if ns and ns not in llm_strongs:
                    llm_strongs.append(ns)
            # When Grok QueryPlanner returns clean specific Strong's on situational/open questions,
            # prioritize Grok's semantic seeds over broad heuristic concept seeds!
            if llm_strongs:
                if query_type == "situational" or not matched_strongs:
                    matched_strongs = llm_strongs + [s for s in matched_strongs if s not in llm_strongs][:3]
                else:
                    for s in llm_strongs:
                        if s not in matched_strongs:
                            matched_strongs.insert(0, s)
            for p in (llm_plan.get("search_phrases_zh") or []) + (llm_plan.get("search_phrases_en") or []):
                ps = str(p).strip()
                if ps and ps not in search_phrases:
                    search_phrases.append(ps)
            for p in llm_plan.get("search_phrases_en") or []:
                for w in re.findall(r"[A-Za-z]{4,}", str(p).lower()):
                    if w not in keywords_en:
                        keywords_en.append(w)
            if llm_plan.get("query_type") in ("concept", "tension", "situational", "passage_history") and not book_refs and not is_tension and not is_situational:
                query_type = llm_plan["query_type"]
            used_llm_router = True
        except Exception:
            pass

    # 6. Move 1: Pure-code 0-LLM Pseudo-Relevance Feedback over ALL 5,883 Bible passages when seeds are sparse!
    if len(matched_strongs) < 2 and not book_refs:
        prf_strongs = _infer_strongs_via_prf(con, q, top_passages=15, max_strongs=8)
        if prf_strongs:
            for s in prf_strongs:
                if s not in matched_strongs:
                    matched_strongs.append(s)
            used_prf = True

    with con.cursor() as cur:
        # Match motifs via validated strongs
        if matched_strongs:
            ph = ",".join(["%s"] * len(matched_strongs))
            cur.execute(
                f"""SELECT mwb.motif_id, COUNT(*) AS hits
                    FROM motif_word_bridges mwb
                    JOIN canonical_motifs cm ON cm.motif_id = mwb.motif_id AND cm.status='verified'
                    WHERE mwb.strong_no IN ({ph})
                    GROUP BY mwb.motif_id
                    ORDER BY hits DESC, cm.strength DESC
                    LIMIT 8""",
                matched_strongs,
            )
            motif_ids = [int(r[0]) for r in cur.fetchall()]

        # Match hashtags directly via slug, aliases, or zh-HK/en labels
        cur.execute(
            """SELECT h.slug, h.aliases_json, GROUP_CONCAT(l.label SEPARATOR '|')
               FROM oia_hashtags h
               LEFT JOIN oia_hashtag_labels l ON l.slug = h.slug
               WHERE h.is_canonical = 1
               GROUP BY h.slug, h.aliases_json"""
        )
        for slug, al_json, labels_str in cur.fetchall():
            slug_words = slug.replace("_", " ").replace("-", " ")
            matched = slug_words in q_low
            if not matched and labels_str:
                for lbl in str(labels_str).split("|"):
                    lb = lbl.strip()
                    if len(lb) >= 2 and (lb.lower() in q_low or lb in q):
                        matched = True
                        break
            if not matched and al_json:
                try:
                    als = json.loads(al_json)
                    for a in als:
                        a_s = str(a).strip()
                        if len(a_s) >= 2 and (a_s.lower() in q_low or a_s in q):
                            matched = True
                            break
                except Exception:
                    pass
            if matched and slug not in hashtags:
                hashtags.append(slug)

    plan = {
        "raw_query": q,
        "normalized_query": normalize_query(q),
        "lang": lang,
        "query_type": query_type,
        "has_tension_signal": bool(is_tension),
        "has_situational_signal": bool(is_situational),
        "matched_concepts": matched_concepts[:5],
        "strongs": matched_strongs[:10],
        "book_refs": book_refs[:6],
        "motif_ids": motif_ids[:8],
        "hashtags": hashtags[:8],
        "keywords_en": keywords_en[:12],
        "keywords_zh": keywords_zh[:10],
        "search_phrases": search_phrases[:6],
        "used_llm_router": used_llm_router,
        "used_prf": used_prf,
    }
    return _validate_ids_in_db(con, plan)
