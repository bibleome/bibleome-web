// Bibleome 前端共用：經文卡（§5）、誠信呈現（§3）、API
const API = '/api';
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// 所有 API 呼叫都帶 lang。伺服器本身識由 Host 判斷（生產環境靠嗰條），
// 但顯式帶住多做兩件事：
//   ① ?lang=en 預覽真係行得通——之前 LANG 只影響前端字串，API 照樣出中文，
//      即係「預覽」預覽唔到一半嘢（e2e 就係咁揪出嚟）
//   ② 前後端語言唔會分家：URL 講咩就係咩，唔使靠兩邊各自估
function withLang(path) {
  if (typeof LANG === 'undefined') return path;
  return path + (path.includes('?') ? '&' : '?') + 'lang=' + encodeURIComponent(LANG);
}

async function api(path, opt) {
  const r = await fetch(API + withLang(path), opt);
  if (!r.ok) {
    const e = await r.json().catch(() => ({ detail: r.statusText }));
    throw new Error(e.detail || ('HTTP ' + r.status));
  }
  return r.json();
}
// 二進制 payload（星圖座標）。刻意唔用 base64 解碼——
// 「base64 解碼 → 逐 byte 砌 Uint8Array → 重解讀做 typed array」係混淆 malware loader 嘅
// 典型簽名，2026-08-10 令個 5 日新域名中咗 Chrome「危險網站」紅屏（伺服器實測乾淨）。
// 直接攞 ArrayBuffer 冇咗個簽名，兼慳返 base64 33% 體積。
async function binFetch(path) {
  const r = await fetch(API + withLang(path));
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.arrayBuffer();
}
async function apiPost(path, body) {
  return api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
}

// 譯本顯示名。API /translations 有就跟語言；唔好喺三個 view 各自寫一份。
const XT_NAME = {
  cut: () => T('和合本（繁）'), cus: () => T('和合本（簡）'),
  chiunl: () => T('文理和合本'),
  kjv: () => 'KJV', web: () => 'WEB', asv: () => 'ASV', ylt: () => 'YLT',
  darby: () => 'Darby', bbe: () => 'BBE', webster: () => 'Webster',
  sblgnt: () => T('希臘原文 SBLGNT'), wlc: () => T('希伯來原文 WLC'), lxx: () => 'LXX',
};
function xtLabel(k) {
  const fn = XT_NAME[k];
  return fn ? fn() : k;
}

// ---------- 損耗溫度計顏色（綠→黃→紅）----------
function lossColor(pct) {
  if (pct == null) return 'transparent';
  const h = (1 - pct / 100) * 130;                 // 130=綠 → 0=紅
  return `hsl(${h},70%,${42 + pct / 100 * 12}%)`;
}

// ---------- 經文卡（所有模式共用）----------
function ensureModal() {
  if ($('#vmask')) return;
  const d = document.createElement('div');
  d.id = 'vmask'; d.className = 'mask';
  d.innerHTML = '<div class="modal" id="vmodal"></div>';
  d.onclick = e => { if (e.target === d) d.classList.remove('on'); };
  document.body.appendChild(d);
}

async function openVerse(b, c, v) {
  ensureModal();
  const mask = $('#vmask'), box = $('#vmodal');
  box.innerHTML = '<div class="loading">載入中…</div>';
  mask.classList.add('on');
  let d;
  try { d = await api(`/verse/${b}/${c}/${v}`); }
  catch (e) { box.innerHTML = `<div class="loading">載入失敗：${esc(e.message)}</div>`; return; }

  // ⚠️ 呢個本來叫 `T`，同 i18n 嘅 T('…') 撞名——喺呢個 function 入面直接遮蔽咗全域嗰個，
  // 令下面每個 T('字串') 變成「攞個 texts 物件嘅屬性」，即刻 TypeError，
  // 成張經文卡開唔到（e2e「撳引用開到經文卡」就係咁揪出嚟）。
  // 呢個係今日第二次撞同一個名（view-group 嗰個教師版 flag 係第一次）。
  const TX = d.texts || {};
  const NAME = { cut: xtLabel('cut'), chiunl: xtLabel('chiunl'), kjv: xtLabel('kjv'),
                 web: xtLabel('web'), asv: xtLabel('asv'), ylt: xtLabel('ylt'),
                 darby: xtLabel('darby'), bbe: xtLabel('bbe'), webster: xtLabel('webster'),
                 sblgnt: xtLabel('sblgnt'), wlc: xtLabel('wlc'), lxx: xtLabel('lxx'),
                 cus: xtLabel('cus') };
  const order = (typeof LANG !== 'undefined' && LANG === 'en')
    ? ['web', 'kjv', 'asv', 'ylt', 'darby', 'bbe', 'webster', 'sblgnt', 'wlc', 'cut', 'chiunl']
    : ['cut', 'chiunl', 'sblgnt', 'wlc', 'kjv', 'web', 'asv', 'ylt', 'darby', 'bbe', 'webster'];
  const hl = d.xt_hl || {};
  const texts = order.filter(k => TX[k]).map(k => {
    const toks = hl[k];
    const body = toks
      ? toks.map(t => t.d ? `<mark class="xthit">${esc(t.w)}</mark>` : esc(t.w)).join(' ')
      : esc(TX[k]);
    return `<div class="xtrow${d.xt_high ? ' xthi' : ''}"><div class="mono">${NAME[k] || k}</div>
     <div class="${(k === 'sblgnt' || k === 'wlc' || k === 'lxx') ? 'gk' : 'vtext'}" style="font-size:15px">${body}</div></div>`;
  }).join('');

  const words = (d.words || []).length ? `<h3>${T('原文逐字（字級分析原子）')}</h3>
    <table><thead><tr><th>${T('原文')}</th><th>${T('音譯')}</th><th>Strong</th><th>${T('詞典義')}</th></tr></thead><tbody>` +
    d.words.slice(0, 24).map(w => `<tr><td class="gk">${esc(w.surface)}</td><td>${esc(w.translit || '')}</td>
      <td class="mono">${esc(w.strong || '')}</td><td>${esc((w.definition || '').slice(0, 70))}</td></tr>`).join('') +
    '</tbody></table>' : '';

  const loss = d.loss_pct != null ? `<h3>${T('翻譯損耗')}</h3>
    <div class="note">${T('同原文語義距離')} <b style="color:${lossColor(d.loss_pct)}">${d.loss}</b>
    ——${T2('全經第 {n} 百分位',{n:d.loss_pct})}${d.loss_pct >= 80 ? `（<b style="color:var(--warn)">${T('值得查原文')}</b>）` : ''}</div>` : '';
  const xtn = d.xt_high ? `<h3>🔀 ${T('譯本分歧')}</h3>
    <div class="note">${T2('跨譯本方差全經第 {n} 百分位。',{n:d.xt_var_pct})}
    ${T('黃色標記＝同一語言譯本之間唔同嘅詞。唔等於譯錯。')}</div>` : '';

  const rel = (d.related || []).map(r =>
    `<div class="item"><span class="ref" onclick="openVerse(${r.b},${r.c},${r.v})">${esc(r.ref)}</span>
     <span class="mono"> cos ${r.cos}</span><div class="vtext">${esc(r.text)}</div></div>`).join('');
  const xr = (d.cross_refs || []).map(r =>
    `<span class="chip ok" onclick="openVerse(${r.b},${r.c},${r.v})">${esc(r.ref)}</span>`).join('');

  // ── I-1 解釋錨點：以經解經嘅算法化（三重錨＝實色、雙重＝空心）──────────
  const LV = { triple: ['三重錨', '#2fd6a6'], double: ['雙重錨', '#8a9bbd'] };
  const anch = (d.anchors || []).map(a => {
    const [nm, col] = LV[a.level] || ['', '#8a9bbd'];
    return `<div class="item"><span class="ref" onclick="openVerse(${a.b},${a.c},${a.v})">${esc(a.ref)}</span>
      <span class="mono" style="color:${col};font-weight:700"> ${nm}</span>
      <span class="mono"> ${esc(a.via)} · cos ${a.cos}</span>
      <div class="vtext">${esc(a.text)}</div></div>`;
  }).join('');

  // ── I-2b 文脈落差（**唔可以**叫引用風險／斷章取義，見 bibleome_i.md I-2 §負面結果）──
  const gap = d.ctx_gap_pct != null ? `<h3>◐ ${T('文脈落差')}</h3>
    <div class="note">${T2('單獨讀呢節，同讀埋成段，語義距離全經第 {n} 百分位。',{n:d.ctx_gap_pct})}
    ${T('建議連埋上下文一齊讀。')}<br><span style="opacity:.7">${T('（呢個量嘅係語義距離，唔係話呢節容易被斷章取義。）')}</span></div>` : '';

  box.innerHTML = `<span class="close" onclick="$('#vmask').classList.remove('on')">✕</span>
    <h2 style="font-size:19px;margin-bottom:4px">${esc(d.ref)}</h2>
    <div class="scripture">${texts}</div>
    ${xtn}${loss}${words}
    ${gap}
    ${anch ? `<h3>${T('解釋錨點')}<span class="chip ok">${T('以經解經')}</span></h3>
      <p class="note">${T('語義最近鄰 ∩ 學者 cross-ref ∩ 同主題。三個都中＝三重錨，最穩。')}</p>${anch}` : ''}
    ${xr ? `<h3>${T('學者 cross-reference（TSK）')}</h3><div>${xr}</div>` : ''}
    ${rel ? `<h3>${T('語義相關經文')}<span class="chip cand">${T('AI 偵測')}</span></h3>${rel}` : ''}
    <div style="margin-top:14px;display:flex;gap:8px">
      <button class="btn" onclick="bookmarkVerse(${d.b},${d.c},${d.v},this)">⭐ ${T('書籤')}</button>
      <button class="btn" onclick="location.href='/#/study/${d.b}/${d.c}?v=${d.v}'">📖 ${T('喺查經模式打開')}</button>
      <button class="btn" onclick="resonateRef(${d.b},${d.c},${d.v})">✨ ${T('喺專題睇分佈')}</button>
      <button class="btn pri" onclick="openSOAP(${d.b},${d.c},${d.v},null)">✍️ ${T('寫 SOAP')}</button>
    </div>`;
}

