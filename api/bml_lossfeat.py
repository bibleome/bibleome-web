#!/usr/bin/env python3
"""BML-14 #3：損耗特徵偵測（零 LLM）。

系統⑥損耗溫度計而家只答到「呢節差幾遠」（一個 cos 數字）。
BibleML 可以答埋**「差喺邊個特徵」**——因為 feat 層知道原文有咩區分，
而邊啲區分目標語表達唔到係已知嘅。

只做三個**本 pilot 實證過**嘅特徵（唔係憑空列一堆）：

 ① verbless clause（零系詞）
    羅 8:1／6／10 全部係。雙盲渲染者原話：「v1、v6、v10 完全冇動詞…
    邊個係主語邊個係謂語，檔案冇 encode；我靠冠詞有無去判斷」。
    中英文都**必須補返個動詞**（是／就是／is），即係一定加咗詮釋。

 ② 第二人稱單複數
    BibleML 招牌。中文保得住（你／你哋）、**英文冚晒**（you）。
    呢個係少數「中文贏英文」嘅位，值得顯示。

 ③ 體貌（aspect）
    中文靠「咗／緊／持續」近似，英文靠時態，兩邊都係部分保留。

點解唔列多啲：冇實測支持嘅特徵列出嚟就係噪音——同全域譯本方差廢案
同一個教訓（睇 ambflag.py）。
"""
import sys, os, json, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# feature → (中文保唔保得住, 英文保唔保得住, 說明)
#   keep / partial / lost
FEATURES = {
    "verbless-clause": ("lost", "lost",
                        "原文冇系詞（「肉體的思念＝死」），中英文都要補返「是／is」——補嘅一刻已經加咗詮釋"),
    "person-number-2": ("keep", "lost",
                        "第二人稱單複數：中文分到「你／你哋」，英文 you 冚晒"),
    "aspect": ("partial", "partial",
               "體貌：中文靠「咗／緊」近似、英文靠時態，兩邊都唔完整"),
}
LABEL_ZH = {"keep": "保得住", "partial": "部分保留", "lost": "表達唔到"}
LABEL_EN = {"keep": "preserved", "partial": "partial", "lost": "not expressible"}

FINITE_MOODS = {"indicative", "subjunctive", "optative", "imperative",
                "jussive", "cohortative"}


def _segs(feat):
    """希臘文 feat 係單一 dict，希伯來文係 {segments:[...]}。統一做 list。"""
    if isinstance(feat, dict) and "segments" in feat:
        return feat["segments"]
    return [feat] if isinstance(feat, dict) else []


def detect_verse(vs):
    """一節 Level 1 → 損耗特徵 list。"""
    has_finite = False
    has_2p = False
    aspects = set()
    for w in vs.get("words", []):
        for f in _segs(w.get("feat")):
            if f.get("pos") == "verb" and f.get("mood") in FINITE_MOODS:
                has_finite = True
            if f.get("person") == 2 and f.get("num"):
                has_2p = True
            if f.get("aspect"):
                aspects.add(f["aspect"])
    out = []
    if not has_finite and vs.get("words"):
        out.append({"feature": "verbless-clause"})
    if has_2p:
        out.append({"feature": "person-number-2"})
    if aspects:
        out.append({"feature": "aspect", "values": sorted(aspects)})
    return out


def explain(features, lang="zh"):
    """畀損耗面板用嘅人話清單。"""
    zh = lang.startswith("zh")
    out = []
    for f in features:
        k = f["feature"] if isinstance(f, dict) else f
        if k not in FEATURES:
            continue
        zh_st, en_st, why = FEATURES[k]
        st = zh_st if zh else en_st
        out.append({
            "feature": k, "status": st,
            "icon": {"keep": "✅", "partial": "◐", "lost": "❌"}[st],
            "label": (f"{why}" if zh else why),
            "verdict": (LABEL_ZH if zh else LABEL_EN)[st],
        })
    return out


def rows_from_doc(d):
    """入庫用：同 ingest_signals 一致嘅 row 格式。"""
    b, c = d["ref"]["book_no"], d["ref"]["chapter"]
    ver = d.get("bl_version")
    out = []
    for vs in d.get("verses", []):
        for f in detect_verse(vs):
            k = f["feature"]
            zh_st, en_st, _ = FEATURES[k]
            payload = {"lost_zh": zh_st, "lost_en": en_st}
            if "values" in f:
                payload["values"] = f["values"]
            out.append((b, c, vs["v"], "loss-feature", k, "confirmed", None, None,
                        json.dumps(payload, ensure_ascii=False), ver))
    return out


if __name__ == "__main__":
    import collections
    d = json.load(open(sys.argv[1] if len(sys.argv) > 1
                       else "./bibleome/bl_pilot/L1_samples/rom8.json",
                       encoding="utf-8"))
    print(f"=== {d['ref']['book_no']}:{d['ref']['chapter']} 損耗特徵 ===")
    for vs in d["verses"]:
        fs = detect_verse(vs)
        if not fs:
            continue
        print(f"  v{vs['v']:>2}: " + "、".join(
            f"{x['icon']}{x['feature']}" for x in explain(fs)))
    cnt = collections.Counter(f["feature"] for vs in d["verses"] for f in detect_verse(vs))
    print("\n統計:", dict(cnt))
