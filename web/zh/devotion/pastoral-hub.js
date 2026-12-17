/* Bibleome Pastoral Discovery Hub (Project 163)
 * Live-wired to:
 *   - GET /api/pastoral-plan365
 *   - GET /api/pastoral-struggles
 *   - GET /api/pastoral-links
 *   - GET /api/books
 */
(function(){
  "use strict";

  var EMO_LABELS = {
    all: "全部處境",
    anxious: "焦慮憂慮",
    weary: "疲憊無力",
    seeking: "迷惘尋求",
    grieving: "哀傷低谷",
    conflicted: "衝突復和",
    waiting: "等候交託",
    hopeful: "盼望回轉",
    grateful: "感恩知足",
    peaceful: "安靜平安",
    courageous: "勇敢站穩",
    angry: "憤怒委屈",
    guilty: "內疚自責",
    lonely: "孤單寂寞"
  };

  var HOT_CHAPTERS = [
    {b:45, c:8,  label:"羅馬書 8"},
    {b:51, c:3,  label:"歌羅西書 3"},
    {b:43, c:14, label:"約翰福音 14"},
    {b:19, c:23, label:"詩篇 23"},
    {b:50, c:3,  label:"腓立比書 3"},
    {b:49, c:2,  label:"以弗所書 2"},
    {b:58, c:12, label:"希伯來書 12"},
    {b:46, c:2,  label:"哥林多前書 2"}
  ];

  var state = {
    books: [],
    booksByZh: {},
    booksByNo: {},
    categories: [],
    catBySlug: {},
    curEmotion: "all",
    curSlug: null,
    curMmDd: null,
    monthOpen: false,
    curMonth: new Date().getMonth() + 1,
    curLinkBook: 45,
    curLinkCh: 8
  };

  function esc(s){
    return String(s == null ? "" : s)
      .replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")
      .replace(/"/g,"&quot;").replace(/'/g,"&#39;");
  }

  function safeVideoUrl(u){
    if (!u || typeof u !== "string") return "";
    return /^\/videos\/[a-zA-Z0-9_.\-\/]+\.mp4$/.test(u) ? u : "";
  }

  function readUrl(bookNo, ch, v){
    var b = parseInt(bookNo, 10) || 1;
    var c = parseInt(ch, 10) || 1;
    var vv = parseInt(v, 10) || 0;
    return "/#/read/" + b + "/" + c + (vv > 0 ? ("?v=" + vv) : "");
  }

  function parseRefZh(refZh){
    if (!refZh) return null;
    var m = String(refZh).trim().match(/^([^\s\d]+)\s+(\d+)(?::(\d+))?/);
    if (!m) return null;
    var b = state.booksByZh[m[1]];
    if (!b) return null;
    return { book_no: b.no, chapter: parseInt(m[2], 10), verse: m[3] ? parseInt(m[3], 10) : 0 };
  }

  function shiftMmDd(mmDd, delta){
    var parts = String(mmDd || "").split("-");
    var mo = parseInt(parts[0], 10) || (new Date().getMonth() + 1);
    var dy = parseInt(parts[1], 10) || new Date().getDate();
    // Use non-leap year 2025 so 365 days cycle cleanly
    var dt = new Date(Date.UTC(2025, mo - 1, dy));
    dt.setUTCDate(dt.getUTCDate() + delta);
    var m2 = String(dt.getUTCMonth() + 1).padStart(2, "0");
    var d2 = String(dt.getUTCDate()).padStart(2, "0");
    return m2 + "-" + d2;
  }

  function fetchJSON(url){
    return fetch(url, { headers: { "Accept": "application/json" } }).then(function(r){
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  /* ── Video Modal ─────────────────────────────────────────── */
  function ensureModal(){
    if (document.getElementById("pVideoModal")) return;
    var div = document.createElement("div");
    div.id = "pVideoModal";
    div.className = "pmodal";
    div.innerHTML =
      '<div class="pmodal-box" role="dialog" aria-modal="true">' +
        '<div class="pmodal-hd"><b id="pVidTitle">4 分鐘查經片</b><button type="button" class="pmodal-x" id="pVidClose" aria-label="關閉">✕</button></div>' +
        '<div class="pmodal-bd"><video id="pVidEl" controls playsinline preload="metadata"></video></div>' +
        '<div class="pmodal-ft"><span id="pVidSub" style="color:var(--mut)"></span><div style="display:flex;gap:8px;flex-wrap:wrap"><a id="pVidOia" class="pbtn sm pri" href="/">前往 OIA 釋經 →</a><a id="pVidRaw" class="pbtn sm" href="#" target="_blank" rel="noopener">新視窗開啟 MP4</a></div></div>' +
      '</div>';
    document.body.appendChild(div);
    function close(){
      var el = document.getElementById("pVidEl");
      if (el){ el.pause(); el.removeAttribute("src"); el.load(); }
      div.classList.remove("open");
    }
    document.getElementById("pVidClose").addEventListener("click", close);
    div.addEventListener("click", function(e){ if (e.target === div) close(); });
    document.addEventListener("keydown", function(e){ if (e.key === "Escape" && div.classList.contains("open")) close(); });
  }

  function openVideo(url, title, oiaHref, langNote){
    var safe = safeVideoUrl(url);
    if (!safe) return;
    ensureModal();
    var modal = document.getElementById("pVideoModal");
    var el = document.getElementById("pVidEl");
    document.getElementById("pVidTitle").textContent = "🎬 " + (title || "4 分鐘查經片");
    document.getElementById("pVidSub").textContent = langNote || "Bibleome 4 分鐘 OIA 查經精華";
    document.getElementById("pVidOia").href = oiaHref || "/";
    document.getElementById("pVidRaw").href = safe;
    el.src = safe;
    modal.classList.add("open");
    el.play().catch(function(){});
  }

  /* ── Card 1: 今日 365 日節期靈修 ─────────────────────────── */
  function loadPlan365(mmDd){
    var box = document.getElementById("planBody");
    if (!box) return;
    box.innerHTML = '<div class="pstate">載入 365 日節期靈修中…</div>';
    var url = "/api/pastoral-plan365" + (mmDd ? ("?mm_dd=" + encodeURIComponent(mmDd)) : "");
    return fetchJSON(url).then(function(data){
      var t = data && data.today;
      if (!t){
        box.innerHTML = '<div class="pstate">暫未找到當日節期靈修資料。</div>';
        return null;
      }
      state.curMmDd = t.mm_dd;
      var parsed = parseRefZh(t.ref_zh);
      var oiaHref = parsed ? readUrl(parsed.book_no, parsed.chapter, parsed.verse) : "/";
      var cat = state.catBySlug[t.theme_slug];
      var themeLabel = cat ? cat.label_zh : (t.theme_slug || "");
      var mmParts = String(t.mm_dd).split("-");
      var dateZh = parseInt(mmParts[0], 10) + " 月 " + parseInt(mmParts[1], 10) + " 日";
      var zhVid = t.has_zh_video ? ("/videos/p" + t.passage_id + ".mp4") : "";
      var enVid = t.has_en_video ? ("/videos/en_p" + t.passage_id + ".mp4") : "";

      var actHtml = '<a class="pbtn pri" href="' + esc(oiaHref) + '">📖 前往 OIA 釋經 →</a>';
      if (zhVid){
        actHtml += '<button type="button" class="pbtn ok" data-play="' + esc(zhVid) + '" data-title="' + esc(t.ref_zh) + '（中文 4 分鐘查經片）" data-oia="' + esc(oiaHref) + '">▶ 4 分鐘中文查經片</button>';
      } else if (enVid){
        actHtml += '<button type="button" class="pbtn" data-play="' + esc(enVid) + '" data-title="' + esc(t.ref_zh) + '（EN 4-min Study Video）" data-oia="' + esc(oiaHref) + '">▶ 4 分鐘英文查經片</button>';
      }
      if (parsed){
        actHtml += '<button type="button" class="pbtn pro" data-jump-links="' + parsed.book_no + ':' + parsed.chapter + '">🕊️ 睇此章共鳴經文</button>';
      }

      box.innerHTML =
        '<div class="plan-box">' +
          '<div class="plan-main">' +
            '<div class="plan-meta">' +
              '<span class="pbadge gold">📅 ' + esc(dateZh) + ' · 第 ' + esc(t.day_of_year) + ' / ' + esc(data.total_days || 365) + ' 日</span>' +
              '<span class="pbadge">' + esc(t.season_zh) + '</span>' +
              (themeLabel ? '<button type="button" class="pbadge pri" style="cursor:pointer" data-jump-slug="' + esc(t.theme_slug) + '">處境：' + esc(themeLabel) + '</button>' : '') +
            '</div>' +
            '<a class="plan-ref" href="' + esc(oiaHref) + '">' + esc(t.ref_zh) + '</a>' +
            '<div class="plan-en">' + esc(t.ref_en) + ' · ' + esc(t.season_en) + '</div>' +
          '</div>' +
          '<div class="plan-actions">' + actHtml + '</div>' +
        '</div>';

      // Bind inline buttons
      box.querySelectorAll("[data-play]").forEach(function(btn){
        btn.addEventListener("click", function(){
          openVideo(btn.dataset.play, btn.dataset.title, btn.dataset.oia);
        });
      });
      box.querySelectorAll("[data-jump-links]").forEach(function(btn){
        btn.addEventListener("click", function(){
          var p = btn.dataset.jumpLinks.split(":");
          jumpToPastoralLinks(parseInt(p[0], 10), parseInt(p[1], 10), true);
        });
      });
      box.querySelectorAll("[data-jump-slug]").forEach(function(btn){
        btn.addEventListener("click", function(){
          selectStruggleSlug(btn.dataset.jumpSlug, true);
        });
      });
      return t;
    }).catch(function(err){
      box.innerHTML = '<div class="pstate">載入今日節期靈修失敗（' + esc(err.message) + '）</div>';
      return null;
    });
  }

  function loadPlanMonth(month){
    state.curMonth = month;
    var wrap = document.getElementById("planMonthGrid");
    if (!wrap) return;
    document.querySelectorAll("#planMonths .pmonth-btn").forEach(function(b){
      b.classList.toggle("on", parseInt(b.dataset.m, 10) === month);
    });
    wrap.innerHTML = '<div class="pstate" style="grid-column:1/-1">載入 ' + month + ' 月計畫中…</div>';
    fetchJSON("/api/pastoral-plan365?month=" + month).then(function(data){
      var days = (data && data.days) || [];
      if (!days.length){
        wrap.innerHTML = '<div class="pstate" style="grid-column:1/-1">此月份暫無資料。</div>';
        return;
      }
      wrap.innerHTML = days.map(function(d){
        var on = d.mm_dd === state.curMmDd ? " on" : "";
        var vidTag = d.has_zh_video ? "🎬中" : (d.has_en_video ? "🎬EN" : "");
        return '<button type="button" class="pmday' + on + '" data-mmdd="' + esc(d.mm_dd) + '">' +
          '<span class="pmday-top"><span>' + esc(d.mm_dd) + '</span><span>' + vidTag + '</span></span>' +
          '<span class="pmday-ref">' + esc(d.ref_zh) + '</span>' +
        '</button>';
      }).join("");
      wrap.querySelectorAll(".pmday").forEach(function(btn){
        btn.addEventListener("click", function(){
          loadPlan365(btn.dataset.mmdd);
          wrap.querySelectorAll(".pmday").forEach(function(x){ x.classList.toggle("on", x === btn); });
        });
      });
    }).catch(function(){
      wrap.innerHTML = '<div class="pstate" style="grid-column:1/-1">未能載入月份計畫。</div>';
    });
  }

  /* ── Card 2: 🕊️ 按心情／處境搵經文 ────────────────────────── */
  function renderEmotionBar(){
    var bar = document.getElementById("emoBar");
    if (!bar) return;
    var seen = {};
    var order = ["all","anxious","weary","seeking","grieving","conflicted","waiting","hopeful","grateful","peaceful","courageous","angry","guilty","lonely"];
    state.categories.forEach(function(c){ seen[c.emotion] = (seen[c.emotion] || 0) + 1; });
    var html = order.filter(function(e){ return e === "all" || seen[e]; }).map(function(e){
      var cnt = e === "all" ? state.categories.length : seen[e];
      var cls = e === state.curEmotion ? "emo-btn on" : "emo-btn";
      return '<button type="button" class="' + cls + '" data-emo="' + esc(e) + '">' + esc(EMO_LABELS[e] || e) + ' (' + cnt + ')</button>';
    }).join("");
    bar.innerHTML = html;
    bar.querySelectorAll(".emo-btn").forEach(function(btn){
      btn.addEventListener("click", function(){
        state.curEmotion = btn.dataset.emo;
        bar.querySelectorAll(".emo-btn").forEach(function(b){ b.classList.toggle("on", b === btn); });
        renderSlugPills();
        // Auto-select first visible slug in this emotion
        var first = filteredCategories()[0];
        if (first) selectStruggleSlug(first.slug, false);
      });
    });
  }

  function filteredCategories(){
    if (state.curEmotion === "all") return state.categories;
    return state.categories.filter(function(c){ return c.emotion === state.curEmotion; });
  }

  function renderSlugPills(){
    var bar = document.getElementById("slugBar");
    if (!bar) return;
    var list = filteredCategories();
    bar.innerHTML = list.map(function(c){
      var cls = c.slug === state.curSlug ? "slug-pill on" : "slug-pill";
      return '<button type="button" class="' + cls + '" data-slug="' + esc(c.slug) + '">' +
        '<span>' + esc(c.label_zh) + '</span>' +
        '<span class="scnt">' + esc(c.total_weight) + '</span>' +
      '</button>';
    }).join("");
    bar.querySelectorAll(".slug-pill").forEach(function(btn){
      btn.addEventListener("click", function(){
        selectStruggleSlug(btn.dataset.slug, false);
      });
    });
  }

  function selectStruggleSlug(slug, scrollToCard){
    if (!slug) return;
    var cat = state.catBySlug[slug];
    if (cat && state.curEmotion !== "all" && cat.emotion !== state.curEmotion){
      state.curEmotion = "all";
      renderEmotionBar();
    }
    state.curSlug = slug;
    renderSlugPills();
    if (scrollToCard){
      var card = document.getElementById("cardStruggles");
      if (card) card.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    var out = document.getElementById("struggleResults");
    var cap = document.getElementById("struggleCaption");
    if (cap && cat){
      cap.textContent = "「" + cat.label_zh + "」— 實證最常被香港牧者引用嘅聖經章節";
    }
    out.innerHTML = '<div class="pstate">載入對應經文中…</div>';
    fetchJSON("/api/pastoral-struggles?slug=" + encodeURIComponent(slug) + "&limit=12").then(function(data){
      var items = (data && data.items) || [];
      if (!items.length){
        out.innerHTML = '<div class="pstate">此處境暫無對應章節。</div>';
        return;
      }
      out.innerHTML = '<div class="pgrid">' + items.map(function(it){
        var oia = readUrl(it.book_no, it.chapter, 0);
        var zhVid = safeVideoUrl(it.zh_video_url);
        var enVid = safeVideoUrl(it.en_video_url);
        var vidBtn = "";
        if (zhVid){
          vidBtn = '<button type="button" class="pbtn sm ok" data-play="' + esc(zhVid) + '" data-title="' + esc(it.ref_zh) + ' · ' + esc(it.label_zh) + '" data-oia="' + esc(oia) + '">▶ 中文片</button>';
        } else if (enVid){
          vidBtn = '<button type="button" class="pbtn sm" data-play="' + esc(enVid) + '" data-title="' + esc(it.ref_zh) + ' (EN Video)" data-oia="' + esc(oia) + '">▶ EN片</button>';
        }
        return '<div class="pitem">' +
          '<div class="pitem-top">' +
            '<div>' +
              '<a class="pitem-ref" href="' + esc(oia) + '">' + esc(it.ref_zh) + '</a>' +
              '<div class="pitem-sub">' + esc(it.ref_en) + '</div>' +
            '</div>' +
            '<span class="pbadge pri">引用 ' + esc(it.weight) + ' 篇</span>' +
          '</div>' +
          '<div class="pitem-acts">' +
            '<a class="pbtn sm pri" href="' + esc(oia) + '">OIA 釋經 →</a>' +
            vidBtn +
            '<button type="button" class="pbtn sm pro" data-jump-links="' + it.book_no + ':' + it.chapter + '">🕊️ 共鳴</button>' +
          '</div>' +
        '</div>';
      }).join("") + '</div>';

      out.querySelectorAll("[data-play]").forEach(function(btn){
        btn.addEventListener("click", function(){
          openVideo(btn.dataset.play, btn.dataset.title, btn.dataset.oia);
        });
      });
      out.querySelectorAll("[data-jump-links]").forEach(function(btn){
        btn.addEventListener("click", function(){
          var p = btn.dataset.jumpLinks.split(":");
          jumpToPastoralLinks(parseInt(p[0], 10), parseInt(p[1], 10), true);
        });
      });
    }).catch(function(err){
      out.innerHTML = '<div class="pstate">載入處境經文失敗（' + esc(err.message) + '）</div>';
    });
  }

  /* ── Card 3: 🕊️ 牧養共鳴經文（活人版 TSK） ────────────────── */
  function populateBookSelects(){
    var bSel = document.getElementById("pBookSel");
    var cSel = document.getElementById("pChSel");
    if (!bSel || !cSel) return;
    bSel.innerHTML = state.books.map(function(b){
      return '<option value="' + b.no + '">' + esc(b.zh) + ' (' + esc(b.en) + ')</option>';
    }).join("");

    function fillChapters(bookNo, targetCh){
      var bk = state.booksByNo[bookNo] || state.books[0];
      var maxC = bk ? bk.chapters : 1;
      var opts = [];
      for (var i = 1; i <= maxC; i++){
        opts.push('<option value="' + i + '">第 ' + i + ' 章</option>');
      }
      cSel.innerHTML = opts.join("");
      cSel.value = String(Math.min(Math.max(1, targetCh || 1), maxC));
    }

    bSel.addEventListener("change", function(){
      var bn = parseInt(bSel.value, 10);
      fillChapters(bn, 1);
      loadPastoralLinks(bn, 1);
    });
    cSel.addEventListener("change", function(){
      loadPastoralLinks(parseInt(bSel.value, 10), parseInt(cSel.value, 10));
    });

    bSel.value = String(state.curLinkBook);
    fillChapters(state.curLinkBook, state.curLinkCh);
    bSel._fillChapters = fillChapters;
  }

  function renderHotChips(){
    var wrap = document.getElementById("hotLinkChips");
    if (!wrap) return;
    wrap.innerHTML = '<span>熱門章節：</span>' + HOT_CHAPTERS.map(function(h){
      var on = (h.b === state.curLinkBook && h.c === state.curLinkCh) ? " on" : "";
      return '<button type="button" class="hot-chip' + on + '" data-b="' + h.b + '" data-c="' + h.c + '">' + esc(h.label) + '</button>';
    }).join("");
    wrap.querySelectorAll(".hot-chip").forEach(function(btn){
      btn.addEventListener("click", function(){
        jumpToPastoralLinks(parseInt(btn.dataset.b, 10), parseInt(btn.dataset.c, 10), false);
      });
    });
  }

  function jumpToPastoralLinks(bookNo, ch, scrollToCard){
    state.curLinkBook = bookNo;
    state.curLinkCh = ch;
    var bSel = document.getElementById("pBookSel");
    if (bSel){
      bSel.value = String(bookNo);
      if (bSel._fillChapters) bSel._fillChapters(bookNo, ch);
    }
    renderHotChips();
    loadPastoralLinks(bookNo, ch);
    if (scrollToCard){
      var card = document.getElementById("cardLinks");
      if (card) card.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function loadPastoralLinks(bookNo, ch){
    state.curLinkBook = bookNo;
    state.curLinkCh = ch;
    renderHotChips();
    var out = document.getElementById("linksResults");
    var bk = state.booksByNo[bookNo];
    var titleRef = (bk ? bk.zh : ("書卷 " + bookNo)) + " " + ch;
    var cap = document.getElementById("linksCaption");
    if (cap) cap.textContent = "正在顯示與「" + titleRef + "」最常被並讀互照嘅牧養共鳴經文";
    out.innerHTML = '<div class="pstate">查詢「' + esc(titleRef) + '」牧養共鳴圖譜中…</div>';

    fetchJSON("/api/pastoral-links?book_no=" + bookNo + "&chapter=" + ch + "&limit=12").then(function(data){
      var links = (data && data.links) || [];
      if (!links.length){
        out.innerHTML =
          '<div class="pstate">「' + esc(titleRef) + '」暫未達到高強度牧養共讀門檻（共讀 ≥3 次且高 PMI）。' +
          '<div style="margin-top:8px"><a class="pbtn sm pri" href="' + esc(readUrl(bookNo, ch, 0)) + '">直接前往 ' + esc(titleRef) + ' OIA 釋經與學術 TSK →</a></div></div>';
        return;
      }
      out.innerHTML = '<div class="pgrid">' + links.map(function(lk){
        var oia = readUrl(lk.book_no, lk.chapter, lk.verse);
        var lvl = lk.level === "verse" ? "節級" : "章級";
        return '<div class="pitem">' +
          '<div class="pitem-top">' +
            '<div>' +
              '<a class="pitem-ref" href="' + esc(oia) + '">' + esc(lk.ref_zh) + '</a>' +
              '<div class="pitem-sub">' + esc(lk.ref_en) + '</div>' +
            '</div>' +
            (lk.cross_testament ? '<span class="pbadge gold">跨舊新約</span>' : '<span class="pbadge">' + lvl + '</span>') +
          '</div>' +
          '<div style="display:flex;flex-wrap:wrap;gap:6px">' +
            '<span class="pbadge pro">共讀 ' + esc(lk.co_count) + ' 次</span>' +
            '<span class="pbadge">PMI ' + esc(lk.pmi_score) + '</span>' +
            (lk.cross_testament ? '<span class="pbadge">' + lvl + '</span>' : '') +
          '</div>' +
          '<div class="pitem-acts">' +
            '<a class="pbtn sm pri" href="' + esc(oia) + '">OIA 釋經 →</a>' +
            '<button type="button" class="pbtn sm pro" data-chain="' + lk.book_no + ':' + lk.chapter + '">🔗 順藤再查</button>' +
          '</div>' +
        '</div>';
      }).join("") + '</div>';

      out.querySelectorAll("[data-chain]").forEach(function(btn){
        btn.addEventListener("click", function(){
          var p = btn.dataset.chain.split(":");
          jumpToPastoralLinks(parseInt(p[0], 10), parseInt(p[1], 10), false);
        });
      });
    }).catch(function(err){
      out.innerHTML = '<div class="pstate">查詢牧養共鳴經文失敗（' + esc(err.message) + '）</div>';
    });
  }

  /* ── Enhance existing 15 .dcard items with quick 共鳴 button ─ */
  function enhanceStaticDevotionCards(){
    document.querySelectorAll(".dcard .dfoot").forEach(function(foot){
      var a = foot.querySelector('a.dlink[href*="/#/read/"]');
      if (!a || foot.querySelector(".dlink-pastoral")) return;
      var m = a.getAttribute("href").match(/#\/read\/(\d+)\/(\d+)/);
      if (!m) return;
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "pbtn sm pro dlink-pastoral";
      btn.textContent = "🕊️ 睇此章共鳴經文";
      btn.addEventListener("click", function(){
        jumpToPastoralLinks(parseInt(m[1], 10), parseInt(m[2], 10), true);
      });
      foot.insertBefore(btn, a);
    });
  }

  /* ── Bootstrap ──────────────────────────────────────────── */
  function init(){
    var mount = document.getElementById("pastoralHub");
    if (!mount) return;

    // Wire Plan 365 nav controls
    var btnPrev = document.getElementById("planPrev");
    var btnToday = document.getElementById("planToday");
    var btnNext = document.getElementById("planNext");
    var btnMonthToggle = document.getElementById("planMonthToggle");
    var monthWrap = document.getElementById("planMonthWrap");

    if (btnPrev) btnPrev.addEventListener("click", function(){ loadPlan365(shiftMmDd(state.curMmDd, -1)); });
    if (btnToday) btnToday.addEventListener("click", function(){ loadPlan365(null); });
    if (btnNext) btnNext.addEventListener("click", function(){ loadPlan365(shiftMmDd(state.curMmDd, 1)); });
    if (btnMonthToggle && monthWrap){
      btnMonthToggle.addEventListener("click", function(){
        state.monthOpen = !state.monthOpen;
        monthWrap.style.display = state.monthOpen ? "" : "none";
        btnMonthToggle.textContent = state.monthOpen ? "收起月份總覽 ▲" : "📆 全年 12 月總覽 ▼";
        if (state.monthOpen) loadPlanMonth(state.curMonth);
      });
    }
    var mBar = document.getElementById("planMonths");
    if (mBar){
      var mHtml = "";
      for (var m = 1; m <= 12; m++){
        mHtml += '<button type="button" class="pmonth-btn' + (m === state.curMonth ? ' on' : '') + '" data-m="' + m + '">' + m + '月</button>';
      }
      mBar.innerHTML = mHtml;
      mBar.querySelectorAll(".pmonth-btn").forEach(function(b){
        b.addEventListener("click", function(){ loadPlanMonth(parseInt(b.dataset.m, 10)); });
      });
    }

    enhanceStaticDevotionCards();

    // Load books + struggle categories in parallel, then hydrate all 3 cards live
    Promise.all([
      fetchJSON("/api/books").catch(function(){ return []; }),
      fetchJSON("/api/pastoral-struggles").catch(function(){ return { categories: [] }; })
    ]).then(function(res){
      state.books = Array.isArray(res[0]) ? res[0] : [];
      state.books.forEach(function(b){
        state.booksByZh[b.zh] = b;
        state.booksByNo[b.no] = b;
      });
      state.categories = (res[1] && res[1].categories) || [];
      state.categories.forEach(function(c){ state.catBySlug[c.slug] = c; });

      populateBookSelects();
      renderHotChips();
      renderEmotionBar();

      // Load Card 1 (Today's 365 Plan), sync Card 2 initial slug to today's theme (fallback: top category)
      loadPlan365(null).then(function(today){
        var initSlug = (today && today.theme_slug && state.catBySlug[today.theme_slug])
          ? today.theme_slug
          : (state.categories[0] ? state.categories[0].slug : "hope-eternity");
        selectStruggleSlug(initSlug, false);
      });

      // Load Card 3 (Romans 8 default — 30 rich pastoral links)
      loadPastoralLinks(state.curLinkBook, state.curLinkCh);
    });
  }

  if (document.readyState === "loading"){
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