async function bookmarkVerse(b, c, v, el) {
  try { await apiPost('/bookmark', { b, c, v }); el.textContent = '✅ 已加書籤'; }
  catch (e) { el.textContent = e.message.includes('登入') ? '需要登入' : '失敗'; }
}
function resonateRef(b, c, v) { location.href = `/topic/?b=${b}&c=${c}&v=${v}`; }

// ---------- §3.1 AI 內容 + citation 驗證呈現 ----------
function aiBlock(html, citations) {
  const cit = citations ? renderCitations(citations) : '';
  return `<div class="aigen">${html}${cit}</div>`;
}
function renderCitations(c) {
  if (!c) return '';
  const ok = (c.verified || []).map(r => `<span class="chip ok">${esc(r)}</span>`).join('');
  const bad = (c.violations || []).map(x =>
    `<span class="chip bad" title="${esc(x.reason)}">⚠ ${esc(x.ref)}</span>`).join('');
  if (!ok && !bad) return '';
  return `<div style="margin-top:7px;font-size:12px">
    ${ok ? `<span class="mono">${T('已驗證引用：')}</span>` + ok : ''}
    ${bad ? `<br><span class="mono" style="color:var(--bad)">${T('攔截（未通過驗證）：')}</span>` + bad : ''}</div>`;
}

// ---------- 拒答狀態（§3.3）----------
function refusalHTML(msg) {
  return `<div class="refusal"><b>${T('搵唔到夠貼題嘅經文')}</b><br>
    ${esc(msg || 'Bibleome 唔會作經文——你可以試下換個講法，或者呢個題目可能唔係聖經直接處理嘅範圍。')}</div>`;
}

// ---------- nav ----------
function navHTML(cur) {
  // 讀經鏡頭已刪（2026-08-18）——舊獨立頁嘅 nav 亦跟住改，/read/ 本身會導去 #/study/
  const items = [['/read/', '📖 查經'], ['/topic/', '✨ 專題'],
                 ['/brief/', '備課'], ['/settings/', '⚙️ 設定']];
  return `<header class="top"><div class="wrap">
    <a class="brand" href="/">Bible<span>ome</span></a>
    <nav>${items.map(([h, t]) => `<a href="${h}" class="${cur === h ? 'on' : ''}">${t}</a>`).join('')}</nav>
  </div></header>`;
}
function footHTML() {
  return `<footer><div class="wrap">Bibleome — ${T('計算釋經')} · ${T('資料')}：和合本／文理和合本／SBLGNT／WLC／LXX／Strong's／TSK（公版）<br>
    <span style="opacity:.9">${T('研經助手，唔係屬靈權威。AI 輸出可能有錯，引用請自行核對原文。工具唔代替禱告、聖靈同教會群體。')}</span></div></footer>`;
}
// ---------- 引用分佈圖例 ----------
// 2026-08-07：用戶報告「沒有解釋藍色和綠色 bar 有什麼分別」。
// 齋講「藍＝新約」唔夠——個顏色編碼真正想講嘅係「引用來源集中喺邊一約」，
// 所以連埋實際條數同一句判讀一齊出。
function xrefLegend(dist) {
  const nt = (dist || []).filter(d => d.t === 'NT').reduce((a, d) => a + d.n, 0);
  const ot = (dist || []).filter(d => d.t !== 'NT').reduce((a, d) => a + d.n, 0);
  const tot = nt + ot;
  if (!tot) return '';
  const p = Math.round(nt / tot * 100);
  const verdict = p >= 80 ? T('引用來源幾乎全部喺新約。')
    : p <= 20 ? T('引用來源幾乎全部喺舊約。')
    : T('兩約都有——呢段喺正典入面前後都有呼應。');
  return `<p class="note" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
    <span class="cdot" style="background:var(--accent)"></span>${T2('藍＝新約 {n} 條',{n:nt})}
    <span class="cdot" style="background:var(--accent2);margin-left:7px"></span>${T2('綠＝舊約 {n} 條',{n:ot})}
    <span style="width:100%">${verdict}${T('條紋長度＝該卷嘅引用條數（同最多嗰卷比）。')}</span></p>`;
}

// ════════ XR-0／XR-1／XR-2／XR-3：連繫全貌（讀經頁 + 小組查經頁共用）════════
// 點解要放喺呢度而唔係各頁自己寫：今日已經連續撞到兩次「同一件事兩套實作各自 drift」——
//   ① 訊號燈個數字（原文掃描）同面板內容（中文 kNN）兩套演算法，講「2 條」但淨係見到 1 條
//   ② 讀經頁改咗新版連繫面板，小組查經頁仲用緊舊版文案（TSK 學者標註）
// 所以連繫呈現只可以有**一份**實作，兩頁都叫呢度。
const XRS = { data: null, ctx: null };

function xrArcSvg(x) {
  const W = 100, H = 42, arcs = x.arcs || [];
  if (!arcs.length) return '';
  const mv = Math.max(...arcs.map(a => a[4]), 1);
  const bx = n => ((n - 0.5) / 66) * W;
  const tx = bx(x.b);
  const paths = arcs.map(a => {
    const [fb, , , , vo] = a;
    const x1 = bx(fb), span = Math.abs(x1 - tx);
    const h = Math.min(H - 3, 5 + span * 0.9);
    const w = (0.12 + Math.log1p(vo) / Math.log1p(mv) * 0.5).toFixed(2);
    const op = (0.18 + Math.log1p(vo) / Math.log1p(mv) * 0.5).toFixed(2);
    const dim = (x.focusBook && x.focusBook !== fb) ? 0.06 : op;
    return `<path d="M${x1.toFixed(2)},${H} Q${((x1 + tx) / 2).toFixed(2)},${(H - h).toFixed(2)} ${tx.toFixed(2)},${H}"
      fill="none" stroke="${fb < 40 ? 'var(--accent2)' : 'var(--accent)'}" stroke-width="${w}" opacity="${dim}"/>`;
  }).join('');
  return `<svg viewBox="0 0 ${W} ${H + 3}" style="width:100%;height:150px;display:block" preserveAspectRatio="none">
      ${paths}<line x1="0" y1="${H}" x2="${W}" y2="${H}" stroke="var(--line)" stroke-width=".3"/>
      <circle cx="${tx.toFixed(2)}" cy="${H}" r=".9" fill="var(--warn)"/></svg>
    <div class="mono" style="display:flex;justify-content:space-between;font-size:10.5px;color:var(--muted);margin-top:-4px">
      <span>${T('創世記')}</span><span style="color:var(--warn)">▲ ${T('本段')}</span><span>${T('啟示錄')}</span></div>`;
}

// ${T('AI 撮要')}——刻意同「讀者投票」「共用原文詞」等可查證據分開排版兼標明來源
function xrAiNote(n) {
  return n ? `<div class="ainote"><span class="aitag">${T('AI 撮要')}</span>${esc(n)}</div>` : '';
}

function xrEvRow(ev) {
  if (!ev) return '';
  const b = [];
  if (ev.vote_pct != null) b.push(`<span class="evb" title="${T('喺全部 cross-ref 入面嘅位置（全經中位數得 3 票）')}">👥 ${T2('讀者認同度第 {n} 百分位',{n:ev.vote_pct})}</span>`);
  if (ev.cos_pct != null) b.push(`<span class="evb" title="${T('兩段經文嘅語義距離，同其他 cross-ref 比較')}">🧭 ${T2('語義接近度第 {n} 百分位',{n:ev.cos_pct})}</span>`);
  if ((ev.words || []).length) b.push(`<span class="evb">📜 ${T('共用原文詞')}：${
    ev.words.map(w => `<b>${esc(w.zh || w.translit || w.strong)}</b> ${esc(w.orig || '')}`).join('・')}</span>`);
  if ((ev.themes || []).length) b.push(`<span class="evb">🏷️ ${T('同主題')}：${ev.themes.map(esc).join('・')}</span>`);
  return `<div class="evrow">${b.join('')}</div>`;
}

async function xrOpenXrefs(pid, ctx) {
  XRS.ctx = ctx;
  ctx.mount(`<div class="loading">${T('載入中…')}</div>`);
  XRS.data = await api(`/passage/${pid}/xrefs?top=5&limit=40`+lnverOne(pid,'&'));
  XRS.data.pid = pid; XRS.data.focusBook = null;
  xrRenderXrefs();
}

