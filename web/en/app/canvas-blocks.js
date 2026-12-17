/* Bibleome Verified UI Blocks Renderer (Project 164: UX7.1 + UX2.2 Context Bridge) */
(function () {
  const isEn = () => (document.documentElement.lang || '').toLowerCase().startsWith('en');
  const txt = (zh, en) => (isEn() ? en : zh);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));

  function fmtDur(sec) {
    if (!sec || !isFinite(sec)) return '';
    const s = Math.round(sec);
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${m}:${String(r).padStart(2, '0')}`;
  }

  function renderBlock(b) {
    if (!b || !b.type) return '';
    if (b.type === 'scripture_insight') {
      return `
        <article class="ux-block primary">
          <div class="ux-bk-kicker">
            <span>📖 ${txt('積木 · 處境共鳴經文與核心洞見', 'Block · Verified Scripture & Insight')}</span>
            <span>${esc(b.ref)}</span>
          </div>
          <h3 class="ux-bk-title">${esc(b.title || b.ref)}</h3>
          ${b.excerpt ? `<div class="ux-bk-mut" style="font-family:Georgia,'Noto Serif TC',serif;margin-bottom:10px;padding:10px 12px;background:var(--ux-surface2);border-radius:10px;color:var(--ux-ink)">${esc(b.excerpt)}</div>` : ''}
          ${b.insight_headline ? `<div style="font-weight:800;font-size:14.5px;margin-bottom:5px;color:var(--ux-accent)">💡 ${esc(b.insight_headline)}</div>` : ''}
          ${b.insight_body ? `<div class="ux-bk-body">${esc(b.insight_body)}</div>` : (b.first_thesis ? `<div class="ux-bk-body">${esc(b.first_thesis)}</div>` : '')}
          <div class="ux-bk-actions">
            <a class="ux-cta" href="${esc(b.study_url)}">📖 ${txt(`進入《${b.ref}》統一查經工作台 →`, `Open ${b.ref} Study Workspace →`)}</a>
          </div>
        </article>`;
    }

    if (b.type === 'video_card') {
      return `
        <article class="ux-block">
          <div class="ux-bk-kicker ai">
            <span>🎬 ${txt('積木 · 本段 OIA 查經影片（支援鎖屏續聽）', 'Block · OIA Study Video (Lockscreen Ready)')}</span>
            <span>${esc(b.ref)} · ${fmtDur(b.duration_s)}</span>
          </div>
          <h3 class="ux-bk-title" style="font-size:16px">${esc(b.title)}</h3>
          <video controls playsinline preload="metadata" style="width:100%;max-height:360px;border-radius:12px;background:#000;margin-top:6px" src="${esc(b.mp4_url)}"></video>
          <div class="ux-bk-actions">
            <a class="ux-cta ghost" href="${esc(b.study_url)}">📖 ${txt('打開本段 OIA 查經頁 →', 'Open Full OIA Study →')}</a>
            <a class="ux-cta ghost" href="/video/">🎬 ${txt('更多查經影片', 'All Study Videos')}</a>
          </div>
        </article>`;
    }

    if (b.type === 'reflection_value') {
      return `
        <article class="ux-block gold">
          <div class="ux-bk-kicker gold">
            <span>✨ ${txt('積木 · 開放式反思與處境價值', 'Block · Open Reflection & Values')}</span>
            <a href="${esc(b.value_url || '/value_eng/')}" style="color:var(--ux-gold);text-decoration:none">💎 ${txt('價值觀圖譜 →', 'Value Atlas →')}</a>
          </div>
          ${b.principle ? `<div class="ux-bk-mut" style="margin-bottom:8px"><b>${txt('經文原則：', 'Principle: ')}</b>${esc(b.principle)}</div>` : ''}
          ${b.question ? `<div class="ux-bk-body" style="font-weight:700">「${esc(b.question)}」</div>` : ''}
          ${(b.hashtags && b.hashtags.length) ? `<div class="ux-pill-row">${b.hashtags.map((t) => `<a class="ux-chip" href="/hashtags/?tags=${encodeURIComponent(t)}">#${esc(t)}</a>`).join('')}</div>` : ''}
        </article>`;
    }

    if (b.type === 'group_brief') {
      const segs = (b.segments || []).map((s, i) => `<li><b>${esc(s.title || ('Part ' + (i + 1)))}</b>${s.why ? ' — ' + esc(s.why) : ''}</li>`).join('');
      const qs = (b.questions || []).map((q) => `<li>${esc(q)}</li>`).join('');
      return `
        <article class="ux-block primary">
          <div class="ux-bk-kicker green">
            <span>👥 ${txt('積木 · 小組查經／備課導引（基於已驗證 OIA）', 'Block · Small-Group Prep Guide (Verified OIA)')}</span>
            <span>${esc(b.ref)}</span>
          </div>
          <h3 class="ux-bk-title">${esc(b.title)} · ${txt('45 分鐘流程建議', '45-Min Session Flow')}</h3>
          <div class="ux-bk-mut" style="margin-bottom:8px">${txt('0–10m 經文直讀與分段 → 10–25m 觀察與解經討論 → 25–40m 開放應用分享 → 40–45m 禱告回應', '0-10m Reading & Flow → 10-25m O&I Discussion → 25-40m Open Application → 40-45m Prayer')}</div>
          ${segs ? `<div style="margin:8px 0"><b>${txt('段落脈絡：', 'Passage Flow:')}</b><ul style="margin:4px 0 0 18px;font-size:13.5px;line-height:1.6">${segs}</ul></div>` : ''}
          ${qs ? `<div style="margin:8px 0"><b>${txt('不劇透討論題：', 'Discussion Questions:')}</b><ol style="margin:4px 0 0 18px;font-size:13.5px;line-height:1.6">${qs}</ol></div>` : ''}
          ${b.open_question ? `<div class="ux-bk-mut" style="margin-top:8px"><b>${txt('壓軸反思題：', 'Closing Reflection: ')}</b>${esc(b.open_question)}</div>` : ''}
          <div class="ux-bk-actions">
            <a class="ux-cta" href="${esc(b.study_url)}">📖 ${txt('打開完整查經工作台', 'Open Full Study Workspace')}</a>
            <a class="ux-cta ghost" href="/#/brief">🖨 ${txt('驗講章／備課工具', 'Sermon Audit Tool')}</a>
          </div>
        </article>`;
    }

    if (b.type === 'map_pin') {
      return `
        <article class="ux-block">
          <div class="ux-bk-kicker gold"><span>🗺️ ${txt('積木 · 聖經地理座標（1,148 古地點）', 'Block · Biblical Geography')}</span><a href="/map/" style="color:var(--ux-gold);text-decoration:none">${txt('全屏地圖 →', 'Full Map →')}</a></div>
          ${(b.items || []).map((p) => `
            <div style="padding:8px 0;border-bottom:1px solid var(--ux-line)">
              <div style="font-weight:800;font-size:15px">📍 ${esc(p.name)}</div>
              ${p.brief ? `<div class="ux-bk-mut">${esc(p.brief)}</div>` : ''}
              <div class="ux-bk-actions" style="margin-top:6px">
                <a class="ux-chip" href="${esc(p.map_url)}">🗺️ ${txt('在地圖查看', 'Open on Map')}</a>
                <a class="ux-chip" href="${esc(p.study_url)}">📖 ${txt('首次出現經文', 'First Mention')}</a>
              </div>
            </div>`).join('')}
        </article>`;
    }

    if (b.type === 'tree_people') {
      return `
        <article class="ux-block">
          <div class="ux-bk-kicker green"><span>🌳 ${txt('積木 · 人物家譜（2,094 人 · 72 代）', 'Block · Biblical People & Genealogy')}</span><a href="/tree/" style="color:var(--ux-green);text-decoration:none">${txt('全屏家譜 →', 'Full Tree →')}</a></div>
          ${(b.items || []).map((p) => `
            <div style="padding:8px 0;border-bottom:1px solid var(--ux-line)">
              <div style="font-weight:800;font-size:15px">👤 ${esc(p.name)} <span class="ux-bk-mut" style="font-weight:600">(${txt(`全經出現 ${p.mentions} 次`, `${p.mentions} mentions`)})</span></div>
              ${p.brief ? `<div class="ux-bk-mut">${esc(p.brief)}</div>` : ''}
              <div class="ux-bk-actions" style="margin-top:6px">
                <a class="ux-chip" href="${esc(p.tree_url)}">🌳 ${txt('在家譜定位', 'Open in Family Tree')}</a>
                <a class="ux-chip" href="${esc(p.study_url)}">📖 ${txt('相關經文', 'Open Passage')}</a>
              </div>
            </div>`).join('')}
        </article>`;
    }

    if (b.type === 'theology_node') {
      return `
        <article class="ux-block">
          <div class="ux-bk-kicker ai"><span>✨ ${txt('積木 · 神學星圖與多傳統命題（絕不落判詞）', 'Block · Theology Atlas & Propositions')}</span><a href="/theology/" style="color:var(--ux-ai);text-decoration:none">${txt('打開神學星圖 →', 'Open Theology Atlas →')}</a></div>
          ${(b.items || []).map((t) => `
            <div style="padding:8px 0;border-bottom:1px solid var(--ux-line)">
              <div style="font-weight:800;font-size:14px;color:var(--ux-ai)">[${esc(t.locus)}] ${esc(t.subject)}</div>
              <div class="ux-bk-body" style="font-size:13.5px;margin-top:3px">${esc(t.claim)}</div>
              <div class="ux-bk-actions" style="margin-top:6px"><a class="ux-chip" href="${esc(t.study_url)}">📖 ${txt('查閱經文證據 →', 'View Scripture Evidence →')}</a></div>
            </div>`).join('')}
        </article>`;
    }

    if (b.type === 'related_passages') {
      return `
        <article class="ux-block">
          <div class="ux-bk-kicker"><span>🔗 ${txt('積木 · 延伸閱讀與相關經文', 'Block · Related Passages')}</span></div>
          ${(b.items || []).map((it) => `
            <a href="${esc(it.study_url)}" style="display:block;text-decoration:none;color:inherit;padding:9px 10px;border-radius:10px;background:var(--ux-surface2);margin-top:7px;border:1px solid var(--ux-line)">
              <div style="font-weight:800;font-size:14px;color:var(--ux-accent)">${esc(it.ref)} · ${esc(it.title)}</div>
              ${it.snippet ? `<div class="ux-bk-mut" style="margin-top:2px">${esc(it.snippet)}</div>` : ''}
            </a>`).join('')}
        </article>`;
    }
    return '';
  }

  async function renderAiCanvas(container, query) {
    container.innerHTML = `<div class="ux-canvas-wrap"><div class="ux-ai-banner"><span>✨ ${txt(`正為「${query}」從已驗證資料庫拼裝專屬畫布（0% GPU）…`, `Assembling verified study blocks for "${query}"…`)}</span></div></div>`;
    try {
      const r = await fetch(`/api/canvas/resolve?q=${encodeURIComponent(query)}&lang=${isEn() ? 'en' : 'zh'}`);
      const d = await r.json();
      if (!d.blocks || !d.blocks.length) {
        container.innerHTML = `
          <div class="ux-canvas-wrap">
            <div class="ux-block">
              <div class="ux-bk-title">${txt(`暫未搵到「${query}」嘅直接積木`, `No direct study blocks matched "${query}"`)}</div>
              <div class="ux-bk-mut">${txt('建議改試全經三軌搜尋（字面＋語義＋原文）或進入探索圖譜。', 'Try full 3-track Bible search (literal + semantic + original terms) or Explore atlases.')}</div>
              <div class="ux-bk-actions">
                <a class="ux-cta" href="/#/search?q=${encodeURIComponent(query)}">🔎 ${txt('切換三軌全經搜尋', 'Open Full 3-Track Search')}</a>
                <a class="ux-cta ghost" href="/explore/">🧭 ${txt('瀏覽六大探索圖譜', 'Open Explore Hub')}</a>
              </div>
            </div>
          </div>`;
        return;
      }
      container.innerHTML = `
        <div class="ux-canvas-wrap">
          <div class="ux-ai-banner">
            <div>
              <span class="ux-ai-tag">✨ ${esc(d.intent_label)}</span>
              <span style="margin-left:8px;font-weight:600">${esc(d.summary)}</span>
            </div>
            <div style="display:flex;gap:6px">
              <a class="ux-chip" href="/#/search?q=${encodeURIComponent(query)}">🔎 ${txt('傳統搜尋檢視', 'Classic Search')}</a>
              <button type="button" class="ux-chip" onclick="window.BibleomeShell&&window.BibleomeShell.openAiModal()">✨ ${txt('換個提問', 'New Query')}</button>
            </div>
          </div>
          ${d.blocks.map(renderBlock).join('')}
        </div>`;
    } catch (err) {
      container.innerHTML = `<div class="ux-canvas-wrap"><div class="ux-block"><div class="ux-bk-title">${txt('畫布載入失敗', 'Canvas load failed')}</div><div class="ux-bk-mut">${esc(err.message)}</div><div class="ux-bk-actions"><a class="ux-cta" href="/#/search?q=${encodeURIComponent(query)}">${txt('改用三軌搜尋', 'Use Classic Search')}</a></div></div></div>`;
    }
  }

  async function renderPassageContextHTML(pid) {
    const r = await fetch(`/api/passage/${pid}/context?lang=${isEn() ? 'en' : 'zh'}`);
    const d = await r.json();
    let html = '';
    if (d.places && d.places.length) {
      html += `<div class="ux-block" style="margin-bottom:10px"><div class="ux-bk-kicker gold"><span>🗺️ ${txt('本段地理座標', 'Places in This Passage')}</span></div><div class="ux-pill-row">${d.places.map((p) => `<a class="ux-chip" href="${esc(p.url)}">📍 ${esc(p.name)}</a>`).join('')}</div></div>`;
    }
    if (d.people && d.people.length) {
      html += `<div class="ux-block" style="margin-bottom:10px"><div class="ux-bk-kicker green"><span>🌳 ${txt('本段人物家譜', 'People in This Passage')}</span></div><div class="ux-pill-row">${d.people.map((p) => `<a class="ux-chip" href="${esc(p.url)}">👤 ${esc(p.name)}</a>`).join('')}</div></div>`;
    }
    if (d.doctrines && d.doctrines.length) {
      html += `<div class="ux-block" style="margin-bottom:10px"><div class="ux-bk-kicker ai"><span>✨ ${txt('關聯神學星圖節點', 'Related Theology Nodes')}</span></div>${d.doctrines.map((x) => `<a class="ux-chip" style="display:inline-block;margin:4px 6px 0 0" href="${esc(x.url)}">${esc(x.locus)} →</a>`).join('')}</div>`;
    }
    if (d.groups && d.groups.length) {
      html += `<div class="ux-block" style="margin-bottom:10px"><div class="ux-bk-kicker"><span>📚 ${txt('對觀／互文群組 OIA', 'Synoptic & Intertextual Groups')}</span></div><div class="ux-pill-row">${d.groups.map((g) => `<a class="ux-chip" href="${esc(g.url)}">${esc(g.title)} →</a>`).join('')}</div></div>`;
    }
    if (d.hashtags && d.hashtags.length) {
      html += `<div class="ux-block" style="margin-bottom:10px"><div class="ux-bk-kicker"><span>🏷️ ${txt('處境標籤', 'Situation Hashtags')}</span></div><div class="ux-pill-row">${d.hashtags.map((h) => `<a class="ux-chip" href="${esc(h.url)}">#${esc(h.label)}</a>`).join('')}</div></div>`;
    }
    html += `<div class="ux-pill-row"><a class="ux-chip" href="${esc(d.timeline_url || '/timeline/')}">⏳ ${txt('在時間線查看本章年代 →', 'Open in Timeline →')}</a><a class="ux-chip" href="${esc(d.value_url || '/value_eng/')}">💎 ${txt('聖經價值觀圖譜 →', 'Value Atlas →')}</a></div>`;
    return { html, data: d };
  }

  window.BibleomeCanvas = {
    renderAiCanvas,
    renderPassageContextHTML,
    renderBlock
  };
})();
