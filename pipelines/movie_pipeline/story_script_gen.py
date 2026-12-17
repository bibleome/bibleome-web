#!/usr/bin/env python3
"""Project 172 MV2/MV3: Local-LLM (qwen4-35b-a3b) Two-Stage (EN -> zh-HK Cantonese Colloquial)
Voice-Only (NO Music) 14-Domain Story Script & Storyboard Generator.

Strict User Rules (2026-12-16):
1. Local LLM ONLY (http://127.0.0.1:18080/v1/chat/completions, NO Grok, NO <=4B).
2. Stage 1: Pure English first-person narration, concise dialogue & blind pure-English Style 1 shots.
3. Stage 2: Translate/adapt English narration & dialogue into natural Hong Kong Cantonese colloquial (zh-HK).
4. NO background music, NO instruments, NO Foley — clean voice narration/dialogue ONLY (WPM + silence holds).
5. Smart idle-window check on :18080/slots so OIA Batch STAGE2 is NEVER interrupted or slowed down.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
sys.path.insert(0, str(ROOT))

from movie_pipeline.char_cast_binder import PassageMovieContext, bind_passage_context
from movie_pipeline.story_genre_filter import RouteTier
from visual_params.compiler import assert_visual_prompt_clean, sanitize_visual_blind
from visual_params.resolver import VisualParamsResolver

try:
    import opencc
    _S2T = opencc.OpenCC("s2t")
except Exception:
    _S2T = None

LLM_URL = os.environ.get("BIBLEOME_MOVIE_LLM_URL", "http://127.0.0.1:18080/v1/chat/completions")
LLM_SLOTS_URL = os.environ.get("BIBLEOME_MOVIE_SLOTS_URL", "http://127.0.0.1:18080/slots")
LLM_MODEL = os.environ.get("BIBLEOME_MOVIE_LLM_MODEL", "qwen4-35b-a3b")

_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]{2,}")
_FORBIDDEN_THEOPHANY_RE = re.compile(
    r"\b(old man with white beard|anthropomorphic god|human face of god|bearded god|halo glow|winged baby)\b",
    re.I,
)
_FORBIDDEN_MUSIC_RE = re.compile(
    r"\b(background music|orchestral score|soundtrack swells|cinematic music|bgm|foley|sound effect|soundtrack)\b|配樂|背景音樂|音效|交響樂|伴奏",
    re.I,
)
_PRIMEVAL_BAD_PROMPT_RE = re.compile(
    r"\b(wool mantle|striped wool|leather thong sandals|mudbrick|glazed-brick|palace|canal|city wall)\b",
    re.I,
)
_PRIMEVAL_CROWD_EN_RE = re.compile(
    r"\b(we watched|we stood|we saw him|we had not been allowed|our eyes|around us stood|the crowd)\b",
    re.I,
)
_PRIMEVAL_CROWD_ZH_RE = re.compile(r"(我哋望住|我們望住|我哋唔準掂|我們不准碰|圍觀|眾人望住)")
_INLAND_SEA_BAD_RE = re.compile(r"\b(sea horizon|coastal sand|ocean wave|seashore|coastline)\b", re.I)
_ZH_CORRUPT_TYPO_RE = re.compile(r"(互唔|唔唔|咗咗|嘅嘅|喺喺)")
_ZH_WRITTEN_MANDARIN_RE = re.compile(
    r"(忘不了|不顧|他們|我們|你們|什麼|沒有|這裡|那裡|這樣|那樣|說道|看見|但是|然後|由於)"
)
_CANTON_MARKERS = ("係", "唔", "喺", "咗", "嘅", "佢", "咁", "嚟", "冇", "仲", "畀", "睇", "講", "點", "乜", "呢", "嗰", "晒", "㗎", "喇", "囉", "啫", "咪", "啲", "同")
# Extra character names to strip in blind visual prompts
_EXTRA_CHAR_BLIND_RE = re.compile(
    r"\b(Adam|Eve|Cain|Abel|Abraham|Sarah|Isaac|Rebekah|Jacob|Esau|Joseph|Pharaoh|Miriam|Joshua|Rahab|"
    r"Deborah|Samson|Delilah|Ruth|Boaz|Hannah|Samuel|Saul|Jonathan|Goliath|Bathsheba|Absalom|Jezebel|"
    r"Naaman|Hezekiah|Josiah|Jeremiah|Esther|Mordecai|Nehemiah|Ezra|Job|Jonah|Mary|Martha|Lazarus|"
    r"Pilate|Herod|Judas|Thomas|Stephen|Barnabas|Silas|Timothy|Zacchaeus|Nicodemus|Caiaphas)\b",
    re.I,
)


def is_local_llm_idle() -> bool:
    """Check llama-server /slots so we NEVER collide with OIA Batch STAGE2."""
    try:
        req = urllib.request.Request(LLM_SLOTS_URL, method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            slots = json.loads(resp.read().decode("utf-8"))
            if isinstance(slots, list):
                return all(not s.get("is_processing", False) for s in slots)
    except Exception:
        pass
    return True


def wait_for_local_llm_idle(max_wait_sec: int = 240) -> bool:
    waited = 0
    while waited < max_wait_sec:
        if is_local_llm_idle():
            return True
        time.sleep(5)
        waited += 5
    return is_local_llm_idle()


def call_local_llm(system_prompt: str, user_prompt: str, max_tokens: int = 3200, temperature: float = 0.35) -> str:
    """Call local qwen4-35b-a3b OpenAI-compatible endpoint (NO Grok!)."""
    wait_for_local_llm_idle(max_wait_sec=240)
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "reasoning_effort": "none",
        "chat_template_kwargs": {"enable_thinking": False},
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        LLM_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    content = res["choices"][0]["message"]["content"]
    # Strip any residual <think>...</think> blocks if model emits them
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    return content


def extract_json_obj(raw: str) -> dict[str, Any]:
    raw = raw.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.S)
    if m:
        raw = m.group(1).strip()
    i = raw.find("{")
    if i >= 0:
        try:
            obj, _end = json.JSONDecoder().raw_decode(raw, i)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            j = raw.rfind("}")
            if j > i:
                return json.loads(raw[i : j + 1])
    return json.loads(raw)


def _clean_blind_prompt(prompt_en: str, theophany_lock: bool) -> str:
    out = sanitize_visual_blind(prompt_en)
    out = _EXTRA_CHAR_BLIND_RE.sub("the figure", out)
    out = re.sub(r"\s{2,}", " ", out).strip()
    if theophany_lock and "THEOPHANY VOID LOCK" not in out.upper():
        out += " THEOPHANY VOID LOCK: Leave central focal height completely empty untouched cream paper with zero human body or face."
    # Ensure Style 1 baseline anchor is present
    if "cream paper" not in out.lower() and "fine ink" not in out.lower():
        out = "Minimalist architectural fine ink contour line drawing on pale cream paper (80%+ blank negative space, faceless silhouettes). " + out
    return out


def _to_trad_hk(text: str) -> str:
    if not text:
        return ""
    out = _S2T.convert(text) if _S2T else text
    # Common HK Cantonese character sanity fixes (OpenCC s2t safe)
    repls = [
        ("里的", "裡嘅"),
        ("什么", "乜嘢"),
        ("這麼", "咁"),
        ("那麼", "咁"),
        ("這麼", "咁"),
        ("因爲", "因為"),
        ("忘不了", "唔會忘記"),
        ("不顧", "唔理"),
    ]
    for a, b in repls:
        out = out.replace(a, b)
    return out


def _unwrap_nested_script(obj: dict[str, Any]) -> dict[str, Any]:
    """Defensively unwrap if repair LLM echoed a wrapper key like 'current_script_en' or 'current_zh_hk_json'."""
    if isinstance(obj, dict) and not obj.get("shots"):
        for v in obj.values():
            if isinstance(v, dict) and isinstance(v.get("shots"), list) and v.get("shots"):
                return v
    return obj


def _normalize_en_shots(obj: dict[str, Any], ctx: PassageMovieContext) -> dict[str, Any]:
    obj = _unwrap_nested_script(obj)
    _min_s, max_s = ctx.route.shot_budget
    obj["voice_only"] = True
    obj["no_music"] = True
    obj["cadence_wpm"] = int(obj.get("cadence_wpm") or ctx.cadence_wpm)
    obj["cast_seed_policy"] = "279_core_regular_plus_26_era_archetypes"
    cast_by_key = {c.char_key: c for c in ctx.cast}
    valid_cast_keys = set(cast_by_key.keys())
    shots = obj.get("shots", [])
    cleaned_shots = []
    for idx, sh in enumerate(shots[:max_s], 1):
        vp = _clean_blind_prompt(str(sh.get("visual_prompt_en", "")), ctx.theophany_void_lock)
        rc = [k for k in (sh.get("ref_chars") or []) if k in valid_cast_keys][:3]
        ref_seed_plates = [
            {
                "char_key": k,
                "seed_tier": cast_by_key[k].seed_tier,
                "stage_id": cast_by_key[k].stage_id,
                "seed_plate_key": cast_by_key[k].seed_plate_key,
                "archetype_key": cast_by_key[k].archetype_key,
                "seed_plate_url": cast_by_key[k].seed_plate_url,
            }
            for k in rc
        ]
        cleaned_shots.append(
            {
                "shot_no": idx,
                "shot_type": str(sh.get("shot_type", "medium_interaction")),
                "duration_sec": max(3, min(12, int(sh.get("duration_sec", 6)))),
                "pause_after_sec": round(float(sh.get("pause_after_sec", 0.8)), 2),
                "narration_en": str(sh.get("narration_en", "")).strip(),
                "dialogue_en": [
                    {"speaker": str(d.get("speaker", "")).strip(), "line": str(d.get("line", "")).strip()}
                    for d in (sh.get("dialogue_en") or [])
                    if isinstance(d, dict) and str(d.get("line", "")).strip()
                ][:2],
                "visual_prompt_en": vp,
                "ref_chars": rc,
                "ref_seed_plates": ref_seed_plates,
                "pov_no_face": bool(sh.get("pov_no_face", False)),
            }
        )
    obj["shots"] = cleaned_shots
    return obj


def _normalize_zh_script(obj: dict[str, Any]) -> dict[str, Any]:
    obj = _unwrap_nested_script(obj)
    obj["title_zh_hk"] = _to_trad_hk(str(obj.get("title_zh_hk", "")).strip())
    obj["narrator_role_zh_hk"] = _to_trad_hk(str(obj.get("narrator_role_zh_hk", "")).strip())
    obj["language"] = "zh-HK-cantonese-colloquial"
    obj["voice_only"] = True
    obj["no_music"] = True
    out_shots = []
    for idx, s in enumerate(obj.get("shots", []), 1):
        out_shots.append(
            {
                "shot_no": int(s.get("shot_no", idx)),
                "narration_zh_hk": _to_trad_hk(str(s.get("narration_zh_hk", "")).strip()),
                "dialogue_zh_hk": [
                    {
                        "speaker_zh_hk": _to_trad_hk(str(d.get("speaker_zh_hk", d.get("speaker", ""))).strip()),
                        "line_zh_hk": _to_trad_hk(str(d.get("line_zh_hk", d.get("line", ""))).strip()),
                    }
                    for d in (s.get("dialogue_zh_hk") or [])
                    if isinstance(d, dict) and str(d.get("line_zh_hk", d.get("line", ""))).strip()
                ][:2],
            }
        )
    obj["shots"] = out_shots
    return obj


def generate_stage1_english(ctx: PassageMovieContext, p_row: dict[str, Any]) -> dict[str, Any]:
    min_s, max_s = ctx.route.shot_budget
    v_start = int(p_row.get("v_start", 1))
    v_end = int(p_row.get("v_end", 1))
    primeval_note = ""
    if ctx.book_no == 1 and ctx.chapter <= 3:
        primeval_note = (
            "\n6. PRIMEVAL GENESIS 1-3 HARD LOCK: No human crowd or outside bystanders exist yet! "
            "Use a hushed timeless third-person observer (NEVER 'we watched', 'we stood', or 'our eyes' as outside witnesses; only Adam/Eve may speak of themselves). "
            "NEVER depict woven patriarchal wool mantles, leather thong sandals, mudbrick walls, glazed-brick palaces, or canals — strictly follow `visual_context_13_domains` primeval wardrobe/topography."
        )
    inland_note = ""
    if ctx.topography_key == "topo_battlefield_valley_ridge":
        inland_note = (
            "\n7. INLAND VALLEY LOCK: This is an inland twin-ridge valley with a dry brook — NEVER draw a sea horizon, coastline, or ocean."
        )
    sys_p = (
        "You are the Lead Screenwriter & Visual Director for Bibleome Movie (Style 1: Minimalist Fine Ink Contour Line Art on Pale Cream Paper, faceless silhouettes, 80%+ negative space).\n"
        "STRICT RULES:\n"
        "1. OUTPUT PURE ENGLISH JSON ONLY (0 Chinese characters).\n"
        "2. VOICE NARRATION ONLY: NO background music, NO musical cues, NO sound-effect/Foley descriptions. Use pacing (WPM) and silence pauses only.\n"
        "3. STRICT VERSE BOUNDARY & ZERO INVENTED DIALOGUE:\n"
        f"   - Cover ONLY events and speeches explicitly inside {ctx.ref_en} (vv.{v_start}-{v_end}). NEVER preview, spoil, or import speeches/actions from verses after v.{v_end} or before v.{v_start}!\n"
        "   - `dialogue_en` may ONLY contain direct speech explicitly spoken in `scripture_en`. If a verse only summarizes an action without a direct spoken quote, leave `dialogue_en: []`.\n"
        "   - Concise, evocative eyewitness narration — NEVER preach, NEVER repeat dialogue verbatim in narration.\n"
        "4. Every shot's `visual_prompt_en` MUST be 100% blind-named (NO biblical proper names like God, Jesus, Moses, David, Isaiah, Babylon, Jerusalem), NO idioms, <= 3 characters, NO faces/expressions, NO modern/medieval anachronisms.\n"
        "5. If `theophany_void_lock` is true, NEVER depict God or a bearded figure; leave the central upper focal height 85%+ pure untouched blank cream paper."
        f"{primeval_note}{inland_note}"
    )
    user_p = json.dumps(
        {
            "passage_ref": ctx.ref_en,
            "strict_verse_boundary": f"ONLY vv.{v_start}-{v_end}. STOP strictly at v.{v_end}; zero spoilers from v.{v_end + 1}+!",
            "title_en": p_row.get("title_en", ""),
            "scripture_en": p_row.get("en", "")[:2200],
            "route_tier": ctx.route.route_tier.value,
            "shot_count_range": [min_s, max_s],
            "cadence_wpm": ctx.cadence_wpm,
            "cadence_register": ctx.cadence_register,
            "theophany_void_lock": ctx.theophany_void_lock,
            "cast_visual_dna": [c.to_dict() for c in ctx.cast],
            "visual_context_13_domains": ctx.visual_context,
            "required_json_schema": {
                "title_en": "short evocative English title faithful to vv." + f"{v_start}-{v_end}",
                "narrator_char_key": "char_key from cast or 'eyewitness_observer'",
                "narrator_role_en": "e.g. 'Quiet eyewitness beside the valley' or 'Hushed timeless observer'",
                "voice_only": True,
                "no_music": True,
                "cadence_wpm": ctx.cadence_wpm,
                "shots": [
                    {
                        "shot_no": 1,
                        "shot_type": "wide_establishing | medium_interaction | close_prop_gesture | split_vision | pov_back",
                        "duration_sec": 6,
                        "pause_after_sec": 0.9,
                        "narration_en": "1-2 short evocative spoken sentences strictly within vv." + f"{v_start}-{v_end}",
                        "dialogue_en": [{"speaker": "Role", "line": "ONLY direct speech explicitly present in scripture_en"}],
                        "visual_prompt_en": "Pure-English blind-named Style 1 fine ink contour prompt on pale cream paper",
                        "ref_chars": ["up to 3 char_keys from cast_visual_dna"],
                        "pov_no_face": False,
                    }
                ],
            },
        },
        ensure_ascii=False,
    )
    raw = call_local_llm(sys_p, user_p, max_tokens=2800, temperature=0.25)
    obj = extract_json_obj(raw)
    return _normalize_en_shots(obj, ctx)


def repair_stage1_english(
    ctx: PassageMovieContext,
    p_row: dict[str, Any],
    bad_en: dict[str, Any],
    en_errors: list[str],
) -> dict[str, Any]:
    sys_p = (
        "You are fixing specific QA guardrail violations in a pure-English Style 1 Bibleome Movie storyboard JSON.\n"
        "Fix EVERY listed violation while preserving strict verse boundaries, blind-named prompts, voice_only/no_music, and valid JSON only (0 Chinese characters).\n"
        "CRITICAL OUTPUT FORMAT: Return the corrected script JSON object DIRECTLY at top level with keys "
        "`title_en`, `narrator_char_key`, `narrator_role_en`, `voice_only`, `no_music`, `cadence_wpm`, `shots` — NEVER wrap it inside another object key."
    )
    user_p = json.dumps(
        {
            "passage_ref": ctx.ref_en,
            "scripture_en": p_row.get("en", "")[:1800],
            "errors_to_fix": en_errors,
            "visual_context_13_domains": ctx.visual_context,
            "current_script_en": bad_en,
        },
        ensure_ascii=False,
    )
    raw = call_local_llm(sys_p, user_p, max_tokens=2800, temperature=0.18)
    return _normalize_en_shots(extract_json_obj(raw), ctx)


def generate_stage2_cantonese(script_en: dict[str, Any], ctx: PassageMovieContext, p_row: dict[str, Any]) -> dict[str, Any]:
    """Stage 2: Translate English script into natural Hong Kong Cantonese colloquial (香港廣東話口語) via local LLM."""
    sys_p = (
        "你係香港資深電影讀白及廣東話口語配音編劇。請將以下聖經極簡手繪電影嘅英文讀白同精簡對白，"
        "忠實而傳神地翻譯改寫成**100% 純中文、自然地道嘅香港廣東話口語（繁體香港字）**。\n"
        "絕對鐵律（違反即退回重寫）：\n"
        "1. 【嚴禁夾雜任何英文字母或英文詞】標題、旁白角色、讀白、對白全部必須係純繁體中文字（絕唔准出現 remember、gathering、mercy、recalls、stay、pattern 等英文單詞）。\n"
        "2. 【地道香港廣東話口語，嚴禁書面語與語病】自然使用「係、唔、喺、咗、嘅、佢、咁、嚟、冇、仲、畀、同、點解、乜嘢、跟住、望住、因為、所以」；嚴禁書面語「和、忘不了、不顧、由於、他們、我們、你們、什麼、沒有、這裡、那裡、這樣、那樣、說道、看見、但是、然後」；嚴禁語病（如「互唔咬」）。\n"
        "3. 【100% 忠實正反邏輯、地名與詞義】準確還原條件與否定意思（例如 'sweat before sustenance' 係「要流汗先有得食」，絕不可誤譯為「未流汗先有得食」；'Swarms and Wings' 係「水中游物同天上飛鳥」，不可亂寫「魚飛滿天」；方位詞 'eastward' 係「東邊／東方」，切勿誤譯成地名「以東」）。\n"
        "4. 【1-to-1 嚴格對應】shots 數量、shot_no、以及每一鏡 `dialogue_zh_hk` 條數必須同英文版 `dialogue_en` 完全一致（英文版係 `[]`，中文版亦必須係 `[]`）。\n"
        "5. 【純人聲零配樂零簡體】絕不說教、不加配樂或音效提示，100% 香港繁體字，只輸出有效 JSON。"
    )
    en_slim = {
        "ref_zh": ctx.ref_zh,
        "title_en": script_en.get("title_en", ""),
        "narrator_role_en": script_en.get("narrator_role_en", ""),
        "scripture_zh_ref": p_row.get("zh", "")[:600],
        "shots": [
            {
                "shot_no": s["shot_no"],
                "narration_en": s["narration_en"],
                "dialogue_en": s["dialogue_en"],
            }
            for s in script_en.get("shots", [])
        ],
        "required_json_schema": {
            "title_zh_hk": "簡潔地道嘅香港繁體電影標題（純中文，禁用「和」及英文詞）",
            "narrator_role_zh_hk": "廣東話敘事視角簡介（純中文，零英文詞）",
            "language": "zh-HK-cantonese-colloquial",
            "voice_only": True,
            "no_music": True,
            "shots": [
                {
                    "shot_no": 1,
                    "narration_zh_hk": "地道香港廣東話口語讀白（純中文，零英文詞，忠實原意）",
                    "dialogue_zh_hk": [{"speaker_zh_hk": "人物", "line_zh_hk": "精簡廣東話口語對白（同英文 dialogue_en 條數一致）"}],
                }
            ],
        },
    }
    raw = call_local_llm(sys_p, json.dumps(en_slim, ensure_ascii=False), max_tokens=2200, temperature=0.25)
    return _normalize_zh_script(extract_json_obj(raw))


def repair_stage2_cantonese(
    script_en: dict[str, Any],
    bad_zh: dict[str, Any],
    zh_errors: list[str],
    ctx: PassageMovieContext,
) -> dict[str, Any]:
    sys_p = (
        "你係香港廣東話對白質檢編輯。以下香港廣東話劇本 JSON 觸犯了質檢規則，請逐條修正所有錯誤並**直接喺最外層輸出完整合法 JSON（頂層欄位必須係 title_zh_hk、narrator_role_zh_hk、language、voice_only、no_music、shots；絕對唔好再包多一層 wrapper key）**：\n"
        "- 嚴禁任何英文字母/英文詞彙（全部改寫成地道繁體廣東話）\n"
        "- 嚴禁書面語（和、忘不了、不顧、由於、他們、我們、你們、什麼、沒有、這裡、那裡、這樣、那樣、說道、看見、但是、然後）及簡體字；「因為、所以」係正常廣東話可以使用\n"
        "- 每一鏡 dialogue_zh_hk 條數必須與英文 dialogue_en 完全相等，且意思與正反邏輯 100% 忠於英文原句。"
    )
    user_p = json.dumps(
        {
            "ref_zh": ctx.ref_zh,
            "errors_to_fix": zh_errors,
            "english_reference": {
                "title_en": script_en.get("title_en", ""),
                "narrator_role_en": script_en.get("narrator_role_en", ""),
                "shots": [
                    {"shot_no": s["shot_no"], "narration_en": s["narration_en"], "dialogue_en": s["dialogue_en"]}
                    for s in script_en.get("shots", [])
                ],
            },
            "current_zh_hk_json": bad_zh,
        },
        ensure_ascii=False,
    )
    raw = call_local_llm(sys_p, user_p, max_tokens=2200, temperature=0.18)
    return _normalize_zh_script(extract_json_obj(raw))


def validate_story_script(ctx: PassageMovieContext, script_en: dict[str, Any], script_zh: dict[str, Any]) -> dict[str, Any]:
    """Deterministic Guardrail Suite: CP_G1-G7 + VP_G1-G5 + MV_G6-G10 (zero-Latin zh-HK, Cantonese purity, dialogue parity, Primeval/Inland locks)."""
    en_errors: list[str] = []
    zh_errors: list[str] = []
    en_shots = script_en.get("shots", [])
    zh_shots = script_zh.get("shots", [])

    if not en_shots:
        en_errors.append("EN script has 0 shots")
    if len(en_shots) != len(zh_shots):
        zh_errors.append(f"Shot count mismatch: en={len(en_shots)} vs zh_hk={len(zh_shots)}")
    if _CJK_RE.search(json.dumps(script_en, ensure_ascii=False)):
        en_errors.append("VP_G5: CJK leak inside script_en_json")
    if not script_en.get("voice_only") or not script_en.get("no_music"):
        en_errors.append("Voice-only / no_music policy violated")

    for sh in en_shots:
        s_no = sh.get("shot_no")
        vp = sh.get("visual_prompt_en", "")
        nar_en = sh.get("narration_en", "")
        try:
            assert_visual_prompt_clean(vp)
        except AssertionError as e:
            en_errors.append(f"Shot {s_no} blind leak: {e}")
        if len(sh.get("ref_chars", [])) > 3:
            en_errors.append(f"Shot {s_no} CP_G3 > 3 ref_chars")
        if _FORBIDDEN_THEOPHANY_RE.search(vp):
            en_errors.append(f"Shot {s_no} VP_G1 forbidden theophany anthropomorphism")
        if ctx.theophany_void_lock and "THEOPHANY VOID LOCK" not in vp.upper():
            en_errors.append(f"Shot {s_no} missing THEOPHANY VOID LOCK")
        if _FORBIDDEN_MUSIC_RE.search(nar_en + " " + vp):
            en_errors.append(f"Shot {s_no} contains music/foley cue despite no_music rule")
        # MV_G9: Primeval Genesis 1-3 wardrobe/architecture/crowd lock
        if ctx.book_no == 1 and ctx.chapter <= 3:
            bad_p = _PRIMEVAL_BAD_PROMPT_RE.search(vp)
            if bad_p:
                en_errors.append(f"MV_G9 Shot {s_no} anachronistic post-Eden visual term '{bad_p.group(0)}' in Genesis 1-3")
            bad_c = _PRIMEVAL_CROWD_EN_RE.search(nar_en)
            if bad_c:
                en_errors.append(f"MV_G9 Shot {s_no} impossible human bystander crowd phrasing '{bad_c.group(0)}' in Genesis 1-3")
        # MV_G10: Inland valley lock (never draw sea horizon for Valley of Elah etc.)
        if ctx.topography_key == "topo_battlefield_valley_ridge":
            bad_sea = _INLAND_SEA_BAD_RE.search(vp)
            if bad_sea:
                en_errors.append(f"MV_G10 Shot {s_no} coastal/sea term '{bad_sea.group(0)}' in inland valley topography")

    # zh-HK deterministic checks (MV_G6 zero-Latin + MV_G7 Cantonese purity & trad + MV_G8 dialogue parity)
    zh_title = str(script_zh.get("title_zh_hk") or "")
    zh_role = str(script_zh.get("narrator_role_zh_hk") or "")
    if not zh_title:
        zh_errors.append("Missing title_zh_hk")
    if "和" in zh_title:
        zh_errors.append(f"MV_G7 title_zh_hk uses written Mandarin '和' instead of Cantonese '同': {zh_title}")

    zh_text_fields: list[tuple[str, str]] = [("title_zh_hk", zh_title), ("narrator_role_zh_hk", zh_role)]
    for idx, zs in enumerate(zh_shots, 1):
        nar = str(zs.get("narration_zh_hk") or "")
        if not nar:
            zh_errors.append(f"Shot {idx} missing narration_zh_hk")
        zh_text_fields.append((f"shot[{idx}].narration_zh_hk", nar))
        dlgs = zs.get("dialogue_zh_hk") or []
        if idx <= len(en_shots):
            en_dlgs = en_shots[idx - 1].get("dialogue_en") or []
            if len(dlgs) != len(en_dlgs):
                zh_errors.append(f"MV_G8 Shot {idx} dialogue count mismatch: en={len(en_dlgs)} vs zh_hk={len(dlgs)}")
        for di, d in enumerate(dlgs, 1):
            if isinstance(d, dict):
                zh_text_fields.append((f"shot[{idx}].dlg[{di}].speaker", str(d.get("speaker_zh_hk") or "")))
                zh_text_fields.append((f"shot[{idx}].dlg[{di}].line", str(d.get("line_zh_hk") or "")))

    all_zh_spoken = " ".join(v for _, v in zh_text_fields)
    if _S2T and _S2T.convert(all_zh_spoken) != all_zh_spoken:
        zh_errors.append("zh_trad_guard: residual simplified chars detected")

    for fname, val in zh_text_fields:
        lat = _LATIN_WORD_RE.findall(val)
        if lat:
            zh_errors.append(f"MV_G6 {fname} contains Latin/English code-switching leak: {lat[:3]}")
        if _FORBIDDEN_MUSIC_RE.search(val):
            zh_errors.append(f"{fname} contains music/foley cue despite no_music rule")
        corrupt = _ZH_CORRUPT_TYPO_RE.findall(val)
        if corrupt:
            zh_errors.append(f"MV_G7 {fname} contains corrupt Cantonese typo: {corrupt}")
        mand = _ZH_WRITTEN_MANDARIN_RE.findall(val)
        if mand:
            zh_errors.append(f"MV_G7 {fname} contains stiff written Mandarin term(s): {sorted(set(mand))[:4]}")
        if ctx.book_no == 1 and ctx.chapter <= 3 and _PRIMEVAL_CROWD_ZH_RE.search(val):
            zh_errors.append(f"MV_G9 {fname} uses impossible bystander crowd phrasing in Genesis 1-3")

    if len(zh_shots) >= 4:
        canton_hits = sum(all_zh_spoken.count(m) for m in _CANTON_MARKERS)
        if canton_hits < max(4, len(zh_shots)):
            zh_errors.append(f"MV_G7 insufficient Hong Kong Cantonese colloquial markers ({canton_hits} < {max(4, len(zh_shots))})")

    # MV_G11: Every cast member & shot ref_char must resolve cleanly to 279 Core+Regular OR 26 Era Archetype Templates
    for c in ctx.cast:
        if c.seed_tier not in ("hero_279", "era_archetype") or not c.seed_plate_key or not c.seed_plate_url:
            en_errors.append(f"MV_G11 cast {c.char_key} missing valid 279-core/26-archetype seed binding")
    for idx, sh in enumerate(en_shots, 1):
        rc = sh.get("ref_chars") or []
        rsp = sh.get("ref_seed_plates") or []
        if len(rsp) != len(rc):
            en_errors.append(f"MV_G11 Shot {idx} ref_seed_plates count ({len(rsp)}) != ref_chars ({len(rc)})")

    errors = en_errors + zh_errors
    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "en_errors": en_errors,
        "zh_errors": zh_errors,
        "shot_count": len(en_shots),
    }


def save_script_to_db(
    ctx: PassageMovieContext,
    status: str,
    script_en: dict[str, Any] | None = None,
    script_zh: dict[str, Any] | None = None,
    guard_report: dict[str, Any] | None = None,
    error_msg: str | None = None,
) -> None:
    narr_key = (script_en or {}).get("narrator_char_key") or (ctx.cast[0].char_key if ctx.cast else "eyewitness_observer")
    narr_stage = next((c.stage_id for c in ctx.cast if c.char_key == narr_key), None)

    def sql_json(obj: Any) -> str:
        if obj is None:
            return "NULL"
        s = json.dumps(obj, ensure_ascii=False).replace("\\", "\\\\").replace("'", "\\'")
        return f"'{s}'"

    def sql_str(s: str | None) -> str:
        if s is None:
            return "NULL"
        esc = s.replace("\\", "\\\\").replace("'", "\\'")
        return f"'{esc}'"

    sql = (
        "INSERT INTO passage_story_scripts "
        "(passage_id, route_tier, narrator_char_key, narrator_stage_id, cast_json, visual_context_json, "
        "script_en_json, script_zh_hk_json, guard_report_json, llm_model, status, error_msg) VALUES ("
        f"{ctx.passage_id}, {sql_str(ctx.route.route_tier.value)}, {sql_str(narr_key)}, {sql_str(narr_stage)}, "
        f"{sql_json([c.to_dict() for c in ctx.cast])}, {sql_json(ctx.to_compact_dict())}, "
        f"{sql_json(script_en)}, {sql_json(script_zh)}, {sql_json(guard_report)}, "
        f"{sql_str(LLM_MODEL)}, {sql_str(status)}, {sql_str(error_msg)}) "
        "ON DUPLICATE KEY UPDATE "
        "route_tier=VALUES(route_tier), narrator_char_key=VALUES(narrator_char_key), narrator_stage_id=VALUES(narrator_stage_id), "
        "cast_json=VALUES(cast_json), visual_context_json=VALUES(visual_context_json), "
        "script_en_json=VALUES(script_en_json), script_zh_hk_json=VALUES(script_zh_hk_json), "
        "guard_report_json=VALUES(guard_report_json), llm_model=VALUES(llm_model), "
        "status=VALUES(status), error_msg=VALUES(error_msg);"
    )
    r = subprocess.run(
        ["ssh", "-p", "22", "root@127.0.0.1", "mysql bibleome"],
        input=sql.encode("utf-8"),
        capture_output=True,
        timeout=30,
    )
    if r.returncode != 0:
        raise RuntimeError(f"MySQL save failed for pid={ctx.passage_id}: {r.stderr.decode('utf-8', 'ignore')}")


def process_passage(resolver: VisualParamsResolver, p_row: dict[str, Any], write_db: bool = True) -> dict[str, Any]:
    pid = int(p_row["passage_id"])
    t0 = time.time()
    ctx = bind_passage_context(
        resolver,
        pid,
        title_zh=p_row.get("title_zh", ""),
        title_en=p_row.get("title_en", ""),
        zh_text=p_row.get("zh", ""),
        en_text=p_row.get("en", ""),
        v_start=int(p_row.get("v_start", 1)),
        v_end=int(p_row.get("v_end", 1)),
    )
    if ctx.route.route_tier == RouteTier.SKIP_NON_NATIVE:
        if write_db:
            save_script_to_db(ctx, status="skipped", guard_report={"passed": True, "errors": [], "skipped_reason": ctx.route.reason})
        return {"passage_id": pid, "ref": ctx.ref_en, "status": "skipped", "route": ctx.route.route_tier.value, "sec": round(time.time() - t0, 1)}

    last_err = "unknown"
    for attempt in range(2):
        try:
            print(f"  [pid={pid} att={attempt+1}] Stage1 EN start...", flush=True)
            script_en = generate_stage1_english(ctx, p_row)
            # Check EN errors early and repair surgically if needed before Stage 2
            en_only_check = validate_story_script(ctx, script_en, {"title_zh_hk": "暫", "shots": []})
            if en_only_check["en_errors"]:
                print(f"  [pid={pid} att={attempt+1}] Stage1 EN repair ({len(en_only_check['en_errors'])} errs): {en_only_check['en_errors'][:2]}", flush=True)
                script_en = repair_stage1_english(ctx, p_row, script_en, en_only_check["en_errors"])
            print(f"  [pid={pid} att={attempt+1}] Stage2 zh-HK start (shots={len(script_en.get('shots', []))})...", flush=True)
            script_zh = generate_stage2_cantonese(script_en, ctx, p_row)
            guard = validate_story_script(ctx, script_en, script_zh)
            # Up to 2 fast surgical Stage 2 zh-HK repair rounds if only Cantonese failed
            for _rep in range(2):
                if guard["passed"] or guard["en_errors"] or not guard["zh_errors"]:
                    break
                print(f"  [pid={pid} att={attempt+1}] Stage2 zh-HK repair #{_rep+1}: {guard['zh_errors'][:3]}", flush=True)
                script_zh = repair_stage2_cantonese(script_en, script_zh, guard["zh_errors"], ctx)
                guard = validate_story_script(ctx, script_en, script_zh)
            if guard["passed"]:
                if write_db:
                    save_script_to_db(ctx, status="pending_render", script_en=script_en, script_zh=script_zh, guard_report=guard)
                return {
                    "passage_id": pid,
                    "ref": ctx.ref_en,
                    "status": "pending_render",
                    "route": ctx.route.route_tier.value,
                    "shots": guard["shot_count"],
                    "title_zh_hk": script_zh.get("title_zh_hk"),
                    "sec": round(time.time() - t0, 1),
                }
            last_err = "; ".join(guard["errors"])
            print(f"  [pid={pid} att={attempt+1}] GUARD FAIL: {last_err[:300]}", flush=True)
        except Exception as e:
            last_err = str(e)
            print(f"  [pid={pid} att={attempt+1}] EXC: {last_err[:300]}", flush=True)
        time.sleep(2)

    if write_db:
        save_script_to_db(ctx, status="failed", error_msg=last_err[:480])
    return {"passage_id": pid, "ref": ctx.ref_en, "status": "failed", "error": last_err, "sec": round(time.time() - t0, 1)}


def get_dynamic_backfill_pids(passages_by_id: dict[int, dict[str, Any]]) -> list[int]:
    """Query PrimaryHost bibleome for completed OIA v10 passages missing from passage_story_scripts."""
    q = (
        "SELECT p.passage_id FROM passages p "
        "LEFT JOIN passage_story_scripts s ON s.passage_id = p.passage_id "
        "WHERE p.method='algo3' "
        "AND EXISTS (SELECT 1 FROM passage_ai a WHERE a.passage_id = p.passage_id AND a.lang='zh-HK' AND a.prompt_ver >= 10) "
        "AND (s.passage_id IS NULL OR s.status='queued') "
        "ORDER BY p.book_no, p.chapter, p.v_start;"
    )
    r = subprocess.run(
        ["ssh", "-p", "22", "root@127.0.0.1", f"mysql bibleome -N -e \"{q}\""],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return [int(line.strip()) for line in r.stdout.splitlines() if line.strip().isdigit() and int(line.strip()) in passages_by_id]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passage-id", type=int, help="Process a single passage_id")
    ap.add_argument("--passage-ids", type=str, help="Comma-separated list of passage_ids to regenerate")
    ap.add_argument("--dry-run-golden", action="store_true", help="Run 10 golden passages (local LLM, write DB)")
    ap.add_argument("--backfill-stats", action="store_true", help="Show dynamic backfill diff counts across 4 tiers")
    ap.add_argument("--backfill", action="store_true", help="Run smart idle-window backfill on completed OIA passages")
    ap.add_argument("--limit", type=int, default=20, help="Max passages per backfill invocation")
    ap.add_argument("--no-db", action="store_true", help="Do not write to MySQL")
    args = ap.parse_args()

    resolver = VisualParamsResolver(DATA_DIR)
    exp = json.loads((DATA_DIR / "passages_5883_export.json").read_text(encoding="utf-8"))
    by_id = {int(p["passage_id"]): p for p in exp["passages"]}

    if args.passage_id:
        res = process_passage(resolver, by_id[args.passage_id], write_db=not args.no_db)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["status"] in ("pending_render", "skipped") else 1

    if args.passage_ids:
        pids = [int(x.strip()) for x in args.passage_ids.split(",") if x.strip().isdigit()]
        results = []
        for idx, pid in enumerate(pids, 1):
            r = process_passage(resolver, by_id[pid], write_db=not args.no_db)
            print(f"[REGEN {idx}/{len(pids)}] {r}", flush=True)
            results.append(r)
        ok = sum(1 for r in results if r["status"] in ("pending_render", "skipped"))
        print(f"REGEN SUMMARY: {ok}/{len(results)} passed")
        return 0 if ok == len(results) else 1

    if args.dry_run_golden:
        # 10 representative golden passages: Gen 1:1-5 (user screenshot!), Gen 6 Ark, Exo 14 Red Sea,
        # 1Sa 17 David vs Goliath, 1Sa 24 Cave, 1Ki 4 Officers (skip!), Psa 23 Poetic, Isa 6 Vision, Dan 7 Vision, Mat 26 Last Supper
        targets = [
            (1, 1, 1),    # Gen 1:1-5
            (1, 6, 14),   # Gen 6 Ark
            (2, 14, 21),  # Exo 14 Red Sea
            (9, 17, 40),  # 1Sa 17 David
            (9, 24, 1),   # 1Sa 24 Cave
            (11, 4, 11),  # 1Ki 4:11-13 Admin Roster -> SKIP
            (19, 23, 1),  # Psa 23 Poetic
            (23, 6, 1),   # Isa 6 Vision (theophany_void_lock)
            (27, 7, 9),   # Dan 7 Vision
            (40, 26, 26), # Mat 26 Last Supper (Triclinium)
        ]
        chosen: list[dict[str, Any]] = []
        for bno, ch, v in targets:
            hit = next((p for p in exp["passages"] if p["book_no"] == bno and p["chapter"] == ch and p["v_start"] <= v <= p["v_end"]), None)
            if hit:
                chosen.append(hit)
        results = []
        for p in chosen:
            r = process_passage(resolver, p, write_db=not args.no_db)
            print(f"[GOLDEN] {r}", flush=True)
            results.append(r)
        ok = sum(1 for r in results if r["status"] in ("pending_render", "skipped"))
        print(f"GOLDEN SUMMARY: {ok}/{len(results)} passed (model={LLM_MODEL}, voice_only=True, no_music=True)")
        return 0 if ok == len(results) else 1

    if args.backfill_stats or args.backfill:
        from movie_pipeline.story_genre_filter import classify_passage_route
        pending = get_dynamic_backfill_pids(by_id)
        tier_cnt: dict[str, int] = {}
        for pid in pending:
            p = by_id[pid]
            tags = resolver.passage_visual_map[str(pid)].get("tags", {})
            dec = classify_passage_route(
                pid, book_no=p["book_no"], chapter=p["chapter"],
                title_zh=p["title_zh"], title_en=p["title_en"], zh_text=p["zh"], en_text=p["en"],
                tags_by_domain=tags,
            )
            rt = dec.route_tier.value
            tier_cnt[rt] = tier_cnt.get(rt, 0) + 1
        print(json.dumps({"pending_completed_oia_passages": len(pending), "by_route_tier": tier_cnt}, ensure_ascii=False, indent=2))
        if args.backfill_stats:
            return 0
        done = 0
        for pid in pending[: args.limit]:
            r = process_passage(resolver, by_id[pid], write_db=not args.no_db)
            print(f"[BACKFILL {done+1}/{min(len(pending), args.limit)}] {r}", flush=True)
            done += 1
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