function xrRenderXrefs() {
  const x = XRS.data, ch = XRS.ctx.chapter;
  const mx = Math.max(...(x.dist || []).map(d => d.n), 1);
  const books = (x.dist || []).slice(0, x.showAllBooks ? 99 : 12);
  XRS.ctx.mount(`<h3 style="margin-top:0">${T2('常被引用（{n} 條指向本段）',{n:x.total})}</h3>
    <p class="note">${T('票數嚟自 openbible.info 群眾投票＝幾多讀者認同呢條連繫（負票已濾走、段內自引唔計）。')}
      ${T2('下面 {n} 條全部喺圖入面',{n:x.total})}——${T('排序只係導航，冇任何一條被隱藏。')}</p>
    <div class="xrbox">${xrArcSvg(x)}
      <div class="note" style="margin:6px 0 0">${T2('每一條線＝一條連繫（共 {n} 條）。',{n:x.total})}${T('線愈粗＝愈多讀者認同；')}
        <b style="color:var(--accent2)">${T('綠＝舊約')}</b>、<b style="color:var(--accent)">${T('藍＝新約')}</b>。
        ${T('睇嘅係形狀——邊一段聖經密集咁指住呢度。')}${
      x.focusBook ? `<br><b>${T('已聚焦')}：${esc((d => d.name || d.zh || '')(x.dist.find(d => d.b === x.focusBook) || {}))}</b>
        <span class="lnk" onclick="XRS.data.focusBook=null;xrRenderXrefs()">← ${T('睇返全部')}</span>` : ''}</div></div>
    <h3>${T('最值得由邊條入手（導讀入口）')}</h3>
    <p class="note">${T('按「讀者認同度 × 語義接近度 × 同主題」複合排序揀出嚟做起點，唔係話其他唔重要。')}
</p>
    ${(x.top || []).some(r => !r.note) ? `
      <div class="aigen" style="margin:8px 0">
        ${x.has_ai ? `<b>${T('呢幾條連繫仲未有「點解相關」解釋。')}</b>
          <p class="note" style="margin:6px 0 0">${T('呢段嘅 AI 點講係喺連繫解釋併入之前生成嘅。')}
            ${T('喺查經模式撳返「🤖 AI 點講」重新生成一次，呢度就會有。')}</p>`
        : `<b>${T('呢幾條連繫仲未有「點解相關」解釋。')}</b>
          <p class="note" style="margin:6px 0 0">${T('連繫解釋係 AI 點講一次過做嘅——')}
            ${T('喺查經模式撳「🤖 AI 點講（未生成）」，生成完呢度每條就會有一句話講清楚關係（神學呼應／預表／應許應驗／對照／同一事件）。')}</p>`}
      </div>` : ''}
    ${(x.top || []).map(r => `<div class="item">
      <span class="ref" onclick="openVerse(${r.b},${r.c},${r.v})">${esc(r.ref)}</span>
      <span class="mono"> → ${ch}:${r.to_v}</span>
      <span class="mono" style="color:var(--accent2)"> ▲${r.votes}</span>
      <div class="vtext">${esc(r.text)}</div>${xrAiNote(r.note)}${xrEvRow(r.ev)}
      <div class="lnk" onclick="xrSideBySide(${r.b},${r.c},${r.v},${x.pid})">⇄ ${T('並排對讀')}</div></div>`).join('')}
    <h3>${T('邊啲書卷引用緊呢段')}</h3>
    ${xrefLegend(x.dist)}
    ${books.map(d => `<div class="item" style="padding:4px 0">
      <div style="display:flex;align-items:center;gap:8px;cursor:pointer"
           onclick="XRS.data.focusBook=(XRS.data.focusBook===${d.b}?null:${d.b});xrRenderXrefs()">
        <span class="ref" style="min-width:74px">${esc(d.name||d.zh)}</span>
        <span style="flex:1;height:8px;background:var(--bg2);border-radius:4px;overflow:hidden">
          <span style="display:block;height:100%;width:${(d.n / mx * 100).toFixed(0)}%;
            background:${d.t === 'NT' ? 'var(--accent)' : 'var(--accent2)'}"></span></span>
        <span class="mono">${d.n}</span></div>
      ${x.focusBook === d.b ? `<div class="chsplit">${d.chs.map(c =>
        `<span class="chbit">${c.c} 章 <b>${c.n}</b></span>`).join('')}</div>` : ''}</div>`).join('')}
    ${(x.dist || []).length > 12 && !x.showAllBooks ? `<div class="lnk"
      onclick="XRS.data.showAllBooks=1;xrRenderXrefs()">▾ ${T2('仲有 {n} 卷',{n:x.dist.length-12})}</div>` : ''}
    <h3>${T2('全部 {n} 條',{n:x.total})}</h3>
    <div id="xrall">${xrItems(x.items, ch)}</div>
    ${x.total > x.items.length ? `<div class="lnk" id="xrmore" onclick="xrMore()">▾ ${T2('載入更多（仲有 {n} 條）',{n:x.total-x.items.length})}</div>` : ''}
    ${aiVerBar(x.pid, x.note_versions, ()=>xrOpenXrefs(x.pid, XRS.ctx), 'link')}`);
}

function xrItems(items, ch) {
  return (items || []).map(r => `<div class="item">
    <span class="ref" onclick="openVerse(${r.b},${r.c},${r.v})">${esc(r.ref)}</span>
    <span class="mono"> → ${ch}:${r.to_v}</span>
    <span class="mono" style="color:var(--accent2)"> ▲${r.votes}</span>
    <div class="vtext">${esc(r.text)}</div></div>`).join('');
}

async function xrMore() {
  const btn = $('#xrmore'); if (btn) btn.textContent = '載入中…';
  const nx = await api(`/passage/${XRS.data.pid}/xrefs?top=0&limit=40&offset=${XRS.data.items.length}`);
  XRS.data.items = XRS.data.items.concat(nx.items);
  $('#xrall').innerHTML = xrItems(XRS.data.items, XRS.ctx.chapter);
  if (btn) {
    if (XRS.data.items.length >= XRS.data.total) btn.remove();
    else btn.textContent = `▾ 載入更多（仲有 ${XRS.data.total - XRS.data.items.length} 條）`;
  }
}

// Level 2：並排對讀——共用原文詞著色
async function xrSideBySide(fb, fc, fv, pid) {
  const ctx = XRS.ctx;
  ctx.mount('<div class="loading">載入中…</div>');
  let d;
  try { d = await api(`/link/evidence?fb=${fb}&fc=${fc}&fv=${fv}&pid=${pid}`); }
  catch (e) { ctx.mount(`<div class="warnbox">攞唔到：${esc(e.message)}</div>`); return; }
  const keys = (d.ev.words || []).map(w => w.zh).filter(Boolean);
  const hl = t => { let s = esc(t); keys.forEach(k => { if (k && s.includes(k)) s = s.split(k).join(`<mark class="xhl">${esc(k)}</mark>`); }); return s; };
  ctx.mount(`<h3 style="margin-top:0">⇄ ${T('並排對讀')}</h3>${xrAiNote(d.note)}${xrEvRow(d.ev)}
    <div class="sbs"><div class="sbstag">${T('來源')}</div>
      <div class="ref" onclick="openVerse(${d.b},${d.c},${d.v})">${esc(d.ref)}</div>
      <div class="vtext">${hl(d.text)}</div></div>
    <div class="sbs tgt"><div class="sbstag">${T('本段')}</div><div class="ref">${esc(ctx.tgtRef)}</div>
      ${(ctx.tgtVerses || []).map(v => `<div class="vtext"><span class="mono">${v.v}</span> ${hl(v.text)}</div>`).join('')}</div>
    ${keys.length ? `<p class="note">${T('著色＝兩段共用嘅原文詞。')}</p>`
      : `<p class="note"><b>${T('呢條連繫冇共用原文詞')}</b>${T('——唔係 bug。希伯來文同希臘文嘅字根本唔會重疊，')}
        ${T('而且好多真連繫（例如預表、應許應驗）本身就係神學呼應，字面唔撞。')}
        機器講得出嘅到此為止，「點解有關」要你自己讀出嚟。</p>`}
    <div class="lnk" onclick="xrRenderXrefs()">← ${T('返連繫全貌')}</div>`);
}

