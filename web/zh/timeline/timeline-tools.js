/* Project 157 Phase 2 (BTL6-BTL8): 8 Interactive Tools for Bibleome Timeline.
 * 100% locale-agnostic (all labels come from global CFG), zero CJK, zero external CDN dependencies.
 */

const TOOLS = {
  tlView: 'cards',        // 'cards' | 'gantt' | 'monarchy' | 'books'
  ganttMin: -1060,
  ganttMax: -580,
  ganttShowBooks: true,
  scrubYear: -722,
  booksData: null,
  bookCat: '',
  bookQ: '',
  monarchyData: null,
  monarchyModelLoaded: '',
  wheelMonth: 1,
  simYear: 30,
  simData: null,
  calMonths: [],
  calFeasts: [],
  // Study Lab state
  labReady: false,
  mapInst: null,
  mapEvents: [],
  mapIdx: 0,
  mapTimer: null,
  mapSpeedMs: 1400,
  mapMarkersLayer: null,
  mapTrailLayer: null,
  mapCurMarker: null,
  quizScope: 'all',
  quizItems: [],
  quizChecked: false,
  quizStreak: 0,
  quizRounds: 0,
  quizDragIdx: null,
};

function fmtYearShort(y) {
  return (y < 0 ? CFG.bc_fmt : CFG.ad_fmt).replace('{y}', Math.abs(y));
}

function histDiff(y1, y2) {
  if (y1 === y2) return 0;
  if (y1 < 0 && y2 > 0) return (y2 - y1) - 1;
  if (y1 > 0 && y2 < 0) return (y2 - y1) + 1;
  return y2 - y1;
}

/* ── View Mode Switcher inside Tab 1 ────────────────────────────────────── */
function setTimelineView(v) {
  TOOLS.tlView = v;
  document.querySelectorAll('.vbtn').forEach(b => b.classList.toggle('on', b.dataset.view === v));
  const fbar = document.getElementById('cardFilterBar');
  if (fbar) fbar.style.display = (v === 'cards') ? 'flex' : 'none';
  if (v === 'cards') {
    renderTimeline();
  } else if (v === 'gantt') {
    ensureBooksLoaded().then(() => renderGanttView());
  } else if (v === 'monarchy') {
    loadMonarchyRibbon();
  } else if (v === 'books') {
    ensureBooksLoaded().then(() => renderBooksView());
  }
}

async function ensureBooksLoaded() {
  if (TOOLS.booksData) return TOOLS.booksData;
  const r = await fetch(`/api/timeline/books?lang=${encodeURIComponent(CFG.api_lang)}`);
  TOOLS.booksData = await r.json();
  return TOOLS.booksData;
}

/* ── Tool #1: Zoomable Proportional 4-Track SVG Swimlane + Time Scrubber ── */
function setGanttWindow(yMin, yMax, defaultScrub) {
  TOOLS.ganttMin = yMin;
  TOOLS.ganttMax = yMax;
  if (defaultScrub != null) {
    TOOLS.scrubYear = defaultScrub;
  } else if (TOOLS.scrubYear < yMin || TOOLS.scrubYear > yMax) {
    TOOLS.scrubYear = Math.round((yMin + yMax) / 2) || 1;
  }
  renderGanttView();
}

function zoomGantt(factor) {
  const span = Math.max(40, TOOLS.ganttMax - TOOLS.ganttMin);
  const center = TOOLS.scrubYear;
  const newSpan = Math.min(3500, Math.max(40, Math.round(span * factor)));
  let nMin = Math.round(center - newSpan / 2);
  let nMax = nMin + newSpan;
  if (nMin < -3500) { nMin = -3500; nMax = nMin + newSpan; }
  if (nMax > 120) { nMax = 120; nMin = nMax - newSpan; }
  TOOLS.ganttMin = nMin;
  TOOLS.ganttMax = nMax;
  renderGanttView();
}

function panGantt(dir) {
  const step = Math.max(20, Math.round((TOOLS.ganttMax - TOOLS.ganttMin) * 0.28)) * dir;
  let nMin = TOOLS.ganttMin + step;
  let nMax = TOOLS.ganttMax + step;
  if (nMin < -3500) { nMax += (-3500 - nMin); nMin = -3500; }
  if (nMax > 120) { nMin -= (nMax - 120); nMax = 120; }
  TOOLS.ganttMin = nMin;
  TOOLS.ganttMax = nMax;
  if (TOOLS.scrubYear < nMin || TOOLS.scrubYear > nMax) {
    TOOLS.scrubYear = Math.round((nMin + nMax) / 2) || 1;
  }
  renderGanttView();
}

function toggleGanttBooks() {
  TOOLS.ganttShowBooks = !TOOLS.ganttShowBooks;
  renderGanttView();
}

function packRows(items, minGap) {
  const sorted = [...items].sort((a, b) => a.x0 - b.x0);
  const ends = [];
  const placed = [];
  for (const it of sorted) {
    let row = -1;
    for (let r = 0; r < ends.length; r++) {
      if (it.x0 >= ends[r] + minGap) { row = r; break; }
    }
    if (row === -1) { row = ends.length; ends.push(0); }
    ends[row] = Math.max(it.x1, it.x0 + it.labelW);
    placed.push({ ...it, row });
  }
  return { placed, rowCount: Math.max(1, ends.length) };
}

