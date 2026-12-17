/* Bibleome Unified Search + Embedded Evidence-First Answer Engine (Plan A)
 * Single entry point across Scripture ref/search, AI Intent Canvas, and Bibleome Answer (/answer/).
 * Bilingual (zh-Hant / en), 0% GPU, cache-first with deterministic Grok cost/speed protection.
 */
(function () {
  if (window.BibleomeUnified) return;

  const isEn = () => (document.documentElement.lang || '').toLowerCase().startsWith('en');
  const langCode = () => (isEn() ? 'en' : 'zh-HK');
  const txt = (zh, en) => (isEn() ? en : zh);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));

  /* ═══ Shared Lightweight Data Caches (Books + Verified Answer Encyclopedia) ═══ */
  let _booksCache = null;
  let _booksPromise = null;
  let _wikiCache = {};
  let _wikiPromise = {};
  const _semCache = new Map();
  const _kgCache = new Map();
  const _oiaCache = new Map();

  async function ensureBooks() {
    if (Array.isArray(window.BKS) && window.BKS.length) return window.BKS;
    if (_booksCache) return _booksCache;
    if (!_booksPromise) {
      _booksPromise = fetch('/api/books')
        .then((r) => (r.ok ? r.json() : []))
        .then((d) => { _booksCache = Array.isArray(d) ? d : (d.books || []); return _booksCache; })
        .catch(() => []);
    }
    return _booksPromise;
  }

  async function ensureWiki(lang) {
    const L = lang || langCode();
    if (_wikiCache[L]) return _wikiCache[L];
    if (!_wikiPromise[L]) {
      _wikiPromise[L] = fetch(`/api/answer/library?lang=${encodeURIComponent(L)}&limit=80`)
        .then((r) => (r.ok ? r.json() : { items: [] }))
        .then(async (d) => {
          let items = d.items || [];
          if (!items.length) {
            const r2 = await fetch('/api/answer/library?limit=80');
            if (r2.ok) items = (await r2.json()).items || [];
          }
          _wikiCache[L] = items;
          return items;
        })
        .catch(() => []);
    }
    return _wikiPromise[L];
  }

  function matchWiki(items, q) {
    const s = (q || '').trim().toLowerCase();
    if (!s || s.length < 2 || !Array.isArray(items)) return [];
    const sClean = s.replace(/[？?！!。，,\s]/g, '');
    const scored = [];
    for (const it of items) {
      const ql = (it.query || '').toLowerCase();
      const qlClean = ql.replace(/[？?！!。，,\s]/g, '');
      let score = 0;
      if (ql === s || (sClean && qlClean === sClean)) score = 100;
      else if (ql.includes(s)) score = 70;
      else if (sClean.length >= 4 && qlClean.length >= 4 && (qlClean.includes(sClean) || sClean.includes(qlClean))) score = 60;
      else {
        const toks = s.split(/[\s，,、？?！!。]+/).filter((t) => t.length >= 2);
        if (toks.length >= 2) {
          let hits = 0;
          for (const t of toks) {
            if (ql.includes(t)) hits += 1;
          }
          if (hits >= 2) score = 20 + hits * 15;
        }
      }
      if (score > 0) scored.push({ it, score });
    }
    scored.sort((a, b) => b.score - a.score);
    return scored.slice(0, 2).map((x) => x.it);
  }

  /* ═══ Built-in Minimal Scripture Reference Parser (works even on sub-pages without common.js) ═══ */
  function parseRefFallback(bks, raw) {
    if (typeof window.parseRefStr === 'function' && Array.isArray(bks) && bks.length) {
      return window.parseRefStr(bks, raw);
    }
    const s = (raw || '').trim().replace(/[：︰．.]/g, ':');
    const m = s.match(/^([1-3]?\s*[A-Za-z\u4e00-\u9fff]+)\s*(\d{1,3})(?::(\d{1,3}))?$/);
    if (!m || !Array.isArray(bks) || !bks.length) return null;
    const head = m[1].replace(/\s+/g, '').toLowerCase();
    const ch = parseInt(m[2], 10);
    const vs = m[3] ? parseInt(m[3], 10) : null;
    const bk = bks.find((b) => {
      const cand = [b.zh, b.en, b.abbr, b.short, b.zh_short, b.en_short]
        .filter(Boolean)
        .map((x) => String(x).replace(/\s+/g, '').toLowerCase());
      return cand.some((c) => c === head || (head.length >= 2 && c.startsWith(head)));
    });
    if (!bk || ch < 1 || (bk.chapters && ch > bk.chapters)) return null;
    return { b: bk.no, c: ch, v: vs, bk };
  }

  /* ═══ 0ms Deterministic Intent Classifier ═══ */
  const ZH_Q_RE = /(?:[？?]|什麼|甚麼|點解|為什麼|為何|可以.{0,10}嗎|可不可以|能不能|應不應該|應該|是否|如何|怎樣|怎麼|點睇|點算|怎麼辦|矛盾|區別|分別|有沒有|有冇|邊個|哪個|誰是|意味著|代表什麼|怎看|怎麼看|算不算|是不是)/;
  const EN_Q_RE = /^(?:who|what|why|how|when|where|can|should|could|would|is|are|does|do|did|will)\b|[?]$|\b(?:meaning of|biblical view|contradict|sin to|allowed to)\b/i;
  const CANVAS_RE = /(?:^#|小組備課|備課|45\s*分|45m|small\s*group|prep\b|路線|地圖|家譜|處境|職場|委屈|欺壓|焦慮|失眠|遲婚|父母|背叛|betrayal|burnout|anxiety)/i;

  function classifyIntent(raw, bks) {
    const q = (raw || '').trim();
    if (!q) return { kind: 'empty', tab: 'search', autoAsk: false };

    // 1. Strong's number (e.g. H2617, G4202)
    if (/^[HG]\d{1,4}$/i.test(q)) {
      return { kind: 'strong', strong: q.toUpperCase(), tab: 'search', autoAsk: false };
    }

    // 2. Pure Scripture reference (e.g. 羅8:1, Rom 8:1, 創1)
    if (!/[？?]/.test(q) && q.length <= 22) {
      const ref = parseRefFallback(bks || window.BKS || _booksCache || [], q);
      if (ref && !CANVAS_RE.test(q)) {
        return { kind: 'ref', ref, tab: 'study', autoAsk: false };
      }
    }

    // 3. Explicit question / ethical / theological inquiry -> Answer tab (autoAsk: true)
    const isZhQ = ZH_Q_RE.test(q);
    const isEnQ = EN_Q_RE.test(q);
    const cjkLen = (q.match(/[\u4e00-\u9fff]/g) || []).length;
    const wordCount = q.split(/\s+/).filter(Boolean).length;
    if (isZhQ || isEnQ) {
      return { kind: 'answer', tab: 'answer', autoAsk: true };
    }

    // 4. Hashtag / situational / study prep -> Canvas tab
    if (CANVAS_RE.test(q)) {
      return { kind: 'canvas', tab: 'canvas', autoAsk: false };
    }

    // 5. Long natural-language sentence (>= 10 CJK chars or >= 6 English words) -> Answer tab
    if (cjkLen >= 10 || wordCount >= 6) {
      return { kind: 'answer', tab: 'answer', autoAsk: true };
    }

    // 6. Short keyword / entity / term -> Search tab (with 1-click upgrade to Answer)
    return { kind: 'search', tab: 'search', autoAsk: false };
  }

  /* ═══ Unified Navigation ═══ */
  function navigate(raw, opts) {
    const o = opts || {};
    const q = (raw || '').trim();
    if (!q) return;

    const bks = o.bks || window.BKS || _booksCache || [];
    if (!o.forceTab && !o.slug) {
      const cls = classifyIntent(q, bks);
      if (cls.kind === 'ref' && cls.ref) {
        const hash = `#/study/${cls.ref.b}/${cls.ref.c}` + (cls.ref.v ? `?v=${cls.ref.v}` : '');
        return goHash(hash);
      }
      if (cls.kind === 'strong') {
        return goHash(`#/orig?strong=${encodeURIComponent(cls.strong)}`);
      }
      const askFlag = cls.autoAsk ? '&ask=1' : '';
      return goHash(`#/q?q=${encodeURIComponent(q)}&tab=${cls.tab}${askFlag}`);
    }

    const tab = o.forceTab || 'answer';
    const params = new URLSearchParams();
    params.set('q', q);
    params.set('tab', tab);
    if (o.slug) params.set('slug', o.slug);
    if (o.autoAsk) params.set('ask', '1');
    return goHash(`#/q?${params.toString()}`);
  }

  function goHash(hash) {
    const isHomePage = (location.pathname === '/' || location.pathname === '/index.html');
    if (isHomePage) {
      if (typeof window.go === 'function') window.go(hash);
      else location.hash = hash;
    } else {
      location.href = '/' + hash;
    }
  }

  function snipText(plain, kw) {
    const s = String(plain || '');
    if (!kw) return s.slice(0, 34);
    const i = s.toLowerCase().indexOf(kw.toLowerCase());
    if (i < 0) return s.slice(0, 34);
    const a = Math.max(0, i - 6);
    const b = Math.min(s.length, i + kw.length + 14);
    return (a > 0 ? '…' : '') + s.slice(a, b) + (b < s.length ? '…' : '');
  }

  function hlSnippet(text, terms) {
    let out = esc(text || '');
    (terms || []).filter(Boolean).slice(0, 3).forEach((t) => {
      const safe = esc(t).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      if (safe) out = out.replace(new RegExp(safe, 'gi'), '<mark>$&</mark>');
    });
    return out;
  }

  /* ═══ Unified Live Suggest Engine (attaches to Hero, Omni, or ⌘K Modal) ═══ */
  function attachLiveSuggest(inputEl, boxEl, opts) {
    if (!inputEl || !boxEl || inputEl.dataset.uniBound === '1') return;
    inputEl.dataset.uniBound = '1';
    const cfg = opts || {};

    let tok = 0;
    let tKg = null, tOia = null, tLit = null, tSem = null, tOri = null;
    let kgData = null, oiaData = null, litData = null, semData = null, oriData = null;
    let activeIdx = -1;
    let currentRows = [];

    // Prewarm books & wiki cache silently on first focus
    inputEl.addEventListener('focus', () => {
      ensureBooks();
      ensureWiki(langCode());
      if (inputEl.value.trim()) onInput();
    });

    function hide() {
      boxEl.style.display = 'none';
      activeIdx = -1;
    }

    function pickRow(row) {
      if (!row) return;
      hide();
      inputEl.blur();
      if (typeof cfg.onPick === 'function') cfg.onPick(row);
      if (row.action === 'hash' && row.href) return goHash(row.href);
      if (row.action === 'url' && row.href) { location.href = row.href; return; }
      if (row.action === 'nav') {
        return navigate(row.q, { forceTab: row.tab, slug: row.slug, autoAsk: row.autoAsk });
      }
    }

    function render(q, bks, wikiItems) {
      const s = (q || '').trim();
      if (!s) { hide(); return; }

      const cls = classifyIntent(s, bks);
      const rows = [];
      const seen = new Set();

      // 1. Direct jump for Scripture reference or Strong's code
      if (cls.kind === 'ref' && cls.ref) {
        const bk = cls.ref.bk || (bks || []).find((x) => x.no === cls.ref.b);
        const bkName = bk ? (isEn() ? (bk.en || bk.zh) : (bk.zh || bk.en)) : `#${cls.ref.b}`;
        const label = `${bkName} ${cls.ref.c}${cls.ref.v ? ':' + cls.ref.v : ''}`;
        rows.push({
          k: txt('直跳', 'Jump'),
          kcls: 'k-ref',
          title: `📖 ${txt('打開查經工作台', 'Open Study Workspace')}：${label}`,
          action: 'hash',
          href: `#/study/${cls.ref.b}/${cls.ref.c}` + (cls.ref.v ? `?v=${cls.ref.v}` : '')
        });
      } else if (cls.kind === 'strong') {
        rows.push({
          k: txt('原文', 'Orig'),
          kcls: 'k-ori',
          title: `📜 ${txt('查考原文詞根與全經分佈', 'Inspect Original Word & Verses')}：${cls.strong}`,
          action: 'hash',
          href: `#/orig?strong=${encodeURIComponent(cls.strong)}`
        });
      }

      // 2. Book prefix match for short non-ref text (e.g. "羅馬", "Rom")
      if (cls.kind !== 'ref' && s.length >= 1 && s.length <= 10 && Array.isArray(bks)) {
        const sl = s.toLowerCase();
        const bkHits = bks.filter((b) => {
          const names = [b.zh, b.en, b.abbr, b.short].filter(Boolean).map((x) => String(x).toLowerCase());
          return names.some((n) => n.startsWith(sl));
        }).slice(0, 2);
        bkHits.forEach((b) => {
          const nm = isEn() ? (b.en || b.zh) : (b.zh || b.en);
          rows.push({
            k: txt('書卷', 'Book'),
            kcls: 'k-ref',
            title: `📖 ${nm}${txt('（含 OIA 查經）', ' (with OIA Study)')}`,
            action: 'hash',
            href: `#/study/${b.no}/1`
          });
        });
      }

      // 3. Cached Verified Answer Encyclopedia matches (0ms!)
      const wikiHits = matchWiki(wikiItems, s);
      wikiHits.forEach((w) => {
        rows.push({
          k: txt('百科秒開', 'Verified'),
          kcls: 'k-ans',
          title: `🧠 ${w.query}`,
          sub: (w.thesis_summary || '').slice(0, 62) + ((w.thesis_summary || '').length > 62 ? '…' : ''),
          action: 'nav',
          q: w.query,
          tab: 'answer',
          slug: w.slug,
          autoAsk: false
        });
      });

      // 3b. Biblical Places & People (Knowledge Graph: 1,148 places + 2,094 figures)
      // Smart homonym & low-frequency noise filter: when an exact high-frequency primary
      // figure/place exists (e.g. Jesus 1160v, Jerusalem 888v), suppress tiny 1-4v homonym noise.
      if (kgData && Array.isArray(kgData.items)) {
        const kgRaw = kgData.items.filter((it) => it.kind === 'place' || it.kind === 'person');
        const topPrimary = kgRaw.find((it) => {
          const nm = (isEn() ? (it.name_en || it.name || '') : (it.name_zh || it.name || '')).toLowerCase();
          return nm === s.toLowerCase() && (it.mention_count || 0) >= 30;
        });
        const filteredKg = kgRaw.filter((it) => {
          if (!topPrimary || it.node_id === topPrimary.node_id) return true;
          const cnt = it.mention_count || 0;
          const nm = (isEn() ? (it.name_en || it.name || '') : (it.name_zh || it.name || '')).toLowerCase();
          const sl = s.toLowerCase();
          // When a major exact entity matches (e.g. Jesus 1160v, David 964v, Jerusalem 888v),
          // only keep other entities whose own display name includes the query (e.g. City of David)
          // and have meaningful mention count (suppressing 1-5v homonyms & alias-only noise like Barabbas).
          if (!nm.includes(sl)) return false;
          if (nm === sl && cnt < Math.max(10, topPrimary.mention_count * 0.05)) return false;
          if (cnt <= 5 && topPrimary.mention_count >= 50) return false;
          return true;
        });
        filteredKg.slice(0, 3).forEach((it) => {
          const isPlace = it.kind === 'place';
          const mainName = isEn() ? (it.name_en || it.name || '') : (it.name_zh || it.name || '');
          const altName = isEn() ? (it.name_zh && it.name_zh !== mainName ? ` (${it.name_zh})` : '') : (it.name_en && it.name_en !== mainName ? ` (${it.name_en})` : '');
          const href = isPlace
            ? `/map/?place=${encodeURIComponent(it.node_id)}&q=${encodeURIComponent(mainName)}`
            : `/character/?id=${encodeURIComponent(it.node_id)}`;
          rows.push({
            k: isPlace ? txt('地名', 'Place') : txt('人物', 'Person'),
            kcls: isPlace ? 'k-place' : 'k-person',
            title: `${isPlace ? '🗺️' : '👤'} ${mainName}${altName}`,
            sub: (it.brief || '').slice(0, 68) + ((it.brief || '').length > 68 ? '…' : ''),
            action: 'url',
            href
          });
        });
      }

      // 4. Primary smart action for questions or canvas intents
      if (cls.kind === 'answer') {
        rows.push({
          k: txt('循證問答', 'Answer'),
          kcls: 'k-ans',
          title: `🧠 ${txt('用循證問答引擎回答', 'Evidence-First Answer')}: 「${s}」`,
          sub: txt('0.5 秒鎖定六層證據卷宗 → Grok 閉卷正面立論（QA_G1–G5）', '0.5s 6-Layer Dossier → Grok Closed-Book Synthesis'),
          action: 'nav',
          q: s,
          tab: 'answer',
          autoAsk: true
        });
      } else if (cls.kind === 'canvas') {
        rows.push({
          k: txt('積木畫布', 'Canvas'),
          kcls: 'k-can',
          title: `🧩 ${txt('拼裝處境與查經積木', 'Build Context Study Canvas')}: 「${s}」`,
          action: 'nav',
          q: s,
          tab: 'canvas',
          autoAsk: false
        });
      }

      // 4b. OIA Insight matches (1,430+ verified bilingual passage insights: keyword + CPU bge-m3)
      if (oiaData && Array.isArray(oiaData.items) && oiaData.items.length) {
        oiaData.items.slice(0, 3).forEach((it) => {
          rows.push({
            k: 'OIA',
            kcls: 'k-oia',
            title: `💡 ${it.insight_headline || it.ref}`,
            sub: `${it.ref}` + (it.insight_body ? ` · ${it.insight_body.slice(0, 52)}${it.insight_body.length > 52 ? '…' : ''}` : ''),
            action: 'hash',
            href: it.study_hash || `#/study/${it.book_no}/${it.chapter}?v=${it.v_start || 1}`
          });
        });
      }

      // 5. Async Scripture hits: Literal -> Semantic -> Original
      const pickVerseText = (it) => {
        const t = it.text || '';
        // Only strip word-segmentation spaces for CJK translations; preserve real English word spaces!
        return (t && !/[\u4e00-\u9fff]/.test(t)) ? t : (it.plain || t);
      };
      if (litData && Array.isArray(litData.items)) {
        litData.items.slice(0, 4).forEach((it) => {
          const key = `${it.b}-${it.c}-${it.v}`;
          if (seen.has(key)) return;
          seen.add(key);
          const vtxt = pickVerseText(it);
          rows.push({
            k: txt('字面', 'Lit'),
            kcls: 'k-lit',
            ref: it.ref,
            snipHtml: hlSnippet(snipText(vtxt, litData.kw || s), [litData.kw || s]),
            action: 'hash',
            href: `#/study/${it.b}/${it.c}?v=${it.v}`
          });
        });
      }
      if (semData && Array.isArray(semData.items)) {
        semData.items.slice(0, 3).forEach((it) => {
          const key = `${it.b}-${it.c}-${it.v}`;
          if (seen.has(key)) return;
          seen.add(key);
          rows.push({
            k: txt('語義', 'Sem'),
            kcls: 'k-sem',
            ref: it.ref,
            snipHtml: esc(snipText(it.text || '', '')),
            action: 'hash',
            href: `#/study/${it.b}/${it.c}?v=${it.v}`
          });
        });
      }
      if (oriData && Array.isArray(oriData.items)) {
        oriData.items.slice(0, 3).forEach((it) => {
          const key = `${it.b}-${it.c}-${it.v}`;
          if (seen.has(key)) return;
          seen.add(key);
          rows.push({
            k: txt('原文', 'Orig'),
            kcls: 'k-ori',
            ref: it.ref,
            snipHtml: hlSnippet(snipText(it.text || '', (it.hl || [])[0] || ''), it.hl || []) + (it.orig ? ` <span class="uni-gk">【${esc(it.orig)}】</span>` : ''),
            action: 'hash',
            href: `#/study/${it.b}/${it.c}?v=${it.v}`
          });
        });
      }

      // 6. Always-available bottom action rows (zero dead ends!)
      if (s.length >= 2 && cls.kind !== 'ref' && cls.kind !== 'strong') {
        if (cls.kind !== 'answer') {
          rows.push({
            k: txt('循證問答', 'Answer'),
            kcls: 'k-ans',
            title: `🧠 ${txt('用循證問答深入拆解', 'Ask Evidence-First Answer')}: 「${s}」`,
            action: 'nav',
            q: s,
            tab: 'answer',
            autoAsk: true
          });
        }
        rows.push({
          k: 'OIA',
          kcls: 'k-oia',
          title: `💡 ${txt('按 OIA 洞見搜尋相關經段', 'Search by OIA Insights')}：「${s}」`,
          action: 'nav',
          q: s,
          tab: 'oia',
          autoAsk: false
        });
        rows.push({
          k: txt('全經搜尋', 'Verses'),
          kcls: 'k-all',
          title: `🔎 ${txt('查看全經經文與原文', 'View All Verses & Original Words')}：「${s}」（${txt('字面 · 語義 · 原文', 'Literal · Semantic · Orig')}）`,
          action: 'nav',
          q: s,
          tab: 'search',
          autoAsk: false
        });
      }

      currentRows = rows.slice(0, 16);
      if (!currentRows.length) { hide(); return; }
      activeIdx = -1;

      boxEl.innerHTML = currentRows.map((r, idx) => {
        const body = r.snipHtml != null
          ? `<div class="uni-row-main"><span class="uni-ref">${esc(r.ref)}</span><span class="uni-snip">${r.snipHtml}</span></div>`
          : `<div class="uni-row-main"><div class="uni-title">${esc(r.title)}</div>${r.sub ? `<div class="uni-sub">${esc(r.sub)}</div>` : ''}</div>`;
        return `<div class="uni-sug" data-idx="${idx}"><span class="uni-k ${r.kcls || ''}">${esc(r.k)}</span>${body}</div>`;
      }).join('');
      boxEl.style.display = 'block';
    }

    async function onInput() {
      const s = (inputEl.value || '').trim();
      const myTok = ++tok;
      clearTimeout(tKg); clearTimeout(tOia); clearTimeout(tLit); clearTimeout(tSem); clearTimeout(tOri);
      kgData = oiaData = litData = semData = oriData = null;
      if (!s) { hide(); return; }

      const L = langCode();
      const bks = (Array.isArray(window.BKS) && window.BKS.length) ? window.BKS : (_booksCache || []);
      let wikiItems = _wikiCache[L] || [];
      if (!bks.length) ensureBooks().then((b) => { if (myTok === tok && b.length) render(s, b, _wikiCache[L] || []); });
      if (!_wikiCache[L]) ensureWiki(L).then((w) => { if (myTok === tok && w.length) render(s, (window.BKS || _booksCache || []), w); });

      render(s, bks, wikiItems);

      const cls = classifyIntent(s, bks);
      if (s.length < 2 || cls.kind === 'ref' || cls.kind === 'strong') return;

      // Fast Knowledge Graph lookup for biblical places (1,148) & people (2,094)
      if (s.length <= 24 && !/[？?]/.test(s)) {
        tKg = setTimeout(async () => {
          try {
            const kKey = L + ':' + s;
            let d = _kgCache.get(kKey);
            if (!d) {
              const r = await fetch(`/api/kg/search?q=${encodeURIComponent(s)}&limit=4&lang=${encodeURIComponent(L)}`);
              if (!r.ok) return;
              d = await r.json();
              _kgCache.set(kKey, d);
              if (_kgCache.size > 80) _kgCache.delete(_kgCache.keys().next().value);
            }
            if (myTok !== tok) return;
            kgData = d;
            render(s, window.BKS || _booksCache || bks, _wikiCache[L] || wikiItems);
          } catch (_) {}
        }, 120);
      }

      // OIA Insight hybrid search (keyword + CPU bge-m3 semantic)
      tOia = setTimeout(async () => {
        try {
          const oKey = L + ':' + s;
          let d = _oiaCache.get(oKey);
          if (!d) {
            const r = await fetch(`/api/search/oia-insights?q=${encodeURIComponent(s)}&lang=${encodeURIComponent(L)}&limit=3`);
            if (!r.ok) return;
            d = await r.json();
            _oiaCache.set(oKey, d);
            if (_oiaCache.size > 60) _oiaCache.delete(_oiaCache.keys().next().value);
          }
          if (myTok !== tok) return;
          oiaData = d;
          render(s, window.BKS || _booksCache || bks, _wikiCache[L] || wikiItems);
        } catch (_) {}
      }, 360);

      tLit = setTimeout(async () => {
        try {
          const r = await fetch('/api/search?q=' + encodeURIComponent(s) + '&limit=5');
          if (!r.ok || myTok !== tok) return;
          litData = await r.json();
          render(s, bks, wikiItems);
        } catch (_) {}
      }, 210);

      tSem = setTimeout(async () => {
        try {
          let d = _semCache.get(s);
          if (!d) {
            const r = await fetch('/api/search/semantic?q=' + encodeURIComponent(s) + '&limit=4&nolit=1');
            if (!r.ok) return;
            d = await r.json();
            _semCache.set(s, d);
            if (_semCache.size > 50) _semCache.delete(_semCache.keys().next().value);
          }
          if (myTok !== tok) return;
          semData = d;
          render(s, bks, wikiItems);
        } catch (_) {}
      }, 620);

      if (/^[\u4e00-\u9fff]{1,6}$/.test(s)) {
        tOri = setTimeout(async () => {
          try {
            const r = await fetch('/api/original/quick?q=' + encodeURIComponent(s) + '&limit=3');
            if (!r.ok || myTok !== tok) return;
            oriData = await r.json();
            render(s, bks, wikiItems);
          } catch (_) {}
        }, 860);
      }
    }

    inputEl.addEventListener('input', onInput);

    // Global capture-phase ghost-click shield (prevents mobile touch taps on a dropdown
    // from falling through onto book buttons / resume cards underneath after the dropdown hides)
    if (!window.__uniGhostShieldBound) {
      window.__uniGhostShieldBound = true;
      document.addEventListener('click', (ev) => {
        if (Date.now() < (window.__uniGhostBlockUntil || 0)) {
          ev.preventDefault();
          ev.stopPropagation();
          ev.stopImmediatePropagation();
        }
      }, true);
    }

    const THRESH = 10;
    let lastFire = 0, sx = 0, sy = 0, sItem = null, moved = false;
    function fireItem(item, isTouch) {
      if (!item) return;
      const now = Date.now();
      if (now - lastFire < 350) return;
      lastFire = now;
      if (isTouch) {
        // Block any synthetic click that mobile Chrome/Safari fires 10-300ms after touchend/pointerup
        window.__uniGhostBlockUntil = now + 480;
      }
      const idx = parseInt(item.dataset.idx, 10);
      if (!isNaN(idx) && currentRows[idx]) pickRow(currentRows[idx]);
    }
    boxEl.addEventListener('pointerdown', (e) => {
      sItem = e.target.closest('.uni-sug');
      sx = e.clientX; sy = e.clientY; moved = false;
      if (e.pointerType === 'mouse' && sItem) e.preventDefault();
    });
    boxEl.addEventListener('pointermove', (e) => {
      if (sItem && (Math.abs(e.clientX - sx) > THRESH || Math.abs(e.clientY - sy) > THRESH)) moved = true;
    });
    boxEl.addEventListener('pointercancel', () => { sItem = null; moved = false; });
    boxEl.addEventListener('pointerup', (e) => {
      const item = sItem; sItem = null;
      if (!item || moved) return;
      e.preventDefault(); e.stopPropagation();
      fireItem(item, e.pointerType !== 'mouse');
    });
    boxEl.addEventListener('touchend', (e) => {
      // W3C spec: calling preventDefault() on non-scrolled touchend suppresses synthetic click
      const item = e.target.closest('.uni-sug');
      if (item && !moved) e.preventDefault();
    }, { passive: false });
    boxEl.addEventListener('click', (e) => {
      const item = e.target.closest('.uni-sug');
      if (!item) return;
      e.preventDefault(); e.stopPropagation();
      fireItem(item, false);
    });

    inputEl.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { hide(); return; }
      if (boxEl.style.display !== 'block' || !currentRows.length) return;
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        activeIdx = (activeIdx + 1) % currentRows.length;
        updateHighlight();
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        activeIdx = (activeIdx - 1 + currentRows.length) % currentRows.length;
        updateHighlight();
      } else if (e.key === 'Enter' && activeIdx >= 0 && currentRows[activeIdx]) {
        e.preventDefault();
        e.stopPropagation();
        pickRow(currentRows[activeIdx]);
      }
    });

    function updateHighlight() {
      boxEl.querySelectorAll('.uni-sug').forEach((el, i) => {
        el.classList.toggle('on', i === activeIdx);
        if (i === activeIdx) el.scrollIntoView({ block: 'nearest' });
      });
    }

    document.addEventListener('click', (e) => {
      if (e.target !== inputEl && !boxEl.contains(e.target)) hide();
    });
  }

  /* ═══ Embedded Evidence-First Answer Renderer (for #/q tab=answer) ═══ */
  let _activePoll = null;
  function stopAnswerPoll() {
    if (_activePoll) { clearInterval(_activePoll); _activePoll = null; }
  }

  function linkifyCodes(text, prefix) {
    const safe = esc(text || '');
    return safe.replace(/\[([PLCVMOTXRD]\d{1,2}(?:\s*[,，、/]\s*[PLCVMOTXRD]\d{1,2})*)\]/g, (_, inner) => {
      const codes = inner.match(/[PLCVMOTXRD]\d{1,2}/g) || [];
      return codes.map((c) => `<button type="button" class="ua-code-pill" data-jump="${esc(prefix + c)}">[${c}]</button>`).join('');
    });
  }

  function buildAnswerCardHTML(res, dossier, slug, cacheHit, prefix) {
    const ans = res.answer || {};
    const gr = res.guard_report || {};
    const cov = (dossier && dossier.coverage_disclosure) || ans.coverage_disclosure || {};
    const bindPct = gr.binding_rate != null ? Math.round(gr.binding_rate * 100) + '%' : '100%';
    const shareUrl = slug ? `${location.origin}/answer/?slug=${encodeURIComponent(slug)}` : '';

    let html = `<div class="ua-thesis">
      <div class="ua-badges">
        <span class="ua-b b-green">✓ QA_G1–G5 ${gr.passed === false ? 'Warn' : 'Verified'}</span>
        <span class="ua-b b-pri">Bind ${bindPct}</span>
        ${cacheHit ? `<span class="ua-b b-teal">⚡ ${txt('已驗證百科秒開（0 LLM）', 'Verified Cache (0 LLM)')}</span>` : ''}
        ${res.critic_score ? `<span class="ua-b b-amber">★ Critic ${res.critic_score}/5</span>` : ''}
        <span class="ua-b b-violet">${esc(res.model_used || 'grok-4.7-build-fast')}</span>
        ${shareUrl ? `<a class="ua-code-pill" style="margin-left:auto;text-decoration:none" href="/answer/?slug=${encodeURIComponent(slug)}">🔗 ${txt('獨立百科頁', 'Permalink')}</a>` : ''}
      </div>
      <div class="ua-sec-k">${txt('正面核心立論（直面問題）', 'Direct Thesis (Evidence-First)')}</div>
      <p class="ua-thesis-txt">${linkifyCodes(ans.thesis || res.thesis_summary || '', prefix)}</p>
    </div>`;

    const dims = ans.dimensions || [];
    if (dims.length) {
      html += `<div class="ua-sec-h">🧩 ${txt('由下而上浮現維度', 'Bottom-Up Emerging Dimensions')}</div><div class="ua-grid">`;
      dims.forEach((d, idx) => {
        const extra = (d.codes || []).map((c) => `<button type="button" class="ua-code-pill" data-jump="${esc(prefix + c)}">[${esc(c)}]</button>`).join('');
        html += `<div class="ua-card">
          <h4>${idx + 1}. ${esc(d.heading || '')}</h4>
          <p>${linkifyCodes(d.summary || '', prefix)}</p>
          ${extra ? `<div style="margin-top:7px">${extra}</div>` : ''}
        </div>`;
      });
      html += `</div>`;
    }

    const ts = ans.tensions_and_spectrum || {};
    const hm = ans.historical_and_modern_dialogue || {};
    if (ts.summary || hm.summary) {
      html += `<div class="ua-two">`;
      if (ts.summary) {
        html += `<div class="ua-card ua-tension">
          <h4>⚖️ ${txt('反面張力與四傳統光譜', 'Counter-Tensions & Four-Tradition Spectrum')}</h4>
          <p>${linkifyCodes(ts.summary, prefix)}</p>
          ${ts.traditions_note ? `<div class="ua-trad">${linkifyCodes(ts.traditions_note, prefix)}</div>` : ''}
        </div>`;
      }
      if (hm.summary) {
        html += `<div class="ua-card ua-mod">
          <h4>🏺🧪 ${txt('歷史實境與現代跨學科對話', 'Historical Realia & Modern DOI Dialogue')}</h4>
          <p>${linkifyCodes(hm.summary, prefix)}</p>
        </div>`;
      }
      html += `</div>`;
    }

    const oq = ans.open_questions || [];
    if (oq.length) {
      html += `<div class="ua-card" style="margin-top:12px">
        <h4>💭 ${txt('延伸探索問題', 'Further Questions')}</h4>
        <div class="ua-oq-list">${oq.map((q) => `<button type="button" class="ua-oq-btn" data-ask="${esc(q)}">${esc(q)}</button>`).join('')}</div>
      </div>`;
    }

    const covText = isEn() ? (cov.summary_en || cov.summary) : (cov.summary_zh || cov.summary);
    if (covText) {
      html += `<div class="ua-cov"><strong>📊 ${txt('數據覆蓋與樣本偏差聲明', 'Coverage & Bias Disclosure')}：</strong>${esc(covText)}</div>`;
    }
    return html;
  }

  function buildDossierHTML(dossier, prefix) {
    if (!dossier || !dossier.corpus_overview) return '';
    const co = dossier.corpus_overview;
    const cl = dossier.clustering || {};
    const wl = dossier.whitelist || {};
    const typeMap = isEn()
      ? { concept: 'Concept', tension: 'Tension', situational: 'Situational', passage_history: 'Passage & History' }
      : { concept: '概念定義', tension: '張力矛盾', situational: '處境應用', passage_history: '經文歷史' };

    let html = `<div class="ua-sec-h" style="margin-top:18px">
      <span>🗂️ ${txt('鎖定版六層證據卷宗（點 [短碼] 直跳原證據卡）', 'Locked 6-Layer Evidence Dossier (Click [Code] to Jump)')}</span>
      <span class="ua-b b-pri">SHA ${esc((dossier.dossier_sha256 || '').slice(0, 10))} · ${esc(typeMap[dossier.query_type] || dossier.query_type || '')}</span>
    </div>`;

    html += `<div class="ua-kpis">
      <div class="ua-kpi"><b>${co.total_verses_matched || 0}</b><span>${txt('全經命中節數', 'Matched Verses')} (OT ${co.ot_verses || 0} / NT ${co.nt_verses || 0})</span></div>
      <div class="ua-kpi"><b>${(wl.allowed_codes || []).length}</b><span>${txt('鎖定證據短碼', 'Locked Codes')}</span></div>
      <div class="ua-kpi"><b>${cl.clustering_degraded ? 'Degraded' : ('k=' + (cl.k || 0))}</b><span>${txt('無監督聚類', 'Clusters')} (n=${cl.n_clustered_passages || 0})</span></div>
      <div class="ua-kpi"><b>${(wl.allowed_dois || []).length}</b><span>${txt('已核實現代 DOI', 'Verified DOIs')}</span></div>
    </div>`;

    // Passages [V#]
    if ((dossier.passages || []).length) {
      html += `<div class="ua-card" style="margin-top:10px"><h4>📖 ${txt('核心證據經文段（[V#]）', 'Core Scripture Passages ([V#])')}</h4><div class="ua-ev-grid">`
        + dossier.passages.map((v) => `
          <div class="ua-ev" id="${esc(prefix + v.code)}">
            <div class="ua-ev-h"><span class="ua-ev-c">${esc(v.code)}</span><a class="ua-lnk" href="#/study/${v.book_no}/${v.chapter}?v=${v.v_start || 1}">${esc(v.ref)} →</a></div>
            <div><b>${esc(v.title)}</b></div>
            <div class="ua-mut">${esc(v.principle || v.excerpt || '')}</div>
          </div>`).join('') + `</div></div>`;
    }

    // PMI [P#] & LXX [L#]
    if ((dossier.pmi || []).length || (dossier.lxx_bridges || []).length) {
      html += `<div class="ua-card" style="margin-top:10px"><h4>📈 ${txt('全經無偏 PMI 共現詞（[P#]）與 LXX 詞橋（[L#]）', 'Unbiased PMI Co-Occurrence ([P#]) & LXX Bridges ([L#])')}</h4><div class="ua-ev-grid">`;
      (dossier.pmi || []).forEach((p) => {
        html += `<div class="ua-ev" id="${esc(prefix + p.code)}">
          <div class="ua-ev-h"><span class="ua-ev-c">${esc(p.code)}</span><span class="ua-b b-violet">${esc(p.testament)} · PMI ${p.pmi}</span></div>
          <div><b>${esc(p.strong_no)} ${esc(p.lemma)}</b> — ${esc(isEn() ? p.gloss_en : (p.gloss_zh || p.gloss_en))}</div>
          <div class="ua-mut">co-occurrence: ${p.co_verses} · df=${p.df}</div>
        </div>`;
      });
      (dossier.lxx_bridges || []).forEach((l) => {
        html += `<div class="ua-ev" id="${esc(prefix + l.code)}">
          <div class="ua-ev-h"><span class="ua-ev-c">${esc(l.code)}</span><span class="ua-b b-teal">LXX · ${l.score}</span></div>
          <div><b>${esc(l.ot_strong)}</b> (${esc(l.ot_lemma)}) ↔ <b>${esc(l.nt_strong)}</b> (${esc(l.nt_lemma)})</div>
        </div>`;
      });
      html += `</div></div>`;
    }

    // Clusters [C#]
    if ((cl.clusters || []).length) {
      html += `<div class="ua-card" style="margin-top:10px"><h4>🔬 ${txt('無監督 OIA 語意聚類（[C#]）', 'Unsupervised OIA Clusters ([C#])')}</h4><div class="ua-ev-grid">`
        + cl.clusters.map((c) => `
          <div class="ua-ev" id="${esc(prefix + c.code)}">
            <div class="ua-ev-h"><span class="ua-ev-c">${esc(c.code)}</span><span class="ua-b b-pri">${c.size} (${c.pct}%)</span></div>
            <div><b>${esc(c.medoid.ref)} — ${esc(c.medoid.title)}</b></div>
            <div class="ua-mut">${esc(c.medoid.principle || c.medoid.insight || '')}</div>
            <a class="ua-lnk" href="#/study/${c.medoid.book_no}/${c.medoid.chapter}?v=${c.medoid.v_start || 1}">${txt('打開查經頁 →', 'Open Study →')}</a>
          </div>`).join('') + `</div></div>`;
    }

    // Network: Motifs [M#], Opposites [O#], Tensions [T#], Cross-Lexical [X#]
    const hasNet = (dossier.motifs || []).length || (dossier.opposites || []).length || (dossier.tensions || []).length || (dossier.cross_lexical || []).length;
    if (hasNet) {
      html += `<div class="ua-card" style="margin-top:10px"><h4>🧵⚖️ ${txt('正典母題（[M#]）・相反張力（[O#]）・傳統光譜（[T#]）・跨詞暗線（[X#]）', 'Motifs ([M#]) · Opposites ([O#]) · Tensions ([T#]) · Cross-Lexical ([X#])')}</h4><div class="ua-ev-grid">`;
      (dossier.motifs || []).forEach((m) => {
        html += `<div class="ua-ev" id="${esc(prefix + m.code)}"><div class="ua-ev-h"><span class="ua-ev-c">${esc(m.code)}</span><span class="ua-b b-violet">Motif</span></div><b>${esc(m.title)}</b><div class="ua-mut">${esc(m.arc_summary)}</div></div>`;
      });
      (dossier.opposites || []).forEach((o) => {
        html += `<div class="ua-ev" id="${esc(prefix + o.code)}" style="border-left:3px solid #c0392b"><div class="ua-ev-h"><span class="ua-ev-c">${esc(o.code)}</span><span class="ua-b b-amber">${esc(o.tension_type)}</span></div><b>${esc(o.ref_a)} ↔ ${esc(o.ref_b)}</b><div class="ua-mut">${esc(o.clash)}</div></div>`;
      });
      (dossier.tensions || []).forEach((t) => {
        html += `<div class="ua-ev" id="${esc(prefix + t.code)}"><div class="ua-ev-h"><span class="ua-ev-c">${esc(t.code)}</span><a class="ua-lnk" href="#/study/${t.book_no}/${t.chapter}?v=${t.v_start || 1}">${esc(t.ref)} →</a></div><b>${esc(t.issue)}</b><div class="ua-mut">${(t.traditions || []).map((x) => `<div><b>${esc(x.tradition)}:</b> ${esc(x.reading)}</div>`).join('')}</div></div>`;
      });
      (dossier.cross_lexical || []).forEach((x) => {
        html += `<div class="ua-ev" id="${esc(prefix + x.code)}"><div class="ua-ev-h"><span class="ua-ev-c">${esc(x.code)}</span><span class="ua-b b-amber">cos ${x.cosine}</span></div><b>${esc(x.ref_a)} ↔ ${esc(x.ref_b)}</b><div class="ua-mut">${esc(x.reason)}</div></div>`;
      });
      html += `</div></div>`;
    }

    // Realia [R#] & Verified Modern DOIs [D#]
    if ((dossier.realia || []).length || (dossier.modern_dois || []).length) {
      html += `<div class="ua-card" style="margin-top:10px"><h4>🏺🧪 ${txt('第一世紀考古實物（[R#]）× 現代七科真實 DOI（[D#]）', 'Historical Realia ([R#]) × Verified Modern DOIs ([D#])')}</h4><div class="ua-ev-grid">`;
      (dossier.realia || []).forEach((r) => {
        html += `<div class="ua-ev" id="${esc(prefix + r.code)}"><div class="ua-ev-h"><span class="ua-ev-c">${esc(r.code)}</span><span class="ua-b b-amber">${esc(r.culture_sphere)}</span></div><b>${esc(r.title)}</b><div class="ua-mut">${esc(r.material_fact)}</div></div>`;
      });
      (dossier.modern_dois || []).forEach((d) => {
        const links = (d.verified_dois || []).map((vr) => `<div><a class="ua-lnk" href="${esc(vr.url)}" target="_blank" rel="noopener">DOI: ${esc(vr.doi)}</a> (${esc(vr.year || 'n.d.')})</div>`).join('');
        html += `<div class="ua-ev" id="${esc(prefix + d.code)}" style="border-left:3px solid #0d7a8a"><div class="ua-ev-h"><span class="ua-ev-c">${esc(d.code)}</span><span class="ua-b b-teal">${esc(d.discipline)}</span></div><b>${esc(d.title)}</b><div class="ua-mut">${esc(d.core_finding)}</div><div style="margin-top:4px;font-size:12px">${links}</div></div>`;
      });
      html += `</div></div>`;
    }
    return html;
  }

  async function renderAnswerEmbed(container, query, opts) {
    stopAnswerPoll();
    const o = opts || {};
    const q = (query || '').trim();
    const L = langCode();
    const prefix = 'ua-ev-';
    let alive = true;
    const isAlive = () => alive && document.body.contains(container);

    container.innerHTML = `
      <div class="ua-wrap">
        <div id="uaStatus" class="ua-status loading"><span class="ua-spin"></span><span>${txt('正在純程式計算全經 31,102 節統計與六層證據卷宗（0.5 秒・0% GPU）…', 'Computing 31,102-verse unbiased stats & 6-layer dossier (0.5s · 0% GPU)…')}</span></div>
        <div id="uaCta"></div>
        <div id="uaAns"></div>
        <div id="uaDossier"></div>
        <div class="ua-foot-links">
          <a href="/answer/" class="ux-chip">📚 ${txt('瀏覽全部已驗證循證問答百科庫 →', 'Browse Verified Q&A Encyclopedia →')}</a>
        </div>
      </div>`;

    container.addEventListener('click', (e) => {
      const jp = e.target.closest('[data-jump]');
      if (jp) {
        const target = document.getElementById(jp.dataset.jump);
        if (target) {
          target.scrollIntoView({ behavior: 'smooth', block: 'center' });
          target.classList.remove('ua-flash');
          void target.offsetWidth;
          target.classList.add('ua-flash');
          setTimeout(() => target.classList.remove('ua-flash'), 2000);
        }
        return;
      }
      const askBtn = e.target.closest('[data-ask]');
      if (askBtn) {
        navigate(askBtn.dataset.ask, { forceTab: 'answer', autoAsk: true });
      }
    });

    const stEl = container.querySelector('#uaStatus');
    const ctaEl = container.querySelector('#uaCta');
    const ansEl = container.querySelector('#uaAns');
    const dosEl = container.querySelector('#uaDossier');

    function setSt(cls, msg) {
      if (!stEl) return;
      stEl.className = 'ua-status ' + cls;
      stEl.innerHTML = (cls === 'loading' ? '<span class="ua-spin"></span>' : '') + `<span>${esc(msg)}</span>`;
    }

    async function launchGrokAsk() {
      if (!isAlive()) return;
      ctaEl.innerHTML = '';
      setSt('loading', txt('已鎖定六層證據卷宗，正以 Grok 進行閉卷正面立論與 QA_G1–G5 零幻覺驗收（約 15–35 秒）…', '6-layer dossier locked. Running Grok closed-book synthesis & QA_G1–G5 guards (~15–35s)…'));
      try {
        const r = await fetch('/api/answer/ask', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ q, lang: L })
        });
        const data = await r.json();
        if (!isAlive()) return;
        if (!r.ok) throw new Error(data.detail || 'Ask failed');
        if (data.dossier) dosEl.innerHTML = buildDossierHTML(data.dossier, prefix);
        if (data.status === 'done' && data.result) {
          ansEl.innerHTML = buildAnswerCardHTML(data.result, data.dossier, data.slug, !!data.cache_hit, prefix);
          setSt('ok', data.cache_hit ? txt('命中已驗證快取百科（0 LLM 秒開）', 'Verified Encyclopedia Cache Hit (0 LLM)') : txt('閉卷正面立論已完成並通過守衛驗收', 'Closed-book synthesis verified'));
          return;
        }
        if (data.job_id) {
          const jid = data.job_id;
          const slug = data.slug;
          const initDossier = data.dossier;
          _activePoll = setInterval(async () => {
            if (!isAlive()) { stopAnswerPoll(); return; }
            try {
              const jr = await fetch(`/api/answer/job/${jid}`);
              const jd = await jr.json();
              if (!isAlive()) { stopAnswerPoll(); return; }
              if (jd.status === 'done' && jd.result) {
                stopAnswerPoll();
                const finalDossier = jd.result.dossier || initDossier;
                if (jd.result.dossier) dosEl.innerHTML = buildDossierHTML(finalDossier, prefix);
                ansEl.innerHTML = buildAnswerCardHTML(jd.result, finalDossier, jd.result.slug || slug, false, prefix);
                setSt('ok', `${txt('閉卷正面立論已完成並通過 QA_G1–G5 驗收', 'Closed-book synthesis verified')} (${Math.round((jd.result.elapsed_ms || 0) / 1000)}s)`);
                delete _wikiCache[L];
              } else if (jd.status === 'error') {
                stopAnswerPoll();
                setSt('err', txt('生成失敗：', 'Synthesis error: ') + (jd.error || 'unknown'));
              }
            } catch (_) {}
          }, 2200);
        }
      } catch (err) {
        if (isAlive()) setSt('err', String(err.message || err));
      }
    }

    try {
      // Case 1: Direct cached encyclopedia slug
      if (o.slug) {
        const r = await fetch(`/api/answer/library/${encodeURIComponent(o.slug)}`);
        const data = await r.json();
        if (!isAlive()) return;
        if (!r.ok) throw new Error(data.detail || 'Not found');
        ansEl.innerHTML = buildAnswerCardHTML(data, data.dossier, data.slug, true, prefix);
        dosEl.innerHTML = buildDossierHTML(data.dossier, prefix);
        setSt('ok', txt('命中已驗證循證百科（0 LLM 秒開）', 'Verified Q&A Encyclopedia (0 LLM)'));
        return;
      }

      // Case 2: Always fetch 0.5s deterministic evidence + cache check FIRST (0 LLM!)
      const r = await fetch(`/api/answer/evidence?q=${encodeURIComponent(q)}&lang=${encodeURIComponent(L)}`);
      const data = await r.json();
      if (!isAlive()) return;
      if (!r.ok) throw new Error(data.detail || 'Evidence request failed');

      dosEl.innerHTML = buildDossierHTML(data.dossier, prefix);

      if (data.cached_answer) {
        ansEl.innerHTML = buildAnswerCardHTML(data.cached_answer, data.dossier, data.slug, true, prefix);
        setSt('ok', txt('命中已驗證快取百科（0 LLM 秒開）', 'Verified Encyclopedia Cache Hit (0 LLM)'));
        return;
      }

      // Not cached yet -> Protect Grok quota for short keyword switches; auto-ask for explicit questions
      if (o.autoAsk) {
        await launchGrokAsk();
      } else {
        setSt('ok', txt(`已即時計算六層證據卷宗（${data.dossier?.elapsed_ms || 0}ms · 0 LLM）`, `6-Layer Evidence Dossier Ready (${data.dossier?.elapsed_ms || 0}ms · 0 LLM)`));
        ctaEl.innerHTML = `
          <div class="ua-cta-box">
            <div>
              <div style="font-weight:850;font-size:15px;margin-bottom:3px">🧠 ${txt(`要為「${q}」啟動 Grok 閉卷正面立論嗎？`, `Run Grok Closed-Book Synthesis for "${q}"?`)}</div>
              <div style="font-size:12.8px;color:var(--ux-muted,var(--muted))">${txt('下方六層證據卷宗已免費算好；點擊按鈕即以閉卷模式整理正面立論與四傳統光譜（約 20 秒，通過 QA_G1–G5 零幻覺守衛）。', 'The 6-layer evidence dossier below is ready (0 LLM). Click to synthesize a closed-book answer (~20s, verified by QA_G1–G5).')}</div>
            </div>
            <button type="button" class="ua-go-btn" id="uaLaunchBtn">⚡ ${txt('啟動閉卷立論', 'Synthesize Answer')}</button>
          </div>`;
        const btn = ctaEl.querySelector('#uaLaunchBtn');
        if (btn) btn.addEventListener('click', launchGrokAsk);
      }
    } catch (err) {
      if (isAlive()) setSt('err', String(err.message || err));
    }

    return () => { alive = false; stopAnswerPoll(); };
  }

  /* ═══ Embedded OIA Insight Search Tab Renderer (for #/q tab=oia) ═══ */
  async function renderOiaInsightsEmbed(container, query) {
    const q = (query || '').trim();
    const L = langCode();
    if (!q) {
      container.innerHTML = `<p class="note">${txt('請輸入關鍵詞或處境，按 OIA 洞見檢索相關經段。', 'Enter a keyword or life theme to search passages by OIA insights.')}</p>`;
      return;
    }
    container.innerHTML = `<div class="ua-status loading"><span class="ua-spin"></span><span>${txt('正在檢索 1,430+ 篇已驗證 OIA 洞見（關鍵詞 ＋ 純 CPU 語義相似度）…', 'Searching 1,430+ verified OIA insights (keyword + CPU semantic)…')}</span></div>`;
    try {
      const r = await fetch(`/api/search/oia-insights?q=${encodeURIComponent(q)}&lang=${encodeURIComponent(L)}&limit=20`);
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || 'OIA insight search failed');
      const items = d.items || [];
      if (!items.length) {
        container.innerHTML = `<div class="ua-card"><h4>💡 ${txt(`暫未在已產出之 ${d.total_indexed || 0} 篇 OIA 洞見中找到「${q}」`, `No OIA insights matched "${q}" yet (${d.total_indexed || 0} indexed)`)}</h4><p class="ua-mut">${txt('建議切換至「📖 經文與原文」搜尋全經 31,102 節，或切至「🧠 循證問答」由全經統計起底。', 'Try switching to "Scripture & Orig" (all 31,102 verses) or "Evidence Q&A".')}</p></div>`;
        return;
      }
      const mLabel = (it) => {
        if (it.match_type === 'both') return txt(`關鍵詞＋語義 ${it.cos || ''}`, `Keyword + Sem ${it.cos || ''}`);
        if (it.match_type === 'keyword') return txt('洞見關鍵詞命中', 'Insight Keyword');
        return txt(`語義相似度 ${it.cos || ''}`, `Semantic ${it.cos || ''}`);
      };
      container.innerHTML = `
        <div class="ua-status ok">💡 ${txt(`在 ${d.total_indexed} 篇已驗證 OIA 洞見中找到 ${items.length} 段相關經文（關鍵詞 ＋ 語義）`, `Found ${items.length} passages across ${d.total_indexed} verified OIA insights`)}</div>
        <div class="oia-ins-list">
          ${items.map((it) => `
            <article class="oia-ins-card">
              <div class="oia-ins-top">
                <a class="oia-ins-ref" href="${esc(it.study_hash)}">📖 ${esc(it.ref)}</a>
                <span class="ua-b ${it.match_type === 'semantic' ? 'b-violet' : 'b-amber'}">${esc(mLabel(it))}</span>
              </div>
              <h3 class="oia-ins-h">💡 ${hlSnippet(it.insight_headline || it.ref, [q])}</h3>
              ${it.insight_body ? `<p class="oia-ins-b">${hlSnippet(it.insight_body, [q])}${it.insight_body.length >= 258 ? '…' : ''}</p>` : ''}
              ${it.principle ? `<div class="oia-ins-pr"><strong>${txt('核心原則：', 'Principle: ')}</strong>${esc(it.principle)}</div>` : ''}
              <div style="margin-top:9px">
                <a class="ua-lnk" href="${esc(it.study_hash)}">${txt('打開本段完整 OIA 查經工作台 →', 'Open Full OIA Study Workspace →')}</a>
              </div>
            </article>
          `).join('')}
        </div>`;
    } catch (err) {
      container.innerHTML = `<div class="ua-status err">${esc(err.message || err)}</div>`;
    }
  }

  window.BibleomeUnified = {
    classifyIntent,
    navigate,
    attachLiveSuggest,
    renderAnswerEmbed,
    renderOiaInsightsEmbed,
    stopAnswerPoll,
    ensureBooks,
    ensureWiki,
    matchWiki
  };
})();