// 舊約迴響（三級 + XR-3 母題卡）
async function xrOpenAllusions(pid, ctx) {
  XRS.ctx = ctx;
  ctx.mount('<div class="loading">載入中…</div>');
  const a = await api(`/passage/${pid}/allusions`+aiverOne(pid,'?'));
  // AI 迴響解釋（2026-08-12 用戶要求）：同 AI 點講一次生成出嘅，掛喺每條迴響下面。
  // 紫框 + 明示「AI」——同上面嘅百分位（機器統計）唔同性質，唔可以混做一睇。
  const AGL2 = a.ai_gloss || {};
  const row = x => `<div class="item"><span class="ref" onclick="openVerse(${x.b},${x.c},${x.v})">${esc(x.ref)}</span>
    ${x.from ? `<span class="mono"> ← ${T('本章')} ${esc(x.from)}</span>` : ''}
    <span class="mono"> ${T2('語義第 {n} 百分位',{n:x.cos_pct ?? '—'})}</span>
    <div class="vtext">${esc(x.text)}</div>
    ${x.ai_note ? `<div class="aigen" style="margin:6px 0 0">
      <span class="aisegtag sub">🤖 AI</span> ${aiGk(x.ai_note, AGL2)}</div>` : ''}</div>`;
  const cards = (a.clusters || []).map(c => `<div class="motif">
    <div class="motifhd" onclick="var e=this.nextElementSibling.nextElementSibling;e.style.display=e.style.display==='none'?'block':'none'">
      <b>${esc(c.label)}</b><span class="mono">×${c.n}</span></div>
    <div class="vtext" style="color:var(--muted);font-size:12.5px">${T('最接近')}：${esc(c.best.ref)}　${esc((c.best.text || '').slice(0, 42))}…</div>
    <div style="display:none">${c.items.map(row).join('')}</div></div>`).join('');
  ctx.mount(`<h3 style="margin-top:0">${esc(ctx.tgtRef)} — ${T('舊約迴響')}</h3>
    ${cards ? `<p class="note">${T('先睇源頭：呢段嘅迴響其實集中喺幾卷書。撳張卡展開見晒入面每一條。')}</p>
      <div class="motifwrap">${cards}</div>` : ''}
    <h3>${T('逐條睇（按信度分三級）')}</h3>
    <p class="note">${T('系統①引喻偵測（原文希臘文 × 七十士譯本掃描），三級由強到弱。全部候選都喺度，只係摺埋——')}
      <b style="color:var(--accent2)">${T('已確認')}</b>${T('＝有 cross-ref 讀者投票背書；')}
      <b style="color:var(--ai)">${T('高信度')}</b>${T('＝語義相近 ∩ cross-ref ∩ 同主題三個訊號齊中；')}
      <b style="color:var(--warn)">${T('弱候選')}</b>${T('＝淨係語義似，未經人手證實。')}</p>
    ${a.confirmed.length ? `<h3 style="color:var(--accent2)">① ${T2('讀者已確認（{n}）',{n:a.confirmed.length})}</h3>` + a.confirmed.map(row).join('') : ''}
    ${a.strong.length ? `<h3 style="color:var(--ai)">② ${T2('高信度候選（{n}）',{n:a.strong.length})}——${T('三個訊號齊中')}</h3>` + a.strong.map(row).join('') : ''}
    ${a.candidate.length ? `<h3 style="color:var(--warn)">③ ${T2('弱候選（顯示 {a} / 共 {b}）',{a:a.candidate.length,b:a.n_candidate})}
        <span class="lnk" style="display:inline;margin-left:6px"
          onclick="this.closest('h3').nextElementSibling.style.display='block';this.remove()">▾ ${T('展開')}</span></h3>
      <div style="display:none">${a.candidate.map(row).join('')}</div>` : ''}
    ${!a.confirmed.length && !a.strong.length ? `<p class="note">${T('呢段冇任何經人確認或者三訊號齊中嘅迴響——')}
      ${T('淨係有演算法覺得似嘅弱候選，要自己判斷。')}</p>` : ''}
    ${aiVerBar(pid, a.ai_versions, ()=>xrOpenAllusions(pid, ctx))}`);
}

// ---------- 書卷簡稱解析（Omnibox 用）----------
// ⚠️ 唔可以齋用「書卷名開頭 match」：打「約」會中約書亞記（正典序行先），
// 但華人教會嘅慣例「約」= 約翰福音、「書」先係約書亞記。實測 e2e 就係咁中招。
// 所以要一張正式簡稱表，簡稱**優先於**開頭 match。
const BIBLE_ABBR = {
  創:'Gen',出:'Exod',利:'Lev',民:'Num',申:'Deut',書:'Josh',士:'Judg',得:'Ruth',
  撒上:'1Sam',撒下:'2Sam',王上:'1Kgs',王下:'2Kgs',代上:'1Chr',代下:'2Chr',
  拉:'Ezra',尼:'Neh',斯:'Esth',伯:'Job',詩:'Ps',箴:'Prov',傳:'Eccl',歌:'Song',
  賽:'Isa',耶:'Jer',哀:'Lam',結:'Ezek',但:'Dan',何:'Hos',珥:'Joel',摩:'Amos',
  俄:'Obad',拿:'Jonah',彌:'Mic',鴻:'Nah',哈:'Hab',番:'Zeph',該:'Hag',亞:'Zech',瑪:'Mal',
  太:'Matt',可:'Mark',路:'Luke',約:'John',徒:'Acts',羅:'Rom',
  林前:'1Cor',林後:'2Cor',加:'Gal',弗:'Eph',腓:'Phil',西:'Col',
  帖前:'1Thess',帖後:'2Thess',提前:'1Tim',提後:'2Tim',多:'Titus',門:'Phlm',
  來:'Heb',雅:'Jas',彼前:'1Pet',彼後:'2Pet',
  約一:'1John',約壹:'1John',約二:'2John',約貳:'2John',約三:'3John',約參:'3John',
  猶:'Jude',啟:'Rev'
};
// 解析書卷：簡稱 → 全名 → 全名開頭 → 英文/OSIS。books = /api/books 個 list
function resolveBook(books, s) {
  s = (s || '').trim();
  if (!s) return null;
  const byOsis = o => books.find(b => b.osis.toLowerCase() === o.toLowerCase());
  if (BIBLE_ABBR[s]) return byOsis(BIBLE_ABBR[s]);
  return books.find(b => b.zh === s)
      || byOsis(s)
      || books.find(b => b.zh.startsWith(s))
      || books.find(b => b.en.toLowerCase().startsWith(s.toLowerCase()))
      || null;
}
// 中文輸入法打出嚟嘅係**全形**字元：冒號「：」、數字「１５」、句號「．」。
// 只認半形嘅話，「太3：15」會 match 唔到，跌落語意搜尋——用家見到「用『太3：15』搵貼題經文」
// 而唔係跳去馬太福音 3:15（2026-08-10 用戶報告）。所以一律先正規化。
function normRef(s) {
  return (s || '').trim().replace(/\s+/g, '')
    .replace(/[０-９]/g, c => String.fromCharCode(c.charCodeAt(0) - 0xFEE0))   // 全形數字
    .replace(/[：∶︓]/g, ':')                                                   // 各種全形冒號
    .replace(/[．。､、,，.]/g, ':')                                              // 「太3.15」「太3,15」都當章節分隔
    .replace(/[–—─]/g, '-');                                                    // 各種破折號 → 連字號
}

// 「羅8」「約 21:1」「太3：15」「1Cor13」「彼前3:18-20」→ {b,c,v,label}
function parseRefStr(books, s) {
  s = normRef(s);
  // 節可以係範圍（3:15-17）——跳去起始節就得
  const m = s.match(/^([一-鿿A-Za-z0-9]+?)(\d+)(?::(\d+)(?:-\d+)?)?$/);
  if (!m) return null;
  const bk = resolveBook(books, m[1]);
  if (!bk) return null;
  const c = Math.max(1, Math.min(+m[2], bk.chapters));
  const v = m[3] ? +m[3] : null;
  return { b: bk.no, c, v, zh: bk.zh,
           label: `${bk.zh} ${c}${v ? ':' + v : ''}` };
}

// ---------- 搜尋命中 highlight（三種搜尋各有唔同嘅「命中」概念）----------
// 字面：直接標關鍵字。
// 原文：標「呢個原文字喺呢節譯成邊個中文詞」（由 API 嘅 hl 帶落嚟）——
//       路 1:30 標「恩」，因為 χάρις 喺度譯咗做「蒙恩」。
// 語義：冇字面命中可標，只能標同 query 共通嘅字（喜樂 ↔ 快樂 → 樂）。
//       標唔到就唔標，唔好為咗有嘢標而亂標。
function hlTerms(text, terms) {
  let s = esc(text);
  (terms || []).filter(Boolean).forEach(t => {
    const e = esc(t);
    if (e && s.includes(e)) s = s.split(e).join(`<mark class="xhl">${e}</mark>`);
  });
  return s;
}
// 最長共通子串——語義結果用，答「點解呢節同你打嗰個有關」
function commonPart(a, b) {
  a = a || ''; b = b || '';
  let best = '';
  for (let i = 0; i < a.length; i++)
    for (let j = i + 1; j <= a.length; j++) {
      const sub = a.slice(i, j);
      if (sub.length > best.length && b.includes(sub)) best = sub;
    }
  return best;
}

// ---------- 主題（深色／淺色）----------
// 真正嘅套用喺每頁 <head> 嘅內聯腳本度做，唔喺呢度——common.js 喺 body 尾先載入，
// 等到嗰陣先套用會閃一下深色。呢度淨係俾設定頁改嘢用。
function applyTheme(t) {
  const dark = t === 'dark' || (t === 'auto' &&
    !window.matchMedia('(prefers-color-scheme: light)').matches);
  document.documentElement.classList.toggle('light', !dark);
}
function setTheme(t) {
  localStorage.setItem('bib_theme', t);
  applyTheme(t);
}
function getTheme() { return localStorage.getItem('bib_theme') || 'auto'; }

function mountChrome(cur) {
  document.body.insertAdjacentHTML('afterbegin', navHTML(cur));
  document.body.insertAdjacentHTML('beforeend', footHTML());
  ensureModal();
}