function renderGanttView() {
  const host = document.getElementById('timelineBody');
  const y0 = TOOLS.ganttMin;
  const y1 = TOOLS.ganttMax;
  const span = Math.max(1, y1 - y0);
  const svgW = 1040;
  const leftPad = 124;
  const rightPad = 24;
  const plotW = svgW - leftPad - rightPad;
  const xOf = y => leftPad + ((y - y0) / span) * plotW;

  const trackColors = {
    kings: '#b87814',
    prophets: '#6b46b8',
    empires: '#4b5563',
    events: '#1f5fa8',
    books: '#0f766e',
  };

  const lanes = ['kings', 'prophets', 'empires', 'events'];
  if (TOOLS.ganttShowBooks && TOOLS.booksData) lanes.push('books');

  const laneLayouts = [];
  let curY = 38;
  const rowH = 22;

  for (const lk of lanes) {
    let rawItems = [];
    if (lk === 'books') {
      rawItems = (TOOLS.booksData.books || [])
        .filter(b => b.year_end >= y0 && b.year_start <= y1)
        .map(b => {
          const cx0 = xOf(Math.max(y0, b.year_start));
          const cx1 = Math.max(cx0 + 8, xOf(Math.min(y1, b.year_end)));
          return {
            id: 'book_' + b.book_no,
            kind: 'book',
            osis: b.osis,
            ch: b.key_chapter,
            label: b.name,
            fullLabel: `${b.name} (${b.year_label})`,
            x0: cx0,
            x1: cx1,
            labelW: Math.min(110, Math.max(46, b.name.length * 8 + 12)),
            color: b.color || trackColors.books,
          };
        });
    } else {
      rawItems = STATE.events
        .filter(e => e.track === lk && e.year_end >= y0 && e.year_start <= y1)
        .map(e => {
          const cx0 = xOf(Math.max(y0, e.year_start));
          const cx1 = Math.max(cx0 + 9, xOf(Math.min(y1, e.year_end)));
          const shortTitle = e.title.split('（')[0].split(' (')[0].slice(0, 18);
          return {
            id: e.event_id,
            kind: 'event',
            label: shortTitle,
            fullLabel: `${e.title} (${e.year_label})`,
            x0: cx0,
            x1: cx1,
            labelW: Math.min(135, Math.max(54, shortTitle.length * 7.5 + 14)),
            color: e.is_anchor ? '#b87814' : trackColors[lk],
            isAnchor: e.is_anchor,
            shifted: !!e.delta_years,
          };
        });
    }
    const { placed, rowCount } = packRows(rawItems, 8);
    const laneH = Math.max(44, rowCount * rowH + 16);
    laneLayouts.push({ lk, yTop: curY, laneH, placed });
    curY += laneH + 8;
  }

  const svgH = curY + 12;

  // Compute clean tick marks
  const rawStep = span / 8;
  const niceSteps = [5, 10, 20, 25, 50, 100, 200, 250, 500];
  const tickStep = niceSteps.find(s => s >= rawStep) || 500;
  const firstTick = Math.ceil(y0 / tickStep) * tickStep;
  let ticksSvg = '';
  for (let ty = firstTick; ty <= y1; ty += tickStep) {
    if (ty === 0) continue;
    const tx = xOf(ty);
    ticksSvg += `<line x1="${tx}" y1="28" x2="${tx}" y2="${svgH - 8}" stroke="var(--bd)" stroke-dasharray="3,3" stroke-width="1"/>`;
    ticksSvg += `<text x="${tx}" y="20" text-anchor="middle" font-size="11" font-weight="700" fill="var(--mut)">${esc(fmtYearShort(ty))}</text>`;
  }

  let lanesSvg = '';
  for (const L of laneLayouts) {
    const meta = L.lk === 'books'
      ? { icon: '📚', name: CFG.tl_books_lane }
      : CFG.tracks[L.lk];
    lanesSvg += `<rect x="0" y="${L.yTop}" width="${svgW}" height="${L.laneH}" rx="8" fill="var(--canvas)" opacity="0.65"/>`;
    lanesSvg += `<text x="12" y="${L.yTop + 24}" font-size="12" font-weight="800" fill="var(--tx)">${meta.icon} ${esc(meta.name)}</text>`;
    lanesSvg += `<text x="12" y="${L.yTop + 39}" font-size="10.5" fill="var(--mut)">${L.placed.length}</text>`;
    for (const it of L.placed) {
      const by = L.yTop + 8 + it.row * rowH;
      const bw = Math.max(8, it.x1 - it.x0);
      const clickAttr = it.kind === 'book'
        ? `onclick="location.href='${refHref(it.osis, it.ch)}'"`
        : `onclick="openProof('${it.id}')"`;
      const strokeAttr = it.shifted ? 'stroke="#ea580c" stroke-width="1.8"' : (it.isAnchor ? 'stroke="#f59e0b" stroke-width="1.5"' : '');
      lanesSvg += `<g class="g-bar" style="cursor:pointer" ${clickAttr}>
        <title>${esc(it.fullLabel)}</title>
        <rect x="${it.x0.toFixed(1)}" y="${by}" width="${bw.toFixed(1)}" height="16" rx="4" fill="${it.color}" opacity="0.86" ${strokeAttr}/>
        <text x="${(it.x0 + 4).toFixed(1)}" y="${by + 11.5}" font-size="10.5" font-weight="700" fill="${bw > 56 ? '#fff' : 'var(--tx)'}" dx="${bw > 56 ? 0 : bw + 2}">${esc(it.label)}</text>
      </g>`;
    }
  }

  const scX = xOf(Math.max(y0, Math.min(y1, TOOLS.scrubYear)));
  const scrubSvg = `
    <line id="scrubLine" x1="${scX.toFixed(1)}" y1="24" x2="${scX.toFixed(1)}" y2="${svgH - 4}" stroke="#dc2626" stroke-width="2.2"/>
    <polygon id="scrubTri" points="${(scX - 6).toFixed(1)},22 ${(scX + 6).toFixed(1)},22 ${scX.toFixed(1)},30" fill="#dc2626"/>
  `;

  const presets = [
    [-2200, 100, -1000, CFG.g_pre_all],
    [-1500, -1000, -1446, CFG.g_pre_exodus],
    [-1060, -580, -722, CFG.g_pre_monarchy],
    [-620, -380, -539, CFG.g_pre_exile],
    [-10, 105, 30, CFG.g_pre_nt],
  ];

  host.innerHTML = `
    <div class="tool-box">
      <div class="tool-hd">
        <div>
          <h3 style="margin:0;font-size:15.5px">${esc(CFG.g_title)}</h3>
          <div style="font-size:12.5px;color:var(--mut);margin-top:2px">${esc(CFG.g_sub)}</div>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <button class="pill" onclick="panGantt(-1)">←</button>
          <button class="pill" onclick="zoomGantt(0.6)">＋ ${esc(CFG.g_zoom_in)}</button>
          <button class="pill" onclick="zoomGantt(1.6)">－ ${esc(CFG.g_zoom_out)}</button>
          <button class="pill" onclick="panGantt(1)">→</button>
          <button class="pill ${TOOLS.ganttShowBooks ? 'on' : ''}" onclick="toggleGanttBooks()">📚 ${esc(CFG.g_toggle_books)}</button>
        </div>
      </div>
      <div class="pill-row" style="margin-bottom:10px">
        ${presets.map(p => `<button class="pill ${(y0 === p[0] && y1 === p[1]) ? 'on' : ''}" onclick="setGanttWindow(${p[0]},${p[1]},${p[2]})">${esc(p[3])}</button>`).join('')}
      </div>
      <div class="scrub-bar">
        <span style="font-size:12.5px;font-weight:800;color:#dc2626;white-space:nowrap">📍 ${esc(CFG.g_scrubber_lbl)}: <span id="scrubValLbl">${esc(fmtYearShort(TOOLS.scrubYear))}</span></span>
        <input id="scrubRange" type="range" min="${y0}" max="${y1}" value="${Math.max(y0, Math.min(y1, TOOLS.scrubYear))}" oninput="onScrubYear(this.value)" style="flex:1;accent-color:#dc2626">
        <span style="font-size:11.5px;color:var(--mut);white-space:nowrap">${esc(fmtYearShort(y0))} → ${esc(fmtYearShort(y1))}</span>
      </div>
      <div class="svg-wrap">
        <svg id="ganttSvg" viewBox="0 0 ${svgW} ${svgH}" width="100%" style="min-width:820px;display:block;cursor:crosshair" onclick="onGanttSvgClick(event,${y0},${y1},${leftPad},${plotW})">
          ${ticksSvg}
          ${lanesSvg}
          ${scrubSvg}
        </svg>
      </div>
      <div id="scrubSnapshot" class="scrub-snap"></div>
    </div>
  `;
  renderScrubSnapshot();
}

function onGanttSvgClick(ev, y0, y1, leftPad, plotW) {
  if (ev.target.closest('.g-bar')) return;
  const svg = document.getElementById('ganttSvg');
  if (!svg) return;
  const rect = svg.getBoundingClientRect();
  const relX = ((ev.clientX - rect.left) / rect.width) * 1040;
  if (relX < leftPad || relX > leftPad + plotW) return;
  let yr = Math.round(y0 + ((relX - leftPad) / plotW) * (y1 - y0));
  if (yr === 0) yr = 1;
  onScrubYear(yr);
  const rng = document.getElementById('scrubRange');
  if (rng) rng.value = yr;
}

