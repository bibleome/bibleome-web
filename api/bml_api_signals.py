import os
#!/usr/bin/env python3
"""BML-14 #2 ／ BML-15：BibleML 信號查詢層。

點解獨立一個模組而唔係直接寫入 api/app.py：
  ① app.py 係 production，deploy 只 copy 一個檔——加咗未驗嘅 code 落去，
     一有事就係成個站。呢度先寫好、先驗，最後先接一個 import。
  ② 呢層純 SQL 唔 import tools/（同 XT_UI 登記冊同一理由：
     production 唔應該依賴 UAT 目錄結構）。

兩個層次：
  passage_signals()  → roll-up 做訊號燈（同 signals_of() 同一格式：k/level/icon/label/n）
  verse_signals()    → 逐節細節，畀面板 drill-down 同 API ?view=signals
"""
import json
import pymysql

DB = dict(host=os.environ.get("BIBLEOME_DB_HOST", "127.0.0.1"), user=os.environ.get("BIBLEOME_DB_USER", "bibleome"), password=os.environ.get("BIBLEOME_DB_PASS", ""),
          database="bibleome", charset="utf8mb4")

# status → 訊號燈 level（沿用實色／空心）
LEVEL = {"confirmed": "confirmed", "hollow": "candidate", "hollow-weak": "candidate"}

# 歧義細分嘅人話標籤（顯示用；t/sub 原值唔郁——前端有 code 靠佢判斷）
SUB_ZH = {
    "genitive-chain": "屬格鏈掛靠",
    "subjective-objective-genitive": "主觀／客觀屬格",
    "disputed-particle": "爭議虛詞",
    "case-sensitive-referent": "大小寫指涉（聖靈／靈）",
    "anarthrous-referent": "無冠詞指涉",
    "construct-chain": "希伯來構造鏈掛靠",
    "vav-ambiguity": "vav 連續完成式（weqatal）",
    "preposition-with-article": "介詞縮合定冠詞指涉",
}
SUB_EN = {
    "genitive-chain": "genitive chain attachment",
    "subjective-objective-genitive": "subjective/objective genitive",
    "disputed-particle": "disputed particle",
    "case-sensitive-referent": "case-sensitive referent",
    "anarthrous-referent": "anarthrous referent",
    "construct-chain": "Hebrew construct chain attachment",
    "vav-ambiguity": "weqatal (vav-sequential perfect)",
    "preposition-with-article": "preposition with definite article",
}


def _conn():
    return pymysql.connect(**DB, cursorclass=pymysql.cursors.DictCursor)


def verse_signals(book, chapter, v1=1, v2=999, kinds=None, conn=None):
    """逐節信號。kinds 可以 filter（例 ('person-shift',)）。"""
    own = conn is None
    conn = conn or _conn()
    try:
        cur = conn.cursor()
        sql = ("SELECT verse, kind, sub, status, pos_start, pos_end, payload "
               "FROM bibleml_signals WHERE book_no=%s AND chapter=%s "
               "AND verse BETWEEN %s AND %s")
        args = [book, chapter, v1, v2]
        if kinds:
            sql += " AND kind IN (" + ",".join(["%s"] * len(kinds)) + ")"
            args += list(kinds)
        sql += " ORDER BY verse, pos_start"
        cur.execute(sql, args)
        out = {}
        for r in cur.fetchall():
            if isinstance(r.get("payload"), str):
                try:
                    r["payload"] = json.loads(r["payload"])
                except ValueError:
                    pass
            out.setdefault(r["verse"], []).append(r)
        return out
    finally:
        if own:
            conn.close()