// ================= A-3 SOAP 靈修迴路（bibleome_a.md A-3）=================
// 設計原則（bibleome_ui.md §自動化梯度）：越白嘅地方越係你嘅。
// O 格系統交貨，A／P 格全部留白——**唔好列點**。教材第6課：
// 「其對生命的震撼比起列出十點可應用之處更有意思」。
async function openSOAP(b, c, v, pid) {
  ensureModal();
  const mask = $('#vmask'), box = $('#vmodal');
  box.innerHTML = '<div class="loading">載入中…</div>';
  mask.classList.add('on');
  let pr = { prompts: [] }, mine = { entries: [] };
  try { pr = await api(`/soap/prompts?b=${b}&c=${c}&v=${v}`); } catch (e) {}
  try { mine = await api(`/soap/mine?b=${b}&c=${c}`); } catch (e) {}

  // 回訪：被動浮現舊筆記（唔 push、唔提示、你唔返嚟佢唔出聲）
  const old = (mine.entries || []).filter(e => e.v === v);
  const revisit = old.length ? `<div class="warnbox" style="margin-bottom:12px">
      你 ${old[0].months_ago > 0 ? old[0].months_ago + ' 個月前' : '之前'}喺呢度寫過：
      <div class="vtext" style="margin-top:6px;opacity:.9">${esc((old[0].a || old[0].p || '').slice(0, 160))}</div>
    </div>` : '';

  box.innerHTML = `<span class="close" onclick="$('#vmask').classList.remove('on')">✕</span>
    <h2 style="font-size:19px">✍️ SOAP</h2>
    <p class="note">S 經文、O 觀察由系統交貨；<b>A 同 P 由你自己寫</b>。
      呢度冇建議答案——應用係行為，唔係文字。</p>
    ${revisit}
    <h3>A — 呢段對我今日嘅意思</h3>
    <p class="note">${(pr.prompts || []).map(x => `・${esc(x)}`).join('<br>')}
      <br><span style="opacity:.6">${esc(pr.source || '')}</span></p>
    <textarea id="soapA" rows="6" placeholder="……"></textarea>
    <h3>P — 禱告</h3>
    <textarea id="soapP" rows="4" placeholder="……"></textarea>
    <div style="margin-top:12px;display:flex;gap:8px;align-items:center">
      <button class="btn pri" onclick="saveSOAP(${b},${c},${v},${pid || 'null'},this)">儲存</button>
      <span class="note">你寫嘅嘢唔會俾 AI 讀。工具唔代替禱告、聖靈同教會群體。</span>
    </div>`;
}

async function saveSOAP(b, c, v, pid, el) {
  const a = ($('#soapA') || {}).value || '', p = ($('#soapP') || {}).value || '';
  if (!a.trim() && !p.trim()) { el.textContent = '寫少少先'; return; }
  try {
    await apiPost('/soap', { b, c, v, passage_id: pid, a_text: a, p_text: p });
    el.textContent = '✅ 已儲存'; el.disabled = true;
  } catch (e) { el.textContent = e.message.includes('登入') ? '需要登入' : '儲存失敗'; }
}


// ================= IA-8「AI 點講」：按需生成嘅 I 層解釋候選 =================
// 呈現原則：AI 出嘅係**候選**唔係答案，所以三樣嘢一定要見到——
//   ① 紫框 + 生成日期 + 模型版本（唔可以扮成系統事實）
//   ② 每句嘅引用 chip（撳得入去自己核對）
//   ③ 難點一定係並排多個立場，唔會出單一「正解」
// cache 嘅代價係一次差生成好多人睇到，所以 ⚑ 回報要同內容擺埋一齊，唔可以收埋。
async function openAi(pid, panel) {
  panel(`<div id="aihost"><div class="loading">查緊有冇人問過呢段…</div></div>`, '🤖 AI 點講');
  const host = () => document.getElementById('aihost');
  let d;
  try { d = await api(`/passage/${pid}/ai`); }
  catch (e) { if (host()) host().innerHTML = `<div class="warnbox">攞唔到：${esc(e.message)}</div>`; return; }
  if (d.cached) return aiRender(pid, d, panel);
  if (!host()) return;
  // ⚠️ **唔可以撳一下就即刻燒 LLM**（2026-08-11 用戶要求）。
  // 生成要 2-5 分鐘兼有成本，用家撳個掣嗰陣未必知道自己觸發緊乜。
  // 所以先講清楚會發生咩事，等佢自己撳「現在生成」先開始。
  PANEL_OF_AI = panel;
  host().innerHTML = `<div class="aigen"><b>呢段仲未有 AI 點講。</b>
    <p class="note" style="margin:6px 0 0">生成之後，AI 分析會<b>分佈落四個地方</b>：
      <b>查經材料（OIA）</b>嘅 O 觀察／I 主旨・答案／A 應用、
      <b>舊約迴響</b>每條嘅解釋、<b>常被引用</b>嘅連繫理由、
      同埋<b>經文分段</b>嘅層級標題。全部有 🤖 AI 標示。</p>
    <p class="note" style="margin:6px 0 0">每個引用都會經系統驗證，每個原文字都會有中文翻譯；
      譯本分歧會並排列出；歷史教會與宗派討論則獨立收納於神學系統。
      <a class="lnk" style="display:inline" href="/method/#ai" target="_blank"
         rel="noopener">睇完整驗證機制 →</a></p>
    <p class="note" style="margin:6px 0 0">你係第一個問呢段嘅人，所以要即時生成，
      <b>大約 2–5 分鐘</b>。完成之後會永久儲起——之後任何人開呢段都係即刻出，
      唔使再等，亦唔使再花成本。</p>
    <div style="display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap">
      <input id="aicode" type="password" inputmode="numeric" autocomplete="off" placeholder="密碼"
             style="width:96px;padding:8px 11px" onkeydown="if(event.key==='Enter')aiStart(${pid})">
      <button class="btn pri" onclick="aiStart(${pid})">🤖 現在生成</button>
    </div>
    <div id="aicodeerr" class="note" style="color:var(--bad);margin-top:6px"></div>
    </div>`;
  const ci = document.getElementById('aicode'); if (ci) ci.focus();
}

// 用家撳咗「現在生成」先至真係開工
async function aiStart(pid, regen) {
  const panel = PANEL_OF_AI;
  const host = () => document.getElementById('aihost');
  // ⚠️ 密碼**唔喺前端比對**——比對邏輯喺伺服器，呢度淨係負責攞同埋顯示錯誤。
  // 前端比對嘅話個密碼會印喺 common.js 入面，人人 view-source 就見到，等於冇擋。
  const ci = document.getElementById('aicode');
  const code = ci ? ci.value.trim() : '';
  const err = document.getElementById('aicodeerr');
  if (ci && !code) { if (err) err.textContent = '請輸入密碼'; ci.focus(); return; }
  // ⚠️ **唔可以**喺打 API 之前清走個畫面。之前係咁做，於是密碼打錯就要靠重畫救返——
  // 而重畫用嘅係伺服器數據，升級路徑重畫完個升級框可能已經唔喺度，
  // 連帶 #aicodeerr 都冇咗，錯誤訊息貼落一個唔存在嘅元素，用家乜都見唔到。
  // 改成「成功攞到 job 先換畫面」：失敗嗰陣原本個畫面（連打過嘅密碼）原封不動。
  const btn = document.querySelector('#aihost .btn.pri');
  const label = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '檢查緊…'; }
  if (err) err.textContent = '';
  let job;
  try { job = await apiPost(`/passage/${pid}/ai`, { code, regen: !!regen }); }
  catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = label; }
    if (err) err.textContent = '⚠️ ' + e.message;
    if (ci && /密碼/.test(e.message)) ci.focus();
    if (!err && host()) host().innerHTML = `<div class="warnbox">${esc(e.message)}</div>`;
    return;
  }
  if (host()) host().innerHTML = `<div class="aigen"><b>生成中…</b>
    <p class="note" style="margin:6px 0 0">可以閂咗個方塊去做第二樣嘢，生成唔會停。
      完成之後返嚟撳返「AI 點講」就見到。</p>
    <div class="loading" id="aiwait" style="margin-top:8px">0s</div></div>`;
  if (job.status === 'done') { const c = await api(`/passage/${pid}/ai`); aiMarkDone(pid); return aiRender(pid, c, panel); }
  for (let i = 0; i < 150; i++) {
    await new Promise(r => setTimeout(r, 2000));
    const w = document.getElementById('aiwait');
    if (w) w.textContent = `${i * 2}s${job.shared ? '　※ 另一位用戶啱啱都問緊呢段，共用同一次生成' : ''}`;
    let st;
    try { st = await api(`/passage/ai/job/${job.job_id}`); } catch (e) { continue; }
    if (st.status === 'done') {
      aiMarkDone(pid);
      const c = await api(`/passage/${pid}/ai`);
      if (host()) return aiRender(pid, c, panel);   // 用家仲喺度先畫；閂咗就唔騷擾佢
      return;
    }
    if (st.status === 'error') {
      // 生成失敗最常見嘅原因就係 citation 驗唔過——呢個係設計上嘅攔截，唔係故障，要照講。
      if (host()) host().innerHTML = `<div class="warnbox"><b>今次生成冇出街。</b>
        <p class="note" style="margin:6px 0 0">內容要通過引用驗證先會儲存同顯示（每句都要引得返檢索到嘅經文，
          每個原文字都要有中文）。今次過唔到，所以寧願唔出。原因：${esc(st.error || '未知')}</p>
        <button class="btn" style="margin-top:8px" onclick="aiStart(${pid})">再試一次</button></div>`;
      return;
    }
  }
  if (host()) host().innerHTML = '<div class="warnbox">等太耐，稍後再開返呢段睇。</div>';
}