function onScrubYear(val) {
  let y = parseInt(val, 10);
  if (isNaN(y) || y === 0) y = 1;
  TOOLS.scrubYear = y;
  const lbl = document.getElementById('scrubValLbl');
  if (lbl) lbl.textContent = fmtYearShort(y);
  const span = Math.max(1, TOOLS.ganttMax - TOOLS.ganttMin);
  const x = 124 + ((y - TOOLS.ganttMin) / span) * (1040 - 124 - 24);
  const ln = document.getElementById('scrubLine');
  const tr = document.getElementById('scrubTri');
  if (ln) { ln.setAttribute('x1', x.toFixed(1)); ln.setAttribute('x2', x.toFixed(1)); }
  if (tr) tr.setAttribute('points', `${(x - 6).toFixed(1)},22 ${(x + 6).toFixed(1)},22 ${x.toFixed(1)},30`);
  renderScrubSnapshot();
}

function renderScrubSnapshot() {
  const box = document.getElementById('scrubSnapshot');
  if (!box) return;
  const y = TOOLS.scrubYear;
  const active = STATE.events.filter(e => e.year_start <= y + 2 && e.year_end >= y - 2);
  const activeBooks = (TOOLS.booksData && TOOLS.booksData.books || []).filter(b => b.year_start <= y + 2 && b.year_end >= y - 2);

  if (!active.length && !activeBooks.length) {
    box.innerHTML = `<div style="font-size:13px;color:var(--mut)">${esc(CFG.g_snap_empty.replace('{y}', fmtYearShort(y)))}</div>`;
    return;
  }
  const evChips = active.map(e => {
    const tm = CFG.tracks[e.track];
    return `<button class="snap-chip t-${e.track}" onclick="openProof('${e.event_id}')">${tm.icon} <b>${esc(e.title)}</b> <span style="opacity:.75">(${esc(e.year_label)})</span></button>`;
  }).join('');
  const bkChips = activeBooks.map(b =>
    `<a class="snap-chip" style="border-left:3px solid ${b.color};text-decoration:none" href="${refHref(b.osis, b.key_chapter)}">📖 <b>${esc(b.name)}</b> <span style="opacity:.75">(${esc(b.year_label)})</span></a>`
  ).join('');

  box.innerHTML = `
    <div style="font-size:13px;font-weight:800;margin-bottom:8px">🔍 ${esc(CFG.g_snap_hd.replace('{y}', fmtYearShort(y)).replace('{n}', active.length + activeBooks.length))}</div>
    <div class="snap-grid">${evChips}${bkChips}</div>
  `;
}

/* ── Tool #2: Divided Monarchy Synchronism & Co-regency Ribbon ──────────── */
async function loadMonarchyRibbon() {
  const host = document.getElementById('timelineBody');
  if (!TOOLS.monarchyData || TOOLS.monarchyModelLoaded !== STATE.models.monarchy) {
    host.innerHTML = `<div class="card">${esc(CFG.loading)}</div>`;
    const r = await fetch(`/api/timeline/monarchy-ribbon?lang=${encodeURIComponent(CFG.api_lang)}&monarchy=${encodeURIComponent(STATE.models.monarchy)}`);
    TOOLS.monarchyData = await r.json();
    TOOLS.monarchyModelLoaded = STATE.models.monarchy;
  }
  renderMonarchyRibbon();
}

function renderMonarchyRibbon() {
  const host = document.getElementById('timelineBody');
  const d = TOOLS.monarchyData;
  if (!d) return;
  const y0 = d.min_year - 5;
  const y1 = d.max_year + 5;
  const span = Math.max(1, y1 - y0);
  const svgW = 1080;
  const leftPad = 115;
  const rightPad = 24;
  const plotW = svgW - leftPad - rightPad;
  const xOf = y => leftPad + ((y - y0) / span) * plotW;

  const isUssher = d.monarchy === 'ussher';

  // Build alternating sub-rows so co-regent kings never visually collide
  const drawKingdom = (list, yBase, colorA, colorB) => {
    let out = '';
    list.forEach((k, idx) => {
      const subRow = idx % 2;
      const x0 = xOf(k.year_start);
      const x1 = Math.max(x0 + 10, xOf(k.year_end));
      const y = yBase + subRow * 24;
      const fill = subRow === 0 ? colorA : colorB;
      out += `<g class="g-bar" style="cursor:pointer" onclick="openProof('${k.event_id}')">
        <title>${esc(k.name)} (${esc(k.year_label)} · ${esc(k.reign_bible)})\n${esc(k.sync_note)}</title>
        <rect x="${x0.toFixed(1)}" y="${y}" width="${(x1 - x0).toFixed(1)}" height="20" rx="4" fill="${fill}" opacity="0.9"/>
        <text x="${(x0 + 3).toFixed(1)}" y="${y + 13.5}" font-size="10" font-weight="700" fill="${(x1 - x0) > 34 ? '#fff' : 'var(--tx)'}" dx="${(x1 - x0) > 34 ? 0 : (x1 - x0) + 1}">${esc(k.short_name)}</text>
      </g>`;
    });
    return out;
  };

  // Year ticks every 25 years
  let ticks = '';
  const firstT = Math.ceil(y0 / 25) * 25;
  for (let ty = firstT; ty <= y1; ty += 25) {
    const tx = xOf(ty);
    ticks += `<line x1="${tx.toFixed(1)}" y1="26" x2="${tx.toFixed(1)}" y2="255" stroke="var(--bd)" stroke-dasharray="3,3"/>`;
    ticks += `<text x="${tx.toFixed(1)}" y="18" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--mut)">${esc(fmtYearShort(ty))}</text>`;
  }

  // Co-regency highlight bands (visible in Thiele mode!)
  let coregSvg = '';
  for (const cr of (d.coregencies || [])) {
    const cx0 = xOf(cr.start);
    const cx1 = Math.max(cx0 + 4, xOf(cr.end));
    const cy = cr.kingdom === 'israel' ? 36 : 166;
    coregSvg += `<rect x="${cx0.toFixed(1)}" y="${cy}" width="${(cx1 - cx0).toFixed(1)}" height="54" rx="4" fill="#f59e0b" opacity="0.24" stroke="#d97706" stroke-dasharray="3,2">
      <title>${esc(cr.label)} — ${esc(cr.note)}</title>
    </rect>`;
  }

  // Scripture Synchronism vertical connectors connecting Israel <-> Judah
  let syncSvg = '';
  (d.synchronisms || []).forEach((s, sIdx) => {
    const sx = xOf(s.year);
    syncSvg += `<g style="cursor:pointer" onclick="showMonarchyNoteByIdx(${sIdx})">
      <title>${esc(s.ref)} (${esc(s.year_label)}): ${esc(s.text)}</title>
      <line x1="${sx.toFixed(1)}" y1="90" x2="${sx.toFixed(1)}" y2="168" stroke="#dc2626" stroke-width="2" stroke-dasharray="4,2"/>
      <circle cx="${sx.toFixed(1)}" cy="90" r="4" fill="#dc2626"/>
      <circle cx="${sx.toFixed(1)}" cy="168" r="4" fill="#dc2626"/>
      <rect x="${(sx - 30).toFixed(1)}" y="118" width="60" height="18" rx="9" fill="var(--card)" stroke="#dc2626"/>
      <text x="${sx.toFixed(1)}" y="130.5" text-anchor="middle" font-size="9.5" font-weight="800" fill="#dc2626">${esc(fmtYearShort(s.year))}</text>
    </g>`;
  });

  const st = d.stats;
  const coregCards = (d.coregencies || []).map(cr =>
    `<div class="card" style="padding:10px 12px;border-left:3px solid #d97706">
      <div style="font-size:12.5px;font-weight:800;color:var(--gold)">⚡ ${esc(cr.label)}</div>
      <div style="font-size:12px;color:var(--mut);margin-top:3px;line-height:1.5">${esc(cr.note)}</div>
    </div>`
  ).join('');

  host.innerHTML = `
    <div class="tool-box">
      <div class="tool-hd">
        <div>
          <h3 style="margin:0;font-size:15.5px">${esc(CFG.m_title)}</h3>
          <div style="font-size:12.5px;color:var(--mut);margin-top:2px">${esc(CFG.m_sub)}</div>
        </div>
        <div style="display:flex;gap:6px">
          <button class="mbtn ${!isUssher ? 'on' : ''}" onclick="setModel('monarchy','thiele')">Thiele (931–586 BC)</button>
          <button class="mbtn ${isUssher ? 'on' : ''}" onclick="setModel('monarchy','ussher')">Ussher (975–588 BC)</button>
        </div>
      </div>

      <div class="m-stats">
        <div class="m-stat"><b>${esc(CFG.m_north)}</b>: ${st.israel_count} · ${esc(CFG.m_raw_sum)} ${Math.round(st.israel_raw_sum)}y vs ${esc(CFG.m_actual)} ${st.israel_actual_span}y</div>
        <div class="m-stat"><b>${esc(CFG.m_south)}</b>: ${st.judah_count} · ${esc(CFG.m_raw_sum)} ${Math.round(st.judah_raw_sum)}y vs ${esc(CFG.m_actual)} ${st.judah_actual_span}y</div>
        <div class="m-stat" style="border-color:var(--gold);color:var(--gold)"><b>${esc(CFG.m_coregs)}</b>: ${st.coregency_count}</div>
      </div>

      <div class="svg-wrap">
        <svg viewBox="0 0 ${svgW} 260" width="100%" style="min-width:860px;display:block">
          ${ticks}
          <rect x="0" y="34" width="${svgW}" height="58" rx="8" fill="var(--pri-bg)" opacity="0.5"/>
          <text x="10" y="58" font-size="12" font-weight="800" fill="var(--pri)">👑 ${esc(CFG.m_north)}</text>
          <text x="10" y="74" font-size="10.5" fill="var(--mut)">(${st.israel_count})</text>
          <rect x="0" y="164" width="${svgW}" height="58" rx="8" fill="var(--gold-bg)" opacity="0.55"/>
          <text x="10" y="188" font-size="12" font-weight="800" fill="var(--gold)">🦁 ${esc(CFG.m_south)}</text>
          <text x="10" y="204" font-size="10.5" fill="var(--mut)">(${st.judah_count})</text>
          ${coregSvg}
          ${drawKingdom(d.israel, 40, '#1f5fa8', '#3b82f6')}
          ${drawKingdom(d.judah, 170, '#b87814', '#d97706')}
          ${syncSvg}
        </svg>
      </div>

      <div id="monarchySyncBox" class="scrub-snap" style="margin-top:10px">
        <div style="font-size:12.5px;font-weight:800;margin-bottom:6px">🔗 ${esc(CFG.m_sync_hd)}</div>
        <div class="snap-grid">
          ${(d.synchronisms || []).map((s, sIdx) => `<button class="snap-chip" style="border-left:3px solid #dc2626" onclick="showMonarchyNoteByIdx(${sIdx})"><b>${esc(s.year_label)}</b> · ${esc(s.ref)}</button>`).join('')}
        </div>
        <div id="monarchyNoteDetail" style="margin-top:8px;font-size:13px;color:var(--tx)"></div>
      </div>

      ${coregCards ? `<h4 style="margin:14px 0 8px;font-size:14px">⚡ ${esc(CFG.m_coreg_hd)}</h4><div class="grid2">${coregCards}</div>` : `<div class="kv" style="margin-top:12px;color:var(--mut)">${esc(CFG.m_ussher_note)}</div>`}
    </div>
  `;
}

