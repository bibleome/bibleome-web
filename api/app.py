# -*- coding: utf-8 -*-
"""Bibleome API — bibleome_ui.md §7 技術路線
薄層包住現成 retrieval 邏輯；重運算全部預計好，API 只查詢。
身分：由 Apache Basic Auth 轉發 X-Auth-User（站台已有 .htaccess 保護）。
      §5 講嘅 magic-link email 待 SMTP 配置，見 /api/auth/whoami 註釋。
"""
import os, sys, json, re, time, hashlib, threading, subprocess, tempfile, unicodedata
import collections
import contextvars
import numpy as np
import pymysql
from fastapi import FastAPI, HTTPException, Request, Response, Query, Path
from typing import Annotated
from fastapi.responses import Response, JSONResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

CACHE = os.environ.get("BIBLEOME_VECTORS", "/var/www/bibleome.com/vectors")
DB = dict(host=os.environ.get("BIBLEOME_DB_HOST", "127.0.0.1"), user=os.environ.get("BIBLEOME_DB_USER", "bibleome"), password=os.environ.get("BIBLEOME_DB_PASS", ""),
          database="bibleome", charset="utf8mb4", autocommit=True)
OLLAMA = os.environ.get("BIBLEOME_OLLAMA", "http://127.0.0.1:11434/api/embed")
# LLM 型號**單一真相來源**。⚠️ 之前 claude() 硬編咗型號，而 AI_MODEL 只係寫入 DB——
# 兩個字串各行各路，改一個唔改另一個，介面就會寫住「claude-opus-5」但實際跑緊舊型號，
# 而個標示本身係我哋叫用戶信嘅嘢。而家淨係一個常數，寫落 DB 嗰個一定係真正跑嗰個。
LLM_MODEL = os.environ.get("BIBLEOME_MODEL", "claude-opus-5")
# 分段方法。2026-08-11 由 algo 切去 algo3（抄本標記約束）——
# 實測用馬索拉分段做 ground truth：跨過公認邊界由 53.1% 降到 4.7%、命中由 45.6% 升到 93.9%。
# 舊 algo 4,898 段仍然喺 passages 表度，改返呢個常數就即刻切返，唔使重跑任何嘢。
SEG_METHOD = os.environ.get("BIBLEOME_SEG", "algo3")
# 開荒生成密碼。⚠️ 一定要喺**伺服器**驗：前端擋嘅話任何人直接 POST 就繞過晒，
# 而且個密碼會印喺 common.js 入面人人睇到。伺服器驗＝密碼永遠唔會出現喺前端 code。
# 呢個唔係安全邊界（共用靜態碼、明文經 HTTPS 傳），係「唔好誤撳／唔好路人亂燒 opus」嘅閘。
AI_GEN_CODE = os.environ.get("BIBLEOME_GEN_CODE", "").strip()
# §3.3 Grounding 門檻——**按輸入長度分流**（實測校準，唔可以一刀切）
#   短 query（關鍵詞，如「浪子回頭」）：相似度分佈有尖峰，需要 margin 判準
#       實測：真題「浪子回頭」top1=.5639/margin=.0475 vs 離題「邊間茶餐廳好食」.5621/.0342
#   長 query（會話句，如「我份工做到好攰，唔知仲有冇意義」）：分佈天然平坦，
#       **margin 完全失效甚至倒轉**（離題長句 margin 最高 .0601 > 真題最低 .0276），
#       但 top1 單獨分得好乾淨：真題最低 .6230 vs 離題最高 .5771 → 取中間 .60
SHORT_LEN = 8
MIN_COS, MIN_MARGIN = 0.56, 0.045     # 短 query
LONG_MIN_COS = 0.60                   # 長 query（只睇 top1）


def grounded_of(text, top1, margin):
    """回傳 (grounded, rule)。

    v3 修正（實測「羔羊救贖」top1=.7093 咁高都被 margin 誤殺）：
    **top1 係主判準，margin 只做曖昧帶嘅 tie-breaker**，唔可以一票否決。
      top1 ≥ .60            → 直接算數（強匹配，唔理 margin）
      .56 ≤ top1 < .60      → 曖昧帶：短 query 睇 margin；長 query 一律唔算
                              （實測長離題句「我部iPhone電池好快冇電」.5771/margin .0513
                                margin 反而過關 → 長句唔可以信 margin）
      top1 < .56            → 拒答
    text=None（ref/theme 模式）用預算好嘅向量，一律算數。"""
    if text is None:
        return True, "ref"
    if top1 >= LONG_MIN_COS:
        return True, "strong"
    if top1 < MIN_COS:
        return False, "weak"
    if len(text.strip()) >= SHORT_LEN:
        return False, "long-ambiguous"
    return bool(margin >= MIN_MARGIN), "short-margin"

app = FastAPI(title="Bibleome API", docs_url="/api/docs", openapi_url="/api/openapi.json")

# ---------- CORS（LF-1：公開俾 LLM／瀏覽器端 agent 直接 call） ----------
# 政策＝檢索免費、唔設 API key，所以 origin 開 "*"。
# ⚠️ allow_credentials **必須**係 False，唔可以為咗方便改做 True：
#   個人資料 endpoint（/api/note、/api/bookmark、/api/soap…）靠 Apache Basic Auth 認人，
#   credentials=False 令瀏覽器唔會跨源帶 cookie／Basic 憑證出去，
#   即係任何第三方網站 call 到嘅永遠只係 anon 身分（＝公開讀嗰批）。
#   一改做 True，配 origin "*" 就等於全世界網站可以用訪客身分讀寫佢哋嘅私人筆記。
#   （況且 CORS 規格本身都禁止 credentials=True 同 origin "*" 並存。）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],   # 冇 PUT/DELETE：對外一律唔提供改寫
    allow_headers=["*"],
    max_age=86400,
)

# ---------- LF-1 不變式：openapi.json 入面唔可以有會寫 DB 嘅 endpoint ----------
# openapi.json 就係 LLM 嘅地圖——地圖冇畫嘅路，LLM 唔會行。
# 所以凡係 INSERT／UPDATE／DELETE 嘅 endpoint 一律 include_in_schema=False：
# 佢哋照舊 work（網站自己個前端 call 緊），只係唔會出現喺對外 spec。
# 唔係靠 API key 擋，係靠「對外根本冇宣傳過」＋原有嘅 need_user／admin 密碼。
# ⚠️ 加新 endpoint 之後跑 `python3 tools/check_readonly.py`——有寫入漏咗出 spec 就會 fail。
# 已知唯一例外：GET /api/passage/{pid}/ai 會 UPDATE passage_ai SET hits=hits+1
#（純計數器，冇 caller 資料入 DB），保留係因為佢係量度 LLM 採用率嘅唯一指標。

# ---------- 資源（啟動時載入一次） ----------
try:
    E = np.load(f"{CACHE}/cut_emb.npy")                       # 31k × 1024
    META = json.load(open(f"{CACHE}/cut_meta.json"))
    IDX = {(m["b"], m["c"], m["v"]): i for i, m in enumerate(META)}
    COORDS = np.load(f"{CACHE}/verse_coords.npy")             # 31k × 2
except FileNotFoundError:
    print(f"[bibleome] Vector cache not found in {CACHE}; running in SQL-only mode.", flush=True)
    E = np.zeros((0, 1024), dtype=np.float32)
    META, IDX = [], {}
    COORDS = np.zeros((0, 2), dtype=np.float32)
# ML-5：英文站嘅語義搜尋對住 WEB 向量。bge-m3 係多語言，英文 query 打 cut_emb
# 其實都中——但排序會偏向「同**中文譯法**相近」而唔係同英文語感相近，
# 而且 highlight 對唔返英文經文嘅字。冇檔就自動退回 cut_emb（唔會爆）。
try:
    E_WEB = np.load(f"{CACHE}/web_emb.npy")
    _WMETA = json.load(open(f"{CACHE}/web_meta.json"))
    # meta 對唔對得齊要即刻驗——對唔齊嘅話搵出嚟嘅節會系統性咁錯位，
    # 而且錯得好似真嘅（每條都係啱格式嘅經文），冇人會察覺。
    # WEB 31,095 節 vs 和合本 31,103 節——本身就對唔齊（唔同譯本嘅分節有出入）。
    # 所以唔可以靠位置，要按 (b,c,v) 重排到同 META 一模一樣嘅次序。
    # 對唔到嗰幾節留零向量：嗰節喺英文搜尋度搵唔到，但**唔會錯位**——
    # 錯位嘅話搵出嚟每條都係啱格式嘅經文，錯得冇人察覺，係最惡劣嗰種。
    _wi = {(m["b"], m["c"], m["v"]): i for i, m in enumerate(_WMETA)}
    _al = np.zeros((len(META), E_WEB.shape[1]), dtype=np.float32)
    _n_miss = 0
    for _j, _m in enumerate(META):
        _k = _wi.get((_m["b"], _m["c"], _m["v"]))
        if _k is None:
            _n_miss += 1
        else:
            _al[_j] = E_WEB[_k]
    E_WEB = _al
    _nrm_w = np.linalg.norm(E_WEB, axis=1, keepdims=True)
    E_WEB = E_WEB / (_nrm_w + 1e-9)
    print(f"web_emb 對齊完成：{len(META)} 節，對唔到 {_n_miss} 節", flush=True)
except Exception as _e:
    E_WEB = None


def emb_of(lang=None):
    """揀邊份向量。英文站有 web_emb 就用，冇就退回中文嗰份。"""
    return E_WEB if ((lang or cur_lang()) == "en" and E_WEB is not None) else E
THEME_SIMS = np.load(f"{CACHE}/theme_sims.npy") if os.path.exists(f"{CACHE}/theme_sims.npy") else np.zeros((0, 0), dtype=np.float32)
# 每卷「基礎亮度」——見 tools/build_bookbase.py。冇檔就退化返純 volume。
try:
    BOOK_BASE = {int(k): v for k, v in
                 json.load(open(f"{CACHE}/book_base.json"))["base_rate"].items()}
except Exception:
    BOOK_BASE = {}
THEME_META = json.load(open(f"{CACHE}/theme_meta.json")) if os.path.exists(f"{CACHE}/theme_meta.json") else []
PEMB = np.load(f"{CACHE}/passage_emb.npy") if os.path.exists(f"{CACHE}/passage_emb.npy") else np.zeros((0, 1024), dtype=np.float32)
PMETA = json.load(open(f"{CACHE}/passage_meta.json")) if os.path.exists(f"{CACHE}/passage_meta.json") else []


def db():
    return pymysql.connect(**DB)


def q(sql, args=None, one=False):
    c = db(); cur = c.cursor()
    cur.execute(sql, args or ())
    r = cur.fetchone() if one else cur.fetchall()
    c.close()
    return r


BOOKS = {b: {"osis": o, "en": e, "zh": z, "t": t}
         for b, o, e, z, t in q("SELECT book_no,osis,name_en,name_zh,testament FROM books")}
ZH2NO = {v["zh"]: k for k, v in BOOKS.items()}
OSIS2NO = {v["osis"].lower(): k for k, v in BOOKS.items()}
EN2NO = {v["en"].lower(): k for k, v in BOOKS.items() if v.get("en")}


# LF-1：呢句會喺 OpenAPI 出現十幾次（每個收 book 嘅 endpoint 都要）。
# 抽做常數係為咗講法一致——同一樣嘢兩種講法，LLM 會當成兩種唔同格式。
BOOK_DESC = ("Book identifier. Accepts any of: number 1-66 (Genesis=1), "
             "Chinese name (羅馬書), English name (Romans), or OSIS code (Rom).")

PID_D = ("Passage ID. Obtain it from `/api/group/passages/{book}/{ch}`, "
         "which returns the passages of a chapter with their `id`.")

VER_D = ("Prompt version of the AI content to view. Omit for the latest "
         "non-retired version. Available versions are listed in `ai_versions`.")


def book_no(s):
    """書卷解析。三個來源都收：數字、OSIS／英文名、中文名。
    英文名一定要收——英文站 omnibox 打 "Romans 8" 唔可以搵唔到，
    而且中英同時收唔會撞（冇一個中文書卷名等於英文書卷名）。"""
    s = str(s).strip()
    if s.isdigit():
        return int(s)
    return OSIS2NO.get(s.lower()) or ZH2NO.get(s) or EN2NO.get(s.lower())


def embed(texts):
    import urllib.request
    req = urllib.request.Request(OLLAMA, data=json.dumps({"model": "bge-m3", "input": texts, "options": {"num_gpu": 0}}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))["embeddings"]


def user_of(request: Request):
    """Apache Basic Auth 轉發嘅身分。未登入 → None（讀 API 照用，寫 API 攔截）。"""
    return request.headers.get("X-Auth-User") or None


# ---------- ML-1：Host → 語言 ----------
# bibleome.com = en、zh.bibleome.com = zh-HK。一份 API 服侍兩個站。
#
# 用 contextvar 唔用逐個 endpoint 加參數：顯示名（書卷名、tradition_label、
# 問題清單…）散落幾十個 helper 度，逐層傳 lang 落去會改到成份 app.py，
# 而且漏一層就靜靜咁出返中文——呢種 bug 冇得測。contextvar 一次過搞掂，
# 而顯式 ?lang= 仍然優先（測試同預覽靠佢）。
_LANG_CTX = contextvars.ContextVar("lang", default="zh-HK")


def cur_lang():
    return _LANG_CTX.get()


@app.middleware("http")
async def lang_middleware(request: Request, call_next):
    qs = request.query_params.get("lang")
    if qs in AI_LANGS:
        lang = qs
    else:
        host = (request.headers.get("X-Forwarded-Host") or request.headers.get("Host") or "").split(":")[0]
        lang = "zh-HK" if host.startswith("zh.") else ("en" if host.endswith("bibleome.com") else "zh-HK")
    tok = _LANG_CTX.set(lang)
    try:
        return await call_next(request)
    finally:
        _LANG_CTX.reset(tok)


def disp_tr(lang=None):
    """顯示用譯本。英文站出 WEB，中文站出和合本。

    ⚠️ 之前全份 app.py 有二十幾處寫死 translation='cut'——面板／錨點／迴響／
    共鳴逐個地方各自寫一次。英文站開咗之後，UI 全英文但**經文全中文**，
    而且逐處改一定會漏（漏咗嗰處唔會報錯，只會靜靜出返中文）。
    所以收埋喺一個 helper，SQL 一律用 %s 帶落去。
    """
    return "web" if (lang or cur_lang()) == "en" else "cut"


def book_name(b, lang=None):
    """書卷顯示名。呢個係「同一份數據兩種顯示」嘅單一出口——
    唔可以再有第二處寫 BOOKS[b]['zh']，否則英文站會零星咁漏返中文出嚟。"""
    bk = BOOKS.get(b) or {}
    return (bk.get("en") or bk.get("zh")) if (lang or cur_lang()) == "en" else (bk.get("zh") or bk.get("en"))


# ---------- Rate limit（embedding 有成本，但唔應該用登入牆擋 —— 見 bibleome_ui.md §8：
#   免費層＝檢索（平），付費層＝LLM（貴）。專題模式屬檢索，應該免費。） ----------
_RL = {}
RL_MAX, RL_WIN = 40, 300      # 每 IP 每 5 分鐘 40 次 embedding 查詢


def client_ip(request: Request):
    """限流一律要用呢個攞 IP。企喺 Cloudflare／Apache 後面，request.client.host
    永遠係 127.0.0.1——照用嘅話全世界共用同一個 bucket，一個人就封晒所有人。"""
    return (request.headers.get("CF-Connecting-IP") or request.headers.get("X-Forwarded-For", "").split(",")[0]
            or (request.client.host if request.client else "?")).strip()


# ================= LG-1 存取紀錄（2026-08-23）=================
# 點解要自己留底：API 公開俾 LLM 之後，唯一分得出「人用」定「LLM 用」嘅訊號係
# user-agent，而 UA 只存在於 Apache access log，logrotate daily×14 一過就冇。
# journald 有 path 冇 UA，幫唔到手。要量度採用率（§六 話 hits 係唯一指標，
# 但佢已知有 bug）就要有自己嘅帳。
#
# ⚠️ 一定要行 @app.middleware，**唔可以**喺 endpoint 叫 helper 寫 DB——
#    check_readonly.py 會跟住 callee 掃落去，一叫就令 27 個純讀 endpoint 全部報 FAIL。
#    middleware 唔喺佢掃描範圍（佢只認 GET/POST/PUT/DELETE/PATCH decorator）。
#    呢個唔係走精面：對外 spec 一條寫入路徑都冇，呢點冇變。
#
# ⚠️ 唔存 request body、唔存 query string。共鳴同驗講章收嘅係用戶私人文字
#    （「我而家好徬徨」嗰類），留低係負債唔係資產。要知用咗邊個功能，route 已經夠。
#
# ⚠️ 寫入唔可以喺 request 線程做。緩衝 + 背景 thread 每 5 秒 executemany 一次；
#    DB 掛咗就掉最舊（maxlen），寧願冇紀錄都唔可以拖慢 API 或者食爆 RAM。

_LOG_Q = collections.deque(maxlen=5000)

# 分類用嘅 UA 特徵。分三類唔係兩類：SEO 爬蟲混入 LLM 會令採用率數字造假，
# 而呢個數字正正係開放 API 想量度嘅嘢。
_LLM_UA = ("gptbot", "chatgpt-user", "oai-searchbot", "openai",
           "claudebot", "claude-user", "claude-searchbot", "anthropic",
           "perplexitybot", "perplexity-user", "google-extended",
           "ccbot", "cohere-ai", "youbot", "duckassistbot",
           "meta-externalagent", "mistralai", "deepseek", "bytespider",
           "diffbot", "timpibot", "webzio")
_TOOL_UA = ("python-requests", "python-urllib", "httpx", "aiohttp", "curl", "wget",
            "node-fetch", "undici", "axios", "go-http-client", "okhttp", "postman",
            "java/", "scrapy", "libwww", "guzzle", "insomnia", "restsharp", "lwp-")
_CRAWLER_UA = ("ahrefsbot", "googlebot", "bingbot", "semrushbot", "yandexbot",
               "baiduspider", "dotbot", "mj12bot", "petalbot", "applebot",
               "facebookexternalhit", "amazonbot", "censys", "expanse",
               "dataforseo", "screaming frog", "seznambot", "slurp", "uptimerobot",
               "pingdom", "zgrab", "netcraft", "linkedinbot", "twitterbot")


def _browser_of(low):
    for k, name in (("edg/", "Edge"), ("opr/", "Opera"), ("chrome/", "Chrome"),
                    ("firefox/", "Firefox"), ("safari/", "Safari")):
        if k in low:
            return name
    return "browser"


def _classify(request: Request, ip: str):
    """回傳 (kind, agent)。kind ∈ human / llm / bot / internal。

    ⚠️ 呢個係啟發式，唔係事實。最實淨嗰條線係 Sec-Fetch-Site：真瀏覽器發
    fetch/XHR 一定帶呢個 header，命令列同大部分 agent 唔帶。UA 冒充 Mozilla
    嘅 agent 就係靠呢條捉出嚟。
    所以 /audit 頁**一定要連 UA 原文一齊顯示**——分類錯咗要睇得出，
    唔可以淨係俾一個信唔過嘅總數。
    """
    ua = (request.headers.get("user-agent") or "").strip()
    low = ua.lower()
    if ip.startswith(("127.", "10.", "192.168.", "172.16.")) or ip in ("::1", "?", ""):
        return "internal", "localhost"
    if not ua:
        return "llm", "(no user-agent)"
    for n in _CRAWLER_UA:
        if n in low:
            return "bot", n
    for n in _LLM_UA:
        if n in low:
            return "llm", n
    for n in _TOOL_UA:
        if n in low:
            return "llm", n.rstrip("/-")
    if "bot" in low or "spider" in low or "crawler" in low:
        return "bot", "(unknown bot)"
    if "mozilla" in low:
        if request.headers.get("sec-fetch-site") or request.headers.get("sec-ch-ua"):
            return "human", _browser_of(low)
        # 冒充瀏覽器但冇 sec-fetch——當程式呼叫，並喺 agent 欄講明點解咁判。
        return "llm", "(browser UA, no sec-fetch)"
    return "llm", (ua.split("/")[0][:40] or "?")


def _norm_path(p):
    """route 攞唔到嗰陣嘅 fallback：數字段落收成 {id}，否則每個 pid 自成一行。"""
    return "/".join("{id}" if s.isdigit() else s for s in p.split("/"))[:120]


@app.middleware("http")
async def access_log_middleware(request: Request, call_next):
    t0 = time.time()
    resp = await call_next(request)
    try:
        p = request.url.path
        if p.startswith("/api"):
            ip = client_ip(request)
            kind, agent = _classify(request, ip)
            route = getattr(request.scope.get("route"), "path", None) or _norm_path(p)
            host = (request.headers.get("X-Forwarded-Host")
                    or request.headers.get("Host") or "").split(":")[0]
            _LOG_Q.append((
                time.strftime("%Y-%m-%d %H:%M:%S"), kind, request.method,
                route[:120], p[:255], resp.status_code, int((time.time() - t0) * 1000),
                ip[:45], (request.headers.get("user-agent") or "")[:200],
                agent[:40], host[:40],
            ))
    except Exception:
        pass          # 記錄失敗絕對唔可以影響回應
    return resp


_LOG_SQL = ("INSERT INTO api_access_log "
            "(ts,kind,method,route,path,status,ms,ip,ua,agent,host) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)")


def _log_flusher():
    """每 5 秒 executemany 一次。建表放喺呢度唔放 startup：
    DB 一時連唔到唔應該令成個 API 起唔到身。"""
    made = False
    while True:
        time.sleep(5)
        rows = []
        while _LOG_Q:
            try:
                rows.append(_LOG_Q.popleft())
            except IndexError:
                break
        if not rows:
            continue
        try:
            c_ = db()
            cur = c_.cursor()
            if not made:
                cur.execute("""CREATE TABLE IF NOT EXISTS api_access_log (
                  id BIGINT AUTO_INCREMENT PRIMARY KEY,
                  ts DATETIME NOT NULL,
                  kind ENUM('human','llm','bot','internal') NOT NULL,
                  method VARCHAR(8) NOT NULL,
                  route VARCHAR(120) NOT NULL,
                  path VARCHAR(255) NOT NULL,
                  status SMALLINT NOT NULL,
                  ms SMALLINT UNSIGNED,
                  ip VARCHAR(45),
                  ua VARCHAR(200),
                  agent VARCHAR(40),
                  host VARCHAR(40),
                  KEY k_ts (ts), KEY k_kind (kind, ts), KEY k_route (route)
                ) CHARACTER SET utf8mb4""")
                made = True
            cur.executemany(_LOG_SQL, rows)
            c_.close()
        except Exception as e:
            # 出 stderr 入 journal——靜靜咁丟紀錄，第日就會問「點解冇數據」。
            print(f"[access_log] flush failed, dropped {len(rows)} rows: {e}",
                  file=sys.stderr, flush=True)


threading.Thread(target=_log_flusher, daemon=True).start()


def rate_limit(request: Request, cost=1):
    ip = client_ip(request)
    now = time.time()
    hits = [t for t in _RL.get(ip, []) if now - t < RL_WIN]
    if len(hits) + cost > RL_MAX:
        raise HTTPException(429, f"查詢太頻密，請等陣再試（每 {RL_WIN//60} 分鐘 {RL_MAX} 次）")
    hits.extend([now] * cost)
    _RL[ip] = hits
    if len(_RL) > 5000:
        for k in [k for k, v in _RL.items() if not v or now - v[-1] > RL_WIN]:
            _RL.pop(k, None)


def need_user(request: Request):
    u = user_of(request)
    if not u:
        raise HTTPException(401, "須登入")
    return u


# ================= 公開讀 API =================
@app.get(
    "/api/chapter/{book}/{ch}",
    summary="Read a full chapter, split into study passages",
    description="""Returns every verse of the chapter in the requested translation,
together with the passage (pericope) boundaries Bibleome uses for study. Each
passage carries the `passage_id` that the `/api/passage/*` and `/api/group/*`
endpoints take as `{pid}`.""")
def chapter(book: str = Path(..., description=BOOK_DESC),
            ch: int = Path(..., description="Chapter number."),
            trans: str = Query("cut", description="Translation code from /api/translations. "
                                                  "Defaults to `cut` (Chinese Union, traditional)."),
            aiver: str = Query(None, description="Override which AI interpretation version to return, "
                                                 "formatted `pid:ver,pid:ver`. Versions are per-passage, "
                                                 "not per-chapter: passage A having v8 does not imply "
                                                 "passage B has v8.")):
    """aiver = 逐段嘅 AI 版本覆寫，格式 "pid:ver,pid:ver"（「舊版 AI 點講」用）。

    ⚠️ 點解係逐段唔係成章一個 ver：prompt_ver 係**逐段獨立**嘅——
    段落 A 有 v8 唔代表段落 B 有 v8，成章一個 ver 會令冇嗰版嘅段落分段全部消失。
    """
    b = book_no(book)
    if not b:
        raise HTTPException(404, S("書卷唔存在"))
    verses = q("SELECT verse,text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s ORDER BY verse",
               (trans, b, ch))
    verses = [(v, t) for v, t in verses if (t or "").strip() and t.strip() != "[]"]
    if not verses:
        raise HTTPException(404, "章唔存在")
    vm = {v: (l, p) for v, l, p in
          q("SELECT verse,loss,loss_pct FROM verse_metrics WHERE book_no=%s AND chapter=%s", (b, ch))}
    try:
        xtm = {v: xp for v, xp in
               q("SELECT verse,xt_var_pct FROM verse_metrics WHERE book_no=%s AND chapter=%s "
                 "AND xt_var_pct IS NOT NULL", (b, ch))}
    except Exception:
        xtm = {}
    # I-6 分段線索（每一刀講得出理由）＋ I-2b 文脈落差
    cues = {}
    for v, ct, ev in q("SELECT verse,cue_type,evidence FROM segment_cues WHERE book_no=%s AND chapter=%s",
                       (b, ch)):
        cues.setdefault(v, []).append(cue_row(ct, ev))
    gaps = {v: g for v, g in q("""SELECT verse,ctx_gap_pct FROM verse_metrics
              WHERE book_no=%s AND chapter=%s AND ctx_gap_show=1""", (b, ch))}
    # 一譯多字：同一節入面 ≥2 個唔同原文字，和合本用咗同一個中文詞。
    # 只出高信心嗰批（通過獨立性測試）——低信心多數係搭配詞（餅／魚），
    # 擺喺讀經流入面會嘈。詳情面板先兩批都出。
    # ── 一譯多字（段落範圍，唔係逐節）──────────────────────────
    # 本來只喺同一節搵碰撞，結果約 21:17 冇任何標記——但嗰節先係重點：
    # 三個「愛」全部係 φιλέω，耶穌轉咗用彼得個字。一節之內冇碰撞，
    # 所以最關鍵嗰刻反而靜晒。改成**段落**範圍：同一段入面
    # 同一個中文詞對到 ≥2 個唔同原文字，就成段每一個出現位都標返係邊個。
    pr = q("SELECT passage_id,v_start,v_end FROM passages "
           "WHERE method=%s AND book_no=%s AND chapter=%s ORDER BY v_start", (SEG_METHOD, b, ch))
    spans = [(x[1], x[2]) for x in pr] or [(min(v for v, _ in verses), max(v for v, _ in verses))]
    PAIRS = {}
    for zh, s1, s2 in q("SELECT zh,s1,s2 FROM zh_pair WHERE conf='high'"):
        PAIRS.setdefault(zh, []).append((s1, s2))
    wrow = q("""SELECT w.verse, w.position, w.strong_no, w.surface, l.translit, l.original
                FROM words w LEFT JOIN lexicon l ON l.strong_no=w.strong_no
                WHERE w.book_no=%s AND w.chapter=%s ORDER BY w.verse, w.position""", (b, ch))
    TXT = dict(verses)
    same = {}
    for v0, v1 in spans:
        inrange = [r for r in wrow if v0 <= r[0] <= v1]
        present = {r[2] for r in inrange}
        for zh, plist in PAIRS.items():
            act = {x for p in plist if p[0] in present and p[1] in present for x in p}
            if len(act) < 2:
                continue
            # ⚠️ 淨係「兩個原文字都喺呢段出現」係**唔夠**嘅——
            # 約 21 嘅 πλείων 喺 v15 出現，但嗰節譯做「比這些更深」，唔係「多」；
            # πολύς 喺 v25 譯做「多」。結果成段只有一個「多」對一個原文字，
            # 冇任何嘢可以對比，標出嚟純粹係噪音（用戶：「我只見到一個多字，為何highlight?」）。
            # 要真係**有出現位**對到 ≥2 個唔同原文字先值得標。
            attrib = set()
            for v in range(v0, v1 + 1):
                if zh not in TXT.get(v, ''):
                    continue
                attrib |= {r[2] for r in inrange if r[0] == v and r[2] in act}
            if len(attrib) < 2:
                continue
            act = attrib
            for v in range(v0, v1 + 1):
                t = TXT.get(v, '')
                nzh = t.count(zh)
                if not nzh:
                    continue
                occ = [r for r in inrange if r[0] == v and r[2] in act]
                same.setdefault(v, []).append({
                    "zh": zh, "aligned": len(occ) == nzh and nzh >= 1,
                    "scope": "passage",
                    "words": [{"strong": o[2], "surface": o[3],
                               "translit": o[4], "orig": o[5]} for o in occ]})

    try:
        ps = q("SELECT passage_id,v_start,v_end,n_verses,title_auto,n_allusions_confirmed,"
               "n_allusions_candidate,loss_pct,chiasm_id,top_themes,xref_in_count,xt_var_pct "
               "FROM passages WHERE method=%s AND book_no=%s AND chapter=%s ORDER BY v_start",
               (SEG_METHOD, b, ch))
    except Exception:
        ps = q("SELECT passage_id,v_start,v_end,n_verses,title_auto,n_allusions_confirmed,"
               "n_allusions_candidate,loss_pct,chiasm_id,top_themes,xref_in_count "
               "FROM passages WHERE method=%s AND book_no=%s AND chapter=%s ORDER BY v_start",
               (SEG_METHOD, b, ch))
    # 每段有冇 AI 點講——掣面要即刻分得出「已生成」定「未生成」（2026-08-11 用戶要求）。
    # 一次過查成章，唔好逐段打 API：五段就五個 round-trip，讀經頁根本唔應該為咗
    # 一個標籤等五次網絡。條件同 ai_cached 一致（citations_ok + schema 版本）。
    # 順便攞埋 AI 分段——讀經頁要即時畫出嚟，唔可以逐段再打一次 API。
    # 只帶顯示要用嘅欄（起訖／小標題／依據），唔好將成份 content 塞落章節 payload。
    # ⚠️ 一定要 filter lang。之前冇——中英兩份記錄一齊撈返嚟，
    # 邊份「贏」淨係睇 ORDER BY prompt_ver 邊個行最後，即係碰彩。
    # 後果：英文站可能出中文分段（或者反過嚟），而且同一版 refresh 兩次可以唔同。
    # has_ai 亦要跟 lang——英文站粒掣寫「已生成」，講嘅應該係**英文版**生成咗。
    has_ai, ai_segs, ai_gl = set(), {}, {}
    # 影片唔分語言（旁白係粵語），所以唔跟 lang——同 has_ai 唔一樣。
    has_video = {r[0] for r in q(
        "SELECT passage_id FROM passage_video WHERE status='published'")}
    movie_status_map = {
        r[0]: ("rendered" if r[1] == "rendered" else "script_ready")
        for r in q(
            "SELECT passage_id, status FROM passage_story_scripts WHERE status IN ('pending_render','images_ready','rendered')"
        )
    }
    has_movie = set(movie_status_map.keys())
    # 解析版本覆寫。壞格式一律當冇——分段係讀經頁嘅骨架，
    # 唔可以因為一個 query string 打錯就成頁冇分段。
    vmap = {}
    for part in (aiver or "").split(","):
        if ":" in part:
            try:
                k, v = part.split(":", 1)
                vmap[int(k)] = int(v)
            except Exception:
                pass
    # 有覆寫嘅段落單獨攞（唔篩 retired：用戶喺版本清單見到標籤後主動揀嘅）
    over = {}
    for pid_, want in vmap.items():
        r_ = q("""SELECT content FROM passage_ai WHERE passage_id=%s AND kind='interpret'
                  AND lang=%s AND citations_ok=1 AND prompt_ver=%s AND prompt_ver>=%s
                  LIMIT 1""", (pid_, cur_lang(), want, AI_SCHEMA_MIN), True)
        if r_:
            over[pid_] = r_[0]
    rows_ = [(k, v) for k, v in over.items()]
    rows_ += [(pid_, ct) for pid_, ct in
              q("""SELECT a.passage_id, a.content FROM passage_ai a
                   JOIN passages p ON p.passage_id=a.passage_id
                   WHERE p.book_no=%s AND p.chapter=%s AND a.citations_ok=1 AND a.retired=0
                     AND a.prompt_ver>=%s AND a.lang=%s
                   ORDER BY a.prompt_ver""", (b, ch, AI_SCHEMA_MIN, cur_lang()))
              if pid_ not in over]      # 有覆寫嘅唔好再俾最新版蓋返轉頭
    for pid_, ct in rows_:
        has_ai.add(pid_)
        try:
            segs = (json.loads(ct) or {}).get("segments") or []
        except Exception:
            segs = []
        if segs:
            ai_segs[pid_] = [{"level": int(x.get("level", 1) or 1),
                              "v_start": x.get("v_start"), "v_end": x.get("v_end"),
                              "title": x.get("title"), "basis": x.get("basis"),
                              # 顯示名跟站語言——寫死 zh-HK 就會出現「英文標題配中文依據」
                              "basis_label": ((SEG_BASIS.get(x.get("basis")) or {}).get(cur_lang())
                                              or x.get("basis")),
                              "why": x.get("why")} for x in segs]
            # 分段標題／理由入面嘅原文字一樣要有中文（2026-08-11 用戶要求）。
            # 只計呢兩欄，唔孭成份解釋落章節 payload。
            try:
                ai_gl[pid_] = ai_gloss_index(pid_, json.loads(ct) or {}, only=[
                    " ".join(str(x.get("title") or "") + " " + str(x.get("why") or "") for x in segs)])
            except Exception:
                ai_gl[pid_] = {}
    return {
        "book": {"no": b, "zh": BOOKS[b]["zh"], "en": BOOKS[b]["en"], "osis": BOOKS[b]["osis"]},
        "chapter": ch, "translation": trans,
        "n_chapters": q("SELECT MAX(chapter) FROM verses WHERE translation=%s AND book_no=%s", (disp_tr(), b,), True)[0],
        "verses": [{"v": v, "text": t,
                    "loss": (round(vm[v][0], 4) if v in vm and vm[v][0] is not None else None),
                    "loss_pct": (vm[v][1] if v in vm else None),
                    "ctx_gap_pct": gaps.get(v),
                    # 逐節線索——令讀經模式可以喺**段落內部**都標出分段位。
                    # 之前淨係俾段落首節（passages[].cues），所以段內轉折睇唔到。
                    "cues": cues.get(v, []),
                    "same_zh": same.get(v, []),
                    "xt_var_pct": xtm.get(v)} for v, t in verses],
        # title_auto 係中文欄——英文站行 AI meta.title（已驗證、已係英文），冇就唔出。
        "passages": [{"id": p[0], "v_start": p[1], "v_end": p[2], "n": p[3],
                      "title": (p[4] if cur_lang() != "en" else _ai_title(p[0])),
                      "cues": cues.get(p[1], []),          # 段落首節嘅線索＝分段依據
                      "signals": signals_of(p) + _bml_lights(b, ch, p[1], p[2]),
                      "has_ai": p[0] in has_ai,
                      "has_video": p[0] in has_video,
                      "has_movie": p[0] in has_movie,
                      "movie_status": movie_status_map.get(p[0]),
                      "ai_segments": ai_segs.get(p[0]),
                      "ai_gloss": ai_gl.get(p[0])} for p in ps],
    }


@app.get(
    "/api/samezh/{b}/{ch}/{v}",
    summary="One Chinese word covering several different original-language words",
    description="""Finds places where a single Chinese rendering stands for several
distinct Greek or Hebrew words. Scoped to the **passage** containing the verse,
not to the verse alone.

Why passage scope: in John 21:17 all three occurrences of \u611b are \u03c6\u03b9\u03bb\u03ad\u03c9, so a
verse-scoped view shows nothing at the exact moment that matters \u2014 Jesus has
switched to Peter's word \u2014 and would also report something false.

\u26a0\ufe0f Reporting rule for callers: this endpoint states the fact that different
original words were used. It does not judge the translation. Do not present these
results as mistranslations, omissions, or differences in meaning; leave the
judgement to the reader.

The inverse view \u2014 one original word rendered as several different Chinese words
\u2014 is `/api/original/bookmap`.""")
def same_zh_detail(b: Annotated[int, Path(description="Book number, 1-66 (Genesis=1).")],
                   ch: Annotated[int, Path(description="Chapter number.")],
                   v: Annotated[int, Path(
                       description="Verse number. The result covers the whole passage "
                                   "containing this verse, not the verse alone.")],
                   zh: Annotated[str, Query(
                       description="The Chinese rendering to examine, e.g. 愛. Returns 404 "
                                   "when this passage has no such one-to-many case.")]):
    """一譯多字詳情（**段落**範圍）。

    點解係段落唔係節：約 21:17 三個「愛」全部係 φιλέω，一節之內冇碰撞。
    但嗰節先係重點——耶穌轉咗用彼得個字。淨睇一節嘅話，
    最緊要嗰刻反而冇嘢顯示，仲會講錯（「呢節有 3 個唔同字」係假嘅）。

    命名鐵律（同 I-2b）：講「原文用咗唔同嘅字」呢個事實，
    **唔可以**寫成「譯錯」「漏咗」「意思唔同」。判斷交返俾讀者。
    """
    pr = q("""SELECT v_start, v_end FROM passages WHERE method=%s
             AND book_no=%s AND chapter=%s AND v_start<=%s AND v_end>=%s""",
           (SEG_METHOD, b, ch, v, v), True)
    v0, v1 = (pr[0], pr[1]) if pr else (max(1, v - 4), v + 4)

    pairs = q("SELECT s1,s2 FROM zh_pair WHERE zh=%s AND conf='high'", (zh,))
    rows = q("""SELECT w.verse, w.position, w.strong_no, w.surface, l.translit, l.original
                FROM words w LEFT JOIN lexicon l ON l.strong_no=w.strong_no
                WHERE w.book_no=%s AND w.chapter=%s AND w.verse BETWEEN %s AND %s
                ORDER BY w.verse, w.position""", (b, ch, v0, v1))
    present = {r[2] for r in rows}
    act = {x for s1, s2 in pairs if s1 in present and s2 in present for x in (s1, s2)}
    if not act:
        raise HTTPException(404, "呢段冇一譯多字")

    meta = {}
    for r in rows:
        if r[2] in act and r[2] not in meta:
            meta[r[2]] = {"strong": r[2], "translit": r[4], "orig": r[5]}
    for sn, m in meta.items():
        m["glosses"] = [g for g, in q("SELECT zh FROM zh_gloss WHERE strong_no=%s ORDER BY rk LIMIT 4", (sn,))]
        m["def_en"] = ((q("SELECT definition FROM lexicon WHERE strong_no=%s", (sn,), True) or [""])[0] or "")[:170]
        m["n_verses"] = q("SELECT COUNT(DISTINCT book_no,chapter,verse) FROM words WHERE strong_no=%s", (sn,), True)[0]

    # 逐節用邊個——呢個先係成個功能嘅重點
    usage = []
    for vv in range(v0, v1 + 1):
        t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), b, ch, vv), True)
        if not t or zh not in t[0]:
            continue
        used = [r[2] for r in rows if r[0] == vv and r[2] in act]
        if not used:
            continue
        usage.append({"v": vv, "n_zh": t[0].count(zh),
                      "strongs": used, "cur": vv == v,
                      "text": t[0][:110]})
    return {"zh": zh, "v_start": v0, "v_end": v1,
            "words": list(meta.values()), "usage": usage}


# 人手校正表。只收「統計同詞典兩邊都失效」嘅高頻核心詞——
# 實測頭 120 個高頻實詞入面得 11 個係咁，唔係一張要長期維護嘅大表。
# 點解要人手：G2316 θεός（神）statistics 出「基督」（f=0.21，低過門檻），
# 詞典首句係 "figuratively"（碎片）——兩邊都答唔到，但呢個字嘅意思冇任何爭議。
# 校正表排喺最前：人手核對過，權威高過統計。
GK_CORE_ZH = {
    "G2316": "神", "G3004": "說", "G444": "人", "G1492": "知道／看見",
    "G5100": "某人／某事", "G2424": "耶穌", "G2962": "主", "G3056": "道／話",
    "H3068": "耶和華", "H3069": "主耶和華", "H1": "父", "H4714": "埃及",
    "H3389": "耶路撒冷", "H3290": "雅各", "H3478": "以色列", "H430": "神",
}

# 英文包底同樣要一份**人手核過**嘅核心詞——lexicon 首句好多時係詞源義唔係語境義。
# 實例：G4151 πνεῦμα 首句係 "current of air"（風），但新約用嘅係「靈／聖靈」；
# 出咗街就係一個睇落好權威但明顯錯嘅註。呢批同 GK_CORE_ZH 覆蓋同一批高頻詞。
GK_CORE_EN = {
    "G2316": "God", "G3004": "to say", "G444": "human being", "G1492": "to know / see",
    "G5100": "someone / something", "G2424": "Jesus", "G2962": "Lord", "G3056": "word",
    "G4151": "spirit / Spirit", "G4561": "flesh", "G3551": "law", "G266": "sin",
    "G4143": "boat", "G1350": "net", "G5547": "Christ / Anointed One",
    "G3962": "father", "G2222": "life", "G1391": "glory", "G1515": "peace",
    "G5485": "grace", "G1343": "righteousness", "G2889": "world", "G3772": "heaven",
    "G2288": "death", "G5207": "son", "G4102": "faith", "G26": "love",
    "H3068": "the LORD (YHWH)", "H3069": "Lord GOD", "H1": "father", "H4714": "Egypt",
    "H3389": "Jerusalem", "H3290": "Jacob", "H3478": "Israel", "H430": "God",
    "H2617": "steadfast love", "H1697": "word / matter",
}

_ZHG = None


def zh_of_strong(strong):
    """Strong's → 中文詞（字級對齊，LM-7）。證據不足就回 None，唔亂猜。

    2026-08-20：zh_gloss 已由統計子字串改建喺 alignments（LM-7 六浪，212,219 條）
    之上，舊表留咗 zh_gloss_stat_bak。舊版嗰兩條門檻（f≥0.30 ＋ 候選字重疊）係
    專門遮統計噪音嘅補丁，而家兩條都唔啱用：
      ・f 唔可以做門檻——f 係「有幾多成譯做呢個詞」，譯法越多樣 f 越低。
        真對齊之下 σάρξ「肉體」f=0.298、χάρις「恩」f=0.276，用舊門檻反而濾走正解。
      ・f 高亦唔代表可信——rk=0 而 tot≤2 嘅有 5,821 個，全部 f 高但只係孤證。
    改用**絕對出現次數**：rk=0 且 n≥3（或 n≥2 而 f≥0.5，救罕見但唯一嘅譯法）。
    實測舊坑樣本全部翻正：υἱός 是神→兒子、ἄνθρωπος 耶穌→人、θεός 基督→神、
    περιπατέω 耶穌→行走、δίκτυον 網跟從了→網。
    """
    global _ZHG
    if _ZHG is None:
        _ZHG = {st: zh for st, zh in
                q("SELECT strong_no,zh FROM zh_gloss WHERE rk=0 "
                  "AND (n>=3 OR (n>=2 AND f>=0.5))")}
    return GK_CORE_ZH.get(strong) or _ZHG.get(strong)


# 詞典首句唔係定義而係詞源／修飾語嘅開頭——攞嚟做翻譯就係亂噏
# （G444 ἄνθρωπος「人」首句係 "from G3700"、G2316 θεός「神」係 "figuratively"）
_BAD_DEF = re.compile(r"^(from|of|figurative|properly|probably|prolong|akin|compare|"
                      r"perhaps|apparently|uncertain|a prim|primary|the same|see |cf)", re.I)


def en_of_strong(strong):
    """Strong's → 英文詞。人手核過嘅核心詞行先，其餘攞詞典首句。
    過唔到品質檢查就回 None——寧願淨顯示音譯，都好過畀個「from G3700」當翻譯。"""
    if strong in GK_CORE_EN:
        return GK_CORE_EN[strong]
    d = q("SELECT definition FROM lexicon WHERE strong_no=%s", (strong,), True)
    if not d or not d[0]:
        return None
    first = re.split(r"[;,(]", d[0].strip())[0].strip()
    first = re.sub(r'^(a|an|the)\s+', "", first).strip(' "')
    if not first or len(first) > 24 or _BAD_DEF.match(first) or re.search(r"G\d{2,}", first):
        return None
    return first



# ---------- ML-2：伺服器散文 i18n ----------
# 同前端一樣用 gettext 風格：**中文原文做 key**。理由一樣——
# 中文站 S() 係 identity，所以加 i18n **唔可能**整爛中文站；
# 英文查唔到就出返中文，難睇但唔會爛，兼且一眼睇得出仲差幾多。
#
# 帶變數嘅用 {} 具名格式：S("常被引用（{n} 條 cross-ref 指向）", n=xin)
_MSG_EN = {
    # 訊號燈
    "{n} 個舊約迴響（cross-ref 已確認）": "{n} Old Testament echoes (confirmed by cross-refs)",
    "{n} 個候選迴響（AI 偵測）": "{n} candidate echoes (algorithmic)",
    "中譯損耗偏高（全經第 {n} 百分位）": "High translation loss ({n}th percentile)",
    "譯本分歧偏高（全經第 {n} 百分位）": "High translation divergence ({n}th percentile)",
    "屬於一個對稱結構（AI 候選）": "Part of a chiastic structure (candidate)",
    "主題：{t}": "Theme: {t}",
    "常被引用（{n} 條 cross-ref 指向）": "Frequently cited ({n} cross-refs point here)",
    # 問題清單（教材三類）
    "本段出現嘅人物（{who}）各自係邊個？佢哋之間有咩關係？":
        "Who are the people in this passage ({who}), and how are they related?",
    "「{place}」係咩地方？嗰度有咩特別？":
        "What kind of place is “{place}”, and what is significant about it?",
    "本段嘅時間標記（{when}）指緊幾時？":
        "What point in time do the time markers ({when}) refer to?",
    "「{word}」喺本段出現咗 {n} 次。作者點解要重複？呢個重複想強調咩？":
        "“{word}” appears {n} times here. Why does the author repeat it, and what is being stressed?",
    "本段呼應緊舊約經文。第一世紀讀者聽到會諗起咩？呢個背景點改變你對本段嘅理解？":
        "This passage echoes the Old Testament. What would a first-century hearer recall, "
        "and how does that background change your reading?",
    "本段屬於一個對稱結構。點解作者將中心放喺嗰度？":
        "This passage forms a chiastic structure. Why does the author place the centre where it is?",
    "本段中譯損耗偏高。原文邊個字譯唔到出嚟？":
        "Translation loss is high here. Which word in the original doesn't carry over?",
    "本段譯本分歧偏高。各譯本喺邊度讀法唔同？":
        "Translations diverge here. Where do the readings split?",
    "本段開頭有轉折連接詞「{conj}」。作者點解喺呢度轉？同上一段係咩關係？":
        "The passage opens with the connective “{conj}”. Why the turn here, and how does it "
        "relate to what precedes?",
    "本段嘅中心思想係咩？": "What is the central idea of this passage?",
    "作者寫呢段嘅目的係咩？對當時受眾有咩意義？":
        "What was the author's purpose, and what would it have meant to the original audience?",
    # 錯誤／狀態
    "段落唔存在": "Passage not found",
    "經節唔存在": "Verse not found",
    "書卷唔存在": "Book not found",
    "job 唔存在": "Job not found",
    "要有關鍵字": "A keyword is required",
    "密碼錯誤": "Wrong passcode",
    "未支援語言：{lang}": "Unsupported language: {lang}",
    "今日開荒次數用完（每日 {n} 段）。": "Daily generation quota used up ({n} passages per day).",
}


def S(zh, **kw):
    """伺服器散文。中文站原樣，英文站查表，查唔到出返中文。"""
    out = _MSG_EN.get(zh, zh) if cur_lang() == "en" else zh
    return out.format(**kw) if kw else out


# 分段線索類型（教材八線索）。DB 存中文，但呢 6 個值本身就係一個**封閉詞彙表**，
# 功能上已經等於 ID——所以唔遷移（改 PK 值嘅風險換唔到任何好處），
# 改為讀取時映射顯示名。同 tradition／seg_basis 一樣嘅 pattern，
# 分別只係嗰邊嘅 ID 係 ASCII，呢邊嘅 ID 啱啱好係中文字。
CUE_LABEL = {
    "介詞": {"zh-HK": "介詞", "en": "Connective"},
    "時間": {"zh-HK": "時間", "en": "Time marker"},
    "地點": {"zh-HK": "地點", "en": "Place"},
    "人物": {"zh-HK": "人物", "en": "Person"},
    "對象": {"zh-HK": "對象", "en": "Addressee"},
    "對話": {"zh-HK": "對話", "en": "Speech"},
}


# 線索證據（介詞／時間）嘅英文。DB 存「γάρ 因為」——原文字 + 中文註。
# 呢兩類全庫加埋得 25 個唯一值（封閉集），所以直接對照，唔使遷移 DB、唔使 LLM。
# 其餘類型（人物／地點）嘅 evidence 係專名，另外由 entities 表處理。
CUE_EV_EN = {
    "δέ 但/然而": "δέ but / and", "γάρ 因為": "γάρ for", "οὖν 所以": "οὖν therefore",
    "ὅτι 因為": "ὅτι because / that", "εἰ 若": "εἰ if", "ἐάν 若": "ἐάν if",
    "ἀλλά 但是": "ἀλλά but", "τότε 那時": "τότε then", "διό 故此": "διό therefore",
    "ὥστε 以致": "ὥστε so that", "ἄρα 這樣看來": "ἄρα so then", "κἄν 縱使": "κἄν even if",
    "νῦν 現在": "νῦν now", "ἡμέρα 日": "ἡμέρα day", "ὥρα 時": "ὥρα hour",
    "כִּי 因為/當": "כִּי for / when", "אִם 若": "אִם if", "לֹא 不（否定轉折）": "לֹא not (negated turn)",
    "יוֹם 日": "יוֹם day", "שָׁנָה 年": "שָׁנָה year", "עַתָּה 現在": "עַתָּה now",
    "עֵת 時候": "עֵת time", "חֹדֶשׁ 月": "חֹדֶשׁ month", "יַעַן 因為": "יַעַן because",
    "לָכֵן 所以": "לָכֵן therefore",
    # 對象（第二人稱出入）——呢兩個係描述唔係原文字，所以整句換
    "第二人稱出現": "2nd person appears", "第二人稱消失": "2nd person drops out",
    # 對話動詞
    "אמר 說": "אמר to say", "λέγω 說": "λέγω to say", "דבר 講": "דבר to speak",
    "εἶπον 說": "εἶπον said", "ἀποκρίνομαι 回答": "ἀποκρίνομαι to answer",
    "φημί 說": "φημί to say",
}


_ENAME = None


def ename_en(zh):
    """中文專名 → 英文名（KJV 拼法行先）。entities 表本身兩個名都有，
    但 segment_cues.evidence 只存咗中文——所以要反查。全表得 2,900 幾個，
    一次載入記住，唔好逐個線索打 DB（一版查經頁有幾十個線索）。"""
    global _ENAME
    if _ENAME is None:
        _ENAME = {}
        for nz, nk, ne in q("""SELECT name_zh, name_kjv, name_en FROM entities
                               WHERE is_current=1 AND name_zh IS NOT NULL"""):
            if nz and (nk or ne):
                _ENAME.setdefault(nz, nk or ne)
    return _ENAME.get(zh)


def cue_ev(ev):
    if cur_lang() != "en" or not ev:
        return ev
    if ev in CUE_EV_EN:
        return CUE_EV_EN[ev]
    en = ename_en(ev)                      # 人物／地點：整個 evidence 就係個中文名
    if en:
        return en
    # 剩返嘅：剝走中文註，淨返原文字。寧願得個原文字，都好過喺英文介面出一串中文——
    # 後者係「未做」，前者係「做少咗」。剝到乜都冇就照出原值。
    stripped = re.sub(r"[\u4e00-\u9fff（）()／/、,]+", " ", ev).strip()
    return stripped or ev


def cue_row(ct, ev):
    """線索一行。`t` 保留原值（前端／驗證有 code 靠佢做判斷，唔可以郁），
    另外帶 `label` 做顯示——**唔可以**用 label 覆蓋 t，否則英文站
    `c["t"] == "介詞"` 呢類判斷會靜靜咁全部唔中。"""
    return {"t": ct, "e": cue_ev(ev), "label": (CUE_LABEL.get(ct) or {}).get(cur_lang()) or ct}


# ── BibleML（BML-14/15）────────────────────────────────────────────
# 增值層：信號由 bibleml_signals 表嚟，**掛咗唔可以拖冧讀經**——
# 所以整段包 try/except 吞晒，同 claudegram usage-log 同一條鐵律。
try:
    import bml_api_signals as _bml
except Exception:                        # noqa: BLE001
    _bml = None
_bml_warned = False


try:
    from bml_router import router as _bml_router
except Exception:                        # noqa: BLE001
    _bml_router = None


def _bml_lights(book_no, chapter, v1, v2):
    """BibleML 訊號燈，併入現有 signals 陣列（前端唔使改）。"""
    global _bml_warned
    if _bml is None:
        return []
    try:
        return _bml.passage_signals(book_no, chapter, v1, v2, lang=cur_lang())
    except Exception as e:               # noqa: BLE001
        if not _bml_warned:              # 只嘈一次，唔好浸死 log
            _bml_warned = True
            import traceback
            print(f"[BibleML] 信號讀取失敗（之後唔再報）: {e!r}")
            traceback.print_exc()
        return []


def signals_of(p):
    """§3.2 訊號分級：confirmed=實色（有 cross-ref 讀者投票背書）、candidate=空心（純演算法）

    p[5]=ac p[6]=acand p[7]=loss p[8]=chi p[9]=themes p[10]=xin p[11]=xt（可省）
    """
    ac, acand, loss, chi, themes, xin = p[5], p[6], p[7], p[8], p[9], p[10]
    xt = p[11] if len(p) > 11 else None
    out = []
    if ac:
        out.append({"k": "allusion", "level": "confirmed", "icon": "🔗",
                    "label": S("{n} 個舊約迴響（cross-ref 已確認）", n=ac), "n": ac})
    if acand:
        out.append({"k": "allusion", "level": "candidate", "icon": "🔗",
                    "label": S("{n} 個候選迴響（AI 偵測）", n=acand), "n": acand})
    if loss is not None and loss >= 80:
        out.append({"k": "loss", "level": "confirmed", "icon": "🌡️",
                    "label": S("中譯損耗偏高（全經第 {n} 百分位）", n=loss), "n": loss})
    if xt is not None and xt >= 90:
        out.append({"k": "xt", "level": "confirmed", "icon": "🔀",
                    "label": S("譯本分歧偏高（全經第 {n} 百分位）", n=xt), "n": xt})
    if chi:
        out.append({"k": "chiasm", "level": "candidate", "icon": "🔄",
                    "label": S("屬於一個對稱結構（AI 候選）"), "n": chi})
    if themes:
        out.append({"k": "theme", "level": "candidate", "icon": "🏷️",
                    "label": S("主題：{t}", t="·".join(theme_label(x) for x in (themes or "").split("·") if x))})
    if xin and xin >= 25:
        out.append({"k": "xref", "level": "confirmed", "icon": "📊",
                    "label": S("常被引用（{n} 條 cross-ref 指向）", n=xin), "n": xin})
    return out


# XT 譯本顯示名。部署只 copy app.py，所以登記冊寫喺呢度，唔 import tools/。
XT_UI = {
    "cut": ("和合本（繁）", "CUV Traditional", "zh"),
    "cus": ("和合本（簡）", "CUV Simplified", "zh"),
    "chiunl": ("文理和合本", "CUV Wenli", "zh"),
    "kjv": ("KJV", "KJV", "en"),
    "web": ("WEB", "WEB", "en"),
    "asv": ("ASV", "ASV (1901)", "en"),
    "ylt": ("YLT", "Young's Literal", "en"),
    "darby": ("Darby", "Darby", "en"),
    "bbe": ("BBE", "Bible in Basic English", "en"),
    "webster": ("Webster", "Webster (1833)", "en"),
    "sblgnt": ("希臘原文 SBLGNT", "SBLGNT", "orig"),
    "wlc": ("希伯來原文 WLC", "WLC", "orig"),
    "lxx": ("七十士譯本 LXX", "LXX", "orig"),
}
XT_BANNED = (
    "NIV", "ESV", "NASB", "NASV", "NKJV", "NLT", "CSB", "NRSV", "RSV",
    "GNB", "CEV", "AMP", "Amplified", "NAB", "NJB",
    "新譯本", "思高", "呂振中", "和合本修訂", "現代中文譯本", "恢復本",
    "CNV", "RCUV", "CUNP",
)
# 方差計算入面嘅譯本（cus 係同一譯本、lxx 係另一文本傳統）
XT_SCORE_KEYS = ("cut", "chiunl", "kjv", "web", "asv", "ylt", "darby", "bbe", "webster")


def xt_name(k, lang=None):
    lang = lang or cur_lang()
    m = XT_UI.get(k)
    if not m:
        return k
    return m[1] if lang == "en" else m[0]


def _xt_tokens(t):
    """英文按空白切；中文冇可靠詞界就按字。"""
    t = (t or "").strip()
    if not t:
        return []
    if " " in t or len(t.split()) > 3:
        return t.split()
    return list(t)


def xt_highlight(texts):
    """同一語言兩份譯文，用 difflib 標出唔同嘅 token。冇對齊就淨出原文。

    ⚠️ cus（和合本簡）同 cut 係**同一譯本**只係繁簡轉換——唔可以入對比，
    否則成句標黃，用家會以為「繁簡都係譯本分歧」（2026-08 用戶報告）。
    """
    import difflib
    by = {}
    for k, t in texts.items():
        if k == "cus":
            continue
        g = (XT_UI.get(k) or (None, None, "x"))[2]
        if g in ("zh", "en") and t:
            by.setdefault(g, []).append((k, t))
    best = None
    for g, items in by.items():
        if len(items) < 2:
            continue
        # 揀「差異字數」最大嗰對
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                wa, wb = _xt_tokens(items[i][1]), _xt_tokens(items[j][1])
                sm = difflib.SequenceMatcher(None, wa, wb)
                ndiff = sum(max(n1, n2) for tag, i1, i2, j1, j2 in sm.get_opcodes()
                            if tag != "equal" for n1, n2 in ((i2 - i1, j2 - j1),))
                if best is None or ndiff > best[0]:
                    best = (ndiff, items[i], items[j], wa, wb, sm)
    if not best:
        return {}
    (_, (ka, ta), (kb, tb), wa, wb, sm) = best
    def toks(which):
        out = []
        seq = wa if which == "a" else wb
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            lo, hi = (i1, i2) if which == "a" else (j1, j2)
            for w in seq[lo:hi]:
                out.append({"w": w, "d": tag != "equal"})
        return out
    return {ka: toks("a"), kb: toks("b")}


def xt_verse_payload(b, ch, v):
    """經文卡／訊號燈面板共用。欄未建就當冇方差。"""
    try:
        vm = q("SELECT xt_var, xt_var_pct FROM verse_metrics "
               "WHERE book_no=%s AND chapter=%s AND verse=%s", (b, ch, v), True)
    except Exception:
        vm = None
    texts = {t: x for t, x in
             q("SELECT translation,text FROM verses WHERE book_no=%s AND chapter=%s AND verse=%s",
               (b, ch, v))}
    show = {k: texts[k] for k in XT_UI
            if k in texts and (texts[k] or "").strip() and texts[k].strip() != "[]"}
    # 分歧並排：cut 在就唔並列 cus——同一譯本、只係繁簡，並列會成片假黃標。
    if "cut" in show and "cus" in show:
        show = {k: t for k, t in show.items() if k != "cus"}
    return {
        "xt_var": (round(float(vm[0]), 4) if vm and vm[0] is not None else None),
        "xt_var_pct": (int(vm[1]) if vm and vm[1] is not None else None),
        "xt_high": bool(vm and vm[1] is not None and vm[1] >= 90),
        "xt_texts": show,
        "xt_hl": xt_highlight({k: show[k] for k in show if (XT_UI.get(k) or (0, 0, ""))[2] in ("zh", "en")}),
    }


def xt_passage_verses(b, ch, v0, v1, limit=12):
    try:
        rows = q("""SELECT verse, xt_var_pct FROM verse_metrics
                    WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s
                      AND xt_var_pct IS NOT NULL
                    ORDER BY xt_var_pct DESC""", (b, ch, v0, v1))
    except Exception:
        return []
    out = []
    for v, p in rows:
        if p is None:
            continue
        item = {"v": v, "xt_var_pct": int(p), **xt_verse_payload(b, ch, v)}
        out.append(item)
        if len(out) >= limit:
            break
    return out


@app.get(
    "/api/translations",
    summary="List available Bible translations",
    description="""Returns the codes accepted by the `trans` parameter elsewhere.
Each item has `k` (code), `n` (display name), `g` (language group) and `c` (coverage).

Chinese: `cut` (Chinese Union, traditional \u2014 the default), `cus` (simplified),
`chiunl` (Wenli). English: `kjv`, `web`, `asv`, `ylt`, `darby`, `bbe`, `webster`.
Original language: `sblgnt` (Greek New Testament).""")
def translations_list():
    """讀經選單／經文卡譯本名。DB 有嘅先出。"""
    have = {t for t, in q("SELECT DISTINCT translation FROM verses")}
    lang = cur_lang()
    items = []
    for k, (zh, en, g) in XT_UI.items():
        if k not in have:
            continue
        items.append({"k": k, "n": en if lang == "en" else zh, "g": g,
                      "c": "NT" if k == "sblgnt" else ("OT" if k in ("wlc", "lxx") else "all")})
    return {"items": items}


@app.get(
    "/api/passage/{pid}/cues",
    summary="Per-verse segmentation cues for a passage",
    description="""Discourse cues for every verse in the passage, extracted from the
morphology of the original text. These are the observable markers used to decide
where a passage begins and ends.

`cues` is keyed by verse number (as a string; verses with no cue are simply
absent). Each entry has:
- `t` — cue type. A stable identifier, always in Chinese regardless of site
  language. Branch on this.
- `label` — display name, localised: Connective, Time marker, Place, Person,
  Addressee, Speech. Never branch on this; it changes with language.
- `e` — the evidence itself, e.g. the Greek connective with its gloss.

Cue types are 介詞 (connective), 時間 (time marker), 地點 (place), 人物
(person), 對象 (addressee) and 對話 (speech).""")
def passage_cues(pid: Annotated[int, Path(description=PID_D)]):
    """I-6：本段每一節有咩分段線索（教材八線索，原文形態學抽取）"""
    p = q("SELECT book_no,chapter,v_start,v_end FROM passages WHERE passage_id=%s", (pid,), True)
    if not p:
        raise HTTPException(404, S("段落唔存在"))
    rows = q("""SELECT verse,cue_type,evidence FROM segment_cues
                WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s
                ORDER BY verse""", (p[0], p[1], p[2], p[3]))
    out = {}
    for v, ct, ev in rows:
        out.setdefault(v, []).append(cue_row(ct, ev))
    return {"passage_id": pid, "cues": out}


# ════════ XR-0／XR-1：連繫全貌 + 導讀證據 ════════
# 設計鐵律（planning#110 XR-0）：**全貌 ≠ 全列表**。
#   344 條逐條列，兩樣都得唔到——冇人讀得晒（唔係全數據），亦睇唔出形狀（唔係全貌）。
#   所以：全部連繫上 `arcs` 畫圖（一條不漏）、`dist` 做卷/章 zoom、`top` 只係**導讀入口**。
#   排序係導航，唔係刪減——任何一條連繫都經「睇全部」或者弧線圖到得返。

_CAL = {}


def calib(k):
    """校準分佈（tools/build_xref_calib.py 預先掃全部 cross-ref 算出）。"""
    if k not in _CAL:
        r = q("SELECT v FROM calib WHERE k=%s", (k,), True)
        _CAL[k] = json.loads(r[0]) if r else None
    return _CAL[k]


def pct_of(val, key):
    """喺同類連繫嘅分佈入面排第幾百分位。

    讀者見到「cos 0.42」冇感覺；要答「呢條連繫算唔算近」，
    只有同**其他 cross-ref** 比先有意思。votes 同理（全經中位數得 3 票）。
    """
    bps = calib(key)
    if not bps:
        return None
    return int(min(100, np.searchsorted(np.array(bps), val)))


_STOP = None
_DF = None


def strong_df():
    """Strong's 文檔頻率 + 功能詞黑名單（df > 3% 節）。

    兩段共用 καί（和）冇任何意義，共用 σάρξ（肉體）先係真呼應——
    所以共用詞證據一定要按罕見度排，兼濾走虛詞。
    """
    global _STOP, _DF
    if _DF is None:
        _DF = {s: d for s, d in q("SELECT strong_no,df FROM strong_df")}
        n = q("SELECT COUNT(DISTINCT book_no,chapter,verse) FROM words", (), True)[0] or 31154
        # 門檻實測校準：1.3%（≈400 節）——
        #   出：εἰ「若」460、διά「藉」599、Ἰησοῦς 878（成本聖經周圍都係，講咗等於冇講）
        #   入：πνεῦμα「靈」344、νόμος「律法」154、σάρξ「肉體」126（羅 8 真正嘅關鍵詞）
        # 再寬就會出返虛詞，再窄就殺埋有意思嘅字。
        _STOP = {s for s, d in _DF.items() if d > n * 0.013}
    return _DF, _STOP


_PIDX = None


def pass_index():
    """(卷,章) → [(v0,v1,passage_id,top_themes)]，用嚟由節反查段落主題。"""
    global _PIDX
    if _PIDX is None:
        _PIDX = {}
        for pid, b, c, v0, v1, th in q("SELECT passage_id,book_no,chapter,v_start,v_end,top_themes "
                                       "FROM passages WHERE method=%s", (SEG_METHOD,)):
            _PIDX.setdefault((b, c), []).append((v0, v1, pid, th))
    return _PIDX


# 主題名（sys02_theme.json 係中文）。8 個，封閉集——同 cue_type 一樣，
# 中文值本身就係 ID，唔遷移，讀取時映射。
# ⚠️ 只映射**顯示**：themes_of() 回嘅集合仍然係中文，因為主題交集、
# passages.top_themes 比對全部靠嗰個值。改咗就會靜靜咁全部對唔上。
THEME_EN = {
    "聖靈": "Holy Spirit", "國度": "Kingdom", "約": "Covenant",
    "羔羊救贖": "Lamb & Redemption", "律法": "Law", "信心": "Faith",
    "審判": "Judgement", "憐憫慈愛": "Mercy & Steadfast Love",
    "復活與盼望": "Resurrection & Hope", "苦難與哀告": "Suffering & Lament",
    "聖殿與同在": "Temple & Presence", "智慧與敬畏": "Wisdom & Fear of God",
    "禱告與敬拜": "Prayer & Worship", "跟隨與呼召": "Calling & Discipleship",
}


# 文體（books.genre）。6 個值，封閉集——同 cue_type／theme 一樣，讀取時映射。
GENRE_EN = {
    "記敘": "Narrative", "律法": "Law", "詩歌智慧": "Poetry & Wisdom",
    "先知": "Prophecy", "啟示": "Apocalyptic", "論說": "Discourse",
}


def genre_label(g):
    return (GENRE_EN.get(g) or g) if cur_lang() == "en" else g


def theme_label(t):
    return (THEME_EN.get(t) or t) if cur_lang() == "en" else t


def themes_of(b, c, v):
    for v0, v1, _pid, th in pass_index().get((b, c), ()):
        if v0 <= v <= v1:
            return set((th or "").split("·")) - {""}
    return set()


def shared_words(src, tgt, k=3):
    """兩段共用嘅原文詞（按罕見度排，最多 k 個）。

    ⚠️ 呢條證據**經常係空**——而且唔係 bug：
    希伯來文（H）同希臘文（G）嘅 Strong's 永遠唔會重疊，所以跨約連繫必然零共用詞；
    就算同約，好多真連繫（羅 8 ↔ 林後 5:17）本身就係神學呼應，字面唔撞。
    寧願咩都唔講，都好過砌一堆虛詞扮有證據。真正嘅「點解有關」係 XR-2 嘅工作。
    """
    DF, STOP = strong_df()
    sb, sc, sv = src
    tb, tc, tv0, tv1 = tgt
    a = {r[0] for r in q("SELECT DISTINCT strong_no FROM words "
                         "WHERE book_no=%s AND chapter=%s AND verse=%s", (sb, sc, sv)) if r[0]}
    if not a:
        return []
    bs = {r[0] for r in q("SELECT DISTINCT strong_no FROM words WHERE book_no=%s AND chapter=%s "
                          "AND verse BETWEEN %s AND %s", (tb, tc, tv0, tv1)) if r[0]}
    common = sorted((a & bs) - STOP, key=lambda s: DF.get(s, 0))[:k]
    if not common:
        return []
    ph = ",".join(["%s"] * len(common))
    lex = {s: (o, t) for s, o, t in q(f"SELECT strong_no,original,translit FROM lexicon "
                                      f"WHERE strong_no IN ({ph})", tuple(common))}
    gl = {}
    # ⚠️ zh_gloss.rk 係 **0-based**（rk=0 先係最常用譯法）。
    # 用 rk=1 攞到嘅係第二義項——σάρξ 會變「肉」唔係「肉體」、πνεῦμα 變「聖」唔係「靈」。
    # 2026-08-20：表已改建喺 alignments 上，門檻由 f>=0.35 換成 n（絕對次數）——
    # 見 zh_of_strong() docstring：f 會被譯法多樣性拉低，濾走 σάρξ／χάρις 呢類正解。
    # 證據不足就唔出中文，淨顯示原文＋音譯——寧願少講。
    for s, z in q(f"SELECT strong_no,zh FROM zh_gloss WHERE rk=0 "
                  f"AND (n>=3 OR (n>=2 AND f>=0.5)) "
                  f"AND strong_no IN ({ph})", tuple(common)):
        gl[s] = z
    # 英文站唔可以出 zh_gloss（嗰個係中文對齊統計）——出咗就係喺英文介面貼中文註。
    # 改行 en_of_strong（人手核過嘅核心詞行先，其餘詞典首句）。
    _en = cur_lang() == "en"
    return [{"strong": s, "orig": lex.get(s, ("", ""))[0], "translit": lex.get(s, ("", ""))[1],
             "zh": (en_of_strong(s) if _en else gl.get(s)), "df": DF.get(s, 0)} for s in common]


def link_score(votes, cos, n_theme):
    """導讀排序分（0-1）。三個獨立訊號加權，唔用乘積——

    乘積會令任何一項為 0 嘅連繫直接歸零（主題覆蓋率得 24%，會誤殺），
    加權和至少令「人夠多認同」或者「語義夠近」單獨都企得住。
    """
    vp = (pct_of(votes, "xref_vote_pct") or 0) / 100
    cp = (pct_of(cos, "xref_cos_pct") or 0) / 100 if cos is not None else 0
    return round(0.45 * vp + 0.40 * cp + 0.15 * min(1, n_theme / 2), 4)


@app.get(
    "/api/passage/{pid}/xrefs",
    summary="Cross-references pointing to a passage, in three levels",
    description="""Verses elsewhere in the Bible that reference this passage. A passage can
attract several hundred links, so the response is layered rather than flat:

- `arcs` — **every** link, no exceptions, as compact arrays
  `[from_book, from_chapter, from_verse, to_verse, votes]`. For drawing the
  overall shape.
- `dist` — grouped by book, then by chapter (`n`, `votes`, `chs[]`). A grouping,
  not a filter: the counts sum to `total`.
- `top` and `items` — readable entries. `top` is ranked by a composite of vote
  percentile, semantic similarity and shared themes, and is meant as an entry
  point for reading. `items` is the plain vote-ordered page controlled by
  `limit` and `offset`.

Ranking is navigation, not selection — every link stays reachable through `arcs`
or by paging, so do not describe `top` as "the" cross-references.

`votes` come from openbible.info crowd voting (how many readers endorsed the
link); negative votes are already excluded, as are self-references from inside
the passage. `note` on a `top` entry is an AI-written reading note;
`note_versions` and `note_viewing_ver` say which version is shown.

For the evidence behind any single link, call `/api/link/evidence`.""")
def passage_xrefs(pid: Annotated[int, Path(description=PID_D)],
                  limit: Annotated[int, Query(
                      description="Maximum entries in `items`. Default 60. Does not "
                                  "affect `arcs`, which is always complete.")] = 60,
                  top: Annotated[int, Query(
                      description="Maximum entries in the composite-ranked `top` list. "
                                  "Default 5.")] = 5,
                  offset: Annotated[int, Query(
                      description="Offset into `items` for paging. Default 0.")] = 0,
                  ver: Annotated[int, Query(
                      description="Prompt version of the AI reading notes to attach. "
                                  "Omit for the latest.")] = None):
    """指向本段嘅 cross-reference——三層呈現。

    Level 0  `arcs`  全部連繫（一條不漏）畫弧線圖，睇形狀唔係逐條讀
    Level 1  `dist`  卷 → 章分佈，撳落去 zoom（分組，唔係篩選；總和 = total）
    Level 2  `top` / `items` 條目 + 證據行

    票數嚟自 openbible.info 群眾投票（幾多讀者認同呢條連繫），負票已濾走。
    """
    p = q("SELECT book_no,chapter,v_start,v_end,top_themes FROM passages WHERE passage_id=%s", (pid,), True)
    if not p:
        raise HTTPException(404, S("段落唔存在"))
    b, ch, v0, v1, tgt_themes = p
    tgt_themes = set((tgt_themes or "").split("·")) - {""}
    # 排除段內自我引用：羅 8:5 → 羅 8:1-11 唔算「其他經文指向本段」，
    # 但複合排序會將佢哋推上頂（同段文字必然語義最近），成個 top 變晒自己引自己。
    rows = q("""SELECT from_book, from_ch, from_v, to_v, votes FROM cross_refs
                WHERE to_book=%s AND to_ch=%s AND to_v BETWEEN %s AND %s AND votes > 0
                  AND NOT (from_book=%s AND from_ch=%s AND from_v BETWEEN %s AND %s)
                ORDER BY votes DESC, from_book, from_ch, from_v""",
             (b, ch, v0, v1, b, ch, v0, v1))

    # ── Level 0：全部連繫，compact array（344 條 × 5 個數 ≈ 8KB，畫圖夠用）──
    arcs = [[fb, fc, fv, tv, vo] for fb, fc, fv, tv, vo in rows]

    # ── Level 1：卷 → 章分佈（zoom 用，總和 = total）──
    bydist = {}
    for fb, fc, fv, tv, vo in rows:
        # `zh` 保留原樣（有 code 靠佢做 key），另外帶 `name` 做顯示——
        # 同 cue 嘅 t/label 一樣嘅分工：識別用一個欄，顯示用另一個。
        d = bydist.setdefault(fb, {"b": fb, "zh": BOOKS[fb]["zh"], "name": book_name(fb),
                                   "t": BOOKS[fb]["t"],
                                   "n": 0, "votes": 0, "chs": {}})
        d["n"] += 1
        d["votes"] += vo
        d["chs"][fc] = d["chs"].get(fc, 0) + 1
    dist = sorted(bydist.values(), key=lambda x: -x["n"])
    for d in dist:
        d["chs"] = [{"c": c, "n": n} for c, n in sorted(d["chs"].items())]

    # ── 複合排序：votes 百分位 × 語義百分位 × 主題交集 ──
    scored = []
    for fb, fc, fv, tv, vo in rows:
        i, j = IDX.get((fb, fc, fv)), IDX.get((b, ch, tv))
        cos = float(E[i] @ E[j]) if (i is not None and j is not None) else None
        nth = len(themes_of(fb, fc, fv) & tgt_themes) if tgt_themes else 0
        scored.append((link_score(vo, cos, nth), fb, fc, fv, tv, vo, cos, nth))
    scored.sort(key=lambda x: -x[0])

    def texts_of(keys):
        if not keys:
            return {}
        ph = " OR ".join(["(book_no=%s AND chapter=%s AND verse=%s)"] * len(keys))
        flat = [x for k in keys for x in k]
        return {(a1, a2, a3): t for a1, a2, a3, t in
                q(f"SELECT book_no,chapter,verse,text FROM verses "
                  f"WHERE translation=%s AND ({ph})", tuple([disp_tr()] + flat))}

    # ── 導讀入口：top N 帶證據行（唔係 filter——全部仍然喺 arcs / items）──
    tp = scored[:top]
    tx = texts_of([(x[1], x[2], x[3]) for x in tp])
    # XR-2：預生成嘅一句解釋（AI 撮要——同讀者投票訊號分開展示，唔可以混做同一級證據）
    # 版本：指定就讀指定嗰版，冇指定就最新未退役（見 link_note_cur_ver）
    _lv = link_note_cur_ver(pid, ver=ver)
    notes = {(a1, a2, a3): n for a1, a2, a3, n in
             q("""SELECT from_book,from_ch,from_v,note FROM link_notes
                    WHERE passage_id=%s AND lang=%s AND note_ver=%s""",
               (pid, cur_lang(), _lv))} if _lv else {}
    tops = []
    for sc, fb, fc, fv, tv, vo, cos, nth in tp:
        tops.append({
            "ref": f"{book_name(fb)} {fc}:{fv}", "b": fb, "c": fc, "v": fv, "to_v": tv,
            "votes": vo, "score": sc, "text": (tx.get((fb, fc, fv)) or "")[:110],
            "note": notes.get((fb, fc, fv)),
            "ev": {"words": shared_words((fb, fc, fv), (b, ch, v0, v1)),
                   "themes": [theme_label(x) for x in sorted(themes_of(fb, fc, fv) & tgt_themes)],
                   "cos": round(cos, 4) if cos is not None else None,
                   "cos_pct": pct_of(cos, "xref_cos_pct") if cos is not None else None,
                   "vote_pct": pct_of(vo, "xref_vote_pct")}})

    # ── 完整列表（分頁，一條都唔篩走）──
    page = rows[offset:offset + limit]
    px = texts_of([(x[0], x[1], x[2]) for x in page])
    items = [{"ref": f"{book_name(fb)} {fc}:{fv}", "b": fb, "c": fc, "v": fv, "to_v": tv,
              "votes": vo, "text": (px.get((fb, fc, fv)) or "")[:90]}
             for fb, fc, fv, tv, vo in page]

    return {"passage_id": pid, "ref": f"{book_name(b)} {ch}:{v0}-{v1}",
            # 版本清單畀「常被引用」面板畫版本列（同其他面板一致，跟住內容出）
            "note_versions": link_note_versions(pid), "note_viewing_ver": _lv,
            "b": b, "c": ch, "v_start": v0, "v_end": v1,
            "total": len(rows), "shown": len(items), "offset": offset,
            "dist": dist, "arcs": arcs, "top": tops, "items": items,
            # 前端要分得出「未有解釋」係邊種未：未撳過 AI點講（叫佢去撳），
            # 定係撳過但當時仲未併入連繫解釋（舊記錄，重生成先有）。
            "has_ai": bool(q("SELECT 1 FROM passage_ai WHERE passage_id=%s AND retired=0 AND citations_ok=1 LIMIT 1",
                             (pid,), True))}


@app.get(
    "/api/link/evidence",
    summary="Evidence behind a single cross-reference link",
    description="""The detail for one link out of `/api/passage/{pid}/xrefs`, fetched on
demand rather than bundled, because a passage can have hundreds of links.

Identify the link by its source verse (`fb`, `fc`, `fv`) and the target passage
(`pid`); all four come straight from the `arcs` or `items` entries.

Response: the source verse `text`, the `to_v` it points at, its `votes`, an AI
`note` if one has been generated, and `ev`:
- `words` — original-language words shared by both sides, rarest first. Function
  words are filtered out: two passages sharing καί means nothing, sharing σάρξ
  is real evidence.
- `themes` — themes shared with the target passage
- `cos` and `cos_pct` — semantic similarity, and its percentile among all
  cross-references
- `vote_pct` — the vote count's percentile

Prefer the percentiles when reporting: "cos 0.42" is meaningless alone, "83rd
percentile among cross-references" answers whether the link is a close one.""")
def link_evidence(fb: Annotated[int, Query(
                      description="Source verse book number, 1-66.")],
                  fc: Annotated[int, Query(description="Source verse chapter.")],
                  fv: Annotated[int, Query(description="Source verse number.")],
                  pid: Annotated[int, Query(
                      description="Target passage ID — the passage the link points at.")]):
    """單一條連繫嘅證據（Level 2 按需攞）。"""
    p = q("SELECT book_no,chapter,v_start,v_end,top_themes FROM passages WHERE passage_id=%s", (pid,), True)
    if not p:
        raise HTTPException(404, S("段落唔存在"))
    b, ch, v0, v1, th = p
    tgt_themes = set((th or "").split("·")) - {""}
    r = q("""SELECT to_v,votes FROM cross_refs WHERE from_book=%s AND from_ch=%s AND from_v=%s
             AND to_book=%s AND to_ch=%s AND to_v BETWEEN %s AND %s AND votes>0
             ORDER BY votes DESC""", (fb, fc, fv, b, ch, v0, v1), True)
    tv, vo = (r[0], r[1]) if r else (v0, 0)
    i, j = IDX.get((fb, fc, fv)), IDX.get((b, ch, tv))
    cos = float(E[i] @ E[j]) if (i is not None and j is not None) else None
    src_t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), fb, fc, fv), True)
    _lv = link_note_cur_ver(pid)
    nt = q("""SELECT note FROM link_notes WHERE passage_id=%s AND from_book=%s AND from_ch=%s
              AND from_v=%s AND lang=%s AND note_ver=%s""",
           (pid, fb, fc, fv, cur_lang(), _lv), True) if _lv else None
    return {"ref": f"{book_name(fb)} {fc}:{fv}", "b": fb, "c": fc, "v": fv, "to_v": tv,
            "votes": vo, "text": src_t[0] if src_t else "", "note": nt[0] if nt else None,
            "ev": {"words": shared_words((fb, fc, fv), (b, ch, v0, v1)),
                   "themes": [theme_label(x) for x in sorted(themes_of(fb, fc, fv) & tgt_themes)],
                   "cos": round(cos, 4) if cos is not None else None,
                   "cos_pct": pct_of(cos, "xref_cos_pct") if cos is not None else None,
                   "vote_pct": pct_of(vo, "xref_vote_pct")}}


@app.get(
    "/api/passage/{pid}/signals",
    summary="What is notable about a passage, at a glance",
    description="""A summary of the passage's noteworthy features — what to look at before
reading it closely.

`signals[]` entries carry `k` (kind identifier, stable), `level`
(`confirmed` or `candidate`), `icon`, `label` (localised, human-readable) and
`n`. Kinds are `allusion` (echoes of earlier scripture), `xt` (translations
disagree here), `xref` (cross-reference density), `chiasm` (detected chiastic
structure), `theme`, and `loss` (wording that the translation could not fully
carry over). Branch on `k` and `level`, not on `label`.

Returned when applicable:
- `xt[]` — verses whose translations diverge unusually much (`xt_var_pct`, the
  percentile, at 90 or above), with the competing renderings themselves in
  `xt_texts` keyed by translation code, plus `divergence[]` notes explaining
  what the disagreement is about when AI content exists.
- `chiasm` — the detected structure with its `units`, `z` score and `lift`.

`ai_versions` and `ai_viewing_ver` describe the AI content available for this
passage; pass `ver` to view an older one.""")
def passage_signals(pid: Annotated[int, Path(description=PID_D)],
                    ver: Annotated[int, Query(description=VER_D)] = None):
    # ver＝「舊版 AI 點講」揀咗嘅版本。呢個面板入面嘅 AI 成分係
    # 譯本分歧嘅 divergence_notes（出自 passage_ai content），所以跟得到版本。
    try:
        p = q("SELECT passage_id,v_start,v_end,n_verses,title_auto,n_allusions_confirmed,"
              "n_allusions_candidate,loss_pct,chiasm_id,top_themes,xref_in_count,xt_var_pct "
              "FROM passages WHERE passage_id=%s", (pid,), True)
    except Exception:
        p = q("SELECT passage_id,v_start,v_end,n_verses,title_auto,n_allusions_confirmed,"
              "n_allusions_candidate,loss_pct,chiasm_id,top_themes,xref_in_count "
              "FROM passages WHERE passage_id=%s", (pid,), True)
    if not p:
        raise HTTPException(404, S("段落唔存在"))
    meta = q("SELECT book_no,chapter,v_start,v_end FROM passages WHERE passage_id=%s", (pid,), True)
    b, ch, v0, v1 = meta
    out = {"passage_id": pid, "ref": f"{book_name(b)} {ch}:{v0}-{v1}", "signals": signals_of(p)}
    if len(p) > 11 and p[11] is not None and p[11] >= 90:
        xts = [x for x in xt_passage_verses(b, ch, v0, v1) if (x.get("xt_var_pct") or 0) >= 90]
        cached = ai_cached(pid, ver=ver)
        notes = ((cached or {}).get("content") or {}).get("divergence_notes") or []
        byv = {}
        for n in notes:
            try:
                byv.setdefault(int(n.get("v")), []).append(n)
            except Exception:
                pass
        for item in xts:
            item["divergence"] = byv.get(item["v"], [])
        out["xt"] = xts
    if p[8]:
        cm = q("SELECT ref,z,lift,n_units,units FROM chiasms WHERE chiasm_id=%s", (p[8],), True)
        if cm:
            out["chiasm"] = {"ref": cm[0], "z": cm[1], "lift": cm[2], "n": cm[3],
                             "units": json.loads(cm[4])}
    # 版本清單跟住出——面板要就地畫版本列，唔想為咗個清單再打多次 API
    out["ai_versions"] = ai_versions(pid)
    out["ai_viewing_ver"] = ver
    return out


@app.get(
    "/api/passage/{pid}/allusions",
    summary="Echoes of earlier scripture in a passage",
    description="""Places where this passage echoes earlier scripture, in three tiers of
evidence — the tier is the point, so always report it:

- `confirmed` — established by scanning the original texts themselves (Greek New
  Testament against the Septuagint). Always returned in full, never truncated by
  `limit`, so the count always matches what you can see.
- `strong` — a `triple` anchor (three independent witnesses agree) but not
  confirmed by the original-text scan.
- `candidate` — semantic similarity only. Frequently a shared theme rather than
  a real quotation; treat accordingly.

`n_confirmed`, `n_strong` and `n_candidate` are the true totals;
`n_shown_candidate` is how many survived `limit`.

Each item: `ref`, `b`/`c`/`v`, a truncated `text`, `cos` with its percentile
`cos_pct`, `from` (which verse of this passage echoes it), `anchor` and `level`.
`clusters[]` groups the items by source book for an overview. `ai_note` appears
on an item when AI commentary was generated for it, and `ai_gloss` maps original
words to their Chinese renderings.""")
def passage_allusions(pid: Annotated[int, Path(description=PID_D)],
                      limit: Annotated[int, Query(
                          description="Maximum entries in `strong` and in `candidate` "
                                      "each. Default 12. `confirmed` is never "
                                      "truncated.")] = 12,
                      ver: Annotated[int, Query(description=VER_D)] = None):
    # ver＝舊版 AI。迴響面板嘅逐條註解出自 passage_ai content 嘅 allusion_notes。
    m = q("SELECT book_no,chapter,v_start,v_end FROM passages WHERE passage_id=%s", (pid,), True)
    if not m:
        raise HTTPException(404, S("段落唔存在"))
    b, ch, v0, v1 = m
    # ⚠️ 一定要同訊號燈個數字**同一個來源**（allusions 表）。
    # 舊版係另一套演算法：用和合本中文 embedding 攞 top-N，再喺入面標邊啲有 cross-ref。
    # 結果晶片講「2 個已確認」（原文 SBLGNT×LXX 掃描），面板 top-N 撈唔到嗰條就少咗一條，
    # 用家撳入去搵唔到係邊兩筆（2026-08-10 羅 8:33-36）。而家數字同內容同源，冇得唔一致。
    anch = {}
    for ab, ac, av, lvl in q("""SELECT a_book,a_chapter,a_verse,level FROM verse_anchors
             WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s
             AND level IN ('triple','double')""", (b, ch, v0, v1)):
        if anch.get((ab, ac, av)) != "triple":
            anch[(ab, ac, av)] = lvl
    rows = q("""SELECT nt_ch,nt_v,ot_book,ot_ch,ot_v,cos,confirmed FROM allusions
                WHERE passage_id=%s ORDER BY confirmed DESC, cos DESC""", (pid,))
    conf, strong, cand = [], [], []
    for nc, nv, ob, oc, ov, cs, ok in rows:
        t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), ob, oc, ov), True)
        item = {"ref": f"{book_name(ob)} {oc}:{ov}", "b": ob, "c": oc, "v": ov,
                "text": (t[0] if t else "")[:110], "cos": round(float(cs), 4),
                "cos_pct": pct_of(float(cs), "xref_cos_pct"),
                "from": f"{ch}:{nv}", "anchor": anch.get((ob, oc, ov))}
        if ok:
            item["level"] = "confirmed"; conf.append(item)
        elif anch.get((ob, oc, ov)) == "triple":
            item["level"] = "strong"; strong.append(item)
        else:
            item["level"] = "candidate"; cand.append(item)
    # 已確認嗰批**全部出晒**（數字話幾多就見到幾多），候選先截斷
    strong, cand = strong[:limit], cand[:limit]
    allitems = conf + strong + cand
    # AI 迴響解釋（2026-08-12 用戶要求）：同一次生成出嘅，掛返落每一條迴響。
    # 冇生成過就冇 ai_note——面板唔畫，唔會出空位。
    d = ai_cached(pid, ver=ver)
    notes, gl = {}, {}
    if d:
        for x in (d["content"].get("allusion_notes") or []):
            r = x.get("ref") or {}
            try:
                notes[(int(r["b"]), int(r["c"]), int(r["v"]))] = x.get("note")
            except Exception:
                pass
        gl = d.get("gloss_index") or {}
    if notes:
        for it in allitems:
            n = notes.get((it["b"], it["c"], it["v"]))
            if n:
                it["ai_note"] = n
    return {"ai_versions": ai_versions(pid), "ai_viewing_ver": ver,
            "confirmed": conf, "strong": strong, "candidate": cand,
            "n_confirmed": len(conf), "n_strong": len(strong),
            "n_candidate": len([r for r in rows if not r[6]]), "n_shown_candidate": len(cand),
            "n_ai_notes": sum(1 for it in allitems if it.get("ai_note")),
            "ai_gloss": gl, "clusters": cluster_echoes(allitems)}


def cluster_echoes(items, cap=4):
    """XR-3：迴響母題卡——按來源書卷 + 主題聚類。

    ⚠️ 聚類係**分組，唔係篩選**：每張卡嘅條數加埋 = 全部條數，冇一條被刪。
    用家個心智模型由「55 條散嘢」變成「呢段有三個舊約源頭」——
    釋經上有意義嘅單位係「源頭」，唔係「第 37 條」。
    """
    if not items:
        return []
    by = {}
    for it in items:
        by.setdefault(it["b"], []).append(it)
    groups = sorted(by.values(), key=lambda g: (-len(g), g[0]["b"]))
    out = []
    for g in groups[:cap]:
        b = g[0]["b"]
        chs = sorted({x["c"] for x in g})
        th = {}
        for x in g:
            for t in themes_of(x["b"], x["c"], x["v"]):
                th[t] = th.get(t, 0) + 1
        top_t = sorted(th.items(), key=lambda kv: -kv[1])[:2]
        span = f"{chs[0]}" if len(chs) == 1 else (f"{chs[0]}–{chs[-1]} 章" if cur_lang() != "en"
                                                  else f"ch. {chs[0]}–{chs[-1]}")
        _tl = [theme_label(t) for t, _ in top_t]
        out.append({"b": b, "zh": BOOKS[b]["zh"], "n": len(g),
                    "label": book_name(b) + (f"：{'·'.join(_tl)}" if _tl else f" {span}"),
                    "chs": chs, "themes": _tl,
                    "best": max(g, key=lambda x: x["cos"]),
                    "items": g})
    rest = [x for g in groups[cap:] for x in g]
    if rest:
        _nb = len({x["b"] for x in rest})
        out.append({"b": None, "zh": "其他書卷", "n": len(rest),
                    "label": (f"其他 {_nb} 卷" if cur_lang() != "en" else f"{_nb} other books"),
                    "chs": [], "themes": [],
                    "best": max(rest, key=lambda x: x["cos"]), "items": rest})
    return out


@app.get(
    "/api/peek/{b}/{c}/{v}",
    summary="Lightweight verse lookup (reference, text, containing passage)",
    description="""Returns the reference, the verse text, and the `passage_id` of the
passage containing this verse \u2014 nothing else.

Use this to resolve a verse or to find which passage it belongs to.
`/api/verse/{book}/{ch}/{v}` returns the same verse plus original-language words,
anchors and cross-references, at much greater cost.

Note this endpoint takes a numeric book number (`b`), not a book name.""")
def peek(b: int = Path(..., description="Book number, 1-66 (Genesis=1). Names are not accepted here."),
         c: int = Path(..., description="Chapter number."),
         v: int = Path(..., description="Verse number.")):
    """星圖點擊彈窗用嘅輕量查詢——只要 ref、經文、同所屬段落。

    唔用 /api/verse/*（嗰個會拉埋原文逐字、錨點、cross-ref，對一個彈窗嚟講太重）。
    回傳 passage_id 係關鍵：令「小組查經」掣可以直接跳去**包住呢節嗰段**，
    而唔係該章第一段。
    """
    t = q("""SELECT text FROM verses WHERE translation=%s
             AND book_no=%s AND chapter=%s AND verse=%s""", (disp_tr(), b, c, v), True)
    if not t:
        raise HTTPException(404, S("經節唔存在"))
    p = q("""SELECT passage_id, v_start, v_end FROM passages
             WHERE method=%s AND book_no=%s AND chapter=%s
               AND %s BETWEEN v_start AND v_end""", (SEG_METHOD, b, c, v), True)
    return {"b": b, "c": c, "v": v,
            "ref": f"{book_name(b)} {c}:{v}", "book_zh": book_name(b),
            "text": t[0],
            "pid": (p[0] if p else None),
            "seg": (f"{c}:{p[1]}-{p[2]}" if p else None)}


@app.get(
    "/api/verse/{book}/{ch}/{v}",
    summary="Full verse card: every translation, original-language words, anchors, cross-references",
    description="""The heaviest single-verse endpoint. Returns:

- `ref`, `b`, `c`, `v` \u2014 canonical reference; cite these rather than reformatting
- `texts` \u2014 the verse in every available translation, keyed by translation code
- `words` \u2014 original-language words with `surface`, `translit`, `strong`, `lemma`,
  `morph`, `definition`
- `loss`, `loss_pct` \u2014 translation-loss score for this verse
- `anchors`, `related`, `cross_refs` \u2014 linked verses with similarity or vote counts

If you only need the reference, the text, and the containing passage, use
`/api/peek/{b}/{c}/{v}` instead \u2014 it is far cheaper.""")
def verse_card(book: str = Path(..., description=BOOK_DESC),
               ch: int = Path(..., description="Chapter number."),
               v: int = Path(..., description="Verse number.")):
    b = book_no(book)
    if not b:
        raise HTTPException(404, S("書卷唔存在"))
    texts = {t: x for t, x in
             q("SELECT translation,text FROM verses WHERE book_no=%s AND chapter=%s AND verse=%s", (b, ch, v))}
    if not texts:
        raise HTTPException(404, S("經節唔存在"))
    words = []
    _df_map, _ = strong_df()
    _zh_align = {}
    if cur_lang() != "en":
        _zh_align = {
            wid: span for wid, span in q(
                "SELECT word_id, zh_span FROM alignments WHERE book_no=%s AND chapter=%s AND verse=%s",
                (b, ch, v),
            ) if span
        }
    for wid, surf, tr, sn, lem, mo in q(
            "SELECT word_id,surface,translit,strong_no,lemma,morph FROM words WHERE book_no=%s AND chapter=%s AND verse=%s ORDER BY position",
            (b, ch, v)):
        d = q("SELECT definition FROM lexicon WHERE strong_no=%s", (sn,), True) if sn else None
        w_item = {"surface": surf, "translit": tr, "strong": sn, "lemma": lem, "morph": mo,
                  "definition": (d[0] if d else ""),
                  "df": _df_map.get(sn) if sn else None}
        if wid in _zh_align:
            w_item["zh_span"] = _zh_align[wid]
        words.append(w_item)
    vm = q("SELECT loss,loss_pct FROM verse_metrics WHERE book_no=%s AND chapter=%s AND verse=%s", (b, ch, v), True)
    rel = []
    if (b, ch, v) in IDX:
        s = E @ E[IDX[(b, ch, v)]]
        for i in np.argsort(s)[::-1][1:7]:
            m = META[int(i)]
            t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), m["b"], m["c"], m["v"]), True)
            rel.append({"ref": f"{BOOKS[m['b']]['zh']} {m['c']}:{m['v']}", "b": m["b"], "c": m["c"], "v": m["v"],
                        "text": (t[0] if t else "")[:90], "cos": round(float(s[int(i)]), 4)})
    xr = [{"ref": f"{book_name(tb)} {tc}:{tv}", "b": tb, "c": tc, "v": tv, "votes": vo}
          for tb, tc, tv, vo in q("SELECT to_book,to_ch,to_v,votes FROM cross_refs WHERE from_book=%s AND from_ch=%s AND from_v=%s AND votes > 0 ORDER BY votes DESC LIMIT 8",
                                  (b, ch, v))]
    # I-1 解釋錨點：kNN ∩ TSK ∩ SameTheme，三級呈現（bibleome_i.md I-1）
    anchors = []
    for ab, ac, av, lvl, cs, via in q("""SELECT a_book,a_chapter,a_verse,level,cos,via
            FROM verse_anchors WHERE book_no=%s AND chapter=%s AND verse=%s
            AND level IN ('triple','double')
            ORDER BY FIELD(level,'triple','double'), cos DESC LIMIT 8""", (b, ch, v)):
        t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), ab, ac, av), True)
        anchors.append({"ref": f"{book_name(ab)} {ac}:{av}", "b": ab, "c": ac, "v": av,
                        "level": lvl, "cos": round(float(cs), 3), "via": via,
                        "text": (t[0] if t else "")[:90]})
    # I-2b 文脈落差（唔可以叫引用風險，見 bibleome_i.md I-2 §負面結果）
    cg = q("""SELECT ctx_gap_pct, ctx_gap_show FROM verse_metrics
              WHERE book_no=%s AND chapter=%s AND verse=%s""", (b, ch, v), True)
    # I-3 多譯本並排（教材第4課「參考多個譯本」）＋ XT 方差
    xt = xt_verse_payload(b, ch, v)
    return {"ref": f"{book_name(b)} {ch}:{v}", "b": b, "c": ch, "v": v,
            "texts": texts, "words": words,
            "loss": (round(vm[0], 4) if vm and vm[0] is not None else None),
            "loss_pct": (vm[1] if vm else None),
            "ctx_gap_pct": (cg[0] if cg and cg[1] else None),
            "anchors": anchors,
            "related": rel, "cross_refs": xr,
            **xt}


@app.get(
    "/api/search",
    summary="Literal full-text verse search",
    description="""Exact-substring search over verse text: returns every verse whose text
contains `q` as a literal string.

Chinese verse text is stored with word-segmentation spaces, and the API strips
them on both sides before matching, so `q=我們在天上的父` does match Matthew 6:9.

Response: `items[]` with `ref`, `b`/`c`/`v`, `text` (as stored) and `plain`
(spaces stripped); `more` is true when results were truncated by `limit`;
`trans` reports the translation actually searched.

Use this for "where does this wording occur". For "what other verses are about
this", use `/api/search/semantic`. Pure SQL, so this endpoint is not rate
limited.""")
def search_text(text: str = Query(..., min_length=1, alias="q",
                                  description="Search phrase. Matched literally, "
                                              "ignoring word-segmentation spaces."),
                limit: int = Query(30, description="Maximum verses to return. Default 30."),
                trans: str = Query(None,
                                   description="Translation code to search. Defaults to `web` "
                                               "(World English Bible) on the English site and "
                                               "`cut` (Chinese Union Version, traditional) "
                                               "otherwise. A `cut` search that returns nothing "
                                               "is retried against `cus` (simplified) "
                                               "automatically.")):
    """經文**字面**全文搜尋（同 /api/topic 嘅語義搜尋係兩件事）。

    ⚠️ 和合本喺 DB 入面帶住**分詞空格**：太 6:9 存住嘅係
    「所以，你們 禱告 要這樣說：我們 在 天上 的父：…」。
    所以一定要兩邊都去掉空格先比對，否則用家打「我們在天上的父」會零結果——
    呢個唔係 edge case，係大部分整句搜尋都會中。
    全表掃 31k 節實測 ~35ms，唔值得為咗慳呢 35ms 而加一張正規化表。
    """
    # 英文站 default 搜 WEB。唔跟語言嘅話，英文站打 "condemnation" 零結果——
    # 因為佢會去和合本度搵。顯式 ?trans= 仍然優先。
    trans = trans or ("web" if cur_lang() == "en" else "cut")
    kw = re.sub(r"[\s\u3000]+", "", text) if cur_lang() != "en" else text.strip()
    if not kw:
        raise HTTPException(400, S("要有關鍵字"))
    def hit(tr):
        return q("""SELECT book_no,chapter,verse,text FROM verses
                    WHERE translation=%s AND REPLACE(REPLACE(text,' ',''),'　','') LIKE %s
                    ORDER BY book_no,chapter,verse LIMIT %s""",
                 (tr, f"%{kw}%", limit + 1))
    rows = hit(trans)
    used = trans
    # DB 有齊繁（cut）同簡（cus）。站台係繁體，但用家打簡體嘅時候
    # 字面比對會一條都唔中——與其出「搵唔到」，不如自動試埋另一版。
    if not rows and trans == "cut":
        rows = hit("cus")
        used = "cus" if rows else trans
    more = len(rows) > limit
    out = []
    for b, c, v, t in rows[:limit]:
        out.append({"ref": f"{book_name(b)} {c}:{v}", "b": b, "c": c, "v": v,
                    "text": t, "plain": re.sub(r"[\s\u3000]+", "", t)})
    return {"q": text, "kw": kw, "n": len(out), "more": more, "trans": used, "items": out}


@app.get(
    "/api/search/semantic",
    summary="Semantic (embedding) verse search",
    description="""Embedding-similarity search across all verses. Pairs with
`/api/search` rather than replacing it: literal search answers "where is this
wording", semantic search answers "what else speaks about this". Querying 喜樂
(joy) also surfaces 快樂 and 歡喜, which literal search cannot reach.

Response: `items[]` with `ref`, `b`/`c`/`v`, `text` and `cos` (cosine
similarity, 0-1, higher is closer), ordered by `cos` descending.

Set `nolit=1` to drop verses that literally contain the query string — that is
how you get the non-obvious matches, since the top hits otherwise duplicate what
`/api/search` already returns.

Rate limited (40 requests per 5 minutes per IP) because each call computes an
embedding.""")
def search_semantic(request: Request,
                    text: str = Query(..., min_length=1, alias="q",
                                      description="Free-text query. A phrase or topic, "
                                                  "not necessarily wording found in the Bible."),
                    limit: int = Query(12, description="Maximum verses to return. Default 12."),
                    nolit: int = Query(0,
                                       description="Set to 1 to exclude verses whose text "
                                                   "literally contains the query string, "
                                                   "leaving only the semantic-only matches. "
                                                   "Default 0.")):
    """語義搜尋——同 /api/search（字面 LIKE）配對使用，唔係取代。

    字面答「呢句喺邊」，語義答「仲有邊啲經文講緊同一件事」：
    打「喜樂」，字面出唔到「快樂／歡喜」，語義出到。
    計算同 /api/topic 一樣（embed query → E @ qv → 排序），
    但唔計 66 卷熱圖同曲線——omnibox 只要一串經文，慳返嗰半。

    ⚠️ 要 embed，所以食 rate limit（每 IP 5 分鐘 40 次）。
    字面搜尋純 SQL 零成本，唔加限制——兩者刻意唔同待遇。
    """
    rate_limit(request)
    qv = np.asarray(embed([text])[0], dtype=np.float32)
    qv /= np.linalg.norm(qv) + 1e-9
    sim = emb_of() @ qv
    kw = re.sub(r"[\s\u3000]+", "", text)
    # 「語義」呢個標籤承諾嘅係「意思相近但**用字唔同**」。
    # 實測打「喜樂」，語義 top 8 全部都係含住「喜樂」二字嗰啲——同字面結果完全重疊，
    # 用家見到兩段一模一樣嘅嘢。真正有價值嗰啲（箴 14:13「快樂至極就生愁苦」）
    # 埋喺第 20 幾位。所以 nolit 模式喺服務端就隔走字面命中，唔好推落前端做。
    cand = min(len(sim), max(limit * 8, 80))
    idx = np.argsort(sim)[::-1][:cand]
    keys = [(META[int(i)]["b"], META[int(i)]["c"], META[int(i)]["v"]) for i in idx]
    ph = " OR ".join(["(book_no=%s AND chapter=%s AND verse=%s)"] * len(keys))
    flat = [x for k in keys for x in k]
    txt = {(a, b_, c_): t for a, b_, c_, t in
           q(f"SELECT book_no,chapter,verse,text FROM verses WHERE translation=%s AND ({ph})",
             tuple(["web" if cur_lang() == "en" else "cut"] + flat))}
    out = []
    for i in idx:
        m = META[int(i)]
        key = (m["b"], m["c"], m["v"])
        raw = txt.get(key, "")
        # 中文和合本喺 DB 帶住分詞空格，要剝走先讀得順；英文剝走就變咗
        # 「MysoulshallbejoyfulinYahweh」——所以只喺中文剝。
        plain = re.sub(r"[\s\u3000]+", "", raw) if cur_lang() != "en" else raw
        if nolit and kw and kw in plain:
            continue
        out.append({"ref": f"{book_name(m['b'])} {m['c']}:{m['v']}",
                    "b": m["b"], "c": m["c"], "v": m["v"],
                    "text": plain, "cos": round(float(sim[int(i)]), 4)})
        if len(out) >= limit:
            break
    return {"q": text, "n": len(out), "items": out}


# ================= 原文反查（中文 → Strong\'s → 經文）=================
# 點解唔用 zh_gloss 個 f 做門檻（原本計劃係咁，實測之後推翻）：
#   f = 「呢個原文字有幾多成譯做呢個中文詞」。ἀγαπάω→「愛」得 f=0.23，
#   因為和合本仲會譯做「喜愛」「愛惜」。即係話**譯法越多樣 f 越低**——
#   而譯法多樣嗰啲正正係最值得查嘅字。用 f≥0.35 過濾等於專登濾走目標。
# 舊做法係共現統計：搵出含該中文詞嘅節，睇邊個 Strong\'s 喺呢批節入面異常密集（lift）。
# LM-7e（2026-08-21）：主路由由 lift 換成 alignments 字級對齊。
#   lift 量嘅係「同一節出現過」，密集 ≠ 對應——所以同一個人物身邊嘅人會一齊上榜：
#   查「大衛」出返 שָׁאוּל（掃羅）排第 2、יְהוֹנָתָן（約拿單）第 6、פְּלִשְׁתִּי 第 10。
#   （用戶 2026-08-21 報障。lift 本身冇計錯，係佢答緊另一條問題。）
#   alignments.zh_span 係逐字對齊嘅答案本身，冇呢種串味；實詞覆蓋 97.5%
#   （212,219 / 217,714，虛詞由設計上唔對齊，所以唔可以除全表 44 萬字嚟報覆蓋）。
# lift 保留做 fallback：虛詞、對齊漏咗嗰 2.5%、同埋英文站（對齊淨係有中文）。
_ORIG_CACHE = {}

# 對齊候選嘅兩道閘（查「大衛」實測校準）：
#   share = n/df ≥ 2%  ── 濾走借位命中：「大衛家」整個 span 對落 בַּיִת(house)，
#                          於是 בַּיִת 都算命中「大衛」（1712 節得 6 節，share 0.4%）
#   n ≥ 2%×top（最少 2）── 濾走零星尾巴：מִזְמוֹר 由「大衛的詩」入面撈到 4 節
ALIGN_MIN_SHARE, ALIGN_MIN_REL = 0.02, 0.02
N_VERSES_ALL = 31103


def _zh_verse_keys(kw):
    return q("""SELECT book_no,chapter,verse FROM verses
                WHERE translation=%s AND REPLACE(REPLACE(text,' ',''),'　','') LIKE %s""", (disp_tr(), f"%{kw}%",))


def _align_candidates(kw, n_keys, limit):
    """字級對齊直接反查：zh_span 就係和合本點譯呢個原文字，唔使估。"""
    rows = q("""SELECT strong_no, COUNT(DISTINCT book_no,chapter,verse) n FROM alignments
                WHERE strong_no IS NOT NULL AND zh_span LIKE %s
                GROUP BY strong_no ORDER BY n DESC LIMIT 40""", (f"%{kw}%",))
    if not rows:
        return []
    DF, _stop = strong_df()
    top, out = rows[0][1], []
    for sn, n in rows:
        df = DF.get(sn, 0)
        if not df or n < max(2, top * ALIGN_MIN_REL) or n / df < ALIGN_MIN_SHARE:
            continue
        # lift 照計，純粹為咗前端顯示同 API 相容——排序已經唔靠佢
        lift = (n / n_keys) / (df / N_VERSES_ALL)
        out.append({"sn": sn, "n": n, "df": df, "lift": round(lift, 1),
                    "share": round(n / df, 3)})
    return out[:limit]


def _lift_candidates(keys, limit):
    """冇對齊可用時嘅代用品——留意佢會連「一齊出現嘅人物」都當成候選。"""
    ph = " OR ".join(["(book_no=%s AND chapter=%s AND verse=%s)"] * len(keys))
    flat = [x for k in keys for x in k]
    co = dict(q(f"""SELECT strong_no, COUNT(DISTINCT book_no,chapter,verse) FROM words
                    WHERE ({ph}) AND strong_no<>'' GROUP BY strong_no""", tuple(flat)))
    DF, _stop = strong_df()
    rows = []
    for sn, n in co.items():
        df = DF.get(sn, 0)
        if df < 3 or n < 3:
            continue
        lift = (n / len(keys)) / (df / N_VERSES_ALL)
        # 用 lift × n（＝超出預期嘅共現節數），唔用 lift × √n。
        # 實測「恩典」：רַחוּם lift=348 但得 8 節共現，χάρις lift=123 有 32 節——
        # √n 加權會令 8 節嗰個排第一，但用家想要嘅明顯係 χάρις（147 節、115 節改用別詞）。
        rows.append((lift * n, {"sn": sn, "n": n, "df": df,
                                "lift": round(lift, 1), "share": None}))
    rows.sort(key=lambda r: -r[0])
    return [d for _s, d in rows[:limit]]


@app.get(
    "/api/original",
    summary="Chinese word to original-language word candidates",
    description="""Given a Chinese word, returns the Greek/Hebrew words the Chinese Union
Version renders with it, ranked by how many verses align.

Several candidates is the normal, useful result, not an ambiguity to resolve:
愛 (love) maps to ἀγαπάω, ἀγάπη, אהב and חסד, which shows how many distinct
original words one Chinese word covers.

Item fields:
- `strong` — Strong's number (`G…` Greek, `H…` Hebrew). Feed this to
  `/api/original/verses`, `/api/original/bookmap` or `/api/samezh`.
- `orig`, `translit` — the original word and its transliteration
- `n_verses` — verses containing that original word
- `n_with_zh` — of those, how many the Union Version renders with your word
- `n_other` — the remainder, i.e. the verses literal search cannot find
- `lift`, `share` — association strength between the pair
- `by` — `align` (word-level alignment) or `lift` (statistical fallback)

`n_verses` at top level is how many verses contain your Chinese word. Results
are cached. Chinese-oriented: on the English site the alignment path is skipped
and the statistical fallback is used.""")
def original_candidates(text: str = Query(..., min_length=1, alias="q",
                                          description="A Chinese word as it appears in the "
                                                      "Chinese Union Version, e.g. 恩典, 愛, 公義."),
                        limit: int = Query(8, description="Maximum candidates to return. "
                                                          "Default 8.")):
    """中文詞 → 對應嘅原文字候選（字級對齊，按對齊到嘅節數排）。

    歧義係**功能唔係 bug**：「愛」對應 ἀγαπάω／ἀγάπη／אהב／חסד 幾個字，
    俾用家自己揀邊個先係佢想查嗰個——順便睇到「一個中文詞蓋住幾多個原文字」。
    """
    kw = re.sub(r"[\s\u3000]+", "", text)
    if not kw:
        raise HTTPException(400, S("要有關鍵字"))
    ck = (cur_lang(), kw)                      # 英文站行 fallback 路，唔可以同中文站共用 cache
    if ck in _ORIG_CACHE:
        return _ORIG_CACHE[ck]
    keys = _zh_verse_keys(kw)
    if not keys:
        return {"q": text, "n_verses": 0, "items": []}
    cands = [] if cur_lang() == "en" else _align_candidates(kw, len(keys), limit)
    by = "align" if cands else "lift"
    if not cands:
        cands = _lift_candidates(keys, limit)
    out = []
    if cands:
        sns = [c["sn"] for c in cands]
        ph2 = ",".join(["%s"] * len(sns))
        lex = {a: (b, c) for a, b, c in
               q(f"SELECT strong_no,original,translit FROM lexicon WHERE strong_no IN ({ph2})", tuple(sns))}
        for c in cands:
            o, tr = lex.get(c["sn"], ("", ""))
            out.append({"strong": c["sn"], "orig": o, "translit": tr,
                        "n_verses": c["df"], "n_with_zh": c["n"],
                        # 差額＝和合本改用咗第二個中文詞嗰啲節，正正係字面搜尋捉唔到嘅
                        "n_other": c["df"] - c["n"], "lift": c["lift"],
                        "share": c["share"], "by": by,
                        "lang": "希臘文" if c["sn"].startswith("G") else "希伯來文"})
    res = {"q": text, "kw": kw, "n_verses": len(keys), "by": by, "items": out}
    _ORIG_CACHE[ck] = res
    if len(_ORIG_CACHE) > 200:
        _ORIG_CACHE.pop(next(iter(_ORIG_CACHE)))
    return res


@app.get(
    "/api/original/verses",
    summary="Every verse containing one original-language word",
    description="""All verses where the given Strong's number occurs, in canonical order.

Pass the Chinese word you started from as `zh` and each item gets
`other: true` when the Union Version rendered that occurrence with a *different*
Chinese word. Those are precisely the verses literal search misses: χάρις
(`G5485`) occurs in 147 verses but only 32 of them read 恩典. `n_other` counts
them.

`hl` lists the Chinese glosses actually present in that verse (longest first),
suitable for highlighting which characters correspond to the original word.
`more` is true when results were truncated by `limit`.""")
def original_verses(strong: str = Query(...,
                                        description="Strong's number, e.g. `G5485` (Greek) or "
                                                    "`H2617` (Hebrew). Obtain it from "
                                                    "`/api/original`."),
                    zh: str = Query("",
                                    description="The Chinese word you searched from. Optional; "
                                                "when given, drives the `other` flag and "
                                                "`n_other` count."),
                    limit: int = Query(200, description="Maximum verses to return. Default 200.")):
    """某個原文字出現嘅全部經文。

    `other=True` 嗰啲＝和合本**冇用**你打嗰個中文詞——即係字面搜尋捉唔到，
    呢批先係原文反查真正嘅價值（例：χάρις 147 節，得 32 節寫住「恩典」）。
    """
    keys = q("""SELECT DISTINCT book_no,chapter,verse FROM words WHERE strong_no=%s
                ORDER BY book_no,chapter,verse LIMIT %s""", (strong, limit + 1))
    more = len(keys) > limit
    keys = keys[:limit]
    if not keys:
        return {"strong": strong, "n": 0, "more": False, "items": []}
    ph = " OR ".join(["(book_no=%s AND chapter=%s AND verse=%s)"] * len(keys))
    flat = [x for k in keys for x in k]
    txt = {(a, b, c): t for a, b, c, t in
           q(f"SELECT book_no,chapter,verse,text FROM verses WHERE translation=%s AND ({ph})",
             tuple([disp_tr()] + flat))}
    kw = re.sub(r"[\s\u3000]+", "", zh)
    lex = q("SELECT original,translit FROM lexicon WHERE strong_no=%s", (strong,), True)
    # 呢個原文字喺和合本嘅對應中文詞——用嚟喺經文度標返「邊個字係佢」。
    # 2026-08-20：改建喺 alignments 之後，舊嗰啲雜訊候選（χάρις 出「基督」「歸與你」）
    # 已經冇咗，f>=0.25 反而只剩「恩」一個，標唔到「恩典」(n=36)「恩惠」(n=33)。
    # 改用 n>=2（要有多過一次實證）——χάρις 出恩／恩典／恩惠／感謝／恩賜，全部係真譯法。
    gl = [g for g, in q("SELECT zh FROM zh_gloss WHERE strong_no=%s AND n>=2 "
                        "AND CHAR_LENGTH(zh)>=1 ORDER BY n DESC", (strong,))]
    items = []
    for b, c, v in keys:
        plain = re.sub(r"[\s\u3000]+", "", txt.get((b, c, v), ""))
        hl = [g for g in gl if g in plain]
        hl.sort(key=len, reverse=True)
        items.append({"ref": f"{book_name(b)} {c}:{v}", "b": b, "c": c, "v": v,
                      "text": plain, "hl": hl[:2],
                      "other": bool(kw) and kw not in plain})
    return {"strong": strong, "orig": lex[0] if lex else "", "translit": lex[1] if lex else "",
            "zh": zh, "n": len(items), "more": more,
            "n_other": sum(1 for i in items if i["other"]), "items": items}


# 「呢卷特別咁譯」嘅門檻，同 tools/build_bookgloss.py 對齊（嗰邊係單一真相來源）
BM_MIN_BOOK, BM_MIN_REST, BM_SHARE_IN, BM_SHARE_OUT = 6, 20, 0.40, 0.12


@app.get(
    "/api/original/bookmap",
    summary="One original word, rendered book by book",
    description="""How a single original-language word is rendered across the different books
of the Chinese Union Version. The inverse of `/api/samezh`, which takes one
Chinese word and spreads it over several original words.

Response:
- `glosses[]` — the word's most frequent renderings overall, with counts
- `top` — the single most frequent rendering
- `books[]` — per-book breakdown, each with its own `glosses[]`
- `outliers[]` — books that systematically switch to a different word: high
  share inside the book (`share_in`), low share everywhere else
  (`share_out`), with `rest_top` giving the usual rendering. Example: חָזַק
  (`H2388`) is 修造 in Nehemiah (33 of 40 occurrences, 0% elsewhere) but
  剛強 in the rest of the Bible.
- `n_books`, `n_align` — book count and total aligned occurrences

Read `outliers` as a descriptive fact — "this book mostly renders it X, other
books render it Y". It is not evidence of a translation error: the Union
Version's books had different translators and differing word choice is often a
matter of register and style. Leave the judgement to the reader.

Chinese only — this describes Chinese word choice, so the English site returns
an empty result.""")
def original_bookmap(strong: str = Query(...,
                                         description="Strong's number, e.g. `H2388`. Obtain it "
                                                     "from `/api/original`."),
                     limit: int = Query(40, description="Maximum books to return in `books[]`. "
                                                        "Default 40. `outliers[]` is always "
                                                        "capped at 12.")):
    """一字多譯地圖：同一個原文字，喺唔同卷和合本點譯。

    同 /api/samezh 啱啱相反——嗰個係「一個中文詞蓋住幾個原文字」，
    呢個係「一個原文字散落成幾個中文詞」。字級對齊先做得到（zh_bookgloss）。

    `outliers` 唔係「幾多卷唔同」——咁樣排出嚟全部係 הָיָה 譯「有／是／要／必」
    嗰類語法變化，睇唔出嘢。要嘅係**異常**：全經一路都咁譯，偏偏呢卷
    系統性換咗個詞（卷內佔比高 × 其他卷佔比低）。實測攞到嘅：
      尼希米記 חָזַק→「修造」33/40（其他卷 0%，成卷講築城牆）
      民數記 גָּאַל→「報血仇的」，全經係「救贖主」——同一個 goel
      阿摩司書 שָׁלוֹשׁ→「三番」（三番四次），其他卷全部「三」

    命名鐵律（同 I-2b、一譯多字一樣）：只講「呢卷主要譯做 X，其他卷主要譯做 Y」
    呢個事實。**唔可以**寫成「譯錯」「不一致」「應該統一」——和合本各卷本來
    就唔同人譯，用詞唔同好多時係文體判斷。判斷交返俾讀者。
    """
    # 英文站唔出（同 zh_of_strong 一樣：呢個係和合本嘅中文選詞，貼落英文介面冇意思）
    if cur_lang() == "en":
        return {"strong": strong, "n_books": 0, "books": [], "outliers": [], "glosses": []}

    rows = q("SELECT book_no, zh, n FROM zh_bookgloss WHERE strong_no=%s", (strong,))
    if not rows:
        return {"strong": strong, "n_books": 0, "books": [], "outliers": [], "glosses": []}

    tot, per = {}, {}
    for b, z, n in rows:
        tot[z] = tot.get(z, 0) + n
        per.setdefault(b, []).append((n, z))
    n_all = sum(tot.values())
    g_top = max(tot.items(), key=lambda kv: kv[1])[0]

    books, outliers = [], []
    for b, gs in per.items():
        gs.sort(reverse=True)
        nb = sum(n for n, _ in gs)
        nz, z = gs[0]
        books.append({"b": b, "name": book_name(b), "n": nb,
                      "glosses": [{"zh": zz, "n": nn} for nn, zz in gs[:6]]})
        n_rest = n_all - nb
        if nb < BM_MIN_BOOK or n_rest < BM_MIN_REST:
            continue
        share_in = nz / nb
        share_out = (tot[z] - nz) / n_rest
        if share_in < BM_SHARE_IN or share_out > BM_SHARE_OUT:
            continue
        # 全經主導係呢卷自己撐起嘅話，「其他卷主要譯 X」就講唔通
        # （尼希米記「修造」166 次入面 33 次係佢自己）。改講「幾乎只喺呢卷出現」。
        #
        # rest_top 一定要真係「**扣走呢一卷之後**其他卷最常用嗰個」——
        # 淨係喺全經榜度剔走 z 係唔夠嘅：咁樣「其他卷主要譯 X」有可能
        # 講緊呢一卷自己嘅第二個譯法，讀落完全誤導。
        own = {zz: nn for nn, zz in gs}
        rest = {k: v - own.get(k, 0) for k, v in tot.items() if k != z}
        rest = {k: v for k, v in rest.items() if v > 0}
        outliers.append({
            "b": b, "name": book_name(b), "zh": z, "n": nz, "n_book": nb,
            "share_in": round(share_in, 3), "share_out": round(share_out, 3),
            "rest_top": max(rest.items(), key=lambda kv: kv[1])[0] if rest else None,
            "only_here": tot[z] - nz == 0})
    books.sort(key=lambda x: -x["n"])
    outliers.sort(key=lambda x: -(x["share_in"] - x["share_out"]))
    lex = q("SELECT original,translit FROM lexicon WHERE strong_no=%s", (strong,), True)
    return {"strong": strong, "orig": lex[0] if lex else "", "translit": lex[1] if lex else "",
            "n_books": len(books), "n_align": n_all, "top": g_top,
            "glosses": [{"zh": z, "n": n} for z, n in
                        sorted(tot.items(), key=lambda kv: -kv[1])[:10]],
            "books": books[:limit], "outliers": outliers[:12]}


@app.get(
    "/api/original/quick",
    summary="One-shot original-word lookup with its hidden verses",
    description="""Combines `/api/original` and `/api/original/verses` into a single call.

Picks the original-language word that hides the most verses (largest `n_other`)
behind your Chinese word, and returns only those verses — the occurrences the
Union Version rendered with some other Chinese word, which literal search cannot
find. `top` is the candidate that was chosen, with the same fields as an
`/api/original` item; each verse in `items[]` also carries `strong`, `orig` and
`translit`.

Use this when you want one good answer rather than a candidate list. Pure SQL
with caching — no embedding, so it is not rate limited.""")
def original_quick(text: str = Query(..., min_length=1, alias="q",
                                     description="A Chinese word as it appears in the Chinese "
                                                 "Union Version, e.g. 恩典."),
                   limit: int = Query(4, description="Maximum verses to return. Default 4 "
                                                     "(sized for a dropdown).")):
    """omnibox 用：一次過攞「最相關嘅原文字 + 佢啲和合本改用別詞嘅經文」。

    點解要獨立一個端點：dropdown 唔可以打兩次 API（候選一次、經文一次），
    而且只需要**最有價值嗰批**——即係和合本冇用該中文詞嗰啲節。
    純 SQL，冇 embedding，所以唔食 rate limit；候選計算有 cache。
    """
    cand = original_candidates(text=text, limit=5)
    kw = cand.get("kw", "")
    out = []
    # dropdown 賣點就係「和合本改用咗第二個詞」嗰批，所以直接揀**藏得最多**嗰個原文字
    items = sorted(cand.get("items", []), key=lambda c: -c["n_other"])
    used = None
    for c in items:
        if c["n_other"] <= 0:
            continue
        used = used or c
        vs = original_verses(strong=c["strong"], zh=kw, limit=200)
        for it in vs["items"]:
            if not it["other"]:
                continue
            out.append({**it, "strong": c["strong"], "orig": c["orig"], "translit": c["translit"]})
            if len(out) >= limit:
                break
        if len(out) >= limit:
            break
    # top 一定要係**真係出咗經文嗰個字**，唔可以係排名第一但冇用到嗰個——
    # 否則標題寫住 אָהַב 但下面列住 חֵסֵד 嘅經文，睇死都唔明。
    return {"q": text, "kw": kw, "n": len(out), "items": out, "top": used}


@app.get(
    "/api/books",
    summary="List all 66 Bible books",
    description="""Returns every book with its number (`no`, 1-66, Genesis=1),
Chinese name (`zh`), English name (`en`), OSIS code (`osis`), genre tag (`t`),
and chapter count (`chapters`).

Call this first. Every endpoint that takes a `book` parameter accepts `no`, `zh`,
`en` or `osis` interchangeably, so this response is the lookup table for the rest
of the API.""")
def books_list():
    out = []
    for b in sorted(BOOKS):
        n = q("SELECT MAX(chapter) FROM verses WHERE translation=%s AND book_no=%s", (disp_tr(), b,), True)[0]
        out.append({"no": b, "zh": BOOKS[b]["zh"], "en": BOOKS[b]["en"],
                    "osis": BOOKS[b]["osis"], "t": BOOKS[b]["t"], "chapters": n})
    return out


# ================= 全經共鳴（UI-5 §10） =================
class ResonanceIn(BaseModel):
    text: str | None = Field(
        None,
        description="Free text to resonate against the whole Bible. Minimum 2 characters. Embeds, so this mode is rate limited.",
    )
    b: int | None = Field(None, description="Book number 1-66, for verse mode. Requires `c` and `v`.")
    c: int | None = Field(None, description="Chapter, for verse mode.")
    v: int | None = Field(None, description="Verse, for verse mode.")
    theme: str | None = Field(
        None,
        description="One of `/api/themes`, passed verbatim. Uses the precomputed vector; not rate limited.",
    )


_RES_CACHE = {}



# ── A-6 共嗚感通：理性／感性／危機 三路分流（bibleome_a.md A-6）────────────
# 教材（oia.md §5.4）：感性共鳴係合法應用路徑。判準唔係「有冇經過 I」，係**出口**：
#   出口係「你應該點做」＝斷章取義；出口係「呢位詩人都行過呢條路」＝共嗚感通。
# 行 server-side 詞表，唔靠 LLM 判斷（要確定性）。
CRISIS_W = ["自殺", "輕生", "自殘", "割手", "唔想再活", "不想再活", "死咗算",
            "了結自己", "跳樓", "食藥自盡", "結束生命", "唔想生存", "生無可戀"]

# ⚠️ ML-2（2026-08-13）：英文站一開，呢個詞表就係一個**安全窿**——
# 用英文打「I want to end my life」中唔到任何中文詞，classify_path 會判 affective，
# 然後照樣去做經文配對。呢度唔係「英文站少個功能」，係最需要攔嗰下攔唔到。
# 所以英文詞表同中文詞表**一齊行**（唔按 lang 分流）：雙語使用者好可能中英夾雜，
# 而危機判斷寧可過度保守。
CRISIS_W_EN = ["kill myself", "end my life", "suicide", "suicidal", "self harm",
               "self-harm", "cut myself", "cutting myself", "want to die",
               "better off dead", "no reason to live", "take my own life",
               "end it all", "hurt myself", "overdose"]

STRONG_AFFECT_EN = ["passed away", "died", "death of my", "funeral", "cancer",
                    "terminal", "chemo", "hospice", "hospitalised", "hospitalized",
                    "despair", "hopeless", "breakdown", "depression", "depressed",
                    "anxiety", "can't go on", "cannot go on", "god has left",
                    "god abandoned", "prayer doesn't work", "divorce", "break up",
                    "broke up", "miscarriage", "laid off", "made redundant"]

MILD_AFFECT_EN = ["tired", "exhausted", "bored", "unhappy", "lonely", "alone",
                  "afraid", "scared", "worried", "stressed", "lost", "confused",
                  "sad", "grief", "helpless", "unmotivated", "meaningless",
                  "don't know what to do"]

DECIDE_RE_EN = __import__("re").compile(
    r"\bshould i\b|\bshould we\b|\bought i\b|\bcan i\b|\bmay i\b|\bis it ok\b|"
    r"\bis it right\b|\bworth it\b|\bwhich one\b|\bhow do i (?:choose|decide)\b|"
    r"\bdecide\b|\bdecision\b|\bchoose between\b|\bquit my job\b|\bchange jobs\b|"
    r"\bresign\b|\bshould i buy\b", __import__("re").I)

# 強情緒：一中即走陪伴路，唔理有冇問句（喪親／重病／絕望唔應該當決策題答）
STRONG_AFFECT = ["過身", "離世", "死咗", "走咗", "過世", "喪禮", "癌", "絕症", "重病",
                 "末期", "化療", "住院", "絕望", "崩潰", "抑鬱", "焦慮症", "撐唔住",
                 "頂唔順", "冇晒希望", "神唔喺", "神不在", "被神離棄", "禱告冇用",
                 "離婚", "分手", "失戀", "流產", "被裁"]

# 輕情緒：只係語氣，遇到決策問句要俾路
MILD_AFFECT = ["攰", "悶", "唔開心", "唔開懷", "孤獨", "寂寞", "驚", "怕", "煩",
               "壓力", "迷茫", "徬徨", "傷心", "難過", "無奈", "灰", "冇動力",
               "冇意義", "沒有意義", "唔知點算"]

# 決策訊號（正則）：模態動詞／選擇／問句
DECIDE_RE = __import__("re").compile(
    r"應該|應唔應|應否|可唔可以|可以嗎|可否|使唔使|要唔要|需唔需要|"
    r"值唔值得|值得嗎|好唔好|啱唔啱|對唔對|係咪應|點揀|點樣揀|揀邊|"
    r"點決定|決定|選擇|轉工|辭職|應該點|點做好|做唔做|去唔去|買唔買")


def classify_path(text):
    """回傳 crisis / affective / rational（bibleome_a.md A-6）。

    次序有意思：
      1. 危機 —— 一票否決，唔做經文配對
      2. 強情緒 —— 喪親／重病／絕望，即使句尾有「？」都唔應該當決策題答
      3. 決策訊號 —— 「我份工好悶，應該轉工嗎？」呢類：輕情緒只係語氣，
                      真正問題係決策，要行理性路
      4. 其餘 —— 預設 affective（保守方向：唔識時寧可陪伴，唔好指導）
    """
    if not text:
        return "rational"
    t = text.strip()
    tl = t.lower()
    # 中英詞表一齊行——雙語使用者中英夾雜好常見，而漏判危機嘅代價唔對稱。
    if any(w in t for w in CRISIS_W) or any(w in tl for w in CRISIS_W_EN):
        return "crisis"
    if any(w in t for w in STRONG_AFFECT) or any(w in tl for w in STRONG_AFFECT_EN):
        return "affective"
    if DECIDE_RE.search(t) or DECIDE_RE_EN.search(t):
        return "rational"
    if any(w in t for w in MILD_AFFECT) or any(w in tl for w in MILD_AFFECT_EN):
        return "affective"
    return "affective"


# 熱線本身唔翻譯號碼——但英文站要出**英文服務**行先：
# 香港撒瑪利亞會（2896 0000）係本地唯一明確提供多語言／英文服務嗰條，
# 排第一唔係隨機，係怕一個唔識中文嘅人打咗第一條就通唔到。
_CRISIS = {
    "zh-HK": {
        "message": "睇到你而家好唔容易。呢一刻最緊要嘅唔係搵經文，係搵個人。",
        "resources": [
            {"name": "撒瑪利亞防止自殺會（24小時）", "tel": "2389 2222"},
            {"name": "生命熱線（24小時）", "tel": "2382 0000"},
            {"name": "香港撒瑪利亞會（多語言，24小時）", "tel": "2896 0000"},
            {"name": "醫院管理局精神健康專線（24小時）", "tel": "2466 7350"},
        ],
        "note": "如果情況緊急，請即致電 999。同時，搵返一個你信任嘅人——牧者、家人、朋友——同佢講你而家嘅感受。",
    },
    "en": {
        "message": "It sounds like you're carrying something very heavy right now. "
                   "What matters most at this moment isn't finding a verse — it's finding a person.",
        "resources": [
            {"name": "The Samaritans Hong Kong (English & multilingual, 24h)", "tel": "2896 0000"},
            {"name": "Suicide Prevention Services (24h)", "tel": "2382 0000"},
            {"name": "Samaritan Befrienders Hong Kong (24h)", "tel": "2389 2222"},
            {"name": "Hospital Authority Mental Health Hotline (24h)", "tel": "2466 7350"},
        ],
        "note": "If this is an emergency, call 999 now. If you're outside Hong Kong, "
                "search for your local crisis line. And please reach out to someone you "
                "trust — a pastor, family member, or friend — and tell them how you're feeling.",
    },
}


def crisis_msg(lang=None):
    d = _CRISIS.get(lang or cur_lang()) or _CRISIS["zh-HK"]
    return {"path": "crisis", "grounded": False, "crisis": True, **d}


@app.post(
    "/api/resonance",
    summary="Whole-Bible resonance for a text, a verse, or a theme",
    description=(
        "Scores all ~31,000 verses against one query and returns both the full score "
        "field and the strongest hits. Supply **exactly one** of:\n\n"
        "- `text` — free text: a question, a situation, a sentence. Minimum 2 characters. "
        "This is the only mode that embeds, so it is the only mode that counts against "
        "the limit of 40 calls per IP per 5 minutes.\n"
        "- `b` + `c` + `v` — an existing verse; resonance is computed against that "
        "verse's vector.\n"
        "- `theme` — one of `/api/themes`, verbatim; uses the precomputed vector.\n\n"
        "Returns:\n\n"
        "- `grounded` — false means no verse is close enough. `hits` is then cut to 3 and "
        "`message` says so. Report that honestly; do not supply verses of your own to "
        "fill the gap.\n"
        "- `hits` — up to 12 verses with `ref`, `b`/`c`/`v`, `text` (first 100 characters) "
        "and `cos`, plus, where available, a `ctx` block: the containing `pid`, the "
        "passage `range` and `title`, the psalm `superscription` (the author's "
        "situation), the `turning_verse` with its text, the passage `principle`, and the "
        "book `genre`. `ctx_gap_pct` appears when the verse reads notably differently in "
        "context than on its own — worth surfacing before quoting the verse alone.\n"
        "- `scores_b64` — base64 of one uint8 per verse, in canonical order. These are "
        "**not** cosines: the range is rescaled so the 90th percentile maps to 0 and the "
        "top hit maps to 255. Use it to draw a distribution across the Bible, never to "
        "state a similarity value.\n"
        "- `path` — `crisis` short-circuits verse matching entirely and returns a support "
        "message instead. If you see it, pass the message through and stop; do not "
        "substitute a verse list."
    ),
)
def resonance(inp: ResonanceIn, request: Request):
    if inp.text:
        rate_limit(request)      # 只有 text 模式先要 embed；ref/theme 模式用預算好嘅向量
    path = classify_path(inp.text)
    if path == "crisis":         # 寧可過度保守：唔做經文配對
        return crisis_msg()
    """回傳 31k 分數（uint8 量化）+ top hits。§10.5：弱共鳴要誠實。"""
    key = None
    if inp.text:
        key = "t:" + hashlib.sha1(inp.text.encode()).hexdigest()
    elif inp.theme:
        key = "th:" + inp.theme
    elif inp.b:
        key = f"r:{inp.b}:{inp.c}:{inp.v}"
    if key in _RES_CACHE:
        return _RES_CACHE[key]

    if inp.theme:
        if inp.theme not in THEME_META["themes"]:
            raise HTTPException(400, "主題唔存在")
        s = THEME_SIMS[:, THEME_META["themes"].index(inp.theme)].astype(np.float32)
    elif inp.b:
        i = IDX.get((inp.b, inp.c, inp.v))
        if i is None:
            raise HTTPException(404, S("經節唔存在"))
        s = E @ E[i]
    elif inp.text and len(inp.text.strip()) >= 2:
        qv = np.asarray(embed([inp.text.strip()])[0], dtype=np.float32)
        qv /= np.linalg.norm(qv) + 1e-9
        s = E @ qv
    else:
        raise HTTPException(400, "要有 text / ref / theme")

    srt = np.sort(s)[::-1]
    top1 = float(srt[0])
    margin = top1 - float(srt[5:20].mean())
    grounded, rule = grounded_of(inp.text, top1, margin)

    lo, hi = float(np.quantile(s, 0.90)), float(srt[0])
    norm = np.clip((s - lo) / max(1e-6, hi - lo), 0, 1)
    qz = (norm * 255).astype(np.uint8)

    hits = []
    for i in np.argsort(s)[::-1][:12]:
        m = META[int(i)]
        t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), m["b"], m["c"], m["v"]), True)
        h = {"ref": f"{BOOKS[m['b']]['zh']} {m['c']}:{m['v']}", "b": m["b"], "c": m["c"], "v": m["v"],
             "text": (t[0] if t else "")[:100], "cos": round(float(s[int(i)]), 4)}
        # ── I-4／A-6 材料：段落主旨、詩篇標題（作者處境）、轉折點、文脈落差 ──
        pr = q("""SELECT p.passage_id, p.chapter, p.v_start, p.v_end, p.title_auto,
                         p.superscription, p.turning_verse, p.principle, b.genre
                  FROM passages p JOIN books b ON b.book_no=p.book_no
                  WHERE p.book_no=%s AND p.chapter=%s AND %s BETWEEN p.v_start AND p.v_end""",
               (m["b"], m["c"], m["v"]), True)
        if pr:
            h["ctx"] = {"pid": pr[0], "range": f"{pr[1]}:{pr[2]}-{pr[3]}", "title": pr[4],
                        "superscription": pr[5], "turning_verse": pr[6],
                        "principle": pr[7], "genre": pr[8]}
            if pr[6]:
                tv = q("""SELECT text FROM verses WHERE translation=%s
                          AND book_no=%s AND chapter=%s AND verse=%s""", (disp_tr(), m["b"], pr[1], pr[6]), True)
                h["ctx"]["turning_text"] = (tv[0] if tv else "")[:110]
        g = q("""SELECT ctx_gap_pct, ctx_gap_show FROM verse_metrics
                 WHERE book_no=%s AND chapter=%s AND verse=%s""", (m["b"], m["c"], m["v"]), True)
        if g and g[1]:
            h["ctx_gap_pct"] = g[0]
        hits.append(h)

    res = {"path": path, "grounded": grounded, "rule": rule, "top1": round(top1, 4), "margin": round(margin, 4),
           "n": len(s), "scores_b64": __import__("base64").b64encode(qz.tobytes()).decode(),
           "hits": hits if grounded else hits[:3],
           "message": None if grounded else
           "搵唔到夠貼題嘅經文。Bibleome 唔會作經文——你可以試下換個講法，或者呢個題目可能唔係聖經直接處理嘅範圍。"}
    if key and len(_RES_CACHE) < 500:
        _RES_CACHE[key] = res
    return res


def _xy_bytes():
    return (np.clip((COORDS + 1) / 2, 0, 1) * 65535).astype("<u2").tobytes()


@app.get("/api/coords.bin", include_in_schema=False)
def coords_bin():
    """星圖座標，**原生二進制**（uint16 little-endian，x,y 交替）。

    點解要有呢個：本來只有下面個 JSON + base64，前端要
    base64 解碼 → 逐 byte 塞落 Uint8Array → 重新解讀做 Uint16Array。
    呢串嘢正正係混淆型 malware dropper 嘅典型簽名——2026-08-10 Chrome
    對呢個 5 日新域名彈「危險網站」紅屏（伺服器實測乾淨、冇任何注入）。
    直接落二進制就冇咗個簽名，順帶慳返 base64 嗰 33% 體積同一次字串轉換。
    """
    b = _xy_bytes()
    return Response(b, media_type="application/octet-stream",
                    headers={"Cache-Control": "public, max-age=86400",
                             "Content-Length": str(len(b))})


@app.get("/api/coords.meta", include_in_schema=False)
def coords_meta():
    """星圖嘅非座標部分（節數、卷別、ref 對照）。座標行 /api/coords.bin。"""
    return JSONResponse({"n": len(META),
                         "books": [m["b"] for m in META],
                         "refs_meta": [[m["b"], m["c"], m["v"]] for m in META]},
                        headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/coords", include_in_schema=False)
def coords():
    """舊版（JSON + base64）。前端已經轉用 .bin/.meta，
    呢個保留住只係因為舊 payload 出過 Cache-Control 一日，
    可能仲有瀏覽器 cache 住舊 HTML 喺度叫緊佢。可以喺 2026-09 之後移除。"""
    payload = {"n": len(META),
               "xy_b64": __import__("base64").b64encode(_xy_bytes()).decode(),
               "books": [m["b"] for m in META],
               "refs_meta": [[m["b"], m["c"], m["v"]] for m in META]}
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=86400"})


# ================= 專題模式（UI-2） =================
@app.get(
    "/api/topic",
    summary="Topical study across the whole Bible",
    description=(
        "Where a topic appears across all 66 books, and which books carry it "
        "disproportionately.\n\n"
        "Two paths, chosen automatically:\n\n"
        "- `q` exactly matches one of `/api/themes` — uses a precomputed multi-variant "
        "vector. No rate limit, and materially more accurate, because the vector covers "
        "the vocabulary the translation actually uses rather than the query word alone. "
        "(Embedding the bare word 國度 scores only 0.4894, because the Chinese Union "
        "Version says 神的國, not 國度.)\n"
        "- anything else — embeds `q` on the fly, and counts against the shared limit of "
        "40 embedding calls per IP per 5 minutes.\n\n"
        "Returns:\n\n"
        "- `grounded` — false means nothing in the Bible is close enough to the query. "
        "`hits` is then empty and `message` explains it. **Do not fill that gap with "
        "verses of your own.** A false here is the endpoint reporting that the topic is "
        "not addressed in these terms, and that is the useful answer.\n"
        "- `hits` — the 40 closest verses, each with `ref`, `b`/`c`/`v`, `text` and raw `cos`.\n"
        "- `curve` — one entry per book: `density` (mean similarity), `volume` (verses in "
        "the global top 1%), `n` (verses in the book), `exp` (expected volume) and `lift`. "
        "`lift` is the conservative minimum of two ratios — against chance, and against "
        "the book's own baseline — so a book only stands out when it beats both. Use "
        "`lift` to name characteristic books; ranking by `volume` alone just surfaces the "
        "long books.\n"
        "- `themes` — the `/api/themes` list, echoed for convenience.\n\n"
        "`top1` and `margin` are the diagnostics behind `grounded`, not quality scores to "
        "report to a reader."
    ),
)
def topic(
    request: Request,
    q_: str = Query(
        ...,
        alias="q",
        description=(
            "The topic to trace. An exact match against `/api/themes` takes the "
            "precomputed path; anything else is embedded on the fly and counts "
            "against the rate limit."
        ),
    ),
    type: str = Query(
        "auto",
        description=(
            "Accepted for backwards compatibility and currently ignored. The path is "
            "chosen by whether `q` matches a built-in theme, not by this field."
        ),
    ),
):
    text = q_.strip()
    if not text:
        raise HTTPException(400, "要有 query")
    # 內建 8 個主題用預算好嘅**多變體**向量（跨約詞彙，準過將個詞生 embed）。
    # 實測：「國度」生 embed 只得 top1=.4894，因為和合本講「神的國」唔講「國度」。
    if text in THEME_META["themes"]:
        s = THEME_SIMS[:, THEME_META["themes"].index(text)].astype(np.float32)
        srt = np.sort(s)[::-1]
        top1 = float(srt[0]); margin = top1 - float(srt[5:20].mean())
        grounded, _rule = True, "theme"
    else:
        rate_limit(request)      # 公開；成本靠 rate limit 控，唔用登入牆
        qv = np.asarray(embed([text])[0], dtype=np.float32); qv /= np.linalg.norm(qv) + 1e-9
        s = E @ qv
        srt = np.sort(s)[::-1]
        top1 = float(srt[0]); margin = top1 - float(srt[5:20].mean())
        grounded, _rule = grounded_of(text, top1, margin)
    if not grounded:
        return {"grounded": False, "top1": round(top1, 4), "margin": round(margin, 4),
                "message": "搵唔到夠貼題嘅經文。Bibleome 唔會作經文——試下換個講法。",
                "hits": []}
    # 逐卷曲線
    bn = np.array([m["b"] for m in META])
    thr = float(np.quantile(s, 0.99))
    curve = []
    for b in sorted(set(bn.tolist())):
        idx = np.where(bn == b)[0]
        n = int(len(idx)); vol = int((s[idx] > thr).sum())
        # lift＝實際入選數 ÷ 該卷平時入選數。用 +2 假計數平滑：
        # 19 卷基礎率係 0（除零），細卷（46 節）基礎率又極不穩。
        exp = BOOK_BASE.get(b, 0.01) * n
        # 兩把尺，取**較保守**嗰把：
        #   lift_chance — 高唔高得過隨機（1% 均勻分佈）
        #   lift_base   — 高唔高得過呢卷自己平時（去詩篇偏）
        # 淨用 lift_base 會出事：19 卷嘅基礎率估到 0，除數趨零就放大噪音——
        # 約書亞記實際率得隨機 0.6 倍（低過隨機）都會顯示 ×3.0。
        # 要做「特徵卷」必須兩個條件都成立，所以 min。
        lift = round(min((vol + 2.0) / (0.01 * n + 2.0),
                         (vol + 2.0) / (exp + 2.0)), 2)
        curve.append({"b": b, "zh": BOOKS[b]["zh"], "t": BOOKS[b]["t"],
                      "density": round(float(s[idx].mean()), 5),
                      "volume": vol, "n": n,
                      "exp": round(exp, 1), "lift": lift})
    hits = []
    for i in np.argsort(s)[::-1][:40]:
        m = META[int(i)]
        t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), m["b"], m["c"], m["v"]), True)
        hits.append({"ref": f"{BOOKS[m['b']]['zh']} {m['c']}:{m['v']}", "b": m["b"], "c": m["c"], "v": m["v"],
                     "text": (t[0] if t else "")[:120], "cos": round(float(s[int(i)]), 4)})
    return {"grounded": True, "query": text, "rule": _rule, "top1": round(top1, 4), "margin": round(margin, 4),
            "curve": curve, "hits": hits, "themes": THEME_META["themes"]}


# ================= 小組查經：OIA 一站式材料（oia.md 學生版 worksheet 就係 schema）=====
# 教材每課出兩份文件：教師版（有答案）／學生版（空白）。呢個 endpoint 一次交齊材料，
# 前端按 mode 決定顯示定留白。
#
# 自動化梯度（bibleome_ui.md）：O 格機器填九成、I 格一半、A 格零。越白嘅地方越係你嘅。

def _ai_meta(pid, key, lang="en"):
    """攞已生成 AI 內容嘅 meta 欄（title／principle）。冇就回 None。

    點解唔另開 DB 欄：呢啲嘢 AI 生成嗰陣已經係該語言、已經過驗證。
    另開欄就要另外維護同步，而且會有「欄有值但同內容唔一致」嘅狀態。
    """
    r = q("""SELECT content FROM passage_ai WHERE passage_id=%s AND lang=%s
             AND citations_ok=1 AND retired=0 ORDER BY prompt_ver DESC LIMIT 1""", (pid, lang), True)
    if not r:
        return None
    try:
        return ((json.loads(r[0]).get("meta") or {}).get(key) or None)
    except Exception:
        return None


def _ai_title(pid, lang="en"):
    return _ai_meta(pid, "title", lang)


@app.get(
    "/api/group/{pid}",
    summary="Inductive (OIA) study material for one passage",
    description="""Observation\u2013Interpretation\u2013Application material for a single passage:
`ref`, `book_zh`, `b`, `c`, `v_start`, `v_end`, `genre`, `genre_label`, `title`,
`superscription`, `turning_verse` and more.

Get `pid` from `/api/group/passages/{book}/{ch}` (returned there as `id`) or from
`/api/peek/{b}/{c}/{v}`.""")
def group_study(pid: int = Path(..., description="Passage id. Returned as `id` by "
                                                 "/api/group/passages, and as `passage_id` elsewhere."),
                ver: int = Query(None, description="Pin a specific AI prompt version. "
                                                   "Omit to get the latest non-retired version.")):
    # ver = 睇舊版 AI（「舊版 AI 點講」）。OIA 三層、迴響註解、AI 分段全部
    # 出自同一份 content JSON，所以呢一個參數就切晒——唔使逐個面板各自記版本。
    try:
        p = q("""SELECT p.passage_id,p.book_no,p.chapter,p.v_start,p.v_end,p.title_zh,p.title_auto,
                        p.n_allusions_confirmed,p.n_allusions_candidate,p.loss_pct,p.chiasm_id,
                        p.top_themes,p.xref_in_count,p.principle,p.principle_type,p.superscription,
                        p.turning_verse,b.genre,b.name_zh,p.xt_var_pct
                 FROM passages p JOIN books b ON b.book_no=p.book_no WHERE p.passage_id=%s""", (pid,), True)
    except Exception:
        p = q("""SELECT p.passage_id,p.book_no,p.chapter,p.v_start,p.v_end,p.title_zh,p.title_auto,
                        p.n_allusions_confirmed,p.n_allusions_candidate,p.loss_pct,p.chiasm_id,
                        p.top_themes,p.xref_in_count,p.principle,p.principle_type,p.superscription,
                        p.turning_verse,b.genre,b.name_zh
                 FROM passages p JOIN books b ON b.book_no=p.book_no WHERE p.passage_id=%s""", (pid,), True)
    if not p:
        raise HTTPException(404, S("段落唔存在"))
    b, ch, v0, v1, genre, zh = p[1], p[2], p[3], p[4], p[17], p[18]

    verses = [{"v": v, "text": t} for v, t in q(
        """SELECT verse,text FROM verses WHERE translation=%s AND book_no=%s
           AND chapter=%s AND verse BETWEEN %s AND %s ORDER BY verse""", (disp_tr(), b, ch, v0, v1))]

    # ── O：分段依據（I-6）+ 訊號燈 ──
    cues = {}
    for v, ct, ev in q("""SELECT verse,cue_type,evidence FROM segment_cues
            WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s ORDER BY verse""",
                       (b, ch, v0, v1)):
        cues.setdefault(v, []).append(cue_row(ct, ev))
    _xtp = p[19] if len(p) > 19 else None
    sig = signals_of((0, 0, 0, 0, 0, p[7], p[8], p[9], p[10], p[11], p[12], _xtp))

    # ── O：七何（原文形態學抽得到嗰幾何；抽唔到嘅留白俾用戶自己觀察）──
    # 用 entities 表（本機統計對齊得出中文名）。⚠️ 唔可以用 morph LIKE '%Np%'——
    # 會誤中 HVNp3ms（希伯來動詞 Niphal 完成式），曾經令「做」「剩下」變咗人名。
    # zh_src='inferred' 嘅名（1-2 節樣本推斷，實測約 67% 準）加「?」標記。
    # 唔隱藏亦唔當事實——同節有兄弟姊妹名嗰陣任何統計方法都分唔開（伯 42:14 約伯三個女）。
    # 專名顯示：中文站行 name_zh，英文站行 name_kjv／name_en（KJV 拼法先——
    # 英語圈讀者對 "Simon Peter"／"Gennesaret" 呢類 KJV 拼法最熟）。
    # 「?」係「推斷得嚟、約 67% 準」嘅標記，兩種語言都要保留——
    # 唔保留就等於將一個有不確定性嘅名當咗事實講。
    _NM = ("COALESCE(e.name_zh,e.translit,e.name_en)" if cur_lang() != "en"
           else "COALESCE(e.name_kjv,e.name_en,e.translit,e.name_zh)")
    _sql = """SELECT DISTINCT CONCAT(""" + _NM + """,
               IF(e.zh_src='inferred' AND e.name_zh IS NOT NULL,'?',''))
             FROM words w JOIN entities e ON e.strong_no=w.strong_no
             WHERE w.book_no=%s AND w.chapter=%s AND w.verse BETWEEN %s AND %s
               AND e.is_current=1 AND e.kind IN {kinds}
             LIMIT {lim}"""
    who = [r[0] for r in q(_sql.format(kinds="('person','ambiguous','people')", lim=12),
                           (b, ch, v0, v1)) if r[0]]
    where = [r[0] for r in q(_sql.format(kinds="('place','ambiguous')", lim=8),
                             (b, ch, v0, v1)) if r[0]]
    when = sorted({c["e"] for vv in cues.values() for c in vv if c["t"] == "時間"})

    # ── O：表達手法——重複（段內重複出現嘅原文 lemma）──
    # 剔除功能詞：冠詞／介詞／連接詞／代名詞／小品詞，再加高頻虛詞 stoplist。
    # 唔剔嘅話 top 榜永遠係 αὐτός（佢）、εἰμί（是）——嗰啲唔係作者強調，係語法必需品。
    STOP = ("G846", "G1510", "G3588", "G2532", "G1161", "G3756", "G3361", "G1722",
            "G3739", "G3778", "G1473", "G4771", "G2192", "G1096", "G3004", "G2036",
            "H1961", "H3605", "H853", "H3808", "H834", "H559", "H413", "H5921")
    # ⚠️ 一定要順手帶埋 strong_no：唔帶嘅話下面就冇嘢可以查中文，
    # 用戶只會見到「ploîon ×6」——唔識希臘文嘅人完全讀唔明（2026-08-12 用戶報告）。
    repeats = [{"word": r[0], "n": r[1], "strong": r[2], "zh": zh_of_strong(r[2]), "en": en_of_strong(r[2])}
               for r in q("""SELECT
               COALESCE((SELECT {ecol} FROM entities e WHERE e.strong_no=w.strong_no AND e.is_current=1), l.translit) w_,
               COUNT(*) n, MIN(w.strong_no) sn
             FROM words w JOIN lexicon l ON l.strong_no=w.strong_no
             WHERE w.book_no=%s AND w.chapter=%s AND w.verse BETWEEN %s AND %s
               AND w.morph NOT LIKE 'HC%%' AND w.morph NOT LIKE 'CONJ%%'
               AND w.morph NOT LIKE 'HT%%' AND w.morph NOT LIKE 'T-%%'
               AND w.morph NOT LIKE 'HR%%' AND w.morph NOT LIKE 'PREP%%'
               AND w.morph NOT LIKE 'HP%%' AND w.morph NOT LIKE 'P-%%'
               AND w.morph NOT LIKE 'HD%%' AND w.morph NOT LIKE 'PRT%%'
               AND w.morph NOT LIKE 'R-%%' AND w.morph NOT LIKE 'D-%%'
               AND w.strong_no NOT IN %s
             GROUP BY w_ HAVING n>=3 ORDER BY n DESC LIMIT 6""".replace(
                   "{ecol}", "name_zh" if cur_lang() != "en" else "COALESCE(name_kjv,name_en)"),
                                                    (b, ch, v0, v1, STOP)) if r[0]]

    # ── I：解釋錨點（I-1，取段內所有節嘅 triple/double）──
    anchors = []
    for ab, ac_, av, lvl, cs, via, fv in q("""SELECT a_book,a_chapter,a_verse,level,cos,via,verse
             FROM verse_anchors WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s
             AND level IN ('triple','double')
             ORDER BY FIELD(level,'triple','double'), cos DESC LIMIT 10""", (b, ch, v0, v1)):
        t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), ab, ac_, av), True)
        anchors.append({"from_v": fv, "ref": f"{book_name(ab)} {ac_}:{av}", "b": ab, "c": ac_, "v": av,
                        "level": lvl, "cos": round(float(cs), 3), "via": via,
                        "text": (t[0] if t else "")[:90]})

    # ── I：問題清單，分 A／B／C（oia.md 第4課；三類可答性唔同）──
    # A 說明事實「多能找到答案」→ 掛得到材料；B 尋找原因「未必有確定答案」；C 含義「只出問題」
    questions = []
    # 頓號係中文標點——英文清單要用逗號，否則出「Simon、Peter」呢種混種。
    _j = "、" if cur_lang() != "en" else ", "
    if who:
        questions.append({"cls": "A", "has_answer": True,
                          "q": S("本段出現嘅人物（{who}）各自係邊個？佢哋之間有咩關係？", who=_j.join(who[:4]))})
    if where:
        questions.append({"cls": "A", "has_answer": True,
                          "q": S("「{place}」係咩地方？嗰度有咩特別？", place=where[0])})
    if when:
        questions.append({"cls": "A", "has_answer": True,
                          "q": S("本段嘅時間標記（{when}）指緊幾時？", when=_j.join(when[:3]))})
    if repeats:
        _r0 = repeats[0]
        _g = _r0.get("zh") if cur_lang() != "en" else (_r0.get("en") or _r0.get("zh"))
        _br = ("（", "）") if cur_lang() != "en" else (" (", ")")
        _w0 = _r0["word"] + (f"{_br[0]}{_g}{_br[1]}" if _g and _g != _r0["word"] else "")
        questions.append({"cls": "C", "has_answer": False,
                          "q": S("「{word}」喺本段出現咗 {n} 次。作者點解要重複？呢個重複想強調咩？",
                                 word=_w0, n=_r0["n"])})
    if p[7] or p[8]:
        questions.append({"cls": "C", "has_answer": False,
                          "q": S("本段呼應緊舊約經文。第一世紀讀者聽到會諗起咩？呢個背景點改變你對本段嘅理解？")})
    if p[10]:
        questions.append({"cls": "C", "has_answer": False,
                          "q": S("本段屬於一個對稱結構。點解作者將中心放喺嗰度？")})
    if p[9] and p[9] >= 80:
        questions.append({"cls": "A", "has_answer": True,
                          "q": S("本段中譯損耗偏高。原文邊個字譯唔到出嚟？")})
    if _xtp is not None and _xtp >= 90:
        questions.append({"cls": "A", "has_answer": True,
                          "q": S("本段譯本分歧偏高。各譯本喺邊度讀法唔同？")})
    for c in [c for vv in cues.values() for c in vv if c["t"] == "介詞"][:1]:
        questions.append({"cls": "B", "has_answer": False,
                          "q": S("本段開頭有轉折連接詞「{conj}」。作者點解喺呢度轉？同上一段係咩關係？",
                                 conj=c["e"])})
    questions.append({"cls": "C", "q": S("本段嘅中心思想係咩？"), "has_answer": False})
    questions.append({"cls": "B", "q": S("作者寫呢段嘅目的係咩？對當時受眾有咩意義？"), "has_answer": False})

    # ── A：教材八問按文體出題（oia.md §5.6）──
    prompts = soap_prompts(b, ch, v0)["prompts"]

    return {"passage_id": pid, "ref": f"{book_name(b)} {ch}:{v0}-{v1}", "book_zh": book_name(b), "b": b, "c": ch,
            "v_start": v0, "v_end": v1, "genre": genre, "genre_label": genre_label(genre),
            # 段落標題：DB 嗰個係中文（title_auto／title_zh）。英文站冇對應欄，
            # 但 AI 內容本身就有一個 meta.title——已經係該語言、已經過驗證，
            # 直接用返佢好過再開一欄或者即場翻譯。冇生成過就唔出標題（好過出中文）。
            "title": (p[6] or p[5]) if cur_lang() != "en" else _ai_title(pid),
            "superscription": p[15], "turning_verse": p[16],
            # principle 係中文欄（IA-3 批跑）。英文站行英文 AI 嘅 meta.principle，
            # 冇就唔出——出返中文比空白更差。
            "principle": (p[13] if cur_lang() != "en" else _ai_meta(pid, "principle")),
            "principle_type": p[14],
            "verses": verses, "cues": cues, "signals": sig,
            "who": who, "where": where, "when": when, "repeats": repeats,
            "study_track": _classify_study_track(b, genre),
            "mechanical_layout": _build_mechanical_layout(verses, lang=cur_lang()),
            "anchors": _sort_and_tag_anchors(anchors, b, lang=cur_lang()),
            "questions": questions, "apply_prompts": prompts,
            "xt_verses": xt_passage_verses(b, ch, v0, v1, limit=8),
            **ai_for_group(pid, questions=questions, ver=ver)}


def _qkey(t):
    """問題文字正規化，淨低漢字／字母數字。模型抄問題嗰陣好易變咗全形標點、
    或者「？」變「?」、「嘅」變「的」——逐字比對一定對唔上。"""
    return "".join(c for c in (t or "") if c.isalnum())


def match_answers(questions, answers):
    """AI 答案 → 系統問題。prompt 叫佢「抄返系統出嗰條」，但抄嘅時候會有出入
    （標點、語氣詞、截短），所以正規化之後先試完全相等，再試互相包含，
    最後用字元重疊率（Jaccard）配對，門檻 0.55。

    ⚠️ 配唔到嘅**唔可以靜靜掉咗**——嗰啲往往就係模型自己另外提嘅好問題。
    回傳 (已配對嘅 index → answer, 配唔到嘅 answer list)，由前端決定點擺。
    """
    keys = [_qkey(q["q"]) for q in questions]
    hit, orphan, used = {}, [], set()
    for a in answers or []:
        ak = _qkey(a.get("question"))
        if not ak:
            orphan.append(a)
            continue
        best, score = None, 0.0
        for i, k in enumerate(keys):
            if i in used or not k:
                continue
            if k == ak or k in ak or ak in k:
                best, score = i, 1.0
                break
            sa, sb = set(k), set(ak)
            j = len(sa & sb) / len(sa | sb)
            if j > score:
                best, score = i, j
        if best is not None and score >= 0.55:
            hit[best] = a
            used.add(best)
        else:
            orphan.append(a)
    return hit, orphan


def ai_for_group(pid, lang=None, questions=None, ver=None):
    lang = lang or cur_lang()
    """OIA 頁要用嘅 AI 內容。冇生成過就回空 dict——前端見唔到 key 就唔畫，
    唔會出一堆空標題（2026-08-12 用戶要求：AI 內容整合入 OIA）。"""
    d = ai_cached(pid, lang, ver=ver)
    if not d:
        return {"ai": None}
    c = d["content"]
    # 答案掛返落對應嘅問題度（2026-08-12 用戶要求：整合入問題清單）。
    # 喺服務端做唔喺前端做——配對規則有門檻同 fallback，兩份實作一定會 drift。
    ans = c.get("answers") or []
    orphan = ans
    if questions is not None:
        hit, orphan = match_answers(questions, ans)
        for i, qq in enumerate(questions):
            if i in hit:
                qq["ai_answer"] = hit[i]
    # Project 159: Hydrate N-language hashtags from normalized index (falls back to JSON payload)
    _hts = []
    try:
        from hashtag_routes import fetch_passage_hashtags_db
        _hc = db()
        try:
            _hts = fetch_passage_hashtags_db(_hc, pid, lang=lang, prompt_ver=d.get("cur_ver"))
        finally:
            _hc.close()
    except Exception:
        _hts = []
    if not _hts and isinstance(c.get("hashtags"), list):
        _hts = c.get("hashtags") or []
    return {"ai": {
        "meta": c.get("meta") or {},
        "reading_lens": c.get("reading_lens"),
        "parallel_comparison": c.get("parallel_comparison") or [],
        "context_insight": c.get("context_insight"),
        "observations": c.get("observations") or [],
        "layer_notes": c.get("layer_notes") or {},
        "theses": c.get("theses") or [],
        "answers": ans,
        "answers_extra": orphan,
        "tensions": c.get("tensions") or [],
        "applications": c.get("applications") or [],
        "insight": c.get("insight"),
        "hashtags": _hts,
        "divergence_notes": c.get("divergence_notes") or [],
        "model": d["model"], "created_at": d["created_at"],
        "prompt_ver": d["prompt_ver"], "stale": d["stale"],
        # 版本清單跟住內容一齊出，前端唔使多叫一次 API——
        # 分開攞就會有「清單同顯示緊嗰版唔同步」呢種 drift。
        "versions": d.get("versions") or [], "cur_ver": d.get("cur_ver"),
    }, "ai_gloss": d.get("gloss_index") or {},
        "obs_kind_label": {k: v.get(lang) or k for k, v in OBS_KIND.items()}}


@app.get(
    "/api/group/passages/{book}/{ch}",
    summary="List the study passages (pericopes) in a chapter",
    description="""Returns `passages`, each with `id`, `v_start`, `v_end` and a `label`.

\u26a0\ufe0f Field-name trap: the passage identifier is called `id` in this response, but
every other endpoint calls the same value `pid` (path parameter) or `passage_id`
(response field). They are the same number \u2014 pass `id` straight through to
`/api/group/{pid}` and `/api/passage/{pid}/*`.""")
def group_passages(book: str = Path(..., description=BOOK_DESC),
                   ch: int = Path(..., description="Chapter number.")):
    b = book_no(book)
    if not b:
        raise HTTPException(404, S("書卷唔存在"))
    rows = q("""SELECT passage_id,v_start,v_end,title_auto,title_zh FROM passages
                WHERE method=%s AND book_no=%s AND chapter=%s ORDER BY v_start""", (SEG_METHOD, b, ch))
    # 段落標題係中文欄——英文站行 AI meta.title，冇就淨出節範圍（好過出中文）
    _en = cur_lang() == "en"
    out = []
    for r in rows:
        t = _ai_title(r[0]) if _en else (r[3] or r[4])
        out.append({"id": r[0], "v_start": r[1], "v_end": r[2],
                    "label": f"{ch}:{r[1]}-{r[2]}" + (f"　{t}" if t else "")})
    return {"passages": out}


@app.get(
    "/api/entities",
    summary="All named people and places",
    description="""The complete list of biblical people and places that carry a Chinese name —
about 2,900 entries, roughly 30KB gzipped, cached for one hour. Intended to be
fetched once and filtered client-side rather than queried per keystroke.

Item fields (short keys, because the list is large):
- `z` — Chinese name
- `e` — English name (KJV form where available)
- `t` — transliteration of the original
- `k` — kind: `person`, `place`, `divine` (names and titles of God), `people`
  (nations and tribes), `ambiguous` (the same name denotes more than one
  referent), `unknown`
- `v` — number of verses the entity appears in; the list is sorted by this,
  descending
- `s` — provenance of the Chinese name""")
def entities_list():
    """全部有中文名嘅人物／地名，俾專題輸入框做自動完成。

    一次過落再喺前端 filter，唔逐個 keystroke 打 API——2,000 幾筆嘅量
    完全食得住（gzip 後約 30KB），而且打字唔會有延遲。
    """
    rows = q("""SELECT name_zh, COALESCE(name_kjv,name_en), translit, kind, n_verses, zh_src
                FROM entities
                WHERE is_current=1 AND name_zh IS NOT NULL
                  AND kind NOT IN ('notname')
                ORDER BY n_verses DESC""")
    return JSONResponse(
        {"n": len(rows),
         "items": [{"z": r[0], "e": r[1], "t": r[2], "k": r[3], "v": r[4],
                    "s": r[5]} for r in rows]},
        headers={"Cache-Control": "public, max-age=3600"})


@app.get(
    "/api/themes",
    summary="The eight built-in study themes",
    description=(
        "The eight themes that have precomputed whole-Bible vectors.\n\n"
        "The strings returned here are **identifiers, not display labels** — they stay "
        "Chinese on the English site, and they are the exact values accepted by "
        "`/api/topic?q=` and by the `theme` field of `POST /api/resonance`. Pass them "
        "through verbatim. A translated or paraphrased theme name will miss the "
        "precomputed vector and silently fall back to on-the-fly embedding, which is "
        "both slower and less accurate (see `/api/topic`)."
    ),
)
def themes():
    return {"themes": THEME_META["themes"]}


# ================= 個人化（UI-3） =================
class NoteIn(BaseModel):
    b: int; c: int; v: int; text: str


@app.post("/api/note", include_in_schema=False)
def add_note(inp: NoteIn, request: Request):
    u = need_user(request)
    c_ = db(); cur = c_.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS user_notes (
      id INT AUTO_INCREMENT PRIMARY KEY, user_key VARCHAR(64), book_no TINYINT,
      chapter SMALLINT, verse SMALLINT, note TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      KEY k_u (user_key), KEY k_ref (book_no,chapter,verse)) CHARACTER SET utf8mb4""")
    cur.execute("INSERT INTO user_notes (user_key,book_no,chapter,verse,note) VALUES (%s,%s,%s,%s,%s)",
                (u, inp.b, inp.c, inp.v, inp.text[:2000]))
    c_.close()
    return {"ok": True}


@app.get("/api/notes", include_in_schema=False)
def list_notes(request: Request, b: int | None = None, c: int | None = None):
    u = need_user(request)
    try:
        if b and c:
            rows = q("SELECT id,book_no,chapter,verse,note FROM user_notes WHERE user_key=%s AND book_no=%s AND chapter=%s ORDER BY verse", (u, b, c))
        else:
            rows = q("SELECT id,book_no,chapter,verse,note FROM user_notes WHERE user_key=%s ORDER BY id DESC LIMIT 200", (u,))
    except Exception:
        return {"notes": []}
    return {"notes": [{"id": r[0], "ref": f"{BOOKS[r[1]]['zh']} {r[2]}:{r[3]}",
                       "b": r[1], "c": r[2], "v": r[3], "note": r[4]} for r in rows]}


# ================= A-3 SOAP 靈修迴路（bibleome_a.md A-3）=================
# S = 經文（現成）／O = 訊號摘要＋文脈卡（現成，呢個係 Bibleome 版 SOAP 嘅差異化）
# A = 用戶寫「呢段對我今日嘅意思」／P = 用戶寫禱告
#
# ⚠️ 鐵律（bibleome_a.md §0b 第2點「應用係行為，唔係文字」）：
#     用戶筆記**唔會**入任何 LLM prompt。唔係技術做唔到，係做到咗反而摧毀咗
#     要達成嘅嘢——你俾 AI 代寫應用，等於將本應發生喺你身上嘅過程外判咗。
#     除非用戶明示撳「幫我整理」，否則呢啲文字唔會離開資料庫。

def ensure_soap(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS soap_entries (
      id INT AUTO_INCREMENT PRIMARY KEY, user_key VARCHAR(64) NOT NULL,
      passage_id INT NULL, book_no TINYINT, chapter SMALLINT, verse SMALLINT,
      a_text TEXT, p_text TEXT,
      created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      KEY k_u (user_key), KEY k_p (passage_id), KEY k_ref (book_no,chapter,verse)
    ) CHARACTER SET utf8mb4""")


class SoapIn(BaseModel):
    b: int; c: int; v: int
    passage_id: int | None = None
    a_text: str = ""
    p_text: str = ""


@app.post("/api/soap", include_in_schema=False)
def save_soap(inp: SoapIn, request: Request):
    u = need_user(request)
    if not (inp.a_text.strip() or inp.p_text.strip()):
        raise HTTPException(400, "A 同 P 至少要寫一格")
    c_ = db(); cur = c_.cursor()
    ensure_soap(cur)
    cur.execute("""INSERT INTO soap_entries (user_key,passage_id,book_no,chapter,verse,a_text,p_text)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (u, inp.passage_id, inp.b, inp.c, inp.v,
                 inp.a_text[:4000], inp.p_text[:4000]))
    c_.close()
    return {"ok": True}


@app.get(
    "/api/soap/prompts",
    summary="Application questions for a passage, chosen by genre",
    description=(
        "Three application questions drawn from the eight in *Basic Bible Study Method*, "
        "lesson 5, selected by the book's literary genre — narrative asks about the "
        "characters and about God, discourse asks about principle and obedience, poetry "
        "asks about resonance and insight.\n\n"
        "⚠️ The questions depend on the **book** only. `c` and `v` are accepted so the "
        "call mirrors every other reference-taking endpoint, but they do not change the "
        "result: every chapter of Romans returns the same three questions. Do not present "
        "them as passage-specific.\n\n"
        "`genre` is a stable Chinese identifier (`記敘`, `論說`, `詩歌智慧`, `先知`, "
        "`律法`, `啟示`) and stays Chinese in every language; `genre_label` is the display "
        "string and follows the site language. Branch on `genre`, show `genre_label`.\n\n"
        "These are questions to hand to the reader, not questions to answer on their "
        "behalf. Bibleome fills in observation almost entirely and interpretation about "
        "halfway, and leaves application deliberately blank — the blank is the point."
    ),
)
def soap_prompts(
    b: int = Query(..., description="Book number, 1-66 (see `/api/books`). This alone selects the questions."),
    c: int = Query(..., description="Chapter. Accepted for reference symmetry; does not affect the result."),
    v: int = Query(..., description="Verse. Accepted for reference symmetry; does not affect the result."),
):
    """A 格提示語——**唔留空白框**（空白框係最勸退嘅 UI）。
    用 oia.md §5.6 教材八條現成提問，按文體出題。"""
    Q = {
        1: "這段經文所描述的處境與你現時的生活有何相似之處？",
        2: "有什麼原則可應用於你的處境中？如何應用？",
        3: "你認為自己像哪個人物？為什麼？你對自己有何新發現？",
        4: "從這段經文中，你對神有何新的認識？",
        5: "哪一個重點最吸引你？為什麼？",
        6: "經文提出的重點中，有哪些你覺得難以實踐？困難何在？怎樣去克服？",
        7: "經文提出的要求／教訓你做到嗎？尚欠什麼？你打算怎樣改善？",
        8: "經文中有什麼地方能引起你的共鳴嗎？作者的體會或洞見對你有何啟發？",
    }
    # 教材原文係中文。英文版唔係逐字直譯——係同一條問題用英文自然嘅問法，
    # 但**問嘅嘢一樣**（編號對應），咁樣兩個站問緊同一批問題。
    Q_EN = {
        1: "How does the situation in this passage resemble your life right now?",
        2: "What principle here applies to your situation — and how would you apply it?",
        3: "Which figure here do you most resemble, and why? What does that show you about yourself?",
        4: "What do you learn about God from this passage that you did not see before?",
        5: "Which point here draws you most strongly, and why?",
        6: "Which of these points do you find hardest to live out? Where is the difficulty, "
           "and how might you work through it?",
        7: "Are you doing what this passage asks? What is still missing, and what would you change?",
        8: "Where does this passage resonate with you? What does the writer's insight open up for you?",
    }
    g = q("SELECT genre FROM books WHERE book_no=%s", (b,), True)
    genre = g[0] if g else None
    pick = {"記敘": [3, 4, 1], "論說": [2, 6, 7], "詩歌智慧": [8, 5, 4],
            "先知": [4, 2, 5], "律法": [2, 7, 4], "啟示": [4, 5, 8]}.get(genre, [1, 4, 5])
    _Q = Q_EN if cur_lang() == "en" else Q
    return {"genre": genre, "genre_label": genre_label(genre), "prompts": [_Q[i] for i in pick],
            "source": ("Basic Bible Study Method, lesson 5 (application questions)"
                       if cur_lang() == "en" else "《基本查經法》第五課 應用提問（oia.md §5.6）")}


@app.get("/api/soap/mine", include_in_schema=False)
def my_soap(request: Request, b: int | None = None, c: int | None = None):
    """回訪用：**被動浮現**，你唔返嚟佢唔出聲（bibleome_a.md A-5 §等候神：唔 push）"""
    u = need_user(request)
    c_ = db(); cur = c_.cursor(); ensure_soap(cur); c_.close()
    if b and c:
        rows = q("""SELECT id,book_no,chapter,verse,a_text,p_text,created_at,
                    TIMESTAMPDIFF(MONTH,created_at,NOW()) FROM soap_entries
                    WHERE user_key=%s AND book_no=%s AND chapter=%s ORDER BY id DESC""", (u, b, c))
    else:
        rows = q("""SELECT id,book_no,chapter,verse,a_text,p_text,created_at,
                    TIMESTAMPDIFF(MONTH,created_at,NOW()) FROM soap_entries
                    WHERE user_key=%s ORDER BY id DESC LIMIT 100""", (u,))
    return {"entries": [{"id": r[0], "ref": f"{BOOKS[r[1]]['zh']} {r[2]}:{r[3]}",
                         "b": r[1], "c": r[2], "v": r[3], "a": r[4], "p": r[5],
                         "at": str(r[6])[:10], "months_ago": r[7]} for r in rows]}


class BookmarkIn(BaseModel):
    b: int; c: int; v: int


@app.post("/api/bookmark", include_in_schema=False)
def bookmark(inp: BookmarkIn, request: Request):
    u = need_user(request)
    c_ = db(); cur = c_.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS bookmarks (
      id INT AUTO_INCREMENT PRIMARY KEY, user_key VARCHAR(64), book_no TINYINT,
      chapter SMALLINT, verse SMALLINT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      UNIQUE KEY u_bm (user_key,book_no,chapter,verse)) CHARACTER SET utf8mb4""")
    cur.execute("INSERT IGNORE INTO bookmarks (user_key,book_no,chapter,verse) VALUES (%s,%s,%s,%s)",
                (u, inp.b, inp.c, inp.v))
    c_.close()
    return {"ok": True}


@app.get("/api/bookmarks", include_in_schema=False)
def list_bookmarks(request: Request):
    u = need_user(request)
    try:
        rows = q("SELECT book_no,chapter,verse FROM bookmarks WHERE user_key=%s ORDER BY book_no,chapter,verse", (u,))
    except Exception:
        return {"bookmarks": []}
    out = []
    for b, c_, v in rows:
        t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), b, c_, v), True)
        out.append({"ref": f"{book_name(b)} {c_}:{v}", "b": b, "c": c_, "v": v, "text": (t[0] if t else "")[:90]})
    return {"bookmarks": out}


class FeedbackIn(BaseModel):
    passage_id: int
    note: str | None = None


# LF-1：全站唯一「唔使登入又會寫 DB」嘅 endpoint。開咗 CORS 之後任何網站都 call 到，
# 所以要獨立限流。⚠️ 唔可以共用 _RL（搜尋嗰個 bucket）——共用即係「搵咗 40 次嘢就報唔到錯」，
# 罰嘅係最勤力嗰批用戶。回報係人手動作，每個鐘 10 次已經好鬆。
FB_RL_MAX, FB_RL_WIN = 10, 3600
_FBRL = {}


@app.post("/api/feedback/segmentation", include_in_schema=False)
def seg_feedback(inp: FeedbackIn, request: Request):
    ip = client_ip(request)
    now = time.time()
    hits = [t for t in _FBRL.get(ip, []) if now - t < FB_RL_WIN]
    if len(hits) >= FB_RL_MAX:
        raise HTTPException(429, f"回報太頻密，請等陣再試（每小時 {FB_RL_MAX} 次）")
    # ⚠️ 計數要喺驗證**之前**入帳——計「嘗試」唔係計「成功」。
    # 掉轉嘅話，亂 send 無效 passage_id 就係一條完全唔受限嘅路。
    hits.append(now); _FBRL[ip] = hits
    # 唔存在嘅 passage_id 一律擋——否則呢個表可以俾人灌爆孤兒 row，
    # 而分段改善係靠人手睇呢個表，垃圾多過訊號就等於呢個功能死咗。
    if not q("SELECT 1 FROM passages WHERE passage_id=%s", (inp.passage_id,), True):
        raise HTTPException(404, S("段落唔存在"))
    if len(_FBRL) > 5000:
        for k in [k for k, v in _FBRL.items() if not v or now - v[-1] > FB_RL_WIN]:
            _FBRL.pop(k, None)
    u = user_of(request) or "anon"
    c_ = db(); cur = c_.cursor()
    cur.execute("INSERT INTO segment_feedback (passage_id,user_key,note) VALUES (%s,%s,%s)",
                (inp.passage_id, u, (inp.note or "")[:255]))
    c_.close()
    return {"ok": True, "message": "多謝回報，會用嚟改善自動分段。"}


# ================= LLM job queue（UI-3 備課／驗講章） =================
def ensure_jobs():
    c_ = db(); cur = c_.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS llm_jobs (
      job_id INT AUTO_INCREMENT PRIMARY KEY, kind VARCHAR(20), user_key VARCHAR(64),
      payload JSON, status ENUM('queued','running','done','error') DEFAULT 'queued',
      result LONGTEXT, error TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      finished_at DATETIME DEFAULT NULL, KEY k_st (status)) CHARACTER SET utf8mb4""")
    c_.close()


ensure_jobs()
QUOTA_PER_DAY = 20


def check_quota(u):
    n = q("SELECT COUNT(*) FROM llm_jobs WHERE user_key=%s AND created_at>DATE_SUB(NOW(),INTERVAL 1 DAY)", (u,), True)[0]
    if n >= QUOTA_PER_DAY:
        raise HTTPException(429, f"今日配額已用完（{QUOTA_PER_DAY} 次／日）")


def claude(prompt, timeout=600, model=None):
    """prompt 經 **stdin** 入，唔再寫 temp file 用 `@path` 叫 CLI 自己讀。

    ⚠️ 舊寫法係一個間歇性故障源：`@/tmp/xxx.txt` 要行 CLI 嘅檔案讀取權限，
    非互動模式（-p）批唔到就會回一句「我無法讀取…請批准讀取權限」——
    唔係 JSON，於是變成「LLM 冇回 JSON」，兩次重試 20 秒內連環失敗。
    2026-08-11 實測踩中（羅 8:19-32）。stdin 冇呢個相依，39KB payload 實測冇問題。
    """
    r = subprocess.run(["claude", "-p", "--model", model or LLM_MODEL],
                       input=prompt, capture_output=True, text=True, timeout=timeout,
                       # HOME 決定 claude CLI 攞邊個帳號嘅認證。生產（PrimaryHost）係 ching，
                       # 但 WorkerHost 冇呢個 user——寫死就本機測唔到，所以開返個環境變數。
                       env={**os.environ, "HOME": os.environ.get("BIBLEOME_CLI_HOME", "/home/ching")})
    return (r.stdout or "").strip()


def run_job(job_id):
    c_ = db(); cur = c_.cursor()
    cur.execute("UPDATE llm_jobs SET status='running' WHERE job_id=%s", (job_id,))
    cur.execute("SELECT kind,payload FROM llm_jobs WHERE job_id=%s", (job_id,))
    kind, payload = cur.fetchone()
    p = json.loads(payload)
    try:
        out = build_brief(p) if kind == "brief" else audit_sermon(p)
        cur.execute("UPDATE llm_jobs SET status='done',result=%s,finished_at=NOW() WHERE job_id=%s",
                    (json.dumps(out, ensure_ascii=False), job_id))
    except Exception as e:
        cur.execute("UPDATE llm_jobs SET status='error',error=%s,finished_at=NOW() WHERE job_id=%s",
                    (str(e)[:500], job_id))
    c_.close()


# ⚠️ {1,8} 唔可以再收窄。原本係 {1,6}，但「帖撒羅尼迦前書／後書」有 7 個字——
# regex 只食到最後 6 個（「撒羅尼迦前書」），ZH2NO 查唔到，而下面係 `continue` 靜靜哋跳過。
# 後果：任何寫成「帖撒羅尼迦前書 4:14」嘅引用**完全冇經過驗證**就出街，
# 連「經文唔存在（疑似作經文）」都捉唔到。2026-08-11 由 IA-8 citation 驗證撞出嚟。
REF_RE = re.compile(r"([一-鿿]{1,8})\s*(\d+)\s*[:：]\s*(\d+)")


def zh_book_no(bz):
    """中文書卷名 → book_no。regex 可能連前面嘅字一齊食咗（「在帖撒羅尼迦前書」），
    所以由左邊逐個字剝，攞最長嘅合法書卷名。"""
    for i in range(len(bz)):
        if bz[i:] in ZH2NO:
            return ZH2NO[bz[i:]], bz[i:]
    return None, bz


def validate_citations(answer, allowed_refs):
    """§3.1：引用 chip 經驗證先出街。回傳 (ok_refs, violations)"""
    ok, bad = [], []
    allow = {r.replace(" ", "") for r in allowed_refs}
    for bz, c_, v in REF_RE.findall(answer or ""):
        no, bz = zh_book_no(bz)
        if no is None:
            continue
        exists = q("SELECT 1 FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), no, int(c_), int(v)), True)
        ref = f"{bz} {c_}:{v}"
        if not exists:
            bad.append({"ref": ref, "reason": "經文唔存在（疑似作經文）"})
        elif ref.replace(" ", "") not in allow:
            bad.append({"ref": ref, "reason": "唔喺檢索結果內（違反 retrieved-only）"})
        else:
            ok.append(ref)
    return ok, bad


def gather_material(b, ch, v0, v1):
    verses = [{"v": v, "cut": (q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), b, ch, v), True) or [""])[0]}
              for v in range(v0, v1 + 1)]
    idx = [IDX[(b, ch, v)] for v in range(v0, v1 + 1) if (b, ch, v) in IDX]
    allu = []
    if idx:
        qv = E[idx].mean(0); qv /= np.linalg.norm(qv) + 1e-9
        s = E @ qv
        for i in np.argsort(s)[::-1]:
            m = META[int(i)]
            if m["b"] == b and m["c"] == ch:
                continue
            t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), m["b"], m["c"], m["v"]), True)
            allu.append({"ref": f"{BOOKS[m['b']]['zh']} {m['c']}:{m['v']}", "text": (t[0] if t else "")[:100],
                         "cos": round(float(s[int(i)]), 4)})
            if len(allu) >= 8:
                break
    words = [{"g": w[0], "translit": w[1], "strong": w[2], "def": (q("SELECT definition FROM lexicon WHERE strong_no=%s", (w[2],), True) or [""])[0][:90]}
             for w in q("SELECT surface,translit,strong_no FROM words WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s ORDER BY verse,position LIMIT 25", (b, ch, v0, v1))]
    return verses, allu, words


def build_brief(p):
    b, ch, v0, v1 = p["b"], p["c"], p["v0"], p["v1"]
    verses, allu, words = gather_material(b, ch, v0, v1)
    ref = f"{book_name(b)} {ch}:{v0}-{v1}"
    allowed = [f"{ref.split()[0]} {ch}:{x['v']}" for x in verses] + [a["ref"] for a in allu]
    material = json.dumps({"段落": ref, "經文": verses, "原文關鍵詞": words[:14], "跨卷呼應": allu},
                          ensure_ascii=False)
    prompt = f"""你係聖經研經助手，為傳道人備課生成「研經簡報」。

【已檢索材料——只准用呢啲，唔准引用材料以外嘅經文】
{material}

輸出 JSON：
{{
 "段落主旨": "80字內",
 "文學文脈": "60字內",
 "原文亮點": ["3個，每個30字內，要用返上面提供嘅原文詞"],
 "跨卷呼應": ["2-3個，格式：經文ref — 點呼應（25字內）"],
 "時代論觀點": "70字內",
 "聖約神學觀點": "70字內",
 "小組討論題": ["3條開放式問題"],
 "應用": "80字內"
}}
只輸出 JSON，唔好 markdown fence。"""
    out = claude(prompt)
    m = re.search(r"\{.*\}", out, re.S)
    data = json.loads(m.group(0)) if m else {"error": "LLM 輸出格式錯誤"}
    ok, bad = validate_citations(json.dumps(data, ensure_ascii=False), allowed)
    return {"ref": ref, "brief": data, "material": {"verses": verses, "allusions": allu, "words": words[:14]},
            "citations": {"verified": ok, "violations": bad}}


def audit_sermon(p):
    text = p["text"][:8000]
    paras = [x.strip() for x in re.split(r"\n\s*\n", text) if len(x.strip()) > 15][:12]
    results = []
    for para in paras:
        qv = np.asarray(embed([para])[0], dtype=np.float32); qv /= np.linalg.norm(qv) + 1e-9
        s = E @ qv
        srt = np.sort(s)[::-1]
        top1 = float(srt[0]); margin = top1 - float(srt[5:20].mean())
        hits = []
        for i in np.argsort(s)[::-1][:5]:
            m = META[int(i)]
            t = q("SELECT text FROM verses WHERE translation=%s AND book_no=%s AND chapter=%s AND verse=%s", (disp_tr(), m["b"], m["c"], m["v"]), True)
            hits.append({"ref": f"{BOOKS[m['b']]['zh']} {m['c']}:{m['v']}", "text": (t[0] if t else "")[:90],
                         "cos": round(float(s[int(i)]), 4)})
        grounded, _r = grounded_of(para, top1, margin)
        cited_ok, cited_bad = validate_citations(para, [h["ref"] for h in hits])
        results.append({"para": para[:300], "grounded": grounded, "top1": round(top1, 4),
                        "margin": round(margin, 4), "support": hits,
                        "citations": {"verified": cited_ok, "violations": cited_bad},
                        "verdict": ("有經文支持" if grounded else "經文支持度低——呢段講法喺聖經搵唔到貼題支持")})
    weak = sum(1 for r in results if not r["grounded"])
    return {"n_paragraphs": len(results), "weak": weak,
            "summary": f"{len(results)} 段之中 {weak} 段經文支持度低",
            "paragraphs": results}


class BriefIn(BaseModel):
    b: int; c: int; v0: int; v1: int


@app.post("/api/brief", include_in_schema=False)
def api_brief(inp: BriefIn, request: Request):
    u = need_user(request); check_quota(u)
    c_ = db(); cur = c_.cursor()
    cur.execute("INSERT INTO llm_jobs (kind,user_key,payload) VALUES ('brief',%s,%s)",
                (u, json.dumps(inp.dict())))
    jid = cur.lastrowid; c_.close()
    threading.Thread(target=run_job, args=(jid,), daemon=True).start()
    return {"job_id": jid, "status": "queued"}


class SermonIn(BaseModel):
    text: str = Field(
        ...,
        description=(
            "The draft to check. Truncated at 8,000 characters; split into paragraphs on "
            "blank lines, paragraphs of 15 characters or fewer dropped, first 12 examined."
        ),
    )


@app.post(
    "/api/sermon/audit",
    summary="Check a draft's paragraphs against scripture",
    description=(
        "Takes prose — a sermon draft, a devotional, a talk — and reports, paragraph by "
        "paragraph, whether scripture actually supports it. **No LLM is involved**: this "
        "is embedding similarity plus retrieval, which is why it is free rather than "
        "behind the quota that guards study briefs.\n\n"
        "Input is `text`, truncated at 8,000 characters. Paragraphs are split on blank "
        "lines; anything 15 characters or shorter is dropped, and at most the first 12 "
        "are examined. Each paragraph costs one embedding, so a 12-paragraph draft "
        "consumes 12 of the 40 calls per IP per 5 minutes.\n\n"
        "Per paragraph you get `grounded`, the five closest verses in `support` with "
        "their `cos`, and `citations`: `verified` lists the references the paragraph "
        "cites that retrieval agrees with, `violations` lists references the paragraph "
        "cites that the text does not in fact support. That second list is the point of "
        "the endpoint — surface it first.\n\n"
        "`verdict` and the top-level `summary` are Chinese strings regardless of request "
        "language. Branch on the `grounded` boolean and on `weak` (the count of "
        "unsupported paragraphs); do not pass the Chinese strings to an English reader.\n\n"
        "A 503 means the embedding backend is unavailable, not that the draft is weak."
    ),
)
def api_sermon(inp: SermonIn, request: Request):
    """驗講章**冇 call LLM**——audit_sermon() 純 embedding + 檢索。

    原本同研經簡報一齊擺喺登入牆後面，但咁樣違反上面 §8 政策（檢索免費、LLM 先收費），
    而站台根本冇登入 UI（magic-link SMTP 未配置、冇 users 表），結果係呢個工具
    由上線到 2026-08-11 為止一次都冇人用過（llm_jobs 表 0 筆）。
    解封：冇 LLM 就唔使 job queue，改同步回應；濫用由 rate_limit 擋（同專題一致）。
    研經簡報唔跟——佢真係 call opus，登入牆保留。
    """
    n = len([x for x in re.split(r"\n\s*\n", inp.text[:8000]) if len(x.strip()) > 15][:12])
    if not n:
        raise HTTPException(400, "冇夠長嘅段落（每段最少 15 字，段落之間用空行分隔）")
    rate_limit(request, cost=n)          # 一段一個 embedding，成本照實算
    try:
        return audit_sermon({"text": inp.text})
    except Exception as e:
        # Ollama 掛咗／未載模型會由 embed() 掟上嚟，原本變 500「Internal Server Error」
        # 白畫面，用家唔知發生咩事。講清楚係後端問題，唔係佢貼錯嘢。
        raise HTTPException(503, f"語義引擎暫時用唔到，稍後再試（{str(e)[:80]}）")


@app.get("/api/job/{jid}", include_in_schema=False)
def job_status(jid: int, request: Request):
    need_user(request)
    r = q("SELECT status,result,error FROM llm_jobs WHERE job_id=%s", (jid,), True)
    if not r:
        raise HTTPException(404, S("job 唔存在"))
    return {"status": r[0], "result": json.loads(r[1]) if r[1] else None, "error": r[2]}


# ================= IA-8「AI點講」：按需生成 I 層解釋候選 =================
# 哲學：機器做 O（事實）、LLM 做**候選解釋**、人做判斷。
# LLM 嘅偏見係「語料多數派共識扮中立」——所以唔俾佢落判詞，B 類問題強制多觀點，
# 令偏見現形（睇得到「改革宗咁講、時代論咁講」，就知道呢度本來就有爭論）。
#
# Delivery：唔批跑。用戶撳「🤖 AI點講」先即時生成，存 passage_ai，
# 下次任何人開同一段零成本即出。全經 4,898 段封頂，流量 Zipf 令熱門段好快免費。
# ver 2（2026-08-11）：O 層補原文文本＋逐字詞形＋詞典義，並加原文聲稱驗證。
# 實測同一段（羅 8:19-32）v1 vs v2：v2 多揾到一個 v1 完全睇唔到嘅難點——
# 8:26「說不出來嘅歎息」στεναγμοῖς(G4726)／ἀλαλήτοις(G215) 方言定無言代求，
# 呢個爭論淨睇和合本係睇唔出嚟嘅。代價係 prompt 大咗，99s → 188s。
# ver 3（2026-08-11）：改語言中性骨架。引用由中文字串 "羅馬書 8:1" 改做 {b,c,v}；
# JSON key 改 ASCII；tradition 改詞彙表 ID（v1 寫「阿民念派」v2 寫「亞米念主義」，
# 同一段兩次生成兩個名——未講多語言中文版自己已經對唔齊）。
# 多語言 = 對住同一副骨架生成該語言散文，每種語言各自行足驗證，唔經翻譯。
# ver 4（2026-08-11）：加 AI 分段（segments）——按語意／文體／修辭／說話者再細分，
# 補演算法分段睇唔到嘅嘢。ver 3 內容冇 segments，照樣出街（顯示層當冇分段處理），
# 但會標「舊版本」，重新生成就有。
# ver 5（2026-08-11）：AI 分段加層級結構（level 1-3），一層一層往重點推進。
# 葉節點要啱啱好鋪滿本段——render 只喺葉節點畫經文，所以呢條係死線。
# ver 6（2026-08-12）：AI 內容整合入 OIA 三層 + 迴響。新增 observations（O）、
# applications（A）、allusion_notes。一次生成填晒查經頁所有位，唔使逐個功能撳。
AI_PROMPT_VER = 8
AI_SCHEMA_MIN = 3        # 低過呢個版本嘅 schema 前端讀唔到，唔再出街
AI_MODEL = LLM_MODEL          # 寫落 DB 嘅型號＝真正跑嗰個，見檔頭 LLM_MODEL
AI_KINDS = ("interpret",)


def _nrm(s):
    """去晒讀音符號＋細楷。用嚟比對原文字形／音譯——
    模型可能寫詞典形 κτίσις 而經文係 κτίσεως、或者寫 ktísis 而 words 表係 ktiseōs，
    帶住重音／長音符號逐字比對一定對唔上。"""
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower())
                   if not unicodedata.combining(c))


def ai_orig_layer(b, ch, v0, v1):
    """原文層：文本 + 逐字詞形 + 實詞詞典義。

    2026-08-11 補。之前 O 層淨係餵和合本，但輸出照樣講「κτίσις 嘅範圍」、
    「萬事都互相效力邊個係主語」——嗰啲係憑記憶，唔係憑材料，違反 prompt 規則 4，
    而引用驗證只驗經文 ref，完全捉唔到。補咗原文，呢啲聲稱先至指得返材料。

    逐字**唔篩虛詞**：冠詞／介詞／格位正正就係解開歧義嘅嘢
    （羅 8:28 πάντα 主格定賓格、有冇 ὁ θεός 做主語，靠嘅就係呢啲）。
    只係詞典義淨係附畀實詞，控制 prompt 大細。
    """
    src = "sblgnt" if b >= 40 else "wlc"
    text = {str(v): t for v, t in
            q("""SELECT verse,text FROM verses WHERE translation=%s AND book_no=%s
                 AND chapter=%s AND verse BETWEEN %s AND %s ORDER BY verse""", (src, b, ch, v0, v1))}
    words, strongs = {}, set()
    FUNC = ("T-", "CONJ", "PREP", "P-", "D-", "R-", "PRT", "INJ", "COND", "PRT-N")
    # l=詞典形（lemma）一定要帶埋。⚠️ 少咗佢，模型引用詞典形就會被誤判做「作嘅」：
    # 實測羅 8:19-32 出「ἀπαρχή」（8:23 ἀπαρχὴν 嘅詞典形）被攔咗兩次，跑足 284 秒白費。
    # 講原文本來就應該用詞典形——攔住佢等於逼模型寫屈折形，讀者反而查唔到字典。
    for v, sf, lm, tl, st, mo in q("""SELECT verse,surface,lemma,translit,strong_no,morph FROM words
             WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s
             ORDER BY verse,position""", (b, ch, v0, v1)):
        words.setdefault(str(v), []).append({"w": sf, "l": lm, "t": tl, "s": st, "m": mo})
        if st and not (mo or "").startswith(FUNC) and not (mo or "").startswith(("HT", "HC", "HR", "HP", "HD")):
            strongs.add(st)
    lex = {}
    if strongs:
        ph = ",".join(["%s"] * len(strongs))
        for st, og, tl, df in q(f"SELECT strong_no,original,translit,definition FROM lexicon "
                                f"WHERE strong_no IN ({ph})", tuple(strongs)):
            lex[st] = f"{og} {tl} — {(df or '')[:150]}"
    return {"src": src.upper(), "text": text, "words": words, "lex": lex}


# 希臘／希伯來虛詞嘅中文，內建。冠詞、介詞、連接詞、小品詞、代名詞呢啲字
# 意思固定、唔隨段落變，冇理由每次生成都叫模型重新列一次——實測佢十次有六次會漏兩三個
# （ἐν／εἰ／τις／οὐχ 呢類），每次報廢一次生成（4 分鐘）。內建就一次過解決，
# 而且比模型即興寫更一致。實詞先要模型按本段語境譯。
# 虛詞英文包底。同 GK_FUNC_ZH 一樣嘅理由：呢啲字意思固定、唔隨段落變，
# 冇理由每次生成都叫模型重新列一次（實測十次有六次會漏兩三個，每漏一個報廢一次生成）。
GK_FUNC_EN = {
    "G3588": "(the)", "G2532": "and", "G1161": "but / and", "G1063": "for",
    "G1722": "in", "G1519": "into / for", "G1537": "out of", "G575": "from",
    "G4314": "toward", "G1223": "through / because of", "G2596": "according to",
    "G3326": "with", "G5228": "for / on behalf of", "G4012": "concerning",
    "G1909": "upon / on", "G5259": "by / under", "G4862": "with", "G3844": "from / beside",
    "G1510": "to be", "G2192": "to have", "G3756": "not", "G3361": "not",
    "G846": "he / she / it", "G3778": "this", "G1565": "that", "G1473": "I",
    "G4771": "you", "G2249": "we", "G5210": "you (pl.)", "G3739": "who / which",
    "G5100": "someone", "G3956": "all / every", "G235": "but", "G1437": "if",
    "G1487": "if", "G3767": "therefore", "G3754": "that / because", "G5613": "as",
    "G2443": "so that", "G1360": "because", "G686": "so then", "G3568": "now",
    "G5119": "then", "G1352": "therefore", "G5620": "so that", "G3303": "on the one hand",
    "G1211": "indeed", "G302": "(contingency particle)", "G3363": "lest",
    "H853": "(direct object marker)", "H3808": "not", "H3605": "all", "H834": "which",
    "H413": "to / toward", "H5921": "on / over", "H3588": "for / when", "H4480": "from",
    "H1961": "to be", "H1571": "also", "H518": "if", "H3651": "thus / so",
}

GK_FUNC_ZH = {
    "G3588": "（冠詞）", "G2532": "同／並且", "G1161": "但／而", "G1063": "因為",
    "G1722": "在…裡", "G1519": "到／進入", "G1537": "出於／由", "G575": "從",
    "G4314": "向／對", "G1223": "藉着／因", "G2596": "按照／向下", "G3326": "同…一齊",
    "G5228": "為咗／代替", "G4012": "關於／為", "G1909": "在…之上", "G5259": "被／在…之下",
    "G3844": "喺…旁／從", "G4862": "同…一齊", "G1799": "喺…面前", "G3756": "唔／冇",
    "G3361": "唔好／唔", "G3767": "所以", "G686": "所以／咁", "G3568": "如今",
    "G2443": "為咗（使）", "G3754": "因為／就是", "G1487": "若", "G1437": "若",
    "G235": "但係", "G2228": "或者", "G5613": "好似／當", "G3739": "呢個／嗰個（關係代名詞）",
    "G846": "佢／自己", "G1473": "我", "G4771": "你", "G2249": "我哋", "G5210": "你哋",
    "G3778": "呢個", "G1565": "嗰個", "G5100": "某個／任何", "G5101": "邊個／乜嘢",
    "G3956": "所有／一切", "G1510": "是", "G1096": "成為／發生", "G2192": "有",
    "G3303": "一方面", "G1211": "的確", "G1065": "至少", "G2531": "正如",
    "G3752": "當", "G3753": "當", "G2089": "仍然", "G2235": "已經", "G3844": "從／喺…旁",
    "H853": "（受詞記號）", "H3605": "所有", "H3808": "唔／冇", "H834": "呢個（關係詞）",
    "G3780": "唔係", "G3364": "絕對唔", "G473": "代替", "G4253": "喺…之前",
    "G3694": "喺…之後", "G1360": "因為", "G1893": "既然", "G2400": "睇吓",
    "G3383": "亦都唔", "G3777": "亦都唔", "G1487": "若", "G5620": "以致",
    "H413": "向／到", "H5921": "在…之上", "H4480": "從", "H1961": "是／成為",
    "H3588": "因為", "H1571": "亦都", "H518": "若", "H3651": "所以／咁樣",
}


# 全經字形 → Strong's 索引（第一次用先建，約 5 萬個唯一字形）。
# ⚠️ 點解要全經而唔係本段：模型會寫**詞典形以外嘅屈折形**——
# 講羅 8:19 τῶν υἱῶν 佢會寫 υἱοὶ、講 νόμος 佢會寫 νόμου、冠詞更加係 ὁ/τὸν/τὰ/τοῦ 亂咁變。
# 逐個字形比對必然失敗（實測連環報廢四次）。而我哋真正想講嘅係
# 「**呢個字**（Strong's）喺本段出現過」，唔係「呢個字形一模一樣咁出現過」。
# 全經索引令任何屈折形都認得返係邊個 Strong's，語義先至啱。
_GK_FORMS = None


def gk_form_strong(tok, forms=None):
    """字形 → Strong's。forms＝本段 [(正規化字形, strong)]，用嚟做前綴回退。

    ⚠️ 前綴回退唔可以少：模型會寫本段冇出現過、全經都冇出現過嘅**合法屈折形**
    （實測 ὑποτάξας，而經文係 ὑποτάξαντα，同一個 G5293 分詞嘅另一格）。
    希臘文屈折係後綴變化，所以前綴 ≥5 字相同就當同一個字；
    唔相干嘅字（ἀγάπη vs ὑποτάξαντα）永遠夾唔埋，攔截能力冇損失。
    """
    global _GK_FORMS
    if _GK_FORMS is None:
        _GK_FORMS = {}
        for sf, lm, st in q("SELECT surface,lemma,strong_no FROM words WHERE strong_no IS NOT NULL"):
            for f in (sf, lm):
                if f:
                    _GK_FORMS.setdefault(_nrm(f), st)
    n = _nrm(tok)
    # ⚠️ **本段優先**，全經索引只做回退。去讀音符號會撞字：
    # οὓς（誰，G3739）同 οὖς（耳，G3775）正規化之後同樣係 "ους"，
    # 全經索引隨機揀咗 G3775，於是「οὓς προέγνω」被判做作嘢。
    # 本段先查就冇呢個問題——我哋真正想問嘅本來就係「本段邊個字」。
    for f, st in (forms or []):
        if f == n:
            return st
    if n in _GK_FORMS:
        return _GK_FORMS[n]
    for f, st in (forms or []):
        i = 0
        while i < min(len(f), len(n)) and f[i] == n[i]:
            i += 1
        if i >= 5:
            return st
    return None


def ai_orig_forms(orig):
    """本段 [(正規化字形, Strong's)]，俾前綴回退用。"""
    out = []
    for ws in orig["words"].values():
        for w in ws:
            for k in ("w", "l"):
                if w.get(k) and w.get("s"):
                    out.append((_nrm(w[k]), w["s"]))
    return out


def ai_orig_allowed(orig):
    """LLM 准講嘅原文 token：本段出現過嘅字形／詞典形／音譯／Strong's。

    另外回傳嘅集合入面亦包含本段全部 Strong's，令 ai_check_orig 可以用
    「呢個字形屬於邊個 Strong's」嚟判斷，而唔係死板咁比對字形。
    """
    ok = set()
    for ws in orig["words"].values():
        for w in ws:
            for k in ("w", "l", "t", "s"):
                if w.get(k):
                    ok.add(_nrm(w[k]))
    for st, d in orig["lex"].items():
        ok.add(_nrm(st))
        # lex 值格式：「原文 音譯 — 定義」，頭兩橛都係合法引用形式
        for part in d.split(" — ")[0].split():
            ok.add(_nrm(part))
    return ok


# 傳統詞彙表（語言中性 ID → 各語言顯示名）。
# ⚠️ LLM 只准出 ID，顯示名由呢度出——唔係咁嘅話同一個傳統每次生成都改名：
# 實測同一段（羅 8:19-32）v1 寫「阿民念派」、v2 寫「亞米念主義」。
# 未講多語言，中文版自己已經對唔齊。
TRADITIONS = {
    "reformed":        {"zh-HK": "改革宗", "en": "Reformed"},
    "arminian":        {"zh-HK": "亞米念主義", "en": "Arminian"},
    "lutheran":        {"zh-HK": "信義宗", "en": "Lutheran"},
    "catholic":        {"zh-HK": "天主教", "en": "Roman Catholic"},
    "orthodox":        {"zh-HK": "東正教", "en": "Eastern Orthodox"},
    "anabaptist":      {"zh-HK": "重浸派／和平教會", "en": "Anabaptist"},
    "dispensational":  {"zh-HK": "時代論", "en": "Dispensational"},
    "covenant":        {"zh-HK": "聖約神學", "en": "Covenant theology"},
    "pentecostal":     {"zh-HK": "五旬宗／靈恩", "en": "Pentecostal / Charismatic"},
    "patristic":       {"zh-HK": "早期教父", "en": "Patristic"},
    "jewish":          {"zh-HK": "猶太釋經傳統", "en": "Jewish interpretation"},
    "critical":        {"zh-HK": "歷史批判學界", "en": "Historical-critical scholarship"},
    "evangelical":     {"zh-HK": "福音派主流", "en": "Mainstream evangelical"},
    "new_perspective": {"zh-HK": "新保羅觀", "en": "New Perspective on Paul"},
    "wesleyan":        {"zh-HK": "衛斯理宗", "en": "Wesleyan"},
    "other":           {"zh-HK": "其他傳統", "en": "Other"},
}
AI_LANGS = {"zh-HK": "廣東話（書面上用繁體中文）", "en": "English"}

# AI 觀察類型（O 層）。同 TRADITIONS／SEG_BASIS 一樣係語言中性 ID。
OBS_KIND = {
    "repeat":   {"zh-HK": "重複", "en": "Repetition"},
    "contrast": {"zh-HK": "對比", "en": "Contrast"},
    "order":    {"zh-HK": "次序／推進", "en": "Sequence"},
    "actor":    {"zh-HK": "人物動作", "en": "Actors"},
    "place":    {"zh-HK": "地點", "en": "Place"},
    "time":     {"zh-HK": "時間", "en": "Time"},
    "grammar":  {"zh-HK": "語法形態", "en": "Grammar"},
    "structure":{"zh-HK": "結構", "en": "Structure"},
    "quote":    {"zh-HK": "引用舊約", "en": "OT quotation"},
    "omission":      {"zh-HK": "刻意不提", "en": "Notable omission"},
    "voice_silence": {"zh-HK": "語態與沉默", "en": "Voice & Silence"},
    "parallel_diff": {"zh-HK": "平行差異", "en": "Parallel Diff"},
    "lexical_trap":  {"zh-HK": "用詞與譯差", "en": "Lexical & Translation"},
    "macro_frame":   {"zh-HK": "文體與結構", "en": "Genre & Frame"},
}

# AI 分段依據詞彙表。同 TRADITIONS 一樣係語言中性 ID——顯示名由服務端出，
# 否則同一種依據每次生成都改名（「語意轉折」／「意思轉」／「語義轉換」）。
SEG_BASIS = {
    "semantic":  {"zh-HK": "語意轉折", "en": "Semantic shift"},
    "genre":     {"zh-HK": "文體轉換", "en": "Genre shift"},
    "rhetoric":  {"zh-HK": "修辭結構", "en": "Rhetorical structure"},
    "grammar":   {"zh-HK": "語法標記", "en": "Grammatical marker"},
    "topic":     {"zh-HK": "主題轉換", "en": "Topic change"},
    "scene":     {"zh-HK": "人物／場景轉換", "en": "Scene or actor change"},
    "chiasm":    {"zh-HK": "對稱結構", "en": "Chiastic structure"},
    "inclusio":  {"zh-HK": "首尾呼應", "en": "Inclusio"},
    "speech":    {"zh-HK": "說話者轉換", "en": "Change of speaker"},
    "time":      {"zh-HK": "時間推進", "en": "Temporal progression"},
}


def ai_allowed_refs(g):
    """LLM 只准引用呢批：段內經文 + 系統已經檢索到嘅錨點／迴響／引用。
    唔喺呢批入面 = 憑記憶作嘅（retrieved-only 原則，同 build_brief 一致）。

    ⚠️ 回傳 (b,c,v) tuple 唔係中文字串。書卷名係成份記錄入面最語言綁死嘅嘢，
    而且每條引用都有一個——用中文名做 key 就等於成個 AI 記錄綁死喺中文。
    順帶解掉一個真 bug 嘅根源：之前要用 REF_RE 由中文字串 parse 返書卷，
    而「帖撒羅尼迦前書」7 個字撞爆咗 {1,6} 個 regex，令嗰批引用完全冇經驗證。
    存數字就冇 parse 呢一步，亦冇呢類 bug。
    """
    refs = {(g["b"], g["c"], v["v"]) for v in g["verses"]}
    for k in ("anchors", "allusions", "xrefs"):
        for x in g.get(k) or []:
            if x.get("b"):
                refs.add((x["b"], x["c"], x["v"]))
    return refs


def ref_label(r, lang=None):
    """(b,c,v) → 顯示用書卷名。多語言喺呢度分流，唔喺 DB。
    default 跟 Host（cur_lang），唔再寫死中文——寫死嘅話英文站嘅 AI 引用
    chip 會全部出中文書卷名，而個內容本身係英文。"""
    return f"{book_name(r['b'], lang)} {r['c']}:{r['v']}"


def ai_prompt(g, allowed, lang="zh-HK"):
    v0, v1 = g["v_start"], g["v_end"]
    # 詞彙表描述用**輸出語言**——模型係靠呢啲描述揀 ID 嘅，
    # 叫佢寫英文但份清單全中文，等於逼佢跨語言對應，冇好處。
    basis_list = chr(10).join("   " + k + " = " + (v.get(lang) or v["zh-HK"]) for k, v in SEG_BASIS.items())
    obs_list = chr(10).join("   " + k + " = " + (v.get(lang) or v["zh-HK"]) for k, v in OBS_KIND.items())
    """成個 O 層落 prompt。LLM 睇到嘅嘢同用戶喺查經模式睇到嘅**完全一樣**——
    佢冇特權資料，所以佢講嘅嘢用戶查得返。

    輸出分兩層：
      骨架（零語言）—— 引用 {b,c,v}、tradition ID、Strong's、立場數目
      表述（語言綁定）—— claim／reading／issue／answer 嘅散文
    多語言 = 對住同一副骨架生成該語言散文，每種語言各自行足驗證，唔經翻譯。
    """
    og = g["orig"]
    o = {
        "段落": g["ref"], "文體": g.get("genre"),
        f"原文（{og['src']}）": og["text"],
        "原文逐字（w=經文字形 l=詞典形 t=音譯 s=Strong's m=語法詞形）": og["words"],
        "實詞詞典義": og["lex"],
        # 英文版餵 WEB 唔餵和合本——glossary 規則叫佢「貼返本段譯本點譯」，
        # 但餵嘅係中文譯本嘅話佢根本冇嘢可以貼。
        "經文": [{"節": v["v"], ("WEB" if lang == "en" else "和合本"): v["text"]}
                 for v in (g.get("verses_en") or g["verses"] if lang == "en" else g["verses"])],
        "分段依據": g.get("cues"), "訊號燈": g.get("signals"),
        "七何（原文形態學抽到嘅）": {"人物": g.get("who"), "地點": g.get("where"), "時間": g.get("when")},
        "段內重複詞": g.get("repeats"),
        "解釋錨點（同語義嘅其他經文）": [{"ref": a["ref"], "經文": a["text"]} for a in (g.get("anchors") or [])],
        "跨卷迴響": [{"ref": a["ref"], "經文": a.get("text", "")} for a in (g.get("allusions") or [])],
        "主題": g.get("top_themes"), "詩篇標題": g.get("superscription"),
        "轉折節": g.get("turning_verse"),
        "系統出嘅問題": g.get("questions"),
        "高方差譯本（只准引用呢批譯文，key 係語言中性 ID）": g.get("xt_feed") or [],
    }
    return f"""你係聖經研經助手。下面係系統**已經確定嘅觀察事實**（O 層），全部由原文形態學、
向量檢索、群眾投票統計得出，唔係你嘅記憶。

=== O 層材料 ===
{json.dumps(o, ensure_ascii=False, indent=1)}

=== 你嘅角色 ===
你唔係做判詞嘅人。你做嘅係**列出解釋候選**，交返用戶判斷。
你嘅訓練語料入面，某啲宗派嘅講法出現得特別多，好易變咗「中立敘述」。
所以凡係歷代有爭論嘅位，你**必須**列出多過一個立場，並講明邊啲傳統持該立場。

=== 硬性規則（違反就成個輸出作廢）===
1. 每一句解釋都要有經文引用。引用寫成 {{"b":卷號,"c":章,"v":節}}，
   而且只可以由下面呢批揀，一條都唔可以加：
{chr(10).join('   ' + json.dumps({"b": r[0], "c": r[1], "v": r[2]}) + '  = ' + ref_label({"b": r[0], "c": r[1], "v": r[2]}) for r in sorted(allowed))}
2. tensions 每一項最少兩個 positions，每個 position 要有自己嘅支持經文同 tradition。
   如果你覺得某個難點冇爭論——咁就唔好當佢係難點，唔好寫。
3. 唔准用裁決式語氣（「這節顯然是」「正確的理解是」「毫無疑問」）。
   用「一種讀法是…另一種讀法是…」。
4. 唔准引用 O 層以外嘅史料、考古、原文細節。你冇嗰啲資料，作出嚟就係作。
5. 講原文字**必須**用返上面「原文逐字」入面出現過嘅字形或者詞典形。
   上面冇出現過嘅原文字，即使你記得，都唔准寫——呢條同引用規則同一級，違反就作廢。
5b. 你用過嘅**每一個**原文字，都要喺 glossary 入面出現一次（見下面 schema）。
   句子入面淨係寫原文字本身就得，**唔使**喺句入面加括號註解——
   系統會自動由 glossary 攞中文，貼喺每一次出現嘅原文字旁邊。
   ✅ 句：第 2 節嘅 νόμος 指邊個律？　glossary：{{"orig":"νόμος","strong":"G3551","zh":"律／律法"}}
   ❌ 用咗 νόμος 但 glossary 冇佢
   理由：睇緊嘅人絕大部分唔識希臘文／希伯來文。淨寫原文加編號，佢哋一個字都讀唔到，
   成句嘢對佢哋嚟講等於空白。虛詞（ἄρα／γάρ／ἵνα 呢類）一樣要入 glossary，冇例外。
6. tradition **只可以**由呢個清單揀一個 ID（唔好自己作名，唔好寫顯示名）：
{chr(10).join('   ' + k + ' = ' + (v.get(lang) or v['zh-HK']) for k, v in TRADITIONS.items())}
   要補充細節就用 tradition_note（例：tradition="orthodox", tradition_note="尤其早期希臘教父"）。

=== 語言 ===
所有散文欄（claim／question／answer／issue／reading／tradition_note／title／principle）
一律用：{AI_LANGS.get(lang, lang)}。
其餘欄（b/c/v、tradition、principle_type）係語言中性，照原樣。

=== 只輸出以下 JSON，前後唔好加任何文字 ===
{{
 "theses": [{{"claim": "一句", "support": [{{"b":45,"c":8,"v":1}}]}}],
 "answers": [{{"question": "抄返系統出嗰條", "answer": "一至兩句", "support": [{{"b":45,"c":8,"v":1}}]}}],
 "tensions": [{{"issue": "一句講清爭咩",
   "positions": [{{"reading": "一至兩句", "support": [{{"b":45,"c":8,"v":1}}],
                   "tradition": "reformed", "tradition_note": "可省"}}]}}],
 "observations": [{{"point": "一句：作者實際寫咗咩（唔係解釋）", "kind": "repeat",
   "support": [{{"b":45,"c":8,"v":5}}]}}],
 "layer_notes": {{"cues": "一句", "seven": "一句", "repeats": "一句"}},
 "applications": [{{"principle": "一句跨時代原則", "for_whom": "邊種處境嘅人",
   "question": "一條開放式問題，幫人自己想", "support": [{{"b":45,"c":8,"v":1}}]}}],
 "insight": {{"headline": "一句 sharp 嘅核心洞見標題",
   "body": "完成整段 OIA 後，提煉全段最有汁、最令人眼前一亮嘅一點（扣緊原文／結構反轉／留白，唔係劇情摘要或說教）",
   "support": [{{"b":45,"c":8,"v":1}}]}},
 "allusion_notes": [{{"ref": {{"b":23,"c":53,"v":5}}, "note": "一句：呢個舊約迴響點樣照亮本段"}}],
 "segments": [{{"level": 1, "v_start": 1, "v_end": 4, "title": "12 字內小標題",
   "basis": "semantic", "why": "一句講點解喺呢度切"}}],
 "glossary": [{{"orig": "νόμος", "strong": "G3551", "zh": "律／律法"}}],
 "divergence_notes": [{{"v": 14, "readings": [
     {{"rendering": "從上面材料抄一句譯文", "represents": "呢個譯法代表邊種讀",
       "trans": ["kjv","asv"]}}], "note": "一句講分歧喺邊"}}],
 "meta": {{"title": "12 字內段落標題", "principle": "80 字內跨時代原則",
   "principle_type": "direct 或 abstracted", "sensitive": 0}}
}}

observations 補充（O 觀察層）：
- **只寫作者實際寫咗咩，唔好解釋意思**。O 同 I 混埋就係歸納式研經法最常見嘅失誤——
  「作者用咗三次 X」係觀察；「所以佢想強調 X」係解釋，後者要放去 tensions／theses。
- 3-5 條，每條要有支持節。kind 由呢個清單揀：
{obs_list}
- 揀機器抽唔到嘅：重複之外仲有對比、次序推進、刻意唔提、語法形態嘅意義。
  系統已經用形態學抽咗七何同重複詞，唔好重覆佢哋做過嘅嘢。

layer_notes 補充（讀機器數據）：
上面三份材料係機器抽嘅**清單**——佢哋列到「有咩」，但列唔到「呢個分佈本身講緊咩」。
每份寫**一句**（60 字內），講個**格局**，唔好逐項覆述：
- cues   ＝ 睇「分段依據」入面連接詞／時間詞／人稱嘅分佈。
           例：連續幾個 γάρ ＝ 層層推理唔係並列；人稱由第三身轉第二身 ＝ 作者轉向讀者。
- seven  ＝ 睇「七何」邊樣有邊樣冇。**冇** 嗰樣同有嗰樣一樣重要
           （冇地點＝唔係敘事係論證；淨得一個人物＝焦點集中）。
- repeats＝ 睇重複詞之間嘅**關係**（對立詞？同一字根？集中喺邊幾節？），
           唔係講「X 出現咗 N 次」——個數字上面已經有。
呢三句仍然係 **O 層**：講文本入面睇得到嘅格局，唔好講神學結論（嗰啲留返去 theses）。
邊份材料本身係空嘅（例如冇重複詞），就唔好寫嗰個 key。
成個 layer_notes 係**選填**——真係睇唔出格局就唔好夾硬砌，寧願唔寫。

divergence_notes 補充（譯本分歧，選填）：
上面「高方差譯本」係機器搵到本段譯法分岔嘅節。每節各譯本點譯已經餵晒。
- **只准寫上面有嘅節**，每段最多 3 節。
- readings 至少 2 個。rendering **必須係上面某份譯文嘅子字串**（抄，唔好改寫）。
- trans 用譯本 key（cut/chiunl/kjv/web/asv/ylt/darby/bbe/webster），唔好寫 NIV/ESV 呢啲冇餵嘅名。
- 唔准提上面材料冇出現過嘅譯本。
- 上面「高方差譯本」若係空清單，呢欄留空陣列或者唔寫。
成欄係**選填**——唔肯定就唔好寫，寫錯唔會令其他欄作廢。

applications 補充（A 應用層）：
⚠️ 呢個 project 嘅立場係「A 格留白，越白嘅地方越係你嘅」。你嘅內容會顯示喺
   **用戶自己寫嘅提問之後**，做對照用，唔係代佢應用。所以：
- 2-3 條。principle 要係**跨時代原則**（唔係本段嘅具體命令照搬）。
- question 一定要係**開放式問題**，幫人自己想。
- **唔准用第二人稱祈使句**（「你應該」「你要」「試吓」）。違反就作廢。
- for_whom 講清楚呢條原則對邊種處境嘅人成立——唔係人人都啱。
- 如果本段係喪親／受苦／罪咎等敏感處境（meta.sensitive=1），
  applications 要行陪伴路線：唔好出「你應該點做」，出「呢段點樣同呢種處境對話」。

allusion_notes 補充（迴響）：
- 上面「跨卷迴響」每一條，用一句講**點樣照亮本段**（預表／應許應驗／對照／同一主題）。
- 最多 6 條，揀最有解釋價值嗰幾條，唔使全部寫。
- 上面「跨卷迴響」如果係演算法弱候選（未經 cross-ref 證實），你嘅註解要**講得出係邊種關係**，
  或者老實講「呢條似係語義相近多過真引用」——唔好硬砌一個神學連繫出嚟。
- ref 要用返上面迴響清單入面嘅 {{b,c,v}}，唔可以自己作第二條。

segments 補充（AI 分段）：
- 系統嘅分段係演算法出嘅（連接詞、詞彙重疊、語義距離）。你嘅工作係**喺呢段入面再細分**，
  用演算法睇唔到嘅嘢：語意點樣推進、文體有冇轉、有冇修辭結構、邊個喺講嘢。
- **層級結構**：level 1 = 最大嘅劃分；level 2 = 喺某個 level 1 之內再細分；如此類推，最多去到 level 3。
  一層一層收窄，**越入越接近本段嘅重點**——上層講「呢一大橛喺度做乜」，
  下層講「呢一橛入面邊句係轉捩點」。level 深啲嘅小標題要**具體啲**，唔好上下層講同一句嘢。
  順序排（深度優先）：一個 level 1 之後，緊接住佢自己嘅 level 2 子項，然後先至落下一個 level 1。
- 唔係每段都要分層。**如果冇嘢好細分就唔好硬分** —— 得一層都完全可以接受，
  硬分出嚟嘅假層次比冇層次更誤導。
- 覆蓋規則（會機械驗證，錯就成個輸出作廢）：
  · level 1 嘅各項要**完整覆蓋** {v0} 到 {v1}，順序、無缺口、無重疊
  · 任何一項如果有子項，啲子項要**啱啱好鋪滿佢自己**（起訖相同，中間無缺口無重疊）
  · level 一次只可以深一層（唔可以由 1 跳去 3）
- 如果你認為本段唔應該再細分，就出**一個** level 1 segment 覆蓋全段，why 講點解佢係一個整體。
- basis 只可以由呢個清單揀一個 ID：
{basis_list}
- 你**改唔到**本段嘅起訖（你冇睇過隔離段嘅經文）。但如果你認為呢一刀本身切錯咗，
  喺 boundary_note 講（可省，冇疑問就唔好寫）：{{"boundary_note": "一句"}}

glossary 補充：
- ⚠️ 個欄名叫 "zh" 係歷史原因（中文版行先），但入面**一定要用返上面指定嗰種輸出語言**。
  英文輸出就寫英文（νόμος → "law"），唔好寫中文——睇英文版嗰個人讀唔明中文註，
  等於成句嘢冇咗註解。
- 一個項目一個**單字**，唔好列詞組。「περὶ ἁμαρτίας」要拆做 περὶ 同 ἁμαρτίας 兩項。
  （詞組嘅整體意思照樣可以喺句子入面解釋，但 glossary 係逐個字嘅。）
- 句子入面用過嘅原文字**全部**要列，包括冠詞、介詞、連接詞呢啲虛詞，
  亦包括你引嘅詞組入面每一個字。漏一個都會令成個輸出作廢。
- zh 要貼返本段譯本點譯（中文版睇和合本，英文版睇 WEB），簡短兩三個字／一兩個詞，
  可以用「／」或者 " / " 列兩個。

meta 補充：principle_type＝direct 係本段命令今日照樣直接適用；abstracted 係要抽出背後原則
再重新處境化（例：徒 1 掣籤揀使徒——唔係叫今日教會掣籤，係「尋求神心意」嘅原則）。
sensitive＝1 係本段涉及喪親／受苦／罪咎等處境，唔應該用來出「你應該點做」嘅應用。
"""


# 唔算「原文聲稱」嘅拉丁字：schema 值、資料集名、我哋自己嘅術語。
# ⚠️ tradition ID 而家係 ASCII（reformed／arminian…），唔加入去就會被當成作嘅音譯攔起。
# new_perspective 咁嘅要拆開——個 regex 逐個拉丁字串捉，唔會保留底線。
ORIG_WHITELIST = ({"direct", "abstracted", "unclear", "json", "sblgnt", "wlc", "lxx", "tsk",
                   "strong", "strongs", "cos", "ai", "bibleome", "kjv", "web",
                   "cut", "cus", "chiunl", "asv", "ylt", "darby", "bbe", "webster",
                   "cuv", "wenli"}
                  | {p for k in TRADITIONS for p in k.split("_")}
                  | {p for k in SEG_BASIS for p in k.split("_")}
                  | {p for k in OBS_KIND for p in k.split("_")})


MAX_SEG_LEVEL = 3


def ai_check_segments(data, v0, v1):
    """AI 分段驗證（v5：層級結構）。

    核心不變量：**葉節點要啱啱好鋪滿本段**。有咗呢個，就保證冇一節經文
    喺畫面上消失或者出兩次——render 只喺葉節點畫經文，所以呢條係死線。
    另外每個父項要俾佢自己嘅子項啱啱好鋪滿，否則層級就係假嘅
    （上層話 1-4，下層得 1-2，等於暗示 3-4 唔屬於上層）。

    分段唔完整比冇分段更差——讀者見到 v5-8 有小標題、v9-11 冇，會以為
    v9-11 唔屬於任何段落，而唔係「AI 冇講」。所以寧願成個輸出作廢。
    """
    if v0 is None:
        return []
    segs = data.get("segments")
    if not isinstance(segs, list) or not segs:
        return ["冇 segments（AI 分段）"]

    bad, norm = [], []
    for i, sg in enumerate(segs):
        if not isinstance(sg, dict):
            bad.append(f"segments[{i}] 唔係物件"); continue
        try:
            a, b = int(sg.get("v_start")), int(sg.get("v_end"))
            lv = int(sg.get("level", 1))
        except Exception:
            bad.append(f"segments[{i}] v_start/v_end/level 唔係數字：{str(sg)[:40]}"); continue
        if a > b:
            bad.append(f"segments[{i}] 起訖倒轉（{a}-{b}）")
        if not (1 <= lv <= MAX_SEG_LEVEL):
            bad.append(f"segments[{i}]（{a}-{b}）level {lv} 超出 1-{MAX_SEG_LEVEL}")
            lv = max(1, min(lv, MAX_SEG_LEVEL))
        if not sg.get("title"):
            bad.append(f"segments[{i}]（{a}-{b}）冇小標題")
        if sg.get("basis") not in SEG_BASIS:
            bad.append(f"segments[{i}]（{a}-{b}）basis「{sg.get('basis')}」唔喺詞彙表")
        if not sg.get("why"):
            bad.append(f"segments[{i}]（{a}-{b}）冇講點解喺呢度切")
        norm.append((i, lv, a, b))
    if bad:
        return bad

    if norm[0][1] != 1:
        bad.append(f"第一個 segment 係 level {norm[0][1]}，一定要由 level 1 開始")
    for k in range(1, len(norm)):
        if norm[k][1] > norm[k - 1][1] + 1:
            bad.append(f"segments[{norm[k][0]}] 由 level {norm[k-1][1]} 跳去 {norm[k][1]}，"
                       f"一次只可以深一層")
    if bad:
        return bad

    # 用 stack 砌樹：level 大過 stack 頂就係子項，否則彈返上去
    children, stack, roots = {}, [], []
    for i, lv, a, b in norm:
        while stack and stack[-1][1] >= lv:
            stack.pop()
        if stack:
            children.setdefault(stack[-1][0], []).append((i, lv, a, b))
        else:
            roots.append((i, lv, a, b))
        stack.append((i, lv, a, b))

    def tile(items, lo, hi, where):
        """items 要啱啱好鋪滿 [lo,hi]：順序、無缺口、無重疊。"""
        prev = None
        for i, lv, a, b in items:
            if prev is None:
                if a != lo:
                    bad.append(f"{where}：第一項由 v{a} 開始，但應該由 v{lo} 開始")
            elif a != prev + 1:
                bad.append(f"{where}：segments[{i}] 由 v{a} 開始，上一項收喺 v{prev}"
                           f"（{'有缺口' if a > prev + 1 else '有重疊'}）")
            prev = b
        if prev is not None and prev != hi:
            bad.append(f"{where}：最後一項收喺 v{prev}，但應該去到 v{hi}")

    tile(roots, v0, v1, "level 1")
    for i, lv, a, b in norm:
        kids = children.get(i)
        if kids:
            tile(kids, a, b, f"segments[{i}]（{a}-{b}）嘅子項")
    return bad


def ai_check_orig(data, orig_ok, forms=None):
    """原文聲稱驗證——同引用驗證同一級。

    2026-08-11 加。之前只驗經文 ref，所以模型可以喺完全冇原文材料嘅情況下
    照講「κτίσις 嘅範圍」「πάντα 係主格定賓格」——內容啱都好，過程係憑記憶，
    用戶查唔返，而規則 4 明明禁止。而家凡係希臘／希伯來字形、音譯、Strong's，
    都要喺本段 words 表出現過。
    """
    bad = []
    # NFC 正規化：模型有時會出**分解形**（ν + ο + 組合尖音 …）。睇落一模一樣，
    # 但 GK_TOK 個 class 冇組合符號，會喺重音位切開——νόμος 變 "νο"＋"μος"，
    # 然後拿住 "νο" 去對本段原文，梗係對唔上，報「憑記憶＝作」。
    # 2026-08-12 羅 8:1-11 v7 生成因為呢個報廢咗一次（同 patḗr 嗰個係同一類 bug，
    # 一個喺拉丁音譯，一個喺原文本身）。組合符號亦已經加入 GK_TOK 做雙保險。
    # 2026-11-28：_strip_xt_quotes 同時適用於 ① 原文字形、③ 音譯、④ glossary，
    # 否則舊約段喺 divergence_notes.readings[].rendering 合法逐字引用 lxx（七十士希臘文譯本）時，
    # 會被 ① 誤判成「憑記憶作希臘文」並被 ④ 報「glossary 未收錄」。
    # rendering／trans 本身由 ai_check_divergence 嚴格驗為 xt_feed 子字串，唔會開後門。
    stripped = _strip_xt_quotes(data)
    blob = unicodedata.normalize("NFC", " ".join(str(x) for x in _walk_str(stripped)))
    # ① 希臘／希伯來字形。按 **Strong's** 判斷，唔係按字形——
    # 「呢個字喺本段出現過」先係我哋真正想講嘅嘢；模型寫邊個屈折形唔重要。
    for tok in re.findall(GK_TOK, blob):
        if _nrm(tok) in orig_ok:
            continue
        st = gk_form_strong(tok, forms)
        if st and _nrm(st) in orig_ok:
            continue
        bad.append(f"原文字「{tok}」唔喺本段原文材料入面（憑記憶＝作）")
    # ② Strong's 編號
    for tok in re.findall(r"\b[GH]\d{1,4}\b", blob):
        if _nrm(tok) not in orig_ok:
            bad.append(f"Strong's「{tok}」唔喺本段原文材料入面")
    # ③ 拉丁字母音譯（中文行文入面嘅拉丁字，基本上一定係音譯）
    # ⚠️ ML-4：呢條檢查嘅前提係「中文行文入面出現拉丁字＝音譯」。
    # 英文內容**成篇都係拉丁字**，前提唔成立——一開 en 就會逐個英文字報
    # 「音譯 xxx 唔喺本段原文材料入面」，100% 報廢。所以英文內容跳過呢條。
    # 唔係放鬆咗：英文嘅原文聲稱由上面 ① 希臘／希伯來字形 + ② Strong's 兩條照舊管，
    # 而嗰兩條先係真正防「憑記憶作原文」嘅閘。
    # ⚠️ 字元類一定要包 Latin Extended Additional（U+1E00–U+1EFF）。
    # 標準希臘文音譯用 ḗ ṓ ṑ（長音＋重音合體）呢啲字，佢哋唔喺 Ā-ſ 入面，
    # 個 class 少咗就會**喺字中間切開**：πατήρ 嘅音譯 patḗr 被斬成 "pat"＋"r"，
    # 然後拿住個殘體 "pat" 去對 words 表（實際係 "patēr"）—— 梗係對唔上，
    # 一條完全合法嘅音譯就咁報廢咗成次生成（2026-08-12 路 15 實測）。
    # 反方向仲衰：sṓzō 成個字一個 token 都捉唔到，真係作嘅音譯反而過骨。
    # 順手包埋 combining marks（U+0300–U+036F），NFD 分解形一樣唔會切爛。
    # \u26a0\ufe0f XT-1 \u4e4b\u5f8c\u591a\u5497\u7b2c\u4e8c\u500b\u4f8b\u5916\uff1adivergence_notes \u5605 rendering\uff0ftrans \u4fc2**\u9010\u5b57\u6284
    # \u9935\u5165\u5605\u8b6f\u6587**\uff08ai_check_divergence \u9a57\u5230 rendering \u4e00\u5b9a\u8981\u4fc2 fed text \u5605\u5b50\u5b57\u4e32\uff09\uff0c
    # \u6240\u4ee5\u4e2d\u6587\u7ad9\u5605\u5167\u5bb9\u4e00\u6a23\u6703\u542b WEB\uff0fKJV \u5605\u82f1\u6587\u539f\u53e5\u3002\u55f0\u5572\u4fc2\u8b6f\u6587\u5f15\u7528\uff0c\u5514\u4fc2\u97f3\u8b6f\u2014\u2014
    # \u651e\u53bb\u5c0d words \u8868\u5c31\u6703\u9010\u500b\u82f1\u6587\u5b57\u5831\u300c\u4f5c\u300d\u30022026-08-14 \u7f85 8 \u5be6\u6e2c\uff1a
    # set\uff0ftheir\uff0fminds\uff0fcarnally\uff0fdeath\uff0fpeace\u2026 \u4e00\u6b21\u904e\u5831\u5ee2\u6210\u76e4\u751f\u6210\u3002
    # \u5169\u689d\u9a57\u8b49\u4e92\u76f8\u6253\u4ea4\uff1a\u4e00\u689d**\u8981\u6c42**\u9010\u5b57\u6284\u82f1\u6587\uff0c\u53e6\u4e00\u689d**\u7981\u6b62**\u51fa\u73fe\u82f1\u6587\u3002
    # \u53ea\u5254 rendering\uff0ftrans\uff1bnote\uff0frepresents \u4fc2\u6a21\u578b\u81ea\u7531\u767c\u63ee\u5605\u4e2d\u6587\uff0c\u7167\u820a\u8981\u7ba1\u3002
    if cur_lang() != "en":
        for tok in re.findall(r"[A-Za-z\u00c0-\u024f\u1e00-\u1eff\u0300-\u036f]{3,}", blob):
            n = _nrm(tok)
            if n in ORIG_WHITELIST or n in orig_ok:
                continue
            bad.append(f"音譯「{tok}」唔喺本段原文材料入面")
    # ④ 每個原文字要有中文翻譯喺旁邊
    bad += ai_check_gloss(stripped, orig_ok, forms)
    return bad


GK_TOK = r"[Ͱ-Ͽἀ-῿֐-׿](?:[Ͱ-Ͽἀ-῿֐-׿\u0300-\u036f]|['’](?=[Ͱ-Ͽἀ-῿֐-׿]))*"
# 鏈接符：模型會寫「προέγνω → προώρισεν → ἐκάλεσεν（… 預知→預定→呼召）」，
# 成串共用一個註解。逐個字要求括號就係逼佢做唔到——實測兩段都因為呢個連環失敗。
GK_SEP = r"[\s,，、;；/／|｜+＋→←…\-–—]*"


def ai_check_gloss(data, orig_ok, forms=None):
    """每個原文字都要有中文翻譯（2026-08-11 用戶要求：翻譯要喺原文旁邊）。

    做法唔係規管句子格式，係要求一份結構化 glossary，再由前端自動貼落每一次出現。
    ⚠️ 之前試過逼模型喺句入面寫「原文（Gxxxx 中文）」——同佢寫作習慣打交，
    佢會將原文擺喺「」引號入面、寫成詞組、或者夾喺中文句中間，
    連續四次生成（每次 3-4 分鐘）全部因為格式驗唔過而報廢。
    結構化欄位一次過解決：模型照佢方式寫句子，翻譯由 glossary 出，
    而且第二、三次出現都自動有得睇（逼佢逐次寫係做唔到嘅）。
    """
    bad = []
    gl = data.get("glossary")
    if not isinstance(gl, list):
        gl = []
    gmap = {}
    for e in gl:
        if not isinstance(e, dict):
            bad.append("glossary 有非物件項目")
            continue
        o, st, zh = e.get("orig"), e.get("strong"), e.get("zh")
        if not o or not zh:
            bad.append(f"glossary 項目缺 orig 或 zh：{str(e)[:40]}")
            continue
        # 呢條檢查嘅用意係「唔好用原文／音譯充當翻譯」（νόμος → "nomos" 等於冇譯）。
        # 中文版靠「有冇漢字」判斷；英文版當然冇漢字，要改為「唔可以係原文字形本身，
        # 亦唔可以淨係音譯」。⚠️ 唔改嘅話英文生成 100% 報廢——實測第一次就係咁。
        if cur_lang() == "en":
            _z = str(zh).strip()
            if re.search(GK_TOK, _z):
                bad.append(f"glossary「{o}」嘅譯文仲係原文：「{zh}」")
            elif _nrm(_z.replace(" ", "")) == _nrm(str(o)) or len(_z) < 2:
                bad.append(f"glossary「{o}」嘅譯文唔係翻譯：「{zh}」")
        elif not re.search(r"[一-鿿]", str(zh)):
            bad.append(f"glossary「{o}」嘅 zh 冇中文：「{zh}」")
        # ⚠️ 只收**單字**。實測模型鍾意列詞組（περὶ ἁμαρτίας、πᾶσα ἡ κτίσις），
        # 但咁樣詞組入面每個字唔會各自有翻譯。逐個字列對讀者更好：
        # 句子入面每一個原文字都貼到中文。詞組嘅整體意思照樣可以喺句子入面解釋。
        toks = re.findall(GK_TOK, str(o))
        if len(toks) > 1:
            bad.append(f"glossary「{o}」係詞組——請逐個字分開列（每個字一個項目）")
            continue
        key = _nrm(st) if st and _nrm(st) in orig_ok else None
        if key is None:
            key = _nrm(gk_form_strong(o, forms) or "")
            if key not in orig_ok:
                bad.append(f"glossary「{o}」唔喺本段原文材料入面")
                continue
        gmap[key] = zh
    # 句子入面用過嘅原文字，全部要喺 glossary（按 Strong's 對，唔係按字形）
    rest = {k: v for k, v in data.items() if k != "glossary"}
    missing = []
    for tok in re.findall(GK_TOK, " ".join(_walk_str(rest))):
        st = gk_form_strong(tok, forms)
        # 虛詞由內建表包底，唔使模型列——佢意思固定，唔隨段落變
        if st and (_nrm(st) in gmap or st in GK_FUNC_ZH or st in GK_FUNC_EN):
            continue
        if tok not in missing:
            missing.append(tok)
    for tok in missing[:12]:
        bad.append(f"原文字「{tok}」用咗但 glossary 冇——讀者睇唔明")
    return bad

def _strip_xt_quotes(data):
    """複製一份 data，剝走系統餵入並要求原樣抄錄嘅兩個欄：
    1. divergence_notes[].readings[].rendering／trans（由 ai_check_divergence 嚴格驗為 xt_feed 子字串）
    2. answers[].question（系統問題原文常帶 ʼĕlôhîym／ʻôwlâm／ʻêth／יוֹם／ἡμέρα 等，模型原樣抄題不應被當成散文音譯或漏 glossary；answers[].answer 照常嚴格全驗）
    """
    if not isinstance(data, dict):
        return data
    out = dict(data)
    notes = data.get("divergence_notes")
    if isinstance(notes, list):
        clean = []
        for n in notes:
            if not isinstance(n, dict):
                clean.append(n)
                continue
            n2 = dict(n)
            n2["readings"] = [
                {k: v for k, v in rd.items() if k not in ("rendering", "trans")}
                if isinstance(rd, dict) else rd
                for rd in (n2.get("readings") or [])
            ]
            clean.append(n2)
        out["divergence_notes"] = clean
    ans = data.get("answers")
    if isinstance(ans, list):
        out["answers"] = [
            {k: v for k, v in a.items() if k != "question"} if isinstance(a, dict) else a
            for a in ans
        ]
    hts = data.get("hashtags")
    if isinstance(hts, list):
        out["hashtags"] = [
            {k: v for k, v in h.items() if k not in ("slug", "category", "source")}
            if isinstance(h, dict) else h
            for h in hts
        ]
    return out


def _walk_str(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _walk_str(v)
    elif isinstance(x, list):
        for v in x:
            yield from _walk_str(v)


def ai_validate(data, allowed, orig_ok=None, forms=None, v0=None, v1=None, xt_feed=None):
    """citation 硬性驗證。IA-8 鐵律：DB 永遠只存驗證過嘅內容。

    一句冇引用嘅 AI 解經足以摧毀 project 信譽——寧願成句唔出。
    """
    bad = []
    if not isinstance(data, dict):
        return ["輸出唔係 JSON object"]

    def chk(refs, where):
        """引用驗證。ref 而家係 {b,c,v} —— 純數字比對，唔使 parse 書卷名，
        亦冇咗 REF_RE 嗰條容易出事嘅路。"""
        if not refs:
            bad.append(f"{where}：冇引用")
            return
        for r in refs:
            if not isinstance(r, dict) or not all(k in r for k in ("b", "c", "v")):
                bad.append(f"{where}：引用格式錯（要 {{b,c,v}}），收到 {str(r)[:40]}")
                continue
            try:
                t = (int(r["b"]), int(r["c"]), int(r["v"]))
            except Exception:
                bad.append(f"{where}：引用 b/c/v 唔係數字：{str(r)[:40]}")
                continue
            if t not in allowed:
                bad.append(f"{where}：引用 {ref_label(r)} 唔喺檢索結果內")
                continue
            # ⚠️ 呢度**刻意**用 cut 唔用 disp_tr()：問嘅係「呢節喺聖經存唔存在」，
            # 唔係「英文站顯示咩」。和合本分節最齊（31,103 vs WEB 31,095），
            # 用 WEB 做標準會誤殺八節真實存在嘅經文。
            if not q("SELECT 1 FROM verses WHERE translation='cut' AND book_no=%s AND chapter=%s AND verse=%s",
                     t, True):
                bad.append(f"{where}：引用 {ref_label(r)} 喺聖經唔存在（疑似作經文）")

    if not data.get("theses"):
        bad.append("冇 theses（主旨候選）")
    for i, x in enumerate(data.get("theses") or []):
        chk(x.get("support"), f"theses[{i}]")
    for i, x in enumerate(data.get("answers") or []):
        chk(x.get("support"), f"answers[{i}]")
    for i, x in enumerate(data.get("tensions") or []):
        st = x.get("positions") or []
        # ⚠️ 呢條係整個功能嘅重點。得一個立場 = LLM 攞語料多數派當咗定論，
        # 正正係我哋要避免嘅嘢。寧願唔出都唔可以放行。
        if len(st) < 2:
            bad.append(f"tensions[{i}]「{str(x.get('issue'))[:20]}」只有 {len(st)} 個立場，違反多觀點要求")
        seen_tr = set()
        for j, s in enumerate(st):
            chk(s.get("support"), f"tensions[{i}].positions[{j}]")
            tr = s.get("tradition")
            if tr not in TRADITIONS:
                bad.append(f"tensions[{i}].positions[{j}]：tradition「{tr}」唔喺詞彙表")
            elif tr in seen_tr:
                # 兩個立場掛同一個傳統 = 根本唔係兩個立場，係同一個講兩次
                bad.append(f"tensions[{i}]：兩個立場都係「{tr}」，唔算多觀點")
            seen_tr.add(tr)
    bad += ai_check_segments(data, v0, v1)

    # ── O 觀察層 ──
    obs = data.get("observations") or []
    if not obs:
        bad.append("冇 observations（AI 觀察）")
    for i, x in enumerate(obs):
        if not isinstance(x, dict) or not x.get("point"):
            bad.append(f"observations[{i}] 冇 point"); continue
        if x.get("kind") not in OBS_KIND:
            bad.append(f"observations[{i}] kind「{x.get('kind')}」唔喺詞彙表")
        chk(x.get("support"), f"observations[{i}]")

    # ── A 應用層 ──
    # ⚠️ 呢度嘅語氣檢查唔係吹毛求疵。本 project 立場係「A 格留白，越白越係你嘅」，
    # AI 出應用已經係踩過界；如果再用祈使句叫人做嘢，就變咗代用戶應用，
    # 同教材立場完全相反。所以第二人稱祈使句一律作廢。
    apps = data.get("applications") or []
    if not apps:
        bad.append("冇 applications（AI 應用）")
    # ML-4：英文一開，中文黑名單一個字都唔會中——A 層嘅祈使句閘等於冇咗。
    # 英文用 regex 唔用子字串：中文係孤立詞（「你應該」）好易捉，
    # 英文要顧語序同縮寫（you should / you've got to / make sure you）。
    IMPER = ("你應該", "你要", "你必須", "你哋要", "請你", "試吓你", "你就要", "務要你")
    IMPER_EN = re.compile(
        r"\byou\s+(?:should|must|need to|have to|ought to|are to|shall)\b|"
        r"\byou'(?:ve|ll)\s+got\s+to\b|\bmake\s+sure\s+you\b|\bbe\s+sure\s+to\b|"
        r"\blet\s+this\s+drive\s+you\b|\byou\s+ought\b", re.I)
    def _strip_quotes(txt: str) -> str:
        t = re.sub(r'["“「][^"”」\n]{2,200}["”」]', ' ', txt or '')
        return re.sub(r"(?:^|(?<=[\s(\[—\-]))['‘][^'’\n]{3,160}['’](?=$|[\s,.;:!?\)\]])", ' ', t)
    for i, x in enumerate(apps):
        if not isinstance(x, dict):
            bad.append(f"applications[{i}] 唔係物件"); continue
        for k, nm in (("principle", "原則"), ("question", "問題"), ("for_whom", "對象")):
            if not x.get(k):
                bad.append(f"applications[{i}] 冇 {nm}")
        qq = str(x.get("question") or "")
        if qq and not any(ch in qq for ch in "？?"):
            bad.append(f"applications[{i}] 個 question 唔係問句：「{qq[:20]}」")
        blob = _strip_quotes(f"{x.get('bridge','')}{x.get('principle','')}{qq}")
        for w in IMPER:
            if w in blob:
                bad.append(f"applications[{i}] 用咗祈使句「{w}」——A 層唔可以代用戶應用")
        _m = IMPER_EN.search(blob)
        if _m:
            bad.append(f"applications[{i}] 用咗祈使句「{_m.group(0)}」——A 層唔可以代用戶應用")
        chk(x.get("support"), f"applications[{i}]")

    # ── 洞見（insight，選填：舊版唔補回；新版有填就嚴格驗證座標同結構）──
    ins = data.get("insight")
    if ins is not None:
        if isinstance(ins, dict):
            hl = str(ins.get("headline") or "").strip()
            bd = str(ins.get("body") or "").strip()
            if not hl:
                bad.append("insight 冇 headline（洞見標題）")
            if not bd:
                bad.append("insight 冇 body（洞見內容）")
            ins_blob = _strip_quotes(f"{hl} {bd}")
            for w in IMPER:
                if w in ins_blob:
                    bad.append(f"insight 用咗祈使句「{w}」——洞見欄請聚焦文本發現而唔係說教")
            _mi = IMPER_EN.search(ins_blob)
            if _mi:
                bad.append(f"insight 用咗祈使句「{_mi.group(0)}」——洞見欄請聚焦文本發現而唔係說教")
            chk(ins.get("support"), "insight")
        elif not (isinstance(ins, str) and ins.strip()):
            bad.append("insight 格式錯誤（須為 {headline, body, support} 物件）")

    # ── Tacit 閱讀前須知（reading_lens，選填；舊版省略）──
    rl = data.get("reading_lens")
    if rl is not None and not isinstance(rl, dict):
        bad.append("reading_lens 格式錯誤（須為物件）")

    # ── 平行經文三欄對照（parallel_comparison，選填；僅有平行經文時出現）──
    pc = data.get("parallel_comparison")
    if pc is not None and not isinstance(pc, list):
        bad.append("parallel_comparison 格式錯誤（須為陣列）")

    # ── I-2 時空與文化背景深化（context_insight，選填；僅有背景觸發時出現）──
    ci = data.get("context_insight")
    if ci is not None and not isinstance(ci, dict):
        bad.append("context_insight 格式錯誤（須為物件）")

    # ── 迴響解釋 ──
    # ref 一定要係本段真有嘅迴響，唔可以自己作一條舊約經文出嚟解
    for i, x in enumerate(data.get("allusion_notes") or []):
        if not isinstance(x, dict) or not x.get("note"):
            bad.append(f"allusion_notes[{i}] 冇 note"); continue
        chk([x.get("ref")], f"allusion_notes[{i}]")
    m = data.get("meta") or {}
    if m.get("principle_type") not in ("direct", "abstracted"):
        bad.append(f"meta.principle_type 唔合法：{m.get('principle_type')}")
    _blob = json.dumps(data, ensure_ascii=False)
    for w in ("顯然是", "毫無疑問", "正確的理解是", "無可否認"):
        if w in _blob:
            bad.append(f"出現裁決式語氣「{w}」")
    # 英文版。⚠️ 唔可以淨係搵 "clearly"——"clearly stated in v.3" 係描述唔係裁決。
    # 要捉嘅係**收窄到單一正解**嗰種講法。
    _VERDICT_EN = re.compile(
        r"\bthe\s+correct\s+(?:reading|interpretation|view)\b|"
        r"\bundoubtedly\b|\bbeyond\s+(?:all\s+)?doubt\b|\bthere\s+is\s+no\s+question\b|"
        r"\bobviously\s+means\b|\bclearly\s+(?:means|teaches|proves)\b|"
        r"\bcan\s+only\s+mean\b|\bmust\s+be\s+understood\s+as\b", re.I)
    _v = _VERDICT_EN.search(_blob)
    if _v:
        bad.append(f"出現裁決式語氣「{_v.group(0)}」")
    if orig_ok is not None:
        bad += ai_check_orig(data, orig_ok, forms)
    # XT-3：選填欄。驗證唔過就剔除呢欄，唔報廢成盤（patḗr 教訓）。
    if ai_check_divergence(data, xt_feed):
        data.pop("divergence_notes", None)
    return bad


def _xt_norm(s):
    return re.sub(r"\s+", "", (s or "")).lower()


def ai_check_divergence(data, fed):
    """譯文引用要對得返餵入嘅材料；唔准提未餵譯本。

    回傳問題清單。空／冇欄 = 合格（選填）。
    """
    notes = data.get("divergence_notes")
    if notes is None or notes == []:
        return []
    if not fed:
        return ["divergence_notes 有內容但本段冇高方差材料"]
    if not isinstance(notes, list):
        return ["divergence_notes 唔係陣列"]
    allowed_keys = set()
    blob_by_v = {}
    for item in fed:
        v = item.get("v")
        tx = item.get("texts") or {}
        blob_by_v[v] = tx
        allowed_keys |= set(tx)
    bad = []
    for i, n in enumerate(notes):
        if not isinstance(n, dict):
            bad.append(f"divergence_notes[{i}] 唔係物件"); continue
        v = n.get("v")
        try:
            v = int(v)
        except Exception:
            bad.append(f"divergence_notes[{i}] v 唔係數字"); continue
        if v not in blob_by_v:
            bad.append(f"divergence_notes[{i}] 節 {v} 唔喺高方差清單")
            continue
        rds = n.get("readings") or []
        if len(rds) < 2:
            bad.append(f"divergence_notes[{i}] readings 少過 2")
        for j, rd in enumerate(rds):
            if not isinstance(rd, dict):
                bad.append(f"divergence_notes[{i}].readings[{j}] 唔係物件"); continue
            rend = rd.get("rendering") or ""
            keys = rd.get("trans") or []
            if not rend:
                bad.append(f"divergence_notes[{i}].readings[{j}] 冇 rendering")
                continue
            hit = False
            for k, t in (blob_by_v.get(v) or {}).items():
                if _xt_norm(rend) and _xt_norm(rend) in _xt_norm(t):
                    hit = True
                    break
            if not hit:
                bad.append(f"divergence_notes[{i}].readings[{j}] rendering 唔喺餵入譯文入面")
            for k in keys:
                if k not in allowed_keys:
                    bad.append(f"divergence_notes[{i}].readings[{j}] 譯本 key「{k}」冇餵")
    blob = json.dumps(notes, ensure_ascii=False)
    for name in XT_BANNED:
        if re.search(r"(?<![A-Za-z])" + re.escape(name) + r"(?![A-Za-z])", blob):
            bad.append(f"divergence_notes 提咗未餵譯本「{name}」")
    return bad


def ai_generate(pid, lang="zh-HK"):
    """跑一次生成：LLM → 驗證 → 唔過重試一次 → 存 DB（順手填 IA-3 四欄）。"""
    if lang not in AI_LANGS:
        raise HTTPException(400, f"未支援語言：{lang}")
    g = group_study(pid)
    # group_study 冇帶迴響同主題落嚟——但呢兩樣正正係「點解呢段咁解」嘅關鍵證據，
    # 唔俾 LLM 睇就等於叫佢憑空猜。喺呢度補返，唔改 group_study（會撞現有測試）。
    al = passage_allusions(pid, limit=8)
    # 已確認 + 高信度行先。但好多段落兩樣都係零（羅 8:1-11 有 55 條弱候選、0 確認），
    # 淨餵前兩類嘅話呢啲段落永遠冇迴響解釋。補幾條最強嘅弱候選落去——
    # 面板本身已經標明「弱候選」，AI 註解只係講「點解演算法覺得似」，唔會抬高佢哋嘅級別。
    g["allusions"] = (al.get("confirmed") or []) + (al.get("strong") or [])
    if len(g["allusions"]) < 3:
        g["allusions"] += (al.get("candidate") or [])[:6 - len(g["allusions"])]
    th = q("SELECT top_themes FROM passages WHERE passage_id=%s", (pid,), True)
    g["top_themes"] = th[0] if th else None
    g["orig"] = ai_orig_layer(g["b"], g["c"], g["v_start"], g["v_end"])
    # XT-3：只餵高方差節（每段最多 3），每節齊晒已入庫譯文。
    _xt = []
    for item in (g.get("xt_verses") or [])[:3]:
        if not item.get("xt_high") and (item.get("xt_var_pct") or 0) < 90:
            continue
        tx = {k: t for k, t in (item.get("xt_texts") or item.get("texts") or {}).items()
              if k in XT_SCORE_KEYS or k in ("sblgnt", "wlc")}
        if len(tx) >= 2:
            _xt.append({"v": item["v"], "texts": tx})
    g["xt_feed"] = _xt
    if lang == "en":
        # group_study 帶落嚟嘅係和合本。英文生成要對住 WEB——
        # 唔換嘅話 glossary 會照抄中文譯法，出咗英文版就係一堆讀唔明嘅註。
        _wv = {v: t for v, t in q("""SELECT verse,text FROM verses WHERE translation='web'
                 AND book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s ORDER BY verse""",
                 (g["b"], g["c"], g["v_start"], g["v_end"]))}
        g["verses_en"] = [{**v, "text": _wv.get(v["v"], v["text"])} for v in g["verses"]]
    allowed = ai_allowed_refs(g)
    orig_ok = ai_orig_allowed(g["orig"])
    last = None
    for attempt in (1, 2):
        raw = claude(ai_prompt(g, allowed, lang), timeout=420)
        m = re.search(r"\{.*\}", raw or "", re.S)
        if not m:
            last = ["LLM 冇回 JSON"]
            continue
        try:
            data = json.loads(m.group(0))
        except Exception as e:
            last = [f"JSON 解析失敗：{e}"]
            continue
        bad = ai_validate(data, allowed, orig_ok, ai_orig_forms(g["orig"]),
                          g["v_start"], g["v_end"], xt_feed=g.get("xt_feed"))
        if not bad:
            _ai_store(pid, data, lang)
            return data
        last = bad
    # 兩次都唔過：唔存唔出。呢個係 feature 唔係 bug。
    raise RuntimeError("生成內容未通過引用驗證：" + "；".join(last or ["未知"])[:400])


def _ai_store_row(pid, data, lang="zh-HK", model=None, prompt_ver=None):
    """存一次通過驗證嘅生成（支援自訂 model／prompt_ver）。

    ⚠️ ON DUPLICATE 一定要清 retired：呢一行係**新內容**，唔係之前被下架嗰份。
    唔清嘅話，任何退役過嘅（passage_id, lang, prompt_ver）組合就永遠翻唔到生——
    生成成功、job 報 done、但 ai_cached 過濾 retired=0 之後乜都攞唔到，
    用家見到嘅係「未生成」。2026-08-13 英文版實測中過（生成咗三次都唔出街）。
    """
    use_model = (model or AI_MODEL)[:48]
    use_ver = int(prompt_ver if prompt_ver is not None else AI_PROMPT_VER)
    c_ = db(); cur = c_.cursor()
    cur.execute("""INSERT INTO passage_ai (passage_id,kind,lang,content,model,prompt_ver,citations_ok)
                   VALUES (%s,'interpret',%s,%s,%s,%s,1)
                   ON DUPLICATE KEY UPDATE content=VALUES(content),model=VALUES(model),
                     citations_ok=1,flags=0,created_at=NOW(),
                     retired=0,retired_note=NULL""",
                (pid, lang, json.dumps(data, ensure_ascii=False), use_model, use_ver))
    # IA-8 吸收咗 IA-3：同一個 call 順手填四欄，唔使再為咗四欄批跑全經 4,898 段。
    # ⚠️ 只填空欄——已經批跑好嗰 140 段唔覆寫（嗰批係 IA-3 專用 prompt 出嘅，質量已驗）。
    # 只有中文版寫返 passages——嗰幾欄係中文欄，英文版唔應該蓋過去。
    f = (data.get("meta") or {}) if lang == "zh-HK" else {}
    if f:
        # ⚠️ 唔可以用 COALESCE(sensitive_flag,…)——呢欄全表都有值（4,853 個 0、45 個 1），
        # COALESCE 永遠揀返舊嗰個 0，LLM 嘅判斷會靜靜哋掉咗（實測羅 8:1-11 判 1，存返出嚟係 0）。
        # 「處理過未」嘅真正標記係 principle：IA-3 批跑過嗰 140 段先有值。
        # 所以整組四欄一齊寫，條件係 principle IS NULL（即未被 LLM 判斷過），
        # 唔會覆寫 IA-3 已驗質量嗰批。
        cur.execute("""UPDATE passages SET
              title_auto=COALESCE(title_auto,%s), principle=%s,
              principle_type=%s, sensitive_flag=%s
            WHERE passage_id=%s AND principle IS NULL""",
                    (str(f.get("title") or "")[:120] or None,
                     str(f.get("principle") or "")[:220] or None,
                     f.get("principle_type") if f.get("principle_type") in ("direct", "abstracted") else None,
                     1 if f.get("sensitive") else 0, pid))
    # Project 159 (BH2.2): Auto-UPSERT N-language hashtags into normalized index tables
    if isinstance(data.get("hashtags"), list) and data.get("hashtags"):
        try:
            from hashtag_routes import upsert_passage_hashtags_db
            upsert_passage_hashtags_db(c_, pid, use_ver, lang, data.get("hashtags"))
        except Exception:
            pass
    c_.close()


def _ai_store(pid, data, lang="zh-HK"):
    return _ai_store_row(pid, data, lang=lang, model=AI_MODEL, prompt_ver=AI_PROMPT_VER)


def ai_gloss_map(content):
    """glossary → {正規化 Strong's: 中文}。"""
    gm = {}
    for e in (content.get("glossary") or []):
        st = _nrm(e.get("strong") or "") or _nrm(gk_form_strong(e.get("orig") or "") or "")
        if st and e.get("zh"):
            gm[st] = e["zh"]
    return gm


def ai_gloss_index(pid, content, gm=None, only=None, lang=None):
    """{字形: 中文}。前端純查表，唔使自己夾屈折形。

    only＝只計呢啲字串入面出現嘅原文字（例如淨係 AI 分段嘅標題同理由），
    唔傳就掃成份 content。讀經頁只需要分段嗰部分，冇必要孭成份解釋落章節 payload。
    """
    lang = lang or cur_lang()
    gm = ai_gloss_map(content) if gm is None else gm
    pm = q("SELECT book_no,chapter,v_start,v_end FROM passages WHERE passage_id=%s", (pid,), True)
    forms = ai_orig_forms(ai_orig_layer(*pm)) if pm else []
    src = only if only is not None else list(_walk_str(
        {k: v for k, v in content.items() if k != "glossary"}))
    idx = {}
    for tok in set(re.findall(GK_TOK, " ".join(src))):
        st = gk_form_strong(tok, forms)
        # 模型出嘅實詞翻譯行先（貼本段語境），虛詞用內建表包底
        # 模型出嘅實詞翻譯行先（貼本段語境），虛詞用內建表包底。
        # 英文站要行英文表——用中文表嘅話，英文內容嘅希臘字旁邊會貼中文，
        # 對英語讀者嚟講同冇註一樣。
        _fb = GK_FUNC_EN if lang == "en" else GK_FUNC_ZH
        zh = gm.get(_nrm(st or "")) or _fb.get(st)
        if zh:
            idx[tok] = zh
    return idx


def link_note_versions(pid, lang=None):
    """XR-2 連繫解釋嘅版本清單（新→舊）。

    2026-08-16 加。之前 link_notes 冇版本欄，regen 直接覆寫——即係
    「常被引用」面板永遠只有一份，睇唔到歷史。而家每次重新生成 +1，
    舊嗰批一律當 v1（加版本之前嘅資料）。
    ⚠️ 版本係**逐段逐語言**一個號，唔係逐條連繫——咁樣切版本先切到一整套，
    唔會出現「呢條係新解釋、隔籬條係舊解釋」嘅拼貼。
    """
    lang = lang or cur_lang()
    rows = q("""SELECT note_ver, MAX(model), MAX(created_at), MIN(retired), COUNT(*)
                FROM link_notes WHERE passage_id=%s AND lang=%s
                GROUP BY note_ver ORDER BY note_ver DESC""", (pid, lang))
    return [{"ver": r[0], "model": r[1] or "", "at": str(r[2])[:16],
             "retired": bool(r[3]), "n": r[4]} for r in rows]


def link_note_next_ver(pid, lang=None):
    r = q("SELECT COALESCE(MAX(note_ver),0)+1 FROM link_notes WHERE passage_id=%s AND lang=%s",
          (pid, lang or cur_lang()), True)
    return int(r[0]) if r else 1


def link_note_cur_ver(pid, lang=None, ver=None):
    """要讀邊個版本：指定就用指定（唔篩 retired——用戶知情下揀），
    冇指定就攞最新未退役嗰版。"""
    lang = lang or cur_lang()
    if ver:
        return int(ver)
    r = q("""SELECT MAX(note_ver) FROM link_notes
             WHERE passage_id=%s AND lang=%s AND retired=0""", (pid, lang), True)
    return int(r[0]) if r and r[0] else None


def ai_versions(pid, lang=None):
    """同一段落嘅所有可讀版本（新→舊）。畀「舊版 AI 點講」揀。

    只列 prompt_ver >= AI_SCHEMA_MIN：低過嗰個係舊 schema（中文 key、中文字串 ref），
    前端 renderer 讀唔到，攞出嚟畀人揀只會白畫面。
    retired 嘅**照樣列但標住**——退役係「唔再自動服務」，唔係「刪咗」；
    用戶主動要睇歷史版本係另一回事，但要見到佢曾經被回報過。
    """
    lang = lang or cur_lang()
    rows = q("""SELECT prompt_ver,model,created_at,retired,hits,flags
                FROM passage_ai
                WHERE passage_id=%s AND kind='interpret' AND lang=%s
                  AND citations_ok=1 AND prompt_ver>=%s
                ORDER BY prompt_ver DESC""", (pid, lang, AI_SCHEMA_MIN))
    return [{"ver": r[0], "model": r[1], "at": str(r[2])[:16],
             "retired": bool(r[3]), "hits": r[4], "flags": r[5]} for r in rows]


def ai_cached(pid, lang=None, ver=None):
    lang = lang or cur_lang()
    # ⚠️ prompt_ver >= AI_SCHEMA_MIN：ver 1/2 係舊 schema（中文 key、中文字串 ref），
    # 前端 renderer 讀唔到。留返做歷史，但唔會再出街。
    if ver:
        # 指定版本＝用戶主動揀舊版。呢條路**唔篩 retired**——
        # 佢已經喺清單度見到「已退役」標籤，係知情下要睇。
        # 但 AI_SCHEMA_MIN 呢條唔可以放鬆：讀唔到就係白畫面，唔係「舊啲」。
        r = q("""SELECT content,model,prompt_ver,hits,flags,created_at FROM passage_ai
                 WHERE passage_id=%s AND kind='interpret' AND lang=%s AND citations_ok=1
                   AND prompt_ver=%s AND prompt_ver>=%s LIMIT 1""",
              (pid, lang, ver, AI_SCHEMA_MIN), True)
    else:
        r = q("""SELECT content,model,prompt_ver,hits,flags,created_at FROM passage_ai
                 WHERE passage_id=%s AND kind='interpret' AND lang=%s AND citations_ok=1
                   AND retired=0 AND prompt_ver>=%s
                 ORDER BY prompt_ver DESC LIMIT 1""", (pid, lang, AI_SCHEMA_MIN), True)
    if not r:
        return None
    d = json.loads(r[0])
    # gloss_index：由服務端計好「每個出現過嘅原文字形 → 中文」，前端純查表。
    # 唔可以叫前端自己夾——屈折形（υἱοὶ vs υἱῶν）要靠全經 Strong's 索引先對得返，
    # 而個索引喺伺服器度。咁樣同一個字第三、四次出現、任何形態，都貼到中文。
    gm = ai_gloss_map(d)
    idx = ai_gloss_index(pid, d, gm)
    # 傳統顯示名由服務端出，唔存落 DB——存 ID 先至跨語言／跨次生成一致
    for t in d.get("tensions") or []:
        for p in t.get("positions") or []:
            p["tradition_label"] = (TRADITIONS.get(p.get("tradition")) or {}).get(lang) or p.get("tradition")
    for sg in d.get("segments") or []:
        sg["basis_label"] = (SEG_BASIS.get(sg.get("basis")) or {}).get(lang) or sg.get("basis")
    # gloss_index 擺喺回應頂層唔擺喺 content 入面——content 係**存落 DB 嗰份原件**，
    # gloss_index 係每次讀嗰陣按虛詞表同全經索引推導出嚟嘅，混埋一齊就分唔清邊份係原件。
    # 連繫解釋唔存喺 content 入面（佢哋喺 link_notes，畀 xref 面板讀），
    # 但導航卡要講得出「引用嗰邊有幾多條」——所以喺呢度帶個數出去。
    _lv = link_note_cur_ver(pid, lang)
    n_xr = q("""SELECT COUNT(*) FROM link_notes
                WHERE passage_id=%s AND lang=%s AND note_ver=%s""",
             (pid, lang, _lv), True) if _lv else None
    return {"content": d, "gloss_index": idx, "model": r[1], "prompt_ver": r[2], "lang": lang,
            "hits": r[3], "flags": r[4], "created_at": str(r[5]),
            "n_xref_notes": n_xr[0] if n_xr else 0,
            "cur_ver": AI_PROMPT_VER,
            # 版本清單一律跟住內容出——前端唔使多叫一次 API，
            # 而且切版本之後個清單一定同啱嗰份內容同步（分開攞就會 drift）。
            "versions": ai_versions(pid, lang),
            "viewing_ver": r[2],
            "stale": r[2] < AI_PROMPT_VER}


def run_passage_ai(job_id, pid, lang="zh-HK"):
    # ⚠️ 生成喺**背景執行緒**跑，唔喺 request context 入面——contextvar 唔會跟住過嚟，
    # cur_lang() 會回 default「zh-HK」。咁樣英文生成就會：
    #   ① 照樣行拉丁音譯檢查 → 逐個英文字報「憑記憶作」→ 100% 報廢
    #   ② prompt 入面嘅引用清單出中文書卷名，但要求佢寫英文
    # 兩樣都係「靜靜咁錯」，冇 exception。喺 thread 入口設返個 lang 一次過解決，
    # 而且之後所有 lang-aware 嘅嘢（S()／book_name()／ref_label()）自動啱。
    _LANG_CTX.set(lang)
    c_ = db(); cur = c_.cursor()
    cur.execute("UPDATE llm_jobs SET status='running' WHERE job_id=%s", (job_id,))
    try:
        ai_generate(pid, lang)
        # 連繫解釋（XR-2）順手喺同一個 job 做埋（2026-08-12 用戶要求）。
        # 之前係「常被引用」面板自己再要一次密碼＋等一分鐘——但用家角度睇，
        # 佢已經喺 AI點講撳過「現在生成」，冇理由同一段嘢要撳兩次密碼。
        # 刻意**唔**併入 ai_prompt 嘅 schema：多一個必填欄＝多一個令成個輸出作廢嘅位，
        # 今日先因為一個音譯字報廢咗兩次 4 分鐘生成。分開一個細 call，失敗都唔會拖冧主內容。
        try:
            n_ln = gen_link_notes(pid)
        except Exception as e:
            n_ln = "error: " + str(e)[:80]
        cur.execute("UPDATE llm_jobs SET status='done',result=%s,finished_at=NOW() "
                    "WHERE job_id=%s", (json.dumps({"ok": True, "link_notes": n_ln}), job_id))
    except Exception as e:
        cur.execute("UPDATE llm_jobs SET status='error',error=%s,finished_at=NOW() WHERE job_id=%s",
                    (str(e)[:500], job_id))
    c_.close()


@app.get(
    "/api/passage/{pid}/ai",
    summary="Cached AI study content for a passage",
    description="""Returns the generated study content for a passage. If none exists yet the
response is `{"cached": false}` with `langs_available` listing the languages
that do have content. Reading is free and never rate limited — once the
generation cost has been paid, everyone reads at no cost. Generation itself is
not part of the public API.

`content` follows an observation - interpretation - application method:
- `meta` — title and the passage's governing principle
- `observations` — what the text says, each with a `kind`, a `point` and
  `support[]` verse references
- `theses` — interpretive claims, each with its `support[]`
- `answers` and `tensions` — questions the passage raises, and readings that
  genuinely compete, given as positions rather than a verdict
- `applications` — `for_whom` plus a question, grounded in `support[]`
- `segments` — the passage's internal structure, with the `basis` for each split
- `glossary` and `gloss_index` — wording mapped to original words and Strong's
  numbers
- `allusion_notes` and `divergence_notes` — consumed by
  `/api/passage/{pid}/allusions` and `/api/passage/{pid}/signals`
- `layer_notes` — how the cues, repetitions and structure were read

Every claim carries `support[]` verse references because the content is grounded
in the text. Keep it that way when relaying it: quote it with its references, and
do not extend it into claims the passage itself does not make.

`versions`, `cur_ver` and `stale` describe what is available. Note that
`segments` lives in the same JSON as the rest, so selecting an older `ver` also
returns that version's segmentation.""")
def passage_ai_get(pid: Annotated[int, Path(description=PID_D)],
                   lang: Annotated[str, Query(
                       description="Content language, `zh-HK` or `en`. Defaults to the "
                                   "site language. Each language is generated "
                                   "separately.")] = None,
                   ver: Annotated[int, Query(description=VER_D)] = None):
    """讀 cache——**免費、唔計 rate limit**。有人開荒過，之後所有人零成本。

    lang 由網站層決定（zh. / en. host），DB 每種語言各自一行。
    ver = 指定 prompt_ver，睇舊版（「舊版 AI 點講」用）。唔畀就自動攞最新未退役嗰份。
    ⚠️ 分段（segments）同 AI 內容係**同一份 content JSON**，所以切版本
    會連查經分段一齊切返舊嗰套——唔使亦唔應該做兩套切換。
    """
    lang = lang or cur_lang()
    d = ai_cached(pid, lang, ver=ver)
    if not d:
        return {"cached": False, "lang": lang, "langs_available":
                [r[0] for r in q("SELECT DISTINCT lang FROM passage_ai WHERE passage_id=%s "
                                 "AND citations_ok=1 AND retired=0 AND prompt_ver>=%s",
                                 (pid, AI_SCHEMA_MIN))]}
    c_ = db(); cur = c_.cursor()
    cur.execute("UPDATE passage_ai SET hits=hits+1 WHERE passage_id=%s AND kind='interpret' AND lang=%s",
                (pid, lang))
    c_.close()
    d["cached"] = True
    d["hits"] += 1
    return d


class GenIn(BaseModel):
    code: str = ""
    regen: bool = False        # 已有內容都照跑（prompt 升版之後補新欄用）


AI_RL_MAX, AI_RL_WIN = 10, 86400       # 開荒（真係要燒 LLM）每 IP 每日 10 次
_AIRL = {}


@app.post("/api/passage/{pid}/ai", include_in_schema=False)
def passage_ai_post(pid: int, request: Request, inp: GenIn = GenIn(), lang: str = None):
    # ⚠️ default **唔可以**寫死 "zh-HK"：FastAPI 嘅參數 default 會蓋過 middleware，
    # 於是英文站撳「生成」出嚟嘅係中文內容，而且 cache 命中中文版之後仲會直接早退，
    # 睇落好似成功咗——最難察覺嗰種錯。
    lang = lang or cur_lang()
    """觸發生成。四重防守：cache → 密碼 → 同段落已有 running job → 先至開新 job。"""
    if lang not in AI_LANGS:
        raise HTTPException(400, f"未支援語言：{lang}")
    if not q("SELECT 1 FROM passages WHERE passage_id=%s", (pid,), True):
        raise HTTPException(404, S("段落唔存在"))
    # regen：prompt 升版之後，舊記錄唔會自己補返新欄（v6 冇 layer_notes），
    # 但 cache 命中就早退，等於升咗版都冇路重跑。
    # 安全性喺於**唔使先刪舊嘢**：新版本係 INSERT 一行 prompt_ver 更大嘅，
    # ai_cached 本身 ORDER BY prompt_ver DESC，所以成功先蓋過，失敗就仍然有舊版兜底。
    if ai_cached(pid, lang) and not inp.regen:
        return {"status": "done", "cached": True}
    # 密碼喺 cache 檢查**之後**——讀已生成嘅內容永遠免費，唔使密碼。
    # 只有真係要燒 LLM 嗰下先攔。
    if not AI_GEN_CODE or (inp.code or "").strip() != AI_GEN_CODE:
        raise HTTPException(403, S("密碼錯誤"))
    # 兩個人同時撳同一段 → 共用同一個 job，唔好燒兩次 opus。
    # 要連 lang 一齊夾——中文同英文係兩次唔同嘅生成，唔可以當同一個 job。
    r = q("""SELECT job_id FROM llm_jobs WHERE kind='passage_ai'
             AND JSON_EXTRACT(payload,'$.pid')=%s AND JSON_EXTRACT(payload,'$.lang')=%s
             AND status IN ('queued','running')
             ORDER BY job_id DESC LIMIT 1""", (pid, lang), True)
    if r:
        return {"status": "queued", "job_id": r[0], "shared": True}
    ip = client_ip(request)
    now = time.time()
    hits = [t for t in _AIRL.get(ip, []) if now - t < AI_RL_WIN]
    if len(hits) >= AI_RL_MAX:
        raise HTTPException(429, f"今日開荒次數用完（每日 {AI_RL_MAX} 段）。"
                                 "已經生成過嘅段落唔計數，照樣即開。")
    hits.append(now); _AIRL[ip] = hits
    c_ = db(); cur = c_.cursor()
    cur.execute("INSERT INTO llm_jobs (kind,user_key,payload) VALUES ('passage_ai',%s,%s)",
                (user_of(request) or ("ip:" + hashlib.sha256(ip.encode()).hexdigest()[:16]),
                 json.dumps({"pid": pid, "lang": lang})))
    jid = cur.lastrowid; c_.close()
    threading.Thread(target=run_passage_ai, args=(jid, pid, lang), daemon=True).start()
    return {"status": "queued", "job_id": jid, "shared": False}


class ImportAiIn(BaseModel):
    code: str = ""
    lang: str = "zh-HK"
    model: str = "v5-ensemble (Gemma26+Qwen27)"
    prompt_ver: int | None = None
    content: dict
    kal_refs: list[dict] | None = None


@app.post("/api/passage/{pid}/ai/import", include_in_schema=False)
def passage_ai_import(pid: int, inp: ImportAiIn):
    """接收外部生成並經驗證嘅 OIA JSON 寫入 passage_ai（嚴禁覆蓋其他型號既有版本）。"""
    if not AI_GEN_CODE or (inp.code or "").strip() != AI_GEN_CODE:
        raise HTTPException(403, S("密碼錯誤"))
    lang = (inp.lang or "zh-HK").strip()
    if lang not in AI_LANGS:
        raise HTTPException(400, f"未支援語言：{lang}")
    model_name = (inp.model or "").strip()[:48]
    if not model_name:
        raise HTTPException(400, "model 不可為空")
    if not q("SELECT 1 FROM passages WHERE passage_id=%s", (pid,), True):
        raise HTTPException(404, S("段落唔存在"))

    tok = _LANG_CTX.set(lang)
    try:
        g = group_study(pid)
        al = passage_allusions(pid, limit=12)
        g["allusions"] = (al.get("confirmed") or []) + (al.get("strong") or [])
        if len(g["allusions"]) < 12:
            g["allusions"] += (al.get("candidate") or [])[:12 - len(g["allusions"])]
        xr = passage_xrefs(pid, limit=60, top=20)
        g["xrefs"] = (xr.get("top") or []) + (xr.get("items") or [])
        g["orig"] = ai_orig_layer(g["b"], g["c"], g["v_start"], g["v_end"])
        _xt = []
        for item in (g.get("xt_verses") or [])[:8]:
            tx = {k: t for k, t in (item.get("xt_texts") or item.get("texts") or {}).items()
                  if k in XT_SCORE_KEYS or k in ("sblgnt", "wlc")}
            if len(tx) >= 2:
                _xt.append({"v": item["v"], "texts": tx})
        g["xt_feed"] = _xt
        allowed = ai_allowed_refs(g)
        # OPT9：同步容許本段各節嘅 outgoing cross_refs 與完整 triple/double anchors（與 /api/verse 檢索結果一致）
        for tb, tc, tv in q(
            """SELECT DISTINCT to_book, to_ch, to_v FROM cross_refs
               WHERE from_book=%s AND from_ch=%s AND from_v BETWEEN %s AND %s AND votes > 0""",
            (g["b"], g["c"], g["v_start"], g["v_end"]),
        ):
            allowed.add((int(tb), int(tc), int(tv)))
        for ab, ac, av in q(
            """SELECT DISTINCT a_book, a_chapter, a_verse FROM verse_anchors
               WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s AND level IN ('triple','double')""",
            (g["b"], g["c"], g["v_start"], g["v_end"]),
        ):
            allowed.add((int(ab), int(ac), int(av)))
        # OPT12: Allow verified KAL-recalled peer coordinates (checked against verses table to prevent hallucination)
        if inp.kal_refs:
            for kr in inp.kal_refs[:60]:
                if isinstance(kr, dict) and all(isinstance(kr.get(k), int) for k in ("b", "c", "v")):
                    kb, kc, kv = int(kr["b"]), int(kr["c"]), int(kr["v"])
                    if (kb, kc, kv) not in allowed and q(
                        "SELECT 1 FROM verses WHERE book_no=%s AND chapter=%s AND verse=%s LIMIT 1",
                        (kb, kc, kv), True,
                    ):
                        allowed.add((kb, kc, kv))
        orig_ok = ai_orig_allowed(g["orig"])
        forms = ai_orig_forms(g["orig"])
        data = dict(inp.content)
        if lang.startswith("zh"):
            from zh_trad_guard import sanitize_zh_trad_obj
            data = sanitize_zh_trad_obj(data)
        bad = ai_validate(data, allowed, orig_ok, forms, g["v_start"], g["v_end"], xt_feed=g.get("xt_feed"))
        # OPT12: Hard-block stray foreign scripts (Devanagari/Bengali/Telugu/Thai/Kana/Hangul/Cyrillic) in zh-HK
        if lang.startswith("zh"):
            _raw_chk = json.dumps(data, ensure_ascii=False)
            _fm = re.findall(r"[\u3040-\u30ff\uac00-\ud7af\u0900-\u097f\u0980-\u09ff\u0c00-\u0c7f\u0400-\u04ff\u0e00-\u0e7f]+", _raw_chk)
            if _fm:
                bad.append(f"輸出含非目標語言異常字元：{', '.join(dict.fromkeys(_fm[:5]))}")
    finally:
        _LANG_CTX.reset(tok)

    if bad:
        raise HTTPException(status_code=422, detail={"ok": False, "errors": bad})

    ver = int(inp.prompt_ver if inp.prompt_ver is not None else AI_PROMPT_VER)
    if ver < AI_SCHEMA_MIN:
        raise HTTPException(400, f"prompt_ver 必須 >= {AI_SCHEMA_MIN}")
    existing = q(
        "SELECT model FROM passage_ai WHERE passage_id=%s AND kind='interpret' AND lang=%s AND prompt_ver=%s",
        (pid, lang, ver), True,
    )
    if existing and existing[0] != model_name:
        mx = q(
            "SELECT COALESCE(MAX(prompt_ver), %s) FROM passage_ai WHERE passage_id=%s AND kind='interpret' AND lang=%s",
            (AI_PROMPT_VER, pid, lang), True,
        )
        ver = max(AI_PROMPT_VER, int(mx[0] if mx else AI_PROMPT_VER)) + 1

    _ai_store_row(pid, data, lang=lang, model=model_name, prompt_ver=ver)
    return {"ok": True, "passage_id": pid, "lang": lang, "model": model_name, "prompt_ver": ver}


# ---- 查經影片（YouTube）----------------------------------------------------
# 影片＝讀經／觀察／解釋／應用四段，內容全部由已生成嘅 AI點講做 grounding。
# ⚠️ 呢個 API 淨係**落單同查狀態**：真正出片要 GPU，喺 WorkerHost 跑
# （dhuman/bibleome/watch.py 輪詢 passage_video.status='requested'）。
# 兩邊靠 bibleome.passage_video 呢張表交接，唔使開跨機 RPC。
def _is_en_video_req(request: Request, lang: str = "") -> bool:
    lg = (lang or "").strip().lower()
    if lg.startswith("en"):
        return True
    if lg.startswith("zh"):
        return False
    host = (request.headers.get("host") or "").lower().split(":")[0]
    return host.endswith("bibleome.com") and not host.startswith("zh.")


def _ver_mp4_url(mp4_url: str | None) -> str | None:
    """Embed mtime in the URL path (/videos/v<mtime>/<file>.mp4) so neither Cloudflare nor mobile browsers can serve stale MP4s."""
    if not mp4_url or not mp4_url.startswith("/videos/"):
        return mp4_url
    clean = mp4_url.split("?", 1)[0]
    fname = os.path.basename(clean)
    fpath = os.path.join("/var/www/bibleome.com/videos", fname)
    try:
        mt = int(os.path.getmtime(fpath))
        return f"/videos/v{mt}/{fname}"
    except OSError:
        return clean


@app.get("/api/passage/{pid}/video", include_in_schema=False)
def passage_video_get(pid: int, request: Request, response: Response, lang: str = ""):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    r = q("SELECT status,stage,youtube_id,error,mp4_url,title,duration_s,size_mb,voice,"
          "en_mp4_url,en_title,en_duration_s,en_size_mb,en_voice "
          "FROM passage_video WHERE passage_id=%s", (pid,), True)
    if not r:
        # 未落過單。順便話返前端有冇 AI點講——冇嘅話根本唔可以出片（唔准無 grounding 生成）
        has_ai = bool(q("SELECT 1 FROM passage_ai WHERE passage_id=%s AND retired=0 LIMIT 1",
                        (pid,), True))
        return {"status": "none", "has_ai": has_ai}
    is_en = _is_en_video_req(request, lang)
    mp4_url = _ver_mp4_url((r[9] or r[4]) if is_en else (r[4] or r[9]))
    title = (r[10] or r[5]) if is_en else (r[5] or r[10])
    dur = (r[11] if r[9] else r[6]) if is_en else (r[6] if r[4] else r[11])
    sz = (r[12] if r[9] else r[7]) if is_en else (r[7] if r[4] else r[12])
    voice = (r[13] if r[9] else r[8]) if is_en else (r[8] if r[4] else r[13])
    return {
        "status": r[0],
        "stage": r[1],
        "youtube_id": r[2],
        "error": r[3],
        "mp4_url": mp4_url,
        "title": title,
        "duration_s": dur,
        "size_mb": sz,
        "voice": voice,
        "lang": "en" if (is_en and r[9]) else "zh-HK",
        "has_ai": True,
    }


@app.get("/api/videos", include_in_schema=False)
def videos_list(
    request: Request,
    response: Response,
    page: str = "1",
    page_size: str = "6",
    book: int = 0,
    lang: str = "",
    q_str: str = Query("", alias="q"),
):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    try:
        page_i = max(1, int(page))
    except Exception:
        page_i = 1
    try:
        ps_i = max(1, min(48, int(page_size)))
    except Exception:
        ps_i = 6
    is_en = _is_en_video_req(request, lang)
    if is_en:
        where = ["pv.status='published'", "pv.en_mp4_url IS NOT NULL"]
        title_expr = "COALESCE(NULLIF(pv.en_title,''), p.title_en, p.title_zh, '')"
        mp4_col, dur_col, sz_col, voice_col = "pv.en_mp4_url", "pv.en_duration_s", "pv.en_size_mb", "pv.en_voice"
    else:
        where = ["pv.status='published'", "(pv.mp4_url IS NOT NULL OR pv.youtube_id IS NOT NULL)"]
        title_expr = "COALESCE(NULLIF(pv.title,''), p.title_zh, '')"
        mp4_col, dur_col, sz_col, voice_col = "pv.mp4_url", "pv.duration_s", "pv.size_mb", "pv.voice"
    args = []
    if book > 0:
        where.append("p.book_no=%s")
        args.append(int(book))
    qs = (q_str or "").strip()
    if qs:
        like = f"%{qs}%"
        where.append("(pv.title LIKE %s OR pv.en_title LIKE %s OR p.title_zh LIKE %s OR b.name_zh LIKE %s OR b.name_en LIKE %s)")
        args.extend([like, like, like, like, like])
    wsql = " AND ".join(where)
    total = int(q(
        f"SELECT COUNT(*) FROM passage_video pv "
        f"JOIN passages p ON p.passage_id=pv.passage_id "
        f"JOIN books b ON b.book_no=p.book_no WHERE {wsql}",
        tuple(args), True,
    )[0])
    total_pages = max(1, (total + ps_i - 1) // ps_i)
    if page_i > total_pages:
        page_i = total_pages
    offset = (page_i - 1) * ps_i
    upd_expr = "COALESCE(pv.en_updated_at, pv.updated_at)" if is_en else "COALESCE(pv.zh_updated_at, pv.updated_at)"
    rows = q(
        f"SELECT pv.passage_id, p.book_no, b.name_zh, b.name_en, p.chapter, p.v_start, p.v_end, "
        f"{title_expr} AS title, {mp4_col}, pv.youtube_id, "
        f"{dur_col}, {sz_col}, {voice_col}, pv.stage, DATE_FORMAT({upd_expr}, '%%Y-%%m-%%d %%H:%%i') "
        f"FROM passage_video pv "
        f"JOIN passages p ON p.passage_id=pv.passage_id "
        f"JOIN books b ON b.book_no=p.book_no "
        f"WHERE {wsql} "
        f"ORDER BY {upd_expr} DESC, p.book_no ASC, p.chapter ASC, p.v_start ASC "
        f"LIMIT %s OFFSET %s",
        tuple(args) + (ps_i, offset),
    ) or []
    items = []
    for r in rows:
        pid, bno, bzh, ben, ch, v0, v1, title, mp4_url, yid, dur, sz, voice, stg, upd = r
        vr = f"{ch}:{v0}-{v1}" if v0 != v1 else f"{ch}:{v0}"
        items.append({
            "passage_id": pid,
            "book_no": bno,
            "book_zh": bzh,
            "book_en": ben,
            "chapter": ch,
            "v_start": v0,
            "v_end": v1,
            "ref_zh": f"{bzh} {vr}",
            "ref_en": f"{ben} {vr}",
            "title": title or (f"{ben} {vr}" if is_en else f"{bzh} {vr}"),
            "mp4_url": _ver_mp4_url(mp4_url),
            "youtube_id": None if is_en else yid,
            "duration_s": dur,
            "size_mb": sz,
            "voice": voice,
            "lang": "en" if is_en else "zh-HK",
            "stage": stg,
            "updated_at": upd,
            "oia_url": f"/#/study/{bno}/{ch}?v={v0}",
        })
    b_cond = "pv.en_mp4_url IS NOT NULL" if is_en else "(pv.mp4_url IS NOT NULL OR pv.youtube_id IS NOT NULL)"
    book_rows = q(
        f"SELECT b.book_no, b.name_zh, b.name_en, COUNT(*) AS cnt "
        f"FROM passage_video pv "
        f"JOIN passages p ON p.passage_id=pv.passage_id "
        f"JOIN books b ON b.book_no=p.book_no "
        f"WHERE pv.status='published' AND {b_cond} "
        f"GROUP BY b.book_no, b.name_zh, b.name_en ORDER BY b.book_no"
    ) or []
    books = [{"book_no": r[0], "name_zh": r[1], "name_en": r[2], "count": r[3]} for r in book_rows]
    return {
        "items": items,
        "total": total,
        "page": page_i,
        "page_size": ps_i,
        "total_pages": total_pages,
        "lang": "en" if is_en else "zh-HK",
        "books": books,
    }


@app.post("/api/passage/{pid}/video", include_in_schema=False)
def passage_video_post(pid: int, inp: GenIn = GenIn()):
    """落單出片。同 AI點講一樣：已有嘅免費即開，要燒資源先驗密碼。"""
    if not q("SELECT 1 FROM passages WHERE passage_id=%s", (pid,), True):
        raise HTTPException(404, S("段落唔存在"))
    r = q("SELECT status,youtube_id,mp4_url FROM passage_video WHERE passage_id=%s", (pid,), True)
    if r and r[0] == "published":
        return {"status": "published", "youtube_id": r[1], "mp4_url": r[2]}
    if r and r[0] in ("requested", "running"):
        return {"status": r[0], "shared": True}
    if not AI_GEN_CODE or (inp.code or "").strip() != AI_GEN_CODE:
        raise HTTPException(403, S("密碼錯誤"))
    # 鐵律：冇 AI點講就冇 grounding，冇 grounding 就唔准出片（唔可以即場叫 LLM 作）
    ai = q("SELECT ai_id FROM passage_ai WHERE passage_id=%s AND retired=0 "
           "ORDER BY prompt_ver DESC, ai_id DESC LIMIT 1", (pid,), True)
    if not ai:
        raise HTTPException(400, S("呢段仲未有 AI 點講，要先生成先可以出片"))
    c_ = db(); cur = c_.cursor()
    cur.execute("""INSERT INTO passage_video (passage_id,status,stage,ai_id)
                   VALUES (%s,'requested','排隊中',%s)
                   ON DUPLICATE KEY UPDATE status='requested',stage='排隊中',
                     ai_id=VALUES(ai_id),error=NULL""", (pid, ai[0]))
    c_.close()
    return {"status": "requested", "shared": False}


@app.get("/api/passage/ai/job/{jid}", include_in_schema=False)
def passage_ai_job(jid: int):
    """AI點講 job 狀態——同 /api/job/ 分開，因為呢個唔使登入（生成本身已 rate limit）。"""
    r = q("SELECT status,error FROM llm_jobs WHERE job_id=%s AND kind='passage_ai'", (jid,), True)
    if not r:
        raise HTTPException(404, S("job 唔存在"))
    return {"status": r[0], "error": r[1]}


# ---- XR-2：連繫解釋改按需生成（原計劃全量批跑 2.5 萬句／34 鐘頭，2026-08-11 廢棄）----
# 同 AI點講一個模式：用戶開 xref 面板、top5 冇 note 就即場生成一次（一個 call 出 5 句），
# 存 link_notes，之後所有人即開。tools/build_link_notes.py 保留做手動補跑工具。
LINK_NOTE_PROMPT = """你係聖經研究工具嘅撰稿員。下面係一段經文，同幾條指向佢嘅 cross-reference。
為**每一條**寫一句廣東話解釋：呢條連繫點解成立（神學呼應／預表／應許應驗／對照／同一事件）。

規則：
- 每句 40 字以內，講**關係**唔好複述經文內容
- 唔肯定就寫 "unclear"，唔好作
- 唔好用「顯示」「彰顯」呢類講章語氣，直白啲
- 只回 JSON，格式：{{"1": "解釋", "2": "解釋", ...}}

本段：{ref}
{tgt}

連繫：
{links}"""

LINK_NOTE_PROMPT_EN = """You write for a Bible study tool. Below is a passage, and several
cross-references that point to it. For **each one**, write a one-sentence explanation of why
the link holds (theological echo, type, promise fulfilled, contrast, same event).

Rules:
- Under 25 words each. Explain the **relationship**; don't restate the verse.
- If you're not sure, write "unclear". Don't invent one.
- Plain register. Avoid sermon words like "manifests" or "demonstrates".
- Reply with JSON only: {{"1": "...", "2": "...", ...}}

Passage: {ref}
{tgt}

Links:
{links}"""


def gen_link_notes(pid):
    """為 top5 連繫生成解釋。一個 call 出 5 句——逐條打會慢 5 倍兼冇上下文對比。"""
    d = passage_xrefs(pid, limit=1, top=5)
    todo = [t for t in d["top"] if not t.get("note")]
    if not todo:
        return 0
    b, ch, v0, v1 = d["b"], d["c"], d["v_start"], d["v_end"]
    _en = cur_lang() == "en"
    tgt = "\n".join(f"{v} {t}" for v, t in
                    q("""SELECT verse,text FROM verses WHERE translation=%s AND book_no=%s
                         AND chapter=%s AND verse BETWEEN %s AND %s ORDER BY verse""",
                      ("web" if _en else "cut", b, ch, v0, v1)))
    body = "\n".join(f"{i+1}. {t['ref']} — {t['text']}" for i, t in enumerate(todo))
    out = claude((LINK_NOTE_PROMPT_EN if _en else LINK_NOTE_PROMPT).format(
        ref=d["ref"], tgt=tgt, links=body), timeout=420)
    m = (out or "")[(out or "").find("{"):(out or "").rfind("}") + 1]
    notes = json.loads(m)
    c_ = db(); cur = c_.cursor(); n = 0
    _nv = link_note_next_ver(pid)      # 整個 batch 一個版本號
    for i, t in enumerate(todo):
        s = (notes.get(str(i + 1)) or "").strip()
        # "unclear" 係 prompt 明文容許嘅出口——寫返落去反而變咗噪音，唔存好過亂寫
        if not s or s.lower() == "unclear":
            continue
        # ⚠️ 唔再 ON DUPLICATE KEY UPDATE 覆寫——覆寫等於銷毀歷史，
        # 「常被引用」面板就永遠冇舊版可揀（2026-08-16 用戶要求保留版本）。
        # 同一次生成 batch 共用一個 note_ver（喺 loop 外面算好）。
        cur.execute("""INSERT INTO link_notes
                       (passage_id,from_book,from_ch,from_v,note,model,lang,note_ver)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                       ON DUPLICATE KEY UPDATE note=VALUES(note),model=VALUES(model)""",
                    (pid, t["b"], t["c"], t["v"], s[:200], AI_MODEL, cur_lang(), _nv))
        n += 1
    c_.close()
    return n


def run_link_notes(job_id, pid, lang="zh-HK"):
    _LANG_CTX.set(lang)
    c_ = db(); cur = c_.cursor()
    cur.execute("UPDATE llm_jobs SET status='running' WHERE job_id=%s", (job_id,))
    try:
        n = gen_link_notes(pid)
        cur.execute("UPDATE llm_jobs SET status='done',result=%s,finished_at=NOW() WHERE job_id=%s",
                    (json.dumps({"n": n}), job_id))
    except Exception as e:
        cur.execute("UPDATE llm_jobs SET status='error',error=%s,finished_at=NOW() WHERE job_id=%s",
                    (str(e)[:500], job_id))
    c_.close()


@app.post("/api/passage/{pid}/notes", include_in_schema=False)
def passage_notes_post(pid: int, request: Request, inp: GenIn = GenIn()):
    if not q("SELECT 1 FROM passages WHERE passage_id=%s", (pid,), True):
        raise HTTPException(404, S("段落唔存在"))
    # 同 AI點講一樣要密碼——呢度一樣係燒 opus 嘅入口，唔閂就等於個閘得半邊。
    # 一樣係伺服器驗：前端擋嘅話直接 POST 就繞過。
    if not AI_GEN_CODE or (inp.code or "").strip() != AI_GEN_CODE:
        raise HTTPException(403, S("密碼錯誤"))
    r = q("""SELECT job_id FROM llm_jobs WHERE kind='link_notes'
             AND JSON_EXTRACT(payload,'$.pid')=%s AND status IN ('queued','running')
             ORDER BY job_id DESC LIMIT 1""", (pid,), True)
    if r:
        return {"status": "queued", "job_id": r[0], "shared": True}
    ip = client_ip(request)
    now = time.time()
    hits = [t for t in _AIRL.get(ip, []) if now - t < AI_RL_WIN]
    if len(hits) >= AI_RL_MAX:
        raise HTTPException(429, f"今日開荒次數用完（每日 {AI_RL_MAX} 段）。")
    hits.append(now); _AIRL[ip] = hits
    c_ = db(); cur = c_.cursor()
    cur.execute("INSERT INTO llm_jobs (kind,user_key,payload) VALUES ('link_notes',%s,%s)",
                (user_of(request) or ("ip:" + hashlib.sha256(ip.encode()).hexdigest()[:16]),
                 json.dumps({"pid": pid})))
    jid = cur.lastrowid; c_.close()
    threading.Thread(target=run_link_notes, args=(jid, pid, cur_lang()), daemon=True).start()
    return {"status": "queued", "job_id": jid, "shared": False}


@app.get("/api/passage/notes/job/{jid}", include_in_schema=False)
def passage_notes_job(jid: int):
    r = q("SELECT status,error FROM llm_jobs WHERE job_id=%s AND kind='link_notes'", (jid,), True)
    if not r:
        raise HTTPException(404, S("job 唔存在"))
    return {"status": r[0], "error": r[1]}


class FlagIn(BaseModel):
    pid: int


FLAG_PULL_AT = 3        # 幾多個**唔同人**回報就自動落架待覆核


@app.post("/api/passage/ai/flag", include_in_schema=False)
def passage_ai_flag(inp: FlagIn, request: Request):
    """⚑ 回報逃生口。cache 嘅代價係一次差生成好多人睇到——要有得即刻叫停。

    ⚠️ 一個人只算一票。原本係 flags+1，累積 3 次就自動落架——即係**同一個人撳三次
    就可以令內容對所有人消失**。2026-08-11 由 e2e 撞出嚟：測試每次跑都撳一次回報，
    跑到第三次就將羅 8:1-11 落晒架（三個版本 citations_ok 全部變 0）。
    測試撞到，真實世界一樣有人撳得到。而家去重表擋住，重複撳係 no-op。
    """
    rate_limit(request, cost=1)
    if not q("SELECT 1 FROM passage_ai WHERE passage_id=%s AND kind='interpret' AND retired=0",
             (inp.pid,), True):
        raise HTTPException(404, "呢段冇 AI 內容")
    who = user_of(request) or ("ip:" + hashlib.sha256(client_ip(request).encode()).hexdigest()[:16])
    c_ = db(); cur = c_.cursor()
    cur.execute("INSERT IGNORE INTO passage_ai_flags (passage_id,flagger) VALUES (%s,%s)", (inp.pid, who))
    # void=1 係人手覆核後判定唔成立嘅票。冇呢個欄嘅話，覆核完重新生成，
    # 舊票仲喺度，一夠數就即刻again落架——即係「覆核」根本冇出口。
    n = q("SELECT COUNT(*) FROM passage_ai_flags WHERE passage_id=%s AND void=0", (inp.pid,), True)[0]
    cur.execute("UPDATE passage_ai SET flags=%s WHERE passage_id=%s AND kind='interpret'", (n, inp.pid))
    pulled = False
    if n >= FLAG_PULL_AT:
        cur.execute("""UPDATE passage_ai SET citations_ok=0
                       WHERE passage_id=%s AND kind='interpret' AND citations_ok=1""", (inp.pid,))
        pulled = cur.rowcount > 0
    c_.close()
    return {"ok": True, "flags": n, "pulled": pulled,
            "msg": "已下架，會人手覆核後重新生成。" if pulled
                   else f"已記錄，多謝（{n}/{FLAG_PULL_AT} 人回報）。"}


@app.get("/api/whoami", include_in_schema=False)
def whoami(request: Request):
    return {"user": user_of(request),
            "note": "身分來自 Apache Basic Auth。magic-link email 登入待 SMTP 配置（bibleome_ui.md §5）。"}


@app.get("/api/health", include_in_schema=False)
def health():
    return {"ok": True, "verses": len(META), "passages": len(PMETA), "themes": THEME_META["themes"]}


# ── /progress dashboard 嘅資料源 ────────────────────────────────────────
# 兩類數字**刻意分開**：
#   planned  = planning DB 嘅 todo／task 狀態（人手維護，會滯後）
#   live     = 直接數 production 表（機器真相，唔會呃人）
# 分開嘅原因就係今日發現嗰個病：「差人手驗收就永遠 in_progress」——
# 淨睇 planning 會以為冇進度，淨睇 live 又唔知仲差幾多步。兩個一齊擺先睇得出真相。
PLANNING_DB = dict(DB, database="planning")
LM_LOG_PATH = "./bibleome/logs_lm.log"


def _pq(sql, args=None):
    c = pymysql.connect(**PLANNING_DB)
    try:
        cur = c.cursor()
        cur.execute(sql, args or ())
        return cur.fetchall()
    finally:
        c.close()


@app.get("/api/progress", include_in_schema=False)
def progress():
    out = {"planned": [], "live": {}, "lm_log": {}}

    # ① planning：project 110 全部 todo + task 完成比例
    try:
        rows = _pq("""SELECT t.todo_id, t.title, t.status, t.estimated_days,
                             COUNT(k.task_id),
                             SUM(k.status='completed'),
                             SUM(k.task_type='manual' AND k.status<>'completed'),
                             SUM(k.task_type='blocked' AND k.status<>'completed')
                      FROM todos t LEFT JOIN tasks k ON k.todo_id=t.todo_id
                      WHERE t.project_id=110
                      GROUP BY t.todo_id ORDER BY t.todo_id DESC""")
        out["planned"] = [
            {"id": r[0], "title": r[1], "status": r[2], "days": r[3],
             "n_task": int(r[4] or 0), "done": int(r[5] or 0),
             "manual": int(r[6] or 0), "blocked": int(r[7] or 0)}
            for r in rows]
    except Exception as e:
        out["planned_error"] = str(e)[:120]

    # ② live：機器真相。每個 job 一條 (做咗, 總數)
    def one(sql):
        try:
            r = q(sql, one=True)
            return int(r[0]) if r and r[0] is not None else 0
        except Exception:
            return None
    n_cut = one("SELECT COUNT(*) FROM verses WHERE translation='cut'")
    out["live"] = {
        "LM-2 人名對齊": {
            "done": one("SELECT COUNT(*) FROM entities WHERE is_current=1 "
                        "AND zh_src IN ('llm_local','llm','llm_null','stat')"),
            "total": one("SELECT COUNT(*) FROM entities WHERE is_current=1 "
                         "AND kind NOT IN ('notname')"),
            "note": "zh_src=inferred 未解決",
            "left": one("SELECT COUNT(*) FROM entities WHERE is_current=1 "
                        "AND zh_src='inferred'")},
        "LM-6 和合本重分詞": {
            "done": one("SELECT COUNT(*) FROM verses_reseg"),
            "total": n_cut, "note": "影子表 verses_reseg，未切換 production"},
        "LM-7 中文字級對齊": {
            "done": one("SELECT COUNT(*) FROM alignments") if one(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema='bibleome' AND table_name='alignments'") else 0,
            "total": one("SELECT COUNT(*) FROM words WHERE strong_no IS NOT NULL"),
            "note": "等 LM-6 完成先開工"},
    }

    # ③ 本地模型命中率——「qwen 到底幫到幾多」嘅唯一硬數據
    # ⚠️ 要由 DB 攞，唔可以讀 logs_lm.log：批次 job 行喺 WorkerHost，
    # 但呢個 API 行喺 PrimaryHost，個檔根本唔喺呢部機（2026-08-15 部署完即刻中招）。
    try:
        rows = q("""SELECT job,
                           SUM(backend='local' AND ok=1),
                           SUM(backend='opus'),
                           SUM(ok=0),
                           SUM(sec),
                           MAX(ts)
                    FROM lm_calls GROUP BY job""")
        agg = {}
        for job, loc, op, bad, sec, last in rows:
            loc, op = int(loc or 0), int(op or 0)
            tot = loc + op
            agg[job] = {"local": loc, "opus": op, "fail": int(bad or 0),
                        "sec": round(float(sec or 0)),
                        "hit": round(100 * loc / tot) if tot else None,
                        "last": last.strftime("%m-%d %H:%M") if last else None}
        out["lm_log"] = agg
    except Exception as e:
        out["lm_log_error"] = str(e)[:120]
    return out


# BibleML router（BML-15）。擺喺最尾——app 一定已經建立。
# include_router 係加法：唔郁任何現有 endpoint，出事只影響 /api/bibleml/*。
if _bml_router is not None:
    app.include_router(_bml_router)


# ── example.com/bibleome：50 段經文 OIA 進度與繁中結果看板 ────────────────
BATCH50_DIR = "./bibleome_batch50"


BATCH_CONFIGS = {
    "v10": {
        "passages": "passages_all.json",
        "state": "state_en2zh_175.json",
        "state_fallback": "",
        "pid": "batch_en2zh_175.pid",
        "log": "batch_en2zh_175.log",
        "log_fallback": "",
        "min_ver": 10,
        "kal_db": "./server01claw-bibleome/state/kal/bibleome_oia_en.db",
        "kal_note": "英文 OIA 寫入 bibleome_oia_en.db（全本聖經 5,883 段｜繁中結果入 zh.bibleome.com）",
    },
    "50": {
        "passages": "passages_50.json",
        "state": "state_v9.json",
        "state_fallback": "state.json",
        "pid": "batch50_v9.pid",
        "log": "batch50_v9.log",
        "log_fallback": "batch50.log",
        "min_ver": 8,
        "kal_db": "./server01claw-bibleome/state/kal/bibleome_oia.db",
        "kal_note": "每過關一段自動寫入 bibleome_oia.db",
    },
    "500": {
        "passages": "passages_500.json",
        "state": "state_500.json",
        "state_fallback": "",
        "pid": "batch500.pid",
        "log": "batch500.log",
        "log_fallback": "",
        "min_ver": 9,
        "kal_db": "./server01claw-bibleome/state/kal/bibleome_oia.db",
        "kal_note": "每過關一段自動寫入 bibleome_oia.db",
    },
}


def _batch50_read_items(batch: str = "50"):
    cfg = BATCH_CONFIGS.get(batch, BATCH_CONFIGS["50"])
    p = os.path.join(BATCH50_DIR, cfg["passages"])
    if not os.path.isfile(p):
        return []
    return json.load(open(p, encoding="utf-8"))


def _kal_active_count(kp: str = "") -> int:
    import sqlite3 as _sq
    if not kp:
        kp = "./server01claw-bibleome/state/kal/bibleome_oia.db"
    if not os.path.isfile(kp):
        return 0
    try:
        c = _sq.connect(f"file:{kp}?mode=ro", uri=True, timeout=2.0)
        n = c.execute("SELECT COUNT(*) FROM source WHERE active=1").fetchone()[0]
        c.close()
        return int(n)
    except Exception:
        return 0


@app.get("/batch50/", include_in_schema=False)
def batch50_ui():
    hp = os.path.join(BATCH50_DIR, "dashboard.html")
    if not os.path.isfile(hp):
        raise HTTPException(404, "dashboard.html 未建立")
    return HTMLResponse(open(hp, encoding="utf-8").read())


@app.get("/batch50/data", include_in_schema=False)
def batch50_data(batch: str = "v10"):
    cfg = BATCH_CONFIGS.get(batch, BATCH_CONFIGS["50"])
    items = _batch50_read_items(batch)
    st_path = os.path.join(BATCH50_DIR, cfg["state"])
    if not os.path.isfile(st_path) and cfg.get("state_fallback"):
        st_path = os.path.join(BATCH50_DIR, cfg["state_fallback"])
    state = json.load(open(st_path, encoding="utf-8")) if os.path.isfile(st_path) else {"items": {}}
    st_items = state.get("items") or {}

    pid_path = os.path.join(BATCH50_DIR, cfg["pid"])
    watcher_pid = None
    watcher_alive = False
    if os.path.isfile(pid_path):
        try:
            watcher_pid = int(open(pid_path, encoding="utf-8").read().strip())
            watcher_alive = os.path.isdir(f"/proc/{watcher_pid}")
        except Exception:
            pass

    log_path = os.path.join(BATCH50_DIR, cfg["log"])
    if not os.path.isfile(log_path) and cfg.get("log_fallback"):
        log_path = os.path.join(BATCH50_DIR, cfg["log_fallback"])
    log_tail = []
    running_pid = None
    running_label = None
    if os.path.isfile(log_path):
        with open(log_path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        log_tail = lines[-20:]
        for ln in reversed(lines):
            if "START pid=" in ln:
                m = re.search(r"\[(\d+/\d+)\].*START pid=(\d+)", ln)
                m2 = re.search(r"START pid=(\d+)", ln)
                if m2:
                    running_pid = int(m.group(2) if m else m2.group(1))
                    stage = "Stage 2 英→中" if "STAGE2" in ln else ("Stage 1 原文→英" if "STAGE1" in ln else "")
                    refm = re.search(r"START pid=\d+ \(([^)]*)\)", ln)
                    ref = refm.group(1).split(",")[0].strip() if refm else ""
                    bits = []
                    if m:
                        bits.append("#" + m.group(1))
                    bits.append(f"pid={running_pid}")
                    if stage:
                        bits.append(stage)
                    if ref:
                        bits.append(ref)
                    running_label = " ".join(bits)
                break
            if any(k in ln for k in ("DONE pid=", "FAIL ", "Batch run finished")):
                break

    pids = [int(it["passage_id"]) for it in items]
    db_map = {}
    if pids:
        min_ver = int(cfg.get("min_ver") or 0)
        if len(pids) <= 500:
            ph = ",".join(["%s"] * len(pids))
            rows = q(
                f"""SELECT pa.passage_id, pa.model, pa.prompt_ver, pa.created_at,
                           JSON_UNQUOTE(JSON_EXTRACT(pa.content, '$.meta.title')),
                           JSON_UNQUOTE(JSON_EXTRACT(pa.content, '$.meta.principle'))
                    FROM passage_ai pa
                    JOIN (
                        SELECT passage_id, MAX(prompt_ver) AS mv
                        FROM passage_ai
                        WHERE passage_id IN ({ph}) AND kind='interpret' AND lang='zh-HK'
                          AND citations_ok=1 AND retired=0 AND prompt_ver >= %s
                        GROUP BY passage_id
                    ) latest ON pa.passage_id=latest.passage_id AND pa.prompt_ver=latest.mv
                    WHERE pa.kind='interpret' AND pa.lang='zh-HK' AND pa.citations_ok=1 AND pa.retired=0
                      AND pa.prompt_ver >= %s""",
                tuple(pids) + (min_ver, min_ver),
            )
        else:
            pid_set = set(pids)
            raw_rows = q(
                """SELECT pa.passage_id, pa.model, pa.prompt_ver, pa.created_at,
                          JSON_UNQUOTE(JSON_EXTRACT(pa.content, '$.meta.title')),
                          JSON_UNQUOTE(JSON_EXTRACT(pa.content, '$.meta.principle'))
                   FROM passage_ai pa
                   JOIN (
                       SELECT passage_id, MAX(prompt_ver) AS mv
                       FROM passage_ai
                       WHERE kind='interpret' AND lang='zh-HK'
                         AND citations_ok=1 AND retired=0 AND prompt_ver >= %s
                       GROUP BY passage_id
                   ) latest ON pa.passage_id=latest.passage_id AND pa.prompt_ver=latest.mv
                   WHERE pa.kind='interpret' AND pa.lang='zh-HK' AND pa.citations_ok=1 AND pa.retired=0
                     AND pa.prompt_ver >= %s""",
                (min_ver, min_ver),
            )
            rows = [r for r in raw_rows if int(r[0]) in pid_set]
        for pid, model, ver, cat, title, prin in rows:
            db_map[int(pid)] = {
                "model": model, "prompt_ver": int(ver),
                "created_at": str(cat)[:19], "title": title, "principle": prin,
            }

    out_items = []
    by_genre = {}
    cnt = {"done": 0, "running": 0, "failed": 0, "pending": 0}
    for it in items:
        pid = int(it["passage_id"])
        srec = st_items.get(str(pid)) or {}
        drec = db_map.get(pid)
        raw_st = srec.get("status")
        ver_ok = bool(drec) and int(drec.get("prompt_ver") or 0) >= int(cfg.get("min_ver") or 0)
        # State wins. A leftover v8/v9 row must not mark a v10 failure as done.
        if raw_st in ("imported", "skipped_already_imported"):
            bucket = "done"
        elif raw_st and "fail" in str(raw_st).lower():
            bucket = "failed"
        elif watcher_alive and running_pid == pid:
            bucket = "running"
        elif ver_ok and not raw_st:
            bucket = "done"
        elif ver_ok and batch != "v10":
            bucket = "done"
        else:
            bucket = "pending"
        cnt[bucket] += 1

        g = it["genre"]
        gs = by_genre.setdefault(g, {"total": 0, "done": 0})
        gs["total"] += 1
        if bucket == "done":
            gs["done"] += 1

        err_msg = srec.get("error") or (json.dumps(srec.get("response"), ensure_ascii=False)[:180] if srec.get("response") else "")
        out_items.append({
            **it,
            "zh_url": f"https://zh.bibleome.com/#/study/{it['book_no']}/{it['chapter']}?v={it['v_start']}",
            "status_bucket": bucket,
            "state_status": raw_st or ("imported" if drec else "pending"),
            "elapsed_s": srec.get("elapsed_s"),
            "error": err_msg,
            "has_oia": bool(drec),
            "db": drec,
        })

    if watcher_alive:
        if running_pid:
            status_text = "正在執行 " + (running_label or f"pid={running_pid}")
        elif any("Waiting for example.com/benchmark" in ln for ln in log_tail):
            status_text = "等候 benchmark 考卷完成中"
        else:
            status_text = "運行中"
    elif cnt["done"] == len(out_items) and out_items:
        status_text = "全部完成"
    else:
        status_text = "未啟動"

    def _video_batch_progress():
        """Live progress for the 0-GPU balanced ZH (edge-tts) + EN (GCP) OIA video batch."""
        st_path = "./geminigram/video_batch_state.json"
        log_path = "./geminigram/video_batch.log"
        st = {}
        if os.path.isfile(st_path):
            try:
                with open(st_path, encoding="utf-8") as f:
                    st = json.load(f)
            except Exception:
                st = {}
        pid = st.get("pid")
        alive = False
        if pid:
            try:
                os.kill(int(pid), 0)
                with open(f"/proc/{int(pid)}/cmdline", "rb") as f:
                    alive = b"run_batch_oia_videos.py" in f.read()
            except Exception:
                alive = False
        zh_total = int((q("SELECT COUNT(DISTINCT passage_id) FROM passage_ai WHERE kind='interpret' AND retired=0 AND lang='zh-HK'", (), True) or [0])[0] or 0)
        en_total = int((q("SELECT COUNT(DISTINCT passage_id) FROM passage_ai WHERE kind='interpret' AND retired=0 AND lang='en'", (), True) or [0])[0] or 0)
        vrow = q(
            "SELECT "
            "SUM(CASE WHEN status='published' AND mp4_url IS NOT NULL AND voice='zh-HK-WanLungNeural' THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN status='published' AND en_mp4_url IS NOT NULL THEN 1 ELSE 0 END) "
            "FROM passage_video",
            (), True,
        ) or (0, 0)
        zh_done = int(vrow[0] or 0)
        en_done = int(vrow[1] or 0)
        free_gb = None
        try:
            st_vfs = os.statvfs("/var/www/bibleome.com/videos")
            free_gb = round((st_vfs.f_bavail * st_vfs.f_frsize) / (1024 ** 3), 1)
        except Exception:
            free_gb = st.get("free_gb")
        v_log_tail = []
        if os.path.isfile(log_path):
            try:
                with open(log_path, encoding="utf-8", errors="replace") as f:
                    v_log_tail = [ln.rstrip("\n") for ln in f.readlines()[-18:]]
            except Exception:
                pass
        if alive:
            v_status_text = "平衡批跑中（1 中 + 1 英）"
        elif zh_done >= zh_total and en_done >= en_total and (zh_total or en_total):
            v_status_text = "全部完成"
        elif st.get("status") == "paused_low_disk":
            v_status_text = "空間不足已暫停"
        else:
            v_status_text = "未運行"
        return {
            "alive": alive,
            "pid": pid if alive else None,
            "status_text": v_status_text,
            "zh_done": zh_done,
            "zh_total": zh_total,
            "zh_voice": "edge-tts (WanLungNeural)",
            "en_done": en_done,
            "en_total": en_total,
            "en_voice": "GCP (en-US Alnilam)",
            "last_zh": st.get("last_zh") or "",
            "last_en": st.get("last_en") or "",
            "en_gcp_chars_session": int(st.get("en_gcp_chars_session") or 0),
            "errors_count": len(st.get("errors") or []),
            "free_gb": free_gb,
            "updated_at": st.get("updated_at") or "",
            "log_tail": v_log_tail,
        }



    def _movie_script_progress():
        oia_tot = int((q(
            "SELECT COUNT(DISTINCT a.passage_id) FROM passage_ai a "
            "JOIN passages p ON p.passage_id=a.passage_id "
            "WHERE p.method='algo3' AND a.lang='zh-HK' AND a.prompt_ver >= 10", (), True
        ) or [0])[0] or 0)
        st_rows = q("SELECT status, route_tier, COUNT(*) FROM passage_story_scripts GROUP BY status, route_tier")
        script_done = 0
        rendered_done = 0
        skipped = 0
        failed = 0
        queued = 0
        by_route = {"story": 0, "vision": 0, "poetic_visual": 0, "skip_non_narrative": 0}
        for st, rt, cnt in st_rows:
            cnt = int(cnt or 0)
            if rt in by_route:
                by_route[rt] += cnt
            if st == "rendered":
                rendered_done += cnt
                script_done += cnt
            elif st in ("pending_render", "images_ready"):
                script_done += cnt
            elif st == "skipped":
                skipped += cnt
            elif st == "failed":
                failed += cnt
            elif st == "queued":
                queued += cnt
        locked_refs = int((q("SELECT COUNT(*) FROM movie_char_refs WHERE qc_status='locked'", (), True) or [0])[0] or 0)
        latest_rows = q(
            "SELECT s.passage_id, b.name_zh, p.book_no, p.chapter, p.v_start, p.v_end, "
            "s.status, s.route_tier, "
            "JSON_UNQUOTE(JSON_EXTRACT(s.script_zh_hk_json, '$.title_zh_hk')), "
            "JSON_LENGTH(s.script_en_json, '$.shots'), "
            "s.updated_at, "
            "TIMESTAMPDIFF(MINUTE, s.updated_at, NOW()) "
            "FROM passage_story_scripts s "
            "JOIN passages p ON p.passage_id=s.passage_id "
            "JOIN books b ON b.book_no=p.book_no "
            "WHERE s.status IN ('pending_render','images_ready','rendered','skipped') "
            "ORDER BY s.updated_at DESC LIMIT 10"
        )
        latest = []
        active_recent = False
        last_updated = ""
        for r in latest_rows:
            if not last_updated and r[10]:
                last_updated = str(r[10])
                active_recent = (r[11] is not None and int(r[11]) <= 25)
            latest.append({
                "passage_id": int(r[0]),
                "ref_zh": f"{r[1]} {r[3]}:{r[4]}-{r[5]}",
                "zh_url": f"https://zh.bibleome.com/#/read/{r[2]}/{r[3]}",
                "status": r[6],
                "route_tier": r[7],
                "title_zh_hk": r[8] or ("（名單跳過）" if r[6] == "skipped" else ""),
                "shots": int(r[9] or 0),
                "updated_at": str(r[10] or ""),
            })
        return {
            "oia_v10_total": oia_tot,
            "script_done": script_done,
            "rendered_done": rendered_done,
            "skipped": skipped,
            "failed": failed,
            "queued": queued,
            "processed_total": script_done + skipped,
            "by_route": by_route,
            "locked_refs": locked_refs,
            "active_recent": active_recent,
            "last_updated_at": last_updated,
            "model": "qwen4-35b-a3b (EN -> 廣東話口語 · 純讀白)",
            "latest": latest,
        }

    return {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "watcher": {
            "pid": watcher_pid,
            "alive": watcher_alive,
            "status_text": status_text,
            "running_pid": running_pid,
            "log_tail": log_tail,
        },
        "video_progress": _video_batch_progress(),
        "movie_script_progress": _movie_script_progress(),
        "batch": batch,
        "kal_active_count": _kal_active_count(cfg.get("kal_db") or ""),
        "kal_note": cfg.get("kal_note") or "",
        "log_name": os.path.basename(log_path) if os.path.isfile(log_path) else (cfg.get("log") or ""),
        "summary": {"total": len(out_items), **cnt, "by_genre": by_genre},
        "items": out_items,
    }


@app.get("/batch50/oia/{pid}", include_in_schema=False)
def batch50_oia(pid: int):
    tok = _LANG_CTX.set("zh-HK")
    try:
        d = ai_cached(pid, "zh-HK")
        if not d:
            raise HTTPException(404, "呢段尚未有繁體中文 OIA 結果")
        p = q("SELECT book_no, chapter, v_start, v_end FROM passages WHERE passage_id=%s", (pid,), True)
        b, ch, v0, v1 = p if p else (45, 8, 1, 1)
        return {
            **d,
            "passage_id": pid,
            "ref": f"{book_name(b, 'zh-HK')} {ch}:{v0}-{v1}",
            "zh_url": f"https://zh.bibleome.com/#/study/{b}/{ch}?v={v0}",
        }
    finally:
        _LANG_CTX.reset(tok)

# Project 150 (BST2/BST3/BST4): Level 2 BT & Level 3 ST read-only APIs
from theology_routes import router as _theology_router
app.include_router(_theology_router)

# Project 154 (BKG4): Factual Biblical Entity Knowledge Graph read-only APIs (CC BY 4.0)
from kg_routes import router as _kg_router
app.include_router(_kg_router)

from timeline_routes import router as _timeline_router
app.include_router(_timeline_router)

# Project 158 (BM3): 4-Way Knowledge Mesh read-only APIs
from mesh_routes import router as _mesh_router
app.include_router(_mesh_router)

# Project 159 (BH3): Native N-Language OIA Situation Hashtags & Hybrid RRF Search APIs
from hashtag_routes import router as _hashtag_router
app.include_router(_hashtag_router)

# Project 160 (GO4.1): Native N-Language Cross-Passage Group OIA APIs (0 GPU)
from group_oia_routes import router as _group_oia_router
app.include_router(_group_oia_router)

# Project 162 (BAPP1): Guest-First App Auth & Cross-Device Sync APIs (include_in_schema=False)
from auth_routes import router as _auth_router
from user_sync_routes import router as _user_sync_router
app.include_router(_auth_router)
app.include_router(_user_sync_router)

# Project 163 (DEV2/3/4): Isolated Pastoral Discovery APIs (include_in_schema=False, TSK zero-pollution)
from pastoral_routes import router as _pastoral_router
app.include_router(_pastoral_router)

# Project 164 (UX2/UX7): AI Intent Dynamic Canvas & Passage Context APIs (0% GPU, include_in_schema=False)
from canvas_routes import router as _canvas_router
app.include_router(_canvas_router)

# ── Study Architecture Extensions (Items 2, 3a, 3b, 3c — 0% GPU) ──
from study_arch_routes import (
    classify_study_track as _classify_study_track,
    build_mechanical_layout as _build_mechanical_layout,
    sort_and_tag_anchors as _sort_and_tag_anchors,
    create_study_arch_router as _create_study_arch_router,
)
app.include_router(_create_study_arch_router(q, cur_lang, book_name, zh_of_strong, en_of_strong))
from modern_routes import router as _modern_router
app.include_router(_modern_router)
from motif_routes import router as _motif_router
app.include_router(_motif_router)
from answer_routes import router as _answer_router
app.include_router(_answer_router)
from movie_routes import router as _movie_router
app.include_router(_movie_router)