// 生成完即刻更新個掣——唔更新嘅話用家要 reload 先見到「已生成」
function aiMarkDone(pid) {
  document.querySelectorAll(`.aibtn[data-pid="${pid}"]`).forEach(b => {
    b.textContent = b.textContent.replace('（未生成）', '（已生成）');
  });
}

let PANEL_OF_AI = null;

// ── 🎬 查經影片 ───────────────────────────────────────────────
// 已生成＝直接 embed YouTube；未生成＝密碼 + 落單。
// 同 openAi 一模一樣嘅四段防守（cache → 密碼 → 已有 job 就共用 → 先開新 job），
// 差別係出片要 GPU，喺 WorkerHost 做，所以呢邊淨係落單再輪詢。
let PANEL_OF_VIDEO = null;

async function openVideo(pid, panel) {
  panel(`<div id="vidhost"><div class="loading">查緊有冇片…</div></div>`, '🎬 查經影片');
  const host = () => document.getElementById('vidhost');
  PANEL_OF_VIDEO = panel;
  let d;
  try { d = await api(`/passage/${pid}/video`); }
  catch (e) { if (host()) host().innerHTML = `<div class="warnbox">攞唔到：${esc(e.message)}</div>`; return; }
  if (!host()) return;
  if (d.status === 'published' && (d.mp4_url || d.youtube_id)) return vidEmbed(pid, d);
  if (d.status === 'requested' || d.status === 'running') return vidWait(pid, d.stage);
  // 冇 AI點講就冇 grounding，出唔到片——講明點解，唔好淨係 disable 粒掣
  if (d.has_ai === false) {
    host().innerHTML = `<div class="aigen"><b>呢段仲未可以出片。</b>
      <p class="note" style="margin:6px 0 0">影片入面嘅觀察／解釋／應用，全部要有
        <b>AI 點講</b>做根據——冇根據就唔會即場作。請先撳上面「🤖 AI 點講」生成，再返嚟出片。</p></div>`;
    return;
  }
  host().innerHTML = `<div class="aigen"><b>呢段仲未有影片。</b>
    <p class="note" style="margin:6px 0 0">影片分四段：<b>讀經</b>（逐節讀和合本原文）→
      <b>觀察</b> → <b>解釋</b> → <b>應用</b>，大約 5 分鐘，會發佈上 YouTube。</p>
    <p class="note" style="margin:6px 0 0">旁白內容<b>全部由呢段嘅 AI 點講改寫</b>，唔會加入新解經；
      讀經段直出經文，唔經 AI。有多過一種讀法嘅位會照講「有唔同讀法」，應用保持開放式提問。</p>
    <p class="note" style="margin:6px 0 0">要出圖同合成，<b>大約 15–25 分鐘</b>。
      完成之後永久儲起，之後任何人開呢段都係即刻睇到。</p>
    <div style="display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap">
      <input id="vidcode" type="password" inputmode="numeric" autocomplete="off" placeholder="密碼"
             style="width:96px;padding:8px 11px" onkeydown="if(event.key==='Enter')vidStart(${pid})">
      <button class="btn pri" onclick="vidStart(${pid})">🎬 開始生成</button>
    </div>
    <div id="vidcodeerr" class="note" style="color:var(--bad);margin-top:6px"></div>
    </div>`;
  const ci = document.getElementById('vidcode'); if (ci) ci.focus();
}

function vidEmbed(pid, info) {
  const host = () => document.getElementById('vidhost');
  if (!host()) return;
  const d = (typeof info === 'string') ? { youtube_id: info } : (info || {});
  if (d.mp4_url) {
    const dur = d.duration_s ? `${Math.floor(d.duration_s/60)}:${String(Math.round(d.duration_s%60)).padStart(2,'0')}` : '';
    const meta = [dur, d.size_mb ? `${d.size_mb} MB` : ''].filter(Boolean).join(' · ');
    host().innerHTML = `<div style="border-radius:10px;overflow:hidden;background:#000">
        <video controls playsinline preload="metadata" controlsList="nodownload noremoteplayback" disablePictureInPicture oncontextmenu="return false" src="${esc(d.mp4_url)}"
          style="width:100%;display:block;max-height:60vh;border-radius:10px"></video></div>
      <p class="note" style="margin:8px 0 0">讀經（和合本）→ 觀察 → 解釋 → 應用。
        旁白由呢段嘅 🤖 AI 點講整理，冇加新解經${meta ? `（${esc(meta)}）` : ''}。
        <a class="lnk" style="display:inline" href="/video/">全部查經影片 →</a>
</p>`;
    return;
  }
  const yid = d.youtube_id;
  host().innerHTML = `<div style="position:relative;padding-top:56.25%;border-radius:10px;overflow:hidden">
      <iframe src="https://www.youtube.com/embed/${esc(yid)}" title="查經影片"
        style="position:absolute;inset:0;width:100%;height:100%;border:0"
        allow="accelerometer;autoplay;clipboard-write;encrypted-media;gyroscope;picture-in-picture"
        allowfullscreen loading="lazy"></iframe></div>
    <p class="note" style="margin:8px 0 0">讀經（和合本）→ 觀察 → 解釋 → 應用。
      旁白由呢段嘅 🤖 AI 點講改寫，冇加新解經。
      <a class="lnk" style="display:inline" href="https://youtu.be/${esc(yid)}"
         target="_blank" rel="noopener">喺 YouTube 開 →</a>
      · <a class="lnk" style="display:inline" href="/video/">全部查經影片 →</a></p>`;
}

async function vidStart(pid) {
  const host = () => document.getElementById('vidhost');
  const ci = document.getElementById('vidcode');
  const code = ci ? ci.value.trim() : '';
  const err = document.getElementById('vidcodeerr');
  if (ci && !code) { if (err) err.textContent = '請輸入密碼'; ci.focus(); return; }
  const btn = document.querySelector('#vidhost .btn.pri');
  const label = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = '檢查緊…'; }
  if (err) err.textContent = '';
  try { await apiPost(`/passage/${pid}/video`, { code }); }
  catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = label; }
    if (err) err.textContent = '⚠️ ' + e.message;
    if (ci && /密碼|passcode/i.test(e.message)) ci.focus();
    return;
  }
  vidWait(pid, '排隊中');
}

// 出片要成廿分鐘，唔可以要人企喺度等——講明閂咗都會繼續。
async function vidWait(pid, stage) {
  const host = () => document.getElementById('vidhost');
  if (host()) host().innerHTML = `<div class="aigen"><b>生成中…</b>
    <p class="note" style="margin:6px 0 0">可以閂咗個方塊去做第二樣嘢，生成唔會停。
      完成之後返嚟撳返「🎬 影片」就見到。</p>
    <div class="loading" id="vidwait" style="margin-top:8px">${esc(stage || '排隊中')}</div></div>`;
  for (let i = 0; i < 240; i++) {          // 240 × 10s ≈ 40 分鐘
    await new Promise(r => setTimeout(r, 10000));
    let st;
    try { st = await api(`/passage/${pid}/video`); } catch (e) { continue; }
    const w = document.getElementById('vidwait');
    if (w) w.textContent = `${st.stage || st.status}（${i * 10}s）`;
    if (st.status === 'published' && (st.mp4_url || st.youtube_id)) {
      document.querySelectorAll(`.vidbtn[data-pid="${pid}"]`).forEach(b => {
        if (!/已生成/.test(b.textContent)) b.textContent = b.textContent + '（已生成）';
      });
      if (host()) vidEmbed(pid, st);
      return;
    }
    if (st.status === 'error') {
      if (host()) host().innerHTML = `<div class="warnbox"><b>今次出唔到片。</b>
        <p class="note" style="margin:6px 0 0">原因：${esc(st.error || '未知')}</p>
        <button class="btn" style="margin-top:8px" onclick="openVideo(${pid}, PANEL_OF_VIDEO)">再試一次</button></div>`;
      return;
    }
  }
  if (host()) host().innerHTML = '<div class="warnbox">等太耐，稍後再開返呢段睇。</div>';
}

// ── 舊版 AI 版本選擇（跨 view 共享）────────────────────────────
// 點解要放喺 common.js 而唔係各自 view：查經材料面板（view-group）揀版本之後，
// 讀經頁（view-read）嘅 AI 分段都要跟住切——兩個 module 唔互相 import，
// 靠呢個共享 map 做唯一真相。key = passage_id，因為 prompt_ver 係逐段獨立。
const AIVER = {};
function aiverSet(pid, ver){ if(ver) AIVER[pid]=+ver; else delete AIVER[pid]; }
function aiverParam(){
  const ks = Object.keys(AIVER);
  return ks.length ? '&aiver=' + ks.map(k=>`${k}:${AIVER[k]}`).join(',') : '';
}
// 單段用嘅版本 query（訊號燈／迴響／譯本分歧面板全部係逐段攞數據）。
// 加 '?' 定 '&' 由呼叫方決定，因為有啲 endpoint 本身已經有 query string。
function aiverOne(pid, sep){
  return AIVER[pid] ? `${sep||'?'}ver=${AIVER[pid]}` : '';
}