function showMonarchyNoteByIdx(idx) {
  const s = (TOOLS.monarchyData?.synchronisms || [])[idx];
  const el = document.getElementById('monarchyNoteDetail');
  if (el && s) el.innerHTML = `<span class="yr anc">${esc(s.year_label)}</span> <b>${esc(s.ref)}</b> — ${esc(s.text)}`;
}

/* ── Tool #3: 66 Canonical Books Historical Overlay ─────────────────────── */
function setBookCat(c) { TOOLS.bookCat = c; renderBooksView(); }
function onBookSearch(v) { TOOLS.bookQ = v.trim().toLowerCase(); renderBooksView(); }

function renderBooksView() {
  const host = document.getElementById('timelineBody');
  const d = TOOLS.booksData;
  if (!d) return;
  const list = (d.books || []).filter(b => {
    if (TOOLS.bookCat && b.category !== TOOLS.bookCat) return false;
    if (TOOLS.bookQ) {
      const hay = `${b.name} ${b.osis} ${b.context} ${b.category_label}`.toLowerCase();
      if (!hay.includes(TOOLS.bookQ)) return false;
    }
    return true;
  });

  const catPills = `<button class="pill ${!TOOLS.bookCat ? 'on' : ''}" onclick="setBookCat('')">${esc(CFG.bk_all)} (66)</button>` +
    (d.categories || []).map(c =>
      `<button class="pill ${TOOLS.bookCat === c.key ? 'on' : ''}" style="${TOOLS.bookCat === c.key ? '' : 'border-left:3px solid ' + c.color}" onclick="setBookCat('${c.key}')">${esc(c.label)}</button>`
    ).join('');

  const cards = list.map(b => `
    <div class="card" style="border-left:4px solid ${b.color};padding:12px 14px">
      <div class="card-top">
        <span class="yr">${esc(b.year_label)}</span>
        <span class="sub-tag" style="color:${b.color};border-color:${b.color}">${esc(b.category_label)}</span>
      </div>
      <div class="ev-title" style="font-size:15px">${b.book_no}. ${esc(b.name)}</div>
      <div class="kv" style="color:var(--mut);margin:5px 0 9px">${esc(b.context)}</div>
      <div class="chip-list">
        <a class="chip" href="${refHref(b.osis, b.key_chapter)}">${esc(CFG.btn_oia)} (${esc(b.osis)} ${b.key_chapter})</a>
        <button class="chip" style="cursor:pointer" onclick="jumpBookToGantt(${b.year_start},${b.year_end})">📏 ${esc(CFG.bk_jump_gantt)}</button>
      </div>
    </div>
  `).join('');

  host.innerHTML = `
    <div class="tool-box">
      <div class="tool-hd">
        <div>
          <h3 style="margin:0;font-size:15.5px">${esc(CFG.bk_title)}</h3>
          <div style="font-size:12.5px;color:var(--mut);margin-top:2px">${esc(CFG.bk_sub)}</div>
        </div>
        <input class="search-in" style="max-width:260px" value="${esc(TOOLS.bookQ)}" placeholder="${esc(CFG.bk_search_ph)}" oninput="onBookSearch(this.value)">
      </div>
      <div class="pill-row" style="margin-bottom:12px">${catPills}</div>
      <div class="grid3">${cards || `<div class="card">${esc(CFG.empty)}</div>`}</div>
    </div>
  `;
}

function jumpBookToGantt(y0, y1) {
  const mid = Math.round((y0 + y1) / 2) || 1;
  const pad = Math.max(40, Math.round((y1 - y0) * 1.5));
  TOOLS.ganttShowBooks = true;
  setGanttWindow(Math.max(-3500, y0 - pad), Math.min(120, y1 + pad), mid);
  setTimelineView('gantt');
}

/* ── Tool #4: Interactive SVG Hebrew Lunisolar Calendar Wheel ───────────── */
function polarPt(cx, cy, r, deg) {
  const rad = (deg - 90) * Math.PI / 180;
  return [cx + r * Math.cos(rad), cy + r * Math.sin(rad)];
}