def passage_signals(book, chapter, v1, v2, lang="zh", conn=None):
    """Roll-up 做訊號燈格式（同 app.py 嘅 signals_of() 一致：k/level/icon/label/n）。

    ⚠️ 只出**有嘢講**嘅燈——冇信號就唔好出一粒「0 個」嘅燈佔位。
    """
    own = conn is None
    conn = conn or _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT kind, status, COUNT(*) n FROM bibleml_signals "
            "WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s "
            "GROUP BY kind, status", (book, chapter, v1, v2))
        agg = {(r["kind"], r["status"]): r["n"] for r in cur.fetchall()}
    finally:
        if own:
            conn.close()

    zh = lang.startswith("zh")
    out = []

    n = agg.get(("person-shift", "confirmed"), 0)
    if n:
        out.append({"k": "person", "level": "confirmed", "icon": "👥", "n": n,
                    "label": (f"{n} 處人稱／單複數轉換" if zh
                              else f"{n} person/number shift(s)")})

    n = agg.get(("ambiguity", "confirmed"), 0)
    if n:
        out.append({"k": "bmlamb", "level": "confirmed", "icon": "⚖️", "n": n,
                    "label": (f"{n} 個歧義（譯者分歧為證）" if zh
                              else f"{n} ambiguity(ies) with translator divergence")})

    n = (agg.get(("ambiguity", "hollow"), 0) + agg.get(("ambiguity", "hollow-weak"), 0))
    if n:
        out.append({"k": "bmlamb", "level": "candidate", "icon": "⚖️", "n": n,
                    "label": (f"{n} 個歧義候選（純演算法）" if zh
                              else f"{n} ambiguity candidate(s) (algorithmic)")})

    n = agg.get(("variant", "hollow"), 0)
    if n:
        out.append({"k": "bmlvar", "level": "candidate", "icon": "📜", "n": n,
                    "label": (f"{n} 處抄本傳統分歧" if zh
                              else f"{n} textual-tradition divergence(s)")})
    return out


def loss_features(book, chapter, v1=1, v2=999, lang="zh", conn=None):
    """BML-14 #3：損耗面板由「差幾遠」升級「差喺邊個特徵」。
    返回 {verse: [{feature, status, icon, verdict, label}]}。"""
    import bml_lossfeat as lossfeat
    zh = lang.startswith("zh")
    out = {}
    for v, rows in verse_signals(book, chapter, v1, v2, ("loss-feature",), conn).items():
        feats = []
        for r in rows:
            k = r["sub"]
            if k not in lossfeat.FEATURES:
                continue
            st = (r["payload"] or {}).get("lost_zh" if zh else "lost_en") \
                 or lossfeat.FEATURES[k][0 if zh else 1]
            feats.append({
                "feature": k, "status": st,
                "icon": {"keep": "✅", "partial": "◐", "lost": "❌"}[st],
                "verdict": (lossfeat.LABEL_ZH if zh else lossfeat.LABEL_EN)[st],
                "label": lossfeat.FEATURES[k][2],
                "values": (r["payload"] or {}).get("values"),
            })
        if feats:
            out[v] = feats
    return out


def person_shift_notes(book, chapter, v1=1, v2=999, lang="zh", conn=None):
    """人稱轉變逐條人話——就係 YouTube 片講嘅「原文轉咗做複數你哋」，而家自動出。"""
    zh = lang.startswith("zh")
    P = {(1, "sg"): ("我", "I"), (1, "pl"): ("我哋", "we"),
         (2, "sg"): ("你", "you (sg)"), (2, "pl"): ("你哋", "you (pl)")}
    out = []
    for v, rows in verse_signals(book, chapter, v1, v2, ("person-shift",), conn).items():
        for r in rows:
            p = r["payload"] or {}
            f, t = p.get("from", {}), p.get("to", {})
            fk = P.get((f.get("person"), f.get("num")))
            tk = P.get((t.get("person"), t.get("num")))
            if not fk or not tk:
                continue
            same = f.get("v") == v          # 同一節內轉換——約 3:7 就係經典例
            out.append({
                "v": v, "pos": r["pos_start"], "same_verse": same,
                "text": (
                    (f"同一節之內由「{fk[0]}」轉做「{tk[0]}」" if same else
                     f"第 {f.get('v')} 節係「{fk[0]}」，到第 {v} 節轉做「{tk[0]}」")
                    if zh else
                    (f"shifts from “{fk[1]}” to “{tk[1]}” within this verse" if same else
                     f"v{f.get('v')} uses “{fk[1]}”, v{v} shifts to “{tk[1]}”")),
            })
    return sorted(out, key=lambda x: (x["v"], x["pos"] or 0))


if __name__ == "__main__":
    import sys
    b, c = int(sys.argv[1]), int(sys.argv[2])
    v1, v2 = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (1, 999)
    print(f"=== passage 訊號燈 {b}:{c}:{v1}-{v2} ===")
    for s in passage_signals(b, c, v1, v2):
        print(f"  {s['icon']} [{s['level']:9}] {s['label']}")
    print("\n=== 人稱轉變逐條 ===")
    for x in person_shift_notes(b, c, v1, v2):
        print(f"  v{x['v']}: {x['text']}")