// 共用版本列：訊號燈／迴響／譯本分歧幾個面板都要，寫一份大家叫。
// ⚠️ 唔好每個面板各自畫一份——呢個 project 中過太多次「同一件事兩套實作必 drift」。
// onPick 由呼叫方傳（每個面板重畫嘅方法唔同），但**顯示同狀態邏輯只有呢一份**。
// 面板重開 context：aiVerBar 畫完之後，撳版本就靠呢兩個值知道「邊段、點重畫」。
// 用單一 context 而唔係逐粒掣 closure，因為 innerHTML 出嚟嘅 onclick 只食得全域名。
let AIVER_CTX = { pid: null, reopen: null, kind: 'ai' };

// ⚠️ 兩套版本號**完全獨立**，唔可以共用一個 map：
//   kind='ai'   → passage_ai.prompt_ver（羅 8 而家去到 v8）
//   kind='link' → link_notes.note_ver（2026-08-16 先加，得 v1）
// 撈亂嘅後果好靜：揀連繫解釋 v1 會連 AI 內容都跳去 prompt_ver=1，
// 而 v1 低過 AI_SCHEMA_MIN，前端讀唔到 → 成個面板變空白，又唔會報錯。
const LNVER = {};
function lnverSet(pid, ver){ if(ver) LNVER[pid]=+ver; else delete LNVER[pid]; }
function lnverOne(pid, sep){ return LNVER[pid] ? `${sep||'?'}ver=${LNVER[pid]}` : ''; }

function aiVerPick(ver){
  if (!AIVER_CTX.pid) return;
  if (AIVER_CTX.kind === 'link') {
    lnverSet(AIVER_CTX.pid, ver || null);
  } else {
    aiverSet(AIVER_CTX.pid, ver || null);    // 0 = 返最新版
    // 讀經頁嘅 AI 分段一齊跟（同 gvPickVer 一致，唔好淨係切呢個面板）
    if (typeof rvReloadAi === 'function') { try { rvReloadAi(); } catch (e) {} }
  }
  if (typeof AIVER_CTX.reopen === 'function') { try { AIVER_CTX.reopen(); } catch (e) {} }
}

function aiVerBar(pid, versions, reopen, kind){
  const vs = versions || [];
  if (vs.length < 2) return '';        // 得一個版本＝冇得揀，唔好阻住
  const k = kind || 'ai';
  const cur = (k === 'link' ? LNVER[pid] : AIVER[pid]) || null;
  AIVER_CTX = { pid: pid, reopen: reopen, kind: k };
  return `<div class="gsec noprint" style="margin-top:14px">
    <b>🕘 ${T('舊版 AI 點講')}</b>
    <p class="note">${T('揀一個版本，呢個面板嘅 AI 內容會切返嗰版。')}</p>
    <div class="verlist">
      ${vs.map(v=>{
        const on = cur ? v.ver===cur : v.ver===vs[0].ver;
        return `<div class="verrow${on?' on':''}" onclick="aiVerPick(${v.ver})">
          <span class="vernum">v${v.ver}</span>
          <span class="vermodel mono">${esc(v.model)}</span>
          <span class="verat mono">${esc(v.at)}</span>
          <span class="vertag">${on?('● '+T('顯示緊')):''}${
            v.retired?(' <span style="color:var(--bad)">⚑ '+T('已退役')+'</span>'):''}</span>
        </div>`;}).join('')}
    </div>
    ${cur?`<div class="warnbox" style="margin-top:8px">
      ${T('你而家睇緊舊版本。呢啲內容可能已經被新版取代或者修正過。')}
      <button class="btn" style="margin-left:8px" onclick="aiVerPick(0)">↩ ${T('返最新版')}</button>
    </div>`:''}
  </div>`;
}

function aiRender(pid, d, panel) {
  PANEL_OF_AI = panel;
  const c = d.content || {};
  const n = k => (c[k] || []).length;
  // ⚠️ 呢個面板**唔再重複內容**（2026-08-12 用戶要求）。
  // AI 生成嘅嘢已經分佈喺 OIA 三層／迴響／引用／經文分段度，喺呢度再出一次
  // 就係同一份嘢兩個地方顯示——今日已經因為「同一件事兩處實作」中過幾次，
  // 而且用家會以為係兩份唔同嘅分析。改做**導航卡**：講清楚去咗邊，兼帶你去睇。
  const row = (icon, name, cnt, desc, onclick) => cnt ? `
    <div class="item" style="cursor:${onclick ? 'pointer' : 'default'}"${onclick ? ` onclick="${onclick}"` : ''}>
      <b>${icon} ${name}</b> <span class="chip ok">${cnt}</span>
      <div class="note" style="margin-top:3px">${desc}</div>
    </div>` : '';
  // 升級框：prompt 升版之後舊記錄唔會自己補新欄（v6 冇 layer_notes），
  // 而 cache 命中就早退——冇呢粒掣就等於升咗版都冇路重跑。
  // 同「現在生成」一樣要密碼：一樣係燒 opus 嘅操作。
  // 舊版本**唔會先刪**：新版本 INSERT 一行 prompt_ver 更大嘅，成功先蓋過，
  // 失敗就仍然睇到舊版，所以撳呢粒掣係冇下行風險嘅。
  const up = d.stale ? `<div class="aigen" style="margin-top:12px;border-style:dashed">
      <b>有新版本嘅分析可以生成。</b>
      <p class="note" style="margin:6px 0 0">呢份係第 ${d.prompt_ver} 版做嘅，而家已經去到第 ${
        d.cur_ver} 版——新版多咗嘅內容（例如分段依據／七何／重複詞嘅 AI 判讀）呢份係冇嘅。
        重新生成約 2–5 分鐘；<b>生成失敗都唔會蝕底</b>，舊版一直留住，新版成功先會蓋過。</p>
      <div style="display:flex;gap:8px;align-items:center;margin-top:9px;flex-wrap:wrap">
        <input id="aicode" type="password" inputmode="numeric" autocomplete="off" placeholder="密碼"
               style="width:96px;padding:8px 11px"
               onkeydown="if(event.key==='Enter')aiStart(${pid},true)">
        <button class="btn pri" onclick="aiStart(${pid},true)">⬆️ 升級到新版本</button>
      </div>
      <div id="aicodeerr" class="note" style="color:var(--bad);margin-top:6px"></div>
    </div>` : '';
  panel(`<div id="aihost"><div class="aigen">
      <p style="margin:0 0 8px"><b>呢段已經生成咗 AI 分析。</b></p>
      <p class="note" style="margin:0 0 10px">內容<b>唔集中喺呢度</b>，而係分別放咗入
        查經材料、迴響、引用同經文分段裏面——放喺你本身會睇嗰個位，
        同相關嘅機器數據並排，好過另開一版重複嘢。全部都有
        <b style="color:var(--ai)">🤖 AI</b> 標示，一眼分得出邊啲係機器算、邊啲係 AI 講。</p>

      ${row('📋', '查經材料（OIA）',
            n('observations') + n('theses') + n('answers') + n('applications'),
            `O 觀察 ${n('observations')}　·　I 主旨 ${n('theses')}／答案 ${n('answers')}　·　A 應用 ${n('applications')}`,
            `panelClose();rvStudy(${pid})`)}
      ${row('🔗', '舊約迴響', n('allusion_notes'),
            '每條迴響下面有一句「點樣照亮本段」', `rvOpenPanel(${pid},&quot;allusion&quot;)`)}
      ${row('📊', '常被引用', d.n_xref_notes || 0,
            'top 連繫下面有一句「點解相關」',
            `rvOpenPanel(${pid},&quot;xref&quot;)`)}
      ${row('📑', '經文分段', n('segments'),
            '紫色 AI 分段標題就喺經文中間，一層一層往重點推進——閂咗呢個方塊就見到',
            'panelClose()')}

      <div class="note" style="margin-top:14px;display:flex;gap:10px;flex-wrap:wrap;align-items:center">
        <span class="mono">${esc(d.model || '')} · ${esc((d.created_at || '').slice(0, 10))}
          · 已有 ${d.hits || 1} 人查閱</span>
        ${d.stale ? `<span class="chip cand">第 ${d.prompt_ver} 版</span>` : ''}
        <span class="lnk" style="display:inline" onclick="aiFlag(${pid},this)">⚑ 呢段內容有問題</span>
        <a class="lnk" style="display:inline" href="/method/#ai" target="_blank"
           rel="noopener">📐 呢啲內容點驗證？</a>
      </div></div>${up}</div>`, '🤖 AI 點講');
}