function ringArcPath(cx, cy, rIn, rOut, a0, a1) {
  const [x1, y1] = polarPt(cx, cy, rOut, a0);
  const [x2, y2] = polarPt(cx, cy, rOut, a1);
  const [x3, y3] = polarPt(cx, cy, rIn, a1);
  const [x4, y4] = polarPt(cx, cy, rIn, a0);
  return `M${x1.toFixed(1)},${y1.toFixed(1)} A${rOut},${rOut} 0 0,1 ${x2.toFixed(1)},${y2.toFixed(1)} L${x3.toFixed(1)},${y3.toFixed(1)} A${rIn},${rIn} 0 0,0 ${x4.toFixed(1)},${y4.toFixed(1)} Z`;
}

function buildCalendarWheelHtml(months) {
  TOOLS.calMonths = months || [];
  const cx = 210, cy = 210;
  // Seasonal colors: Nisan-Sivan Spring Harvest, Tammuz-Elul Dry Summer/Grapes, Tishri-Cheshvan Autumn Rain/Olives, Kislev-Adar Winter Rain
  const mColors = [
    '#15803d', '#16a34a', '#22c55e',
    '#ca8a04', '#d97706', '#ea580c',
    '#b45309', '#92400e', '#1d4ed8',
    '#1e40af', '#2563eb', '#0284c7'
  ];

  let wedges = '';
  months.forEach((m, i) => {
    const a0 = i * 30;
    const a1 = a0 + 30;
    const mid = a0 + 15;
    const sel = m.month_no === TOOLS.wheelMonth;
    const col = mColors[i % 12];
    const outerP = ringArcPath(cx, cy, 152, 198, a0 + 0.6, a1 - 0.6);
    const midP = ringArcPath(cx, cy, 98, 150, a0 + 0.6, a1 - 0.6);
    const innerP = ringArcPath(cx, cy, 58, 96, a0 + 0.6, a1 - 0.6);
    const [gx, gy] = polarPt(cx, cy, 175, mid);
    const [mx, my] = polarPt(cx, cy, 124, mid);
    const [fx, fy] = polarPt(cx, cy, 77, mid);
    const shortM = m.name.split('（')[0].split(' (')[0].slice(0, 7);
    const hasFeast = (m.feasts || []).length > 0;

    wedges += `<g class="w-slice" style="cursor:pointer" onclick="selectWheelMonth(${m.month_no})">
      <path d="${outerP}" fill="var(--canvas)" stroke="${sel ? '#dc2626' : 'var(--bd)'}" stroke-width="${sel ? 2.4 : 1}"/>
      <text x="${gx.toFixed(1)}" y="${(gy + 3.5).toFixed(1)}" text-anchor="middle" font-size="9.2" font-weight="700" fill="var(--mut)">${esc(m.gregorian)}</text>
      <path d="${midP}" fill="${col}" opacity="${sel ? 1 : 0.78}" stroke="${sel ? '#dc2626' : '#fff'}" stroke-width="${sel ? 2.4 : 1}"/>
      <text x="${mx.toFixed(1)}" y="${(my - 2).toFixed(1)}" text-anchor="middle" font-size="10.2" font-weight="800" fill="#fff">${esc(shortM)}</text>
      <text x="${mx.toFixed(1)}" y="${(my + 10).toFixed(1)}" text-anchor="middle" font-size="9" fill="#fff" opacity="0.9">${m.month_no}</text>
      <path d="${innerP}" fill="${hasFeast ? 'var(--gold-bg)' : 'var(--card)'}" stroke="${sel ? '#dc2626' : 'var(--bd)'}" stroke-width="${sel ? 2 : 0.8}"/>
      <text x="${fx.toFixed(1)}" y="${(fy + 4).toFixed(1)}" text-anchor="middle" font-size="11.5">${hasFeast ? '🎺' : '·'}</text>
    </g>`;
  });

  return `
    <div class="wheel-grid">
      <div style="display:flex;flex-direction:column;align-items:center">
        <svg viewBox="0 0 420 420" width="370" height="370" style="max-width:100%;height:auto">
          ${wedges}
          <circle cx="${cx}" cy="${cy}" r="55" fill="var(--card)" stroke="var(--gold)" stroke-width="2"/>
          <text x="${cx}" y="${cy - 8}" text-anchor="middle" font-size="12" font-weight="800" fill="var(--gold)">${esc(CFG.wh_center_1)}</text>
          <text x="${cx}" y="${cy + 10}" text-anchor="middle" font-size="10.5" fill="var(--mut)">${esc(CFG.wh_center_2)}</text>
          <text x="${cx}" y="${cy + 25}" text-anchor="middle" font-size="9.5" fill="var(--mut)">${esc(CFG.wh_center_3)}</text>
        </svg>
      </div>
      <div id="wheelDetailBox"></div>
    </div>
  `;
}

function selectWheelMonth(mNo) {
  TOOLS.wheelMonth = mNo;
  const wheelHost = document.getElementById('wheelHost');
  if (wheelHost) wheelHost.innerHTML = buildCalendarWheelHtml(TOOLS.calMonths);
  renderWheelDetail();
}

function renderWheelDetail() {
  const box = document.getElementById('wheelDetailBox');
  if (!box) return;
  const m = TOOLS.calMonths.find(x => x.month_no === TOOLS.wheelMonth) || TOOLS.calMonths[0];
  if (!m) return;
  const fChips = (m.feasts || []).map(f => `<span class="chip gold">🎺 ${esc(f)}</span>`).join('');
  const rChips = (m.refs || []).map(r => `<a class="chip" href="${refHref(r.osis, r.c)}">📖 ${esc(r.label)}</a>`).join('');
  box.innerHTML = `
    <div class="card" style="border-left:4px solid var(--gold);height:100%">
      <div class="card-top">
        <span class="yr anc">${esc(CFG.cal_rel.replace('{n}', m.month_no))} · ${esc(CFG.cal_civil.replace('{n}', m.civil_no))}</span>
        <span class="heb" style="font-size:18px">${esc(m.hebrew)}</span>
      </div>
      <h3 style="margin:6px 0 4px;font-size:19px">${esc(m.name)}</h3>
      <div class="kv"><b>📅 ${esc(CFG.wh_greg)}:</b> ${esc(m.gregorian)} (${m.days} d)</div>
      <div class="kv" style="color:var(--ok);font-weight:700">🌾 ${esc(m.season)}</div>
      ${fChips ? `<div class="chip-list" style="margin:8px 0">${fChips}</div>` : ''}
      <div class="kv" style="margin-top:8px;color:var(--tx)">${esc(m.events)}</div>
      <div class="chip-list" style="margin-top:10px">${rChips}</div>
    </div>
  `;
}

/* ── Tool #5: Arbitrary-Year Passover & Lunar Phase Simulator ───────────── */
function buildMoonSvg(ageDays, illumPct) {
  // ageDays in [0, 29.53]: 0=new, 14.76=full
  const syn = 29.530588853;
  const phase = (ageDays % syn) / syn; // 0..1
  // Simple crisp astronomical SVG disk: full gold circle + dynamic shadow ellipse
  const r = 34, cx = 42, cy = 42;
  const isFull = illumPct >= 95;
  let shadow = '';
  if (!isFull) {
    const k = Math.cos(phase * 2 * Math.PI); // +1 new, 0 quarter, -1 full
    const rx = Math.abs(k) * r;
    const waxing = phase < 0.5;
    const sweep1 = waxing ? 0 : 1;
    const sweep2 = (k > 0) ? (waxing ? 1 : 0) : (waxing ? 0 : 1);
    shadow = `<path d="M${cx},${cy - r} A${r},${r} 0 0,${sweep1} ${cx},${cy + r} A${rx.toFixed(1)},${r} 0 0,${sweep2} ${cx},${cy - r} Z" fill="#1e293b" opacity="0.88"/>`;
  }
  return `<svg viewBox="0 0 84 84" width="76" height="76">
    <circle cx="${cx}" cy="${cy}" r="${r + 2}" fill="none" stroke="var(--gold)" stroke-width="1.5" opacity="0.5"/>
    <circle cx="${cx}" cy="${cy}" r="${r}" fill="#fde68a"/>
    <circle cx="${cx - 10}" cy="${cy - 8}" r="6" fill="#f59e0b" opacity="0.22"/>
    <circle cx="${cx + 11}" cy="${cy + 7}" r="9" fill="#f59e0b" opacity="0.18"/>
    ${shadow}
  </svg>`;
}

async function runPassoverSim(yr) {
  const y = parseInt(yr, 10);
  if (isNaN(y) || y === 0 || y < -4000 || y > 2500) return;
  TOOLS.simYear = y;
  const inp = document.getElementById('simYearIn');
  if (inp) inp.value = y;
  const r = await fetch(`/api/calendar/simulate?year=${y}&lang=${encodeURIComponent(CFG.api_lang)}`);
  if (!r.ok) return;
  TOOLS.simData = await r.json();
  renderPassoverSim();
}

function renderPassoverSim() {
  const box = document.getElementById('simResultBox');
  if (!box || !TOOLS.simData) return;
  const s = TOOLS.simData.simulation;
  const pilate = TOOLS.simData.pilate_years || [];
  const pilateBtns = pilate.map(p => {
    const active = p.year === s.year;
    return `<button class="pilate-cell ${p.is_friday ? 'fri' : ''} ${active ? 'cur' : ''}" onclick="runPassoverSim(${p.year})">
      <div style="font-weight:800;font-size:12px">AD ${p.year}</div>
      <div style="font-size:10.5px">${p.nisan14_month}/${p.nisan14_day}</div>
      <div style="font-size:10.5px;font-weight:700">${esc(p.weekday.slice(0, 3))}${p.is_friday ? ' ✓' : ''}</div>
    </button>`;
  }).join('');

  box.innerHTML = `
    <div class="sim-card">
      <div style="display:flex;gap:14px;align-items:center;flex-wrap:wrap">
        ${buildMoonSvg(s.lunar_age_days, s.illumination_pct)}
        <div style="flex:1;min-width:220px">
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <span class="yr anc" style="font-size:13px">${esc(s.nisan14_label)}</span>
            <span class="chip ${s.is_friday ? 'ok' : ''}">${esc(s.weekday)}${s.is_friday ? ' ✓' : ''}</span>
            <span class="chip gold">🌕 ${s.illumination_pct}% (${s.lunar_age_days} d)</span>
            <span class="chip">${s.has_adar_ii_leap_month ? esc(CFG.sim_leap_yes) : esc(CFG.sim_leap_no)} (${s.metonic_cycle_year}/19)</span>
          </div>
          <div class="kv" style="margin-top:6px"><b>${esc(CFG.sim_nisan1)}:</b> ${esc(s.nisan1_label)} · <b>${esc(CFG.sim_heb_yr)}:</b> AM ${s.hebrew_year}</div>
          ${s.pilate_note ? `<div class="kv" style="margin-top:4px;font-weight:700;color:${s.is_friday ? 'var(--ok)' : 'var(--mut)'}">${esc(s.pilate_note)}</div>` : ''}
        </div>
      </div>
      <div style="margin-top:12px;font-size:12px;font-weight:800;color:var(--mut)">${esc(CFG.sim_pilate_hd)}</div>
      <div class="pilate-strip">${pilateBtns}</div>
    </div>
  `;
}

/* ── Tab 3: Interactive Study Lab (Tools #6, #7, #8) ────────────────────── */
function initStudyLab() {
  TOOLS.labReady = true;
  const host = document.getElementById('labBody');
  host.innerHTML = `
    <section class="tool-box" id="spanCalcBox"></section>
    <section class="tool-box" id="mapPlayBox" style="margin-top:16px"></section>
    <section class="tool-box" id="quizBox" style="margin-top:16px"></section>
  `;
  renderSpanCalc();
  renderMapPlayBox();
  startQuiz('all');
}

/* ── Tool #6: Two-Point Time Distance & Contemporary Overlap Calculator ─── */
function renderSpanCalc() {
  const box = document.getElementById('spanCalcBox');
  if (!box || !STATE.events.length) return;
  const opts = STATE.events.map(e => `<option value="${e.event_id}">${esc(e.title)} (${esc(e.year_label)})</option>`).join('');
  const presets = [
    ['k_moses', 'k_david', CFG.sc_p1],
    ['p_daniel', 'p_ezekiel', CFG.sc_p2],
    ['ev_esther', 'k_nehemiah', CFG.sc_p3],
    ['p_elijah', 'p_isaiah', CFG.sc_p4],
  ];
  box.innerHTML = `
    <div class="tool-hd">
      <div>
        <h3 style="margin:0;font-size:15.5px">${esc(CFG.sc_title)}</h3>
        <div style="font-size:12.5px;color:var(--mut);margin-top:2px">${esc(CFG.sc_sub)}</div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        ${presets.map(p => `<button class="pill" onclick="setSpanPreset('${p[0]}','${p[1]}')">${esc(p[2])}</button>`).join('')}
      </div>
    </div>
    <div class="grid2" style="margin-bottom:10px">
      <label style="font-size:12.5px;font-weight:700">${esc(CFG.sc_lbl_a)}<select id="spanSelA" class="sel-in" onchange="calcTwoPoints()">${opts}</select></label>
      <label style="font-size:12.5px;font-weight:700">${esc(CFG.sc_lbl_b)}<select id="spanSelB" class="sel-in" onchange="calcTwoPoints()">${opts}</select></label>
    </div>
    <div id="spanResult"></div>
  `;
  setSpanPreset('p_daniel', 'p_ezekiel');
}

function setSpanPreset(idA, idB) {
  const a = document.getElementById('spanSelA');
  const b = document.getElementById('spanSelB');
  if (!a || !b) return;
  if (STATE.events.some(e => e.event_id === idA)) a.value = idA;
  if (STATE.events.some(e => e.event_id === idB)) b.value = idB;
  calcTwoPoints();
}