// 原文字用專用字體標出，並且**每一次出現**都自動貼返中文翻譯。
// 翻譯嚟自 content.glossary（模型交嘅結構化欄位，已經驗證過每個字都喺本段原文材料入面）。
// ⚠️ 一定要喺 esc() 之後先做——直接對原文落 innerHTML 就係 XSS 缺口。
// 點解唔叫模型喺句入面直接寫「原文（中文）」：試過，同佢寫作習慣打交（佢會擺入「」引號、
// 寫成詞組、夾喺中文句中間），連續四次生成全部因為格式驗唔過而報廢。
// 而且逐次寫係做唔到嘅——同一個字第三、四次出現一樣要有得睇，只有 render 側做得到。
const GK_RE = /[\u0370-\u03ff\u1f00-\u1fff\u0590-\u05ff][\u0370-\u03ff\u1f00-\u1fff\u0590-\u05ff'’]*/g;
// gloss_index 由服務端計好（字形 → 中文），呢度純查表。
// 屈折形（υἱοὶ vs υἱῶν）要靠全經 Strong's 索引先對得返，個索引喺伺服器度，前端唔應該夾。
function aiGk(t, idx) {
  return esc(t).replace(GK_RE, w => {
    const zh = idx && idx[w];
    return `<span class="gk">${w}</span>` + (zh ? `<span class="gloss">（${esc(zh)}）</span>` : '');
  });
}

function aiRefLabel(r) {
  // AI 記錄存 {b,c,v}（語言中性），書卷名喺呢度先渲染——所以同一份記錄
  // 換個語言就係換個書卷名，唔使重生內容。⚠️ 唔可以寫死 bk.zh：
  // 英文 AI 內容嘅引用 chip 會全部出中文書卷名（2026-08-13 實測）。
  const bk = (typeof BKS !== 'undefined' ? BKS : []).find(x => x.no === r.b) || {};
  const en = (typeof LANG !== 'undefined' && LANG === 'en');
  const nm = (en ? (bk.en || bk.zh) : (bk.zh || bk.en)) || ('#' + r.b);
  return `${nm} ${r.c}:${r.v}`;
}
function aiGoRef(b, c, v) {
  if (typeof go === 'function') go(`#/study/${b}/${c}?v=${v}`);
}

async function aiFlag(pid, el) {
  el.textContent = '回報緊…';
  try {
    const r = await apiPost('/passage/ai/flag', { pid });
    el.textContent = r.pulled ? '✅ 已下架待覆核' : '✅ 已記錄，多謝';
  } catch (e) { el.textContent = '回報失敗'; }
}


// XR-2：連繫解釋。2026-08-12 起**唔再喺呢個面板生成**——收咗入 AI 點講嗰個 job
// （run_passage_ai 跑完 ai_generate 就順手叫 gen_link_notes）。
// 用家角度：同一段嘢冇理由要撳兩次密碼、等兩次。
// /api/passage/{pid}/notes 保留做手動補跑（舊記錄回填），但前端唔再有入口。


// ── 🎥 Project 172 極簡手繪純讀白電影（先英後廣東話口語 · 不配樂只讀白）──────────
async function openMovie(pid, panel) {
  const isEn = (typeof LANG !== 'undefined' && LANG === 'en');
  panel(`<div id="movhost"><div class="loading">${isEn ? 'Loading Bibleome Movie…' : '載入電影劇本與分鏡中…'}</div></div>`,
        isEn ? '🎥 Bibleome Movie' : '🎥 聖經電影（純讀白）');
  const host = () => document.getElementById('movhost');
  let d;
  try { d = await api(`/movie/passage/${pid}`); }
  catch (e) { if (host()) host().innerHTML = `<div class="warnbox">載入失敗：${esc(e.message)}</div>`; return; }
  if (!host()) return;
  if (!d.has_movie) {
    const skipNote = d.status === 'skipped'
      ? (isEn ? 'This passage is a genealogy, roster, or legal list and is intentionally skipped for narrative movie framing.'
              : '呢段屬家譜／名單／條例體裁，系統刻意唔強行虛構電影劇情。')
      : (isEn ? 'The voice-only bilingual storyboard for this passage is queued in the local-LLM pipeline.'
              : '呢段嘅第一身廣東話口語／英文純讀白電影劇本正排隊由本地模型生成中。');
    host().innerHTML = `<div class="aigen"><b>${isEn ? 'Movie not yet generated for this passage.' : '呢段電影尚未生成。'}</b>
      <p class="note" style="margin:6px 0 0">${skipNote}</p>
      <p class="note" style="margin:8px 0 0"><a class="lnk" href="/visual/">🏛 瀏覽 13 維聖經視覺參數庫 →</a> · <a class="lnk" href="/character_list/">👥 全聖經 3,054 人物庫 →</a></p></div>`;
    return;
  }
  let curL = isEn ? 'en' : 'zh';
  function renderMovie() {
    const sEn = d.script_en || {};
    const sZh = d.script_zh_hk || {};
    const title = (curL === 'en') ? (sEn.title_en || d.ref_en) : (sZh.title_zh_hk || d.ref_zh);
    const role = (curL === 'en') ? (sEn.narrator_role_en || '') : (sZh.narrator_role_zh_hk || '');
    const vUrl = (curL === 'en') ? d.video_url_en : d.video_url_zh;
    const enShots = sEn.shots || [];
    const zhShots = sZh.shots || [];
    const refs = d.locked_refs || [];

    const videoHtml = vUrl
      ? `<div style="border-radius:10px;overflow:hidden;background:#000;margin-bottom:12px">
           <video controls playsinline preload="metadata" src="${esc(vUrl)}" style="width:100%;display:block;max-height:55vh"></video>
         </div>`
      : `<div class="note" style="padding:8px 10px;border:1px solid var(--line);border-radius:8px;margin-bottom:10px">
           🎞 <b>${curL === 'en' ? '14-Domain Script & Storyboard Ready (Pending Post-OIA ComfyUI Render)' : '14 維電影劇本與分鏡已就緒（待 OIA 全完後雙機 ComfyUI 出片）'}</b><br>
           ${curL === 'en' ? 'Voice narration ONLY (no background music) · Pace: ' : '純人聲讀白（不配樂） · 語速節奏：'}${esc(String(sEn.cadence_wpm || 125))} WPM · ${esc(d.route_tier || 'story')}
         </div>`;

    const refsHtml = refs.length
      ? `<div style="margin:10px 0"><div class="note" style="margin-bottom:6px"><b>🎨 ${curL === 'en' ? 'Locked Style-1 Reference Plates' : '已鎖版風格 ① 人物／聖物定妝參考圖'}</b></div>
         <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:8px">` +
         refs.map(r => `<div style="border:1px solid var(--line);border-radius:8px;overflow:hidden;background:#f3efe4;text-align:center">
           <img src="${esc(r.image_path)}" alt="${esc(r.asset_key)}" style="width:100%;aspect-ratio:16/9;object-fit:cover;display:block">
           <div style="font-size:11px;padding:3px 4px;color:#222;font-weight:700">${esc(r.asset_key)}</div>
         </div>`).join('') + `</div></div>`
      : '';

    const shotsHtml = enShots.map((sh, i) => {
      const z = zhShots[i] || {};
      const narr = (curL === 'en') ? (sh.narration_en || '') : (z.narration_zh_hk || sh.narration_en || '');
      const dlgs = (curL === 'en')
        ? (sh.dialogue_en || []).map(x => `<div><b>${esc(x.speaker)}：</b>「${esc(x.line)}」</div>`).join('')
        : (z.dialogue_zh_hk || []).map(x => `<div><b>${esc(x.speaker_zh_hk)}：</b>「${esc(x.line_zh_hk)}」</div>`).join('');
      return `<div style="border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin-bottom:9px">
        <div style="display:flex;justify-content:space-between;gap:8px;font-size:12px;color:var(--muted);margin-bottom:5px">
          <b>Shot ${sh.shot_no} · ${esc(sh.shot_type)}</b>
          <span>${esc(String(sh.duration_sec||''))}s · 停頓 ${esc(String(sh.pause_after_sec||''))}s</span>
        </div>
        <div style="font-size:14.5px;line-height:1.6;margin-bottom:4px">🎙 ${esc(narr)}</div>
        ${dlgs ? `<div style="font-size:13.5px;padding-left:10px;border-left:2px solid var(--accent);margin:5px 0">${dlgs}</div>` : ''}
        <details style="margin-top:6px"><summary class="note" style="cursor:pointer">🧬 Style ① 純英文盲名分鏡 Prompt（VP_G5 0 CJK）</summary>
          <div style="font-family:monospace;font-size:11.5px;margin-top:5px;white-space:pre-wrap;opacity:.85">${esc(sh.visual_prompt_en || '')}</div>
        </details>
      </div>`;
    }).join('');

    host().innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
        <div><b style="font-size:16px">${esc(title)}</b><div class="note">${esc(d.ref_zh)} · ${esc(role)}</div></div>
        <div style="display:flex;gap:6px">
          <button class="btn ${curL==='zh'?'pri':''}" id="movBtnZh" type="button">廣東話口語</button>
          <button class="btn ${curL==='en'?'pri':''}" id="movBtnEn" type="button">English</button>
        </div>
      </div>
      ${videoHtml}
      ${refsHtml}
      ${shotsHtml}
      <div class="note" style="margin-top:8px">本地模型 <code>${esc(d.llm_model || 'qwen4-35b-a3b')}</code> 先英後粵生成 · CP_G1–G7 &amp; VP_G1–G5 雙守衛通過 · <a class="lnk" href="/visual/">13 維視覺參數庫</a></div>`;
    const bz = document.getElementById('movBtnZh');
    const be = document.getElementById('movBtnEn');
    if (bz) bz.onclick = () => { curL = 'zh'; renderMovie(); };
    if (be) be.onclick = () => { curL = 'en'; renderMovie(); };
  }
  renderMovie();
}