function calcTwoPoints() {
  const aId = document.getElementById('spanSelA')?.value;
  const bId = document.getElementById('spanSelB')?.value;
  const res = document.getElementById('spanResult');
  if (!res) return;
  const evA = STATE.events.find(e => e.event_id === aId);
  const evB = STATE.events.find(e => e.event_id === bId);
  if (!evA || !evB) return;

  const [first, second] = evA.year_start <= evB.year_start ? [evA, evB] : [evB, evA];
  const startGap = Math.abs(histDiff(first.year_start, second.year_start));
  const ovStart = Math.max(first.year_start, second.year_start);
  const ovEnd = Math.min(first.year_end, second.year_end);
  const overlap = ovEnd >= ovStart;
  const overlapYrs = overlap ? Math.abs(histDiff(ovStart, ovEnd)) + 1 : 0;
  const sepGap = overlap ? 0 : Math.abs(histDiff(first.year_end, second.year_start));

  const anchorsBetween = (STATE.meta?.anchors || []).filter(a => a.year_num >= first.year_start && a.year_num <= second.year_end).slice(0, 6);

  res.innerHTML = `
    <div class="scrub-snap">
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
        <span class="yr anc" style="font-size:13px">${esc(CFG.sc_start_gap.replace('{n}', startGap))}</span>
        ${overlap
          ? `<span class="chip ok" style="font-size:12.5px">🤝 ${esc(CFG.sc_overlap_yes.replace('{n}', overlapYrs).replace('{a}', fmtYearShort(ovStart)).replace('{b}', fmtYearShort(ovEnd)))}</span>`
          : `<span class="chip gold" style="font-size:12.5px">↔️ ${esc(CFG.sc_overlap_no.replace('{n}', sepGap))}</span>`}
      </div>
      <div class="kv"><b>1.</b> <a href="javascript:void(0)" onclick="openProof('${first.event_id}')">${esc(first.title)}</a> (${esc(first.year_label)}) → <b>2.</b> <a href="javascript:void(0)" onclick="openProof('${second.event_id}')">${esc(second.title)}</a> (${esc(second.year_label)})</div>
      ${anchorsBetween.length ? `<div class="chip-list" style="margin-top:8px"><span style="font-size:11.5px;color:var(--mut);align-self:center">⚓ ${esc(CFG.sc_anchors_between)}:</span>${anchorsBetween.map(a => `<span class="chip">★ ${esc(a.year_label)} · ${esc(a.title)}</span>`).join('')}</div>` : ''}
    </div>
  `;
}

/* ── Tool #7: Timeline x Ancient Map Playbar (Leaflet + 101 GPS events) ─── */
function renderMapPlayBox() {
  const box = document.getElementById('mapPlayBox');
  if (!box) return;
  TOOLS.mapEvents = STATE.events.filter(e => e.lat != null && e.lng != null);
  TOOLS.mapIdx = 0;
  box.innerHTML = `
    <div class="tool-hd">
      <div>
        <h3 style="margin:0;font-size:15.5px">${esc(CFG.mp_title)}</h3>
        <div style="font-size:12.5px;color:var(--mut);margin-top:2px">${esc(CFG.mp_sub.replace('{n}', TOOLS.mapEvents.length))}</div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <button class="pill" onclick="stepMapTo(TOOLS.mapIdx - 1)">⏮</button>
        <button class="pill on" id="mapPlayBtn" onclick="toggleMapPlay()">▶ ${esc(CFG.mp_play)}</button>
        <button class="pill" onclick="stepMapTo(TOOLS.mapIdx + 1)">⏭</button>
        <button class="pill" onclick="stopMapPlay();stepMapTo(0)">↺</button>
        <select class="sel-in" style="width:auto;padding:4px 8px;margin:0" onchange="TOOLS.mapSpeedMs=parseInt(this.value,10)">
          <option value="2200">0.5×</option>
          <option value="1400" selected>1×</option>
          <option value="700">2×</option>
        </select>
      </div>
    </div>
    <div class="scrub-bar" style="margin-bottom:10px">
      <span id="mapStepLbl" style="font-size:12.5px;font-weight:800;color:var(--pri);white-space:nowrap">1 / ${TOOLS.mapEvents.length}</span>
      <input id="mapRange" type="range" min="0" max="${Math.max(0, TOOLS.mapEvents.length - 1)}" value="0" oninput="stopMapPlay();stepMapTo(parseInt(this.value,10))" style="flex:1;accent-color:var(--pri)">
      <span id="mapYearLbl" style="font-size:12.5px;font-weight:800;color:var(--gold);white-space:nowrap"></span>
    </div>
    <div class="map-lab-grid">
      <div id="tlMiniMap" style="height:360px;border-radius:10px;border:1px solid var(--bd);overflow:hidden;z-index:1"></div>
      <div id="mapActiveCard"></div>
    </div>
  `;

  if (typeof L !== 'undefined' && TOOLS.mapEvents.length) {
    if (TOOLS.mapInst) { TOOLS.mapInst.remove(); TOOLS.mapInst = null; }
    TOOLS.mapInst = L.map('tlMiniMap', { center: [32.2, 35.5], zoom: 5, scrollWheelZoom: false });
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Physical_Map/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 8, attribution: 'Esri World Physical'
    }).addTo(TOOLS.mapInst);
    TOOLS.mapTrailLayer = L.layerGroup().addTo(TOOLS.mapInst);
    TOOLS.mapMarkersLayer = L.layerGroup().addTo(TOOLS.mapInst);
    stepMapTo(0);
    setTimeout(() => TOOLS.mapInst && TOOLS.mapInst.invalidateSize(), 200);
  }
}

function toggleMapPlay() {
  if (TOOLS.mapTimer) { stopMapPlay(); return; }
  const btn = document.getElementById('mapPlayBtn');
  if (btn) btn.textContent = '⏸ ' + CFG.mp_pause;
  TOOLS.mapTimer = setInterval(() => {
    const next = TOOLS.mapIdx + 1;
    if (next >= TOOLS.mapEvents.length) { stopMapPlay(); return; }
    stepMapTo(next);
  }, TOOLS.mapSpeedMs);
}

function stopMapPlay() {
  if (TOOLS.mapTimer) { clearInterval(TOOLS.mapTimer); TOOLS.mapTimer = null; }
  const btn = document.getElementById('mapPlayBtn');
  if (btn) btn.textContent = '▶ ' + CFG.mp_play;
}

function stepMapTo(idx) {
  if (!TOOLS.mapEvents.length) return;
  idx = Math.max(0, Math.min(TOOLS.mapEvents.length - 1, idx));
  TOOLS.mapIdx = idx;
  const ev = TOOLS.mapEvents[idx];
  const rng = document.getElementById('mapRange');
  if (rng) rng.value = idx;
  const sl = document.getElementById('mapStepLbl');
  if (sl) sl.textContent = `${idx + 1} / ${TOOLS.mapEvents.length}`;
  const yl = document.getElementById('mapYearLbl');
  if (yl) yl.textContent = ev.year_label;

  if (TOOLS.mapInst) {
    TOOLS.mapMarkersLayer.clearLayers();
    TOOLS.mapTrailLayer.clearLayers();
    const recent = TOOLS.mapEvents.slice(Math.max(0, idx - 8), idx + 1);
    const coords = recent.map(x => [x.lat, x.lng]);
    if (coords.length > 1) {
      L.polyline(coords, { color: '#1f5fa8', weight: 2.2, dashArray: '5,5', opacity: 0.7 }).addTo(TOOLS.mapTrailLayer);
    }
    TOOLS.mapEvents.slice(0, idx).forEach(x => {
      L.circleMarker([x.lat, x.lng], { radius: 4, color: '#1f5fa8', fillColor: '#60a5fa', fillOpacity: 0.65, weight: 1 })
        .bindTooltip(`${x.year_label}: ${x.title}`).addTo(TOOLS.mapMarkersLayer);
    });
    L.circleMarker([ev.lat, ev.lng], { radius: 9, color: '#b45309', fillColor: '#f59e0b', fillOpacity: 0.95, weight: 2.5 })
      .bindTooltip(`${ev.year_label}: ${ev.title}`).addTo(TOOLS.mapMarkersLayer);
    TOOLS.mapInst.panTo([ev.lat, ev.lng], { animate: true, duration: 0.45 });
  }

  const card = document.getElementById('mapActiveCard');
  if (card) {
    const tm = CFG.tracks[ev.track];
    card.innerHTML = `
      <div class="card" style="border-left:4px solid var(--gold);height:100%">
        <div class="card-top">
          <span class="yr anc">${ev.is_anchor ? '★ ' : ''}${esc(ev.year_label)}</span>
          <span class="sub-tag">${tm.icon} ${esc(tm.name)}</span>
        </div>
        <h3 style="margin:6px 0 6px;font-size:17px">${esc(ev.title)}</h3>
        <div class="kv" style="font-weight:700;color:var(--pri)">📍 ${esc(ev.place)} (${ev.lat.toFixed(2)}, ${ev.lng.toFixed(2)})</div>
        <div class="kv" style="margin:8px 0;color:var(--tx)">${esc(ev.summary)}</div>
        <div class="chip-list" style="margin-top:10px">
          <button class="chip gold" style="cursor:pointer" onclick="openProof('${ev.event_id}')">🔍 ${esc(CFG.mp_proof)}</button>
          ${ev.osis && ev.c ? `<a class="chip" href="${refHref(ev.osis, ev.c)}">${esc(CFG.btn_oia)}</a>` : ''}
          <a class="chip" href="/map/?lat=${ev.lat}&lng=${ev.lng}">${esc(CFG.btn_map)}</a>
        </div>
      </div>
    `;
  }
}

/* ── Tool #8: "Which Came First?" Chronology Ordering Quiz ──────────────── */
function startQuiz(scope) {
  if (scope) TOOLS.quizScope = scope;
  TOOLS.quizChecked = false;
  let pool = STATE.events.filter(e => e.importance <= 2);
  if (TOOLS.quizScope === 'ot') pool = pool.filter(e => e.year_start < 0);
  else if (TOOLS.quizScope === 'monarchy') pool = pool.filter(e => e.era === 'divided_monarchy' || e.era === 'united_monarchy');
  else if (TOOLS.quizScope === 'nt') pool = pool.filter(e => e.era === 'new_testament');
  if (pool.length < 4) pool = STATE.events;

  // Shuffle and pick 4 items with distinct start years (>= 5 years apart so zero ambiguity)
  const shuffled = [...pool].sort(() => Math.random() - 0.5);
  const chosen = [];
  for (const ev of shuffled) {
    if (chosen.every(c => Math.abs(c.year_start - ev.year_start) >= 5)) {
      chosen.push(ev);
      if (chosen.length === 4) break;
    }
  }
  // Ensure initial order isn't already trivially sorted
  chosen.sort(() => Math.random() - 0.5);
  TOOLS.quizItems = chosen;
  renderQuiz();
}

function moveQuizItem(idx, dir) {
  if (TOOLS.quizChecked) return;
  const nxt = idx + dir;
  if (nxt < 0 || nxt >= TOOLS.quizItems.length) return;
  const tmp = TOOLS.quizItems[idx];
  TOOLS.quizItems[idx] = TOOLS.quizItems[nxt];
  TOOLS.quizItems[nxt] = tmp;
  renderQuiz();
}

function onQuizDragStart(idx) { TOOLS.quizDragIdx = idx; }
function onQuizDrop(targetIdx) {
  if (TOOLS.quizChecked || TOOLS.quizDragIdx == null || TOOLS.quizDragIdx === targetIdx) return;
  const item = TOOLS.quizItems.splice(TOOLS.quizDragIdx, 1)[0];
  TOOLS.quizItems.splice(targetIdx, 0, item);
  TOOLS.quizDragIdx = null;
  renderQuiz();
}

function checkQuiz() {
  if (TOOLS.quizChecked) return;
  TOOLS.quizChecked = true;
  TOOLS.quizRounds += 1;
  const correctOrder = [...TOOLS.quizItems].sort((a, b) => a.year_start - b.year_start);
  let hits = 0;
  TOOLS.quizItems.forEach((it, i) => { if (it.event_id === correctOrder[i].event_id) hits++; });
  if (hits === 4) TOOLS.quizStreak += 1;
  else TOOLS.quizStreak = 0;
  renderQuiz(hits, correctOrder);
}

function renderQuiz(hits, correctOrder) {
  const box = document.getElementById('quizBox');
  if (!box) return;
  const scopes = [
    ['all', CFG.qz_sc_all],
    ['ot', CFG.qz_sc_ot],
    ['monarchy', CFG.qz_sc_mon],
    ['nt', CFG.qz_sc_nt],
  ];
  const sortedRef = correctOrder || [...TOOLS.quizItems].sort((a, b) => a.year_start - b.year_start);

  const cardsHtml = TOOLS.quizItems.map((ev, idx) => {
    const tm = CFG.tracks[ev.track];
    const isRight = TOOLS.quizChecked && ev.event_id === sortedRef[idx].event_id;
    const cls = TOOLS.quizChecked ? (isRight ? 'qz-ok' : 'qz-bad') : '';
    const trueRank = sortedRef.findIndex(x => x.event_id === ev.event_id) + 1;
    return `
      <div class="qz-card ${cls}" draggable="${!TOOLS.quizChecked}" ondragstart="onQuizDragStart(${idx})" ondragover="event.preventDefault()" ondrop="onQuizDrop(${idx})">
        <div class="qz-num">${idx + 1}</div>
        <div style="flex:1">
          <div style="font-weight:800;font-size:14px">${tm.icon} ${esc(ev.title)}</div>
          <div style="font-size:12px;color:var(--mut);margin-top:2px">${esc(ev.summary)}</div>
          ${TOOLS.quizChecked ? `<div style="margin-top:5px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <span class="yr anc">${esc(ev.year_label)}</span>
            <span class="chip ${isRight ? 'ok' : ''}">${isRight ? '✓ ' + esc(CFG.qz_right) : '#' + trueRank}</span>
            <button class="chip" style="cursor:pointer" onclick="openProof('${ev.event_id}')">🔍 ${esc(CFG.mp_proof)}</button>
          </div>` : ''}
        </div>
        ${!TOOLS.quizChecked ? `<div style="display:flex;flex-direction:column;gap:4px">
          <button class="pill" style="padding:2px 8px" onclick="moveQuizItem(${idx},-1)" ${idx === 0 ? 'disabled' : ''}>↑</button>
          <button class="pill" style="padding:2px 8px" onclick="moveQuizItem(${idx},1)" ${idx === TOOLS.quizItems.length - 1 ? 'disabled' : ''}>↓</button>
        </div>` : ''}
      </div>
    `;
  }).join('');

  box.innerHTML = `
    <div class="tool-hd">
      <div>
        <h3 style="margin:0;font-size:15.5px">${esc(CFG.qz_title)}</h3>
        <div style="font-size:12.5px;color:var(--mut);margin-top:2px">${esc(CFG.qz_sub)}</div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <span class="chip gold">🔥 ${esc(CFG.qz_streak)}: ${TOOLS.quizStreak}</span>
        ${scopes.map(s => `<button class="pill ${TOOLS.quizScope === s[0] ? 'on' : ''}" onclick="startQuiz('${s[0]}')">${esc(s[1])}</button>`).join('')}
      </div>
    </div>
    <div class="qz-list">${cardsHtml}</div>
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:12px">
      ${!TOOLS.quizChecked
        ? `<button class="dr-btn pri" style="cursor:pointer;border:none" onclick="checkQuiz()">✓ ${esc(CFG.qz_check)}</button>`
        : `<span style="font-weight:800;font-size:14px;color:${hits === 4 ? 'var(--ok)' : 'var(--gold)'}">${hits === 4 ? '🎉 ' : ''}${esc(CFG.qz_score.replace('{h}', hits))}</span>`}
      <button class="dr-btn" style="cursor:pointer" onclick="startQuiz()">🎲 ${esc(CFG.qz_next)}</button>
    </div>
  `;
}
