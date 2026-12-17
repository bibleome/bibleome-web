/* Bibleome Minimalist Unified Shell: 5-Tab Mobile Bar + Desktop Left Rail + ⌘K AI Canvas + Guest-First Sync (Project 164 & 162) */
(function () {
  const isEn = () => (document.documentElement.lang || '').toLowerCase().startsWith('en');
  const txt = (zh, en) => (isEn() ? en : zh);

  function isNative() {
    return (
      location.protocol === 'capacitor:' ||
      location.hostname === 'localhost' ||
      !!(window.Capacitor && typeof window.Capacitor.isNativePlatform === 'function' && window.Capacitor.isNativePlatform())
    );
  }

  if (!isNative() && 'serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/sw.js').catch(() => {});
    });
  }

  if (isNative()) {
    document.documentElement.classList.add('bib-native-app');
  }

  function bindVideoMediaSession() {
    if (!('mediaSession' in navigator)) return;
    document.addEventListener('play', (ev) => {
      const el = ev.target;
      if (el && el.tagName === 'VIDEO') {
        try {
          el.setAttribute('playsinline', '');
          navigator.mediaSession.metadata = new MediaMetadata({
            title: document.title || 'Bibleome Study Video',
            artist: 'Bibleome',
            artwork: [{ src: '/icon-512.png', sizes: '512x512', type: 'image/png' }]
          });
        } catch (_) {}
      }
    }, true);
  }

  function recordRecentStudy(b, c, ref, title) {
    try {
      const rec = { b: +b, c: +c, ref: ref || '', title: title || '', ts: Date.now() };
      localStorage.setItem('bib_last_study', JSON.stringify(rec));
      let hist = JSON.parse(localStorage.getItem('bib_recent_history') || '[]');
      hist = [rec].concat(hist.filter((x) => !(x.b === rec.b && x.c === rec.c))).slice(0, 12);
      localStorage.setItem('bib_recent_history', JSON.stringify(hist));
    } catch (_) {}
  }

  function getLastStudy() {
    try {
      return JSON.parse(localStorage.getItem('bib_last_study') || 'null');
    } catch (_) {
      return null;
    }
  }

  function buildTabBar() {
    if (document.getElementById('bib-tabbar')) return;
    const bar = document.createElement('nav');
    bar.id = 'bib-tabbar';
    bar.setAttribute('aria-label', txt('主導覽', 'Main navigation'));
    const nat = isNative();

    // Desktop Left Rail brand icon
    const brandA = document.createElement('a');
    brandA.className = 'bib-rail-brand';
    brandA.href = nat ? '/index.html' : '/';
    brandA.title = 'Bibleome';
    brandA.innerHTML = `<img src="/favicon.svg" alt="Bibleome">`;
    bar.appendChild(brandA);

    const items = [
      { id: 'study', ico: '📖', label: txt('查經', 'Study'), href: nat ? '/index.html#/study/1/1?v=1' : '/#/study/1/1?v=1' },
      { id: 'devotion', ico: '🕊️', label: txt('靈修', 'Today'), href: nat ? '/devotion/index.html' : '/devotion/' },
      { id: 'explore', ico: '🧭', label: txt('探索', 'Explore'), href: nat ? '/explore/index.html' : '/explore/' },
      { id: 'video', ico: '🎬', label: txt('影音', 'Watch'), href: nat ? '/video/index.html' : '/video/' },
      { id: 'me', ico: '👤', label: txt('我的', 'Me'), href: nat ? '/me/index.html' : '/me/' }
    ];

    items.forEach((it) => {
      const el = document.createElement('a');
      el.className = 'bib-tab';
      el.dataset.tab = it.id;
      el.href = it.href;
      el.innerHTML = `<span class="ico">${it.ico}</span><span>${it.label}</span>`;
      bar.appendChild(el);
    });

    // Desktop Left Rail Unified Search trigger (⌘K)
    const aiBtn = document.createElement('button');
    aiBtn.type = 'button';
    aiBtn.className = 'bib-rail-ai';
    aiBtn.title = txt('🔍 全站統一搜尋 · 查經 / 問答 / 積木 (⌘K)', '🔍 Unified Search · Scripture / Q&A / Canvas (⌘K)');
    aiBtn.textContent = '🔍';
    aiBtn.addEventListener('click', openAiModal);
    bar.appendChild(aiBtn);

    document.body.appendChild(bar);
    highlightTab();
    window.addEventListener('hashchange', highlightTab);
  }

  function highlightTab() {
    const p = location.pathname;
    let active = 'study';
    if (p.startsWith('/devotion')) active = 'devotion';
    else if (p.startsWith('/video')) active = 'video';
    else if (
      p.startsWith('/explore') || p.startsWith('/answer') || p.startsWith('/scholar') ||
      p.startsWith('/motifs') || p.startsWith('/meaning') || p.startsWith('/opposite') ||
      p.startsWith('/book') || p.startsWith('/character') || p.startsWith('/map') || p.startsWith('/tree') ||
      p.startsWith('/timeline') || p.startsWith('/theology') || p.startsWith('/value') ||
      p.startsWith('/hashtags') || p.startsWith('/groups') || p.startsWith('/topic')
    ) active = 'explore';
    else if (
      p.startsWith('/me') || p.startsWith('/settings') || p.startsWith('/docs') || p.startsWith('/tacit') || p.startsWith('/guide') ||
      p.startsWith('/method') || p.startsWith('/progress') || p.startsWith('/privacy') ||
      p.startsWith('/terms') || p.startsWith('/support') || p.startsWith('/account-delete')
    ) active = 'me';

    document.querySelectorAll('#bib-tabbar .bib-tab').forEach((el) => {
      el.classList.toggle('active', el.dataset.tab === active);
    });
  }

  /* ═══ Auto-load Unified Search Core on Sub-Pages ═══ */
  let _uniLoadPromise = null;
  function ensureUnifiedScript() {
    if (window.BibleomeUnified) return Promise.resolve(window.BibleomeUnified);
    if (!_uniLoadPromise) {
      _uniLoadPromise = new Promise((resolve) => {
        const s = document.createElement('script');
        s.src = '/app/unified-search.js?v=20261215e';
        s.async = true;
        s.onload = () => resolve(window.BibleomeUnified || null);
        s.onerror = () => resolve(null);
        document.head.appendChild(s);
      });
    }
    return _uniLoadPromise;
  }

  /* ═══ Global ⌘K Unified Search Palette (Scripture + Answer + Canvas) ═══ */
  function ensureAiModal() {
    let bd = document.getElementById('bib-cmdk-bd');
    if (bd) return bd;
    bd = document.createElement('div');
    bd.id = 'bib-cmdk-bd';
    const samples = isEn()
      ? [
          ['🧠 What is wisdom?', 'What is wisdom?', 'answer', true],
          ['⚖️ Faith vs works?', 'Are we justified by faith or by works?', 'answer', true],
          ['🏷️ Workplace betrayal', 'Dealing with workplace betrayal', 'canvas', false],
          ['📖 Romans 8:1', 'Romans 8:1', '', false]
        ]
      : [
          ['🧠 什麼是智慧？', '什麼是智慧？', 'answer', true],
          ['⚖️ 信心還是行為稱義？', '人稱義是因著信心，還是因著行為？', 'answer', true],
          ['🏷️ #面對不公', '最近職場被人設局好唔甘心', 'canvas', false],
          ['📖 羅馬書 8:1', '羅8:1', '', false]
        ];
    bd.innerHTML = `
      <div id="bib-cmdk-box" role="dialog" aria-modal="true">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
          <div style="font-weight:850;font-size:14.5px;color:var(--ux-accent)">🔍 ${txt('全站統一搜尋 · 經文 · 循證問答 · 處境積木', 'Unified Search · Scripture · Evidence Q&A · Canvas')}</div>
          <button type="button" class="bib-close-btn" id="bib-cmdk-x">✕</button>
        </div>
        <form class="bib-cmdk-row" id="bib-cmdk-form">
          <input id="bib-cmdk-in" type="search" autocomplete="off" placeholder="${txt('輸入經文（羅8:1）、提問（婚前性行為可以嗎？）、原文或處境…', 'Enter passage (Rom 8:1), question, Strong\'s, or life context…')}">
          <button type="submit" class="bib-cmdk-go">${txt('前往', 'Go')}</button>
        </form>
        <div id="bib-cmdk-sug" class="uni-sug-box"></div>
        <div class="bib-cmdk-chips">
          ${samples.map(([lbl, q, tab, ask]) => `<button type="button" class="bib-cmdk-chip" data-q="${q.replace(/"/g, '&quot;')}" data-tab="${tab}" data-ask="${ask ? '1' : ''}">${lbl}</button>`).join('')}
        </div>
      </div>
    `;
    bd.addEventListener('click', (e) => {
      if (e.target === bd) closeAiModal();
    });
    bd.querySelector('#bib-cmdk-x').onclick = closeAiModal;
    bd.querySelector('#bib-cmdk-form').onsubmit = (e) => {
      e.preventDefault();
      const q = (bd.querySelector('#bib-cmdk-in').value || '').trim();
      if (!q) return;
      closeAiModal();
      goUnified(q);
    };
    bd.querySelectorAll('.bib-cmdk-chip').forEach((btn) => {
      btn.onclick = () => {
        closeAiModal();
        goUnified(btn.dataset.q || '', {
          forceTab: btn.dataset.tab || undefined,
          autoAsk: btn.dataset.ask === '1'
        });
      };
    });
    document.body.appendChild(bd);

    ensureUnifiedScript().then((U) => {
      if (U) {
        U.attachLiveSuggest(bd.querySelector('#bib-cmdk-in'), bd.querySelector('#bib-cmdk-sug'), {
          onPick: closeAiModal
        });
      }
    });
    return bd;
  }

  function goUnified(q, opts) {
    if (window.BibleomeUnified) {
      return window.BibleomeUnified.navigate(q, opts || {});
    }
    const o = opts || {};
    const tab = o.forceTab || 'search';
    const target = `/#/q?q=${encodeURIComponent(q)}&tab=${encodeURIComponent(tab)}${o.autoAsk ? '&ask=1' : ''}`;
    if (location.pathname === '/' || location.pathname === '/index.html') {
      location.hash = target.slice(1);
    } else {
      location.href = target;
    }
  }

  function goToCanvas(q) {
    goUnified(q, { forceTab: 'canvas' });
  }

  function openAiModal(prefill) {
    const bd = ensureAiModal();
    bd.classList.add('open');
    const inp = bd.querySelector('#bib-cmdk-in');
    if (inp) {
      if (typeof prefill === 'string' && prefill) inp.value = prefill;
      setTimeout(() => { inp.focus(); inp.select(); }, 40);
    }
  }

  function closeAiModal() {
    const bd = document.getElementById('bib-cmdk-bd');
    if (bd) bd.classList.remove('open');
  }

  /* Inject a single sleek Unified Search trigger pill into sub-page headers */
  function injectSubpageSearchTrigger() {
    const p = location.pathname;
    if (p === '/' || p === '/index.html' || p.startsWith('/answer')) return;
    if (document.getElementById('bib-subpage-search-btn')) return;
    const host =
      document.querySelector('.exp-top-in') ||
      document.querySelector('.topbar .wrap') ||
      document.querySelector('.topbar .in') ||
      document.querySelector('header .wrap') ||
      document.querySelector('header .in') ||
      document.querySelector('header');
    if (!host) return;
    const btn = document.createElement('button');
    btn.id = 'bib-subpage-search-btn';
    btn.type = 'button';
    btn.className = 'bib-top-search-btn';
    btn.innerHTML = `<span>🔍</span><span class="bts-full">${txt('搜尋經文 · 提問 · 處境', 'Search · Ask · Context')}</span><span class="bts-short">${txt('搜尋 / 問答', 'Search')}</span><kbd>⌘K</kbd>`;
    btn.addEventListener('click', () => openAiModal());

    // Place cleanly before right-hand action buttons if spacer exists, else append
    const sp = host.querySelector('.exp-sp, .sp, .spacer');
    if (sp && sp.parentNode === host) {
      sp.insertAdjacentElement('afterend', btn);
    } else {
      host.appendChild(btn);
    }
  }

  window.addEventListener('keydown', (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      openAiModal();
    } else if (e.key === 'Escape') {
      closeAiModal();
      closeAccountDrawer();
    }
  });

  /* ═══ Guest-First Account Drawer (preserved from Project 162) ═══ */
  function ensureDrawer() {
    let bd = document.getElementById('bib-acct-backdrop');
    if (bd) return bd;
    bd = document.createElement('div');
    bd.id = 'bib-acct-backdrop';
    bd.innerHTML = `<div id="bib-acct-sheet" role="dialog" aria-modal="true"></div>`;
    bd.addEventListener('click', (e) => {
      if (e.target === bd) closeAccountDrawer();
    });
    document.body.appendChild(bd);
    return bd;
  }

  function closeAccountDrawer() {
    const bd = document.getElementById('bib-acct-backdrop');
    if (bd) bd.classList.remove('open');
  }

  async function openAccountDrawer() {
    const bd = ensureDrawer();
    bd.classList.add('open');
    await renderAccountSheet();
  }

  async function renderAccountSheet(msgText, isErr) {
    const sheet = document.getElementById('bib-acct-sheet');
    if (!sheet) return;
    const auth = window.BibleomeAuth;
    const user = auth ? (await auth.getMe()) : null;
    const bms = auth ? auth.getLocalBookmarks() : [];
    const notes = auth ? auth.getLocalNotes() : [];
    const hasNativeShare = !!(window.BibleomeNative && window.BibleomeNative.shareCurrentPage);
    const hasNativeNotify = !!(window.BibleomeNative && window.BibleomeNative.scheduleDailyReminder);

    let html = `
      <div class="bib-acct-hdr">
        <h3>${txt('帳號與同步', 'Account & Sync')}</h3>
        <button class="bib-close-btn" id="bib-acct-close" aria-label="Close">✕</button>
      </div>
      <div class="bib-card">
        <div class="bib-muted">${txt(
          `本機已存：${bms.length} 個收藏 · ${notes.length} 則筆記（免登入即可使用）`,
          `Saved on device: ${bms.length} bookmarks · ${notes.length} notes (no sign-in required)`
        )}</div>
        <div class="bib-row">
          <button class="bib-btn" id="bib-bm-cur">⭐ ${txt('收藏此頁', 'Bookmark Page')}</button>
          <button class="bib-btn" id="bib-share-cur">↗ ${txt('分享', 'Share')}</button>
        </div>
      </div>
    `;

    if (hasNativeNotify) {
      const savedTime = localStorage.getItem('bib_daily_reminder') || '07:30';
      html += `
        <div class="bib-card">
          <div style="font-weight:600;margin-bottom:4px">🔔 ${txt('每日讀經提醒（本機推播）', 'Daily Reading Reminder')}</div>
          <div class="bib-row">
            <input type="time" id="bib-rem-time" class="bib-input" style="margin-top:0" value="${savedTime}">
            <button class="bib-btn primary" id="bib-rem-save" style="margin-top:0;width:auto;white-space:nowrap">${txt('開啟', 'Enable')}</button>
          </div>
        </div>
      `;
    }

    if (user) {
      html += `
        <div class="bib-card">
          <div style="font-weight:700">${user.display_name || user.email || 'Reader'}</div>
          <div class="bib-muted">${user.email || ''}</div>
          <button class="bib-btn primary" id="bib-sync-now">🔄 ${txt('立即雲端同步', 'Sync Now')}</button>
          <button class="bib-btn" id="bib-logout">${txt('登出', 'Sign Out')}</button>
        </div>
        <div class="bib-card">
          <div class="bib-muted" style="margin-bottom:6px">${txt(
            '刪除帳號會永久清除所有雲端筆記、收藏與登入紀錄，無法復原。',
            'Deleting your account permanently removes all cloud notes, bookmarks, and sessions.'
          )}</div>
          <button class="bib-btn danger" id="bib-del-acct">${txt('永久刪除帳號與所有資料', 'Permanently Delete Account & Data')}</button>
          <div id="bib-del-confirm-box" style="display:none;margin-top:8px">
            <input class="bib-input" id="bib-del-input" placeholder="${txt('輸入 DELETE 以確認', 'Type DELETE to confirm')}">
            <button class="bib-btn danger" id="bib-del-exec">${txt('確認永久刪除', 'Confirm Permanent Deletion')}</button>
          </div>
        </div>
      `;
    } else {
      html += `
        <div class="bib-card">
          <div style="font-weight:700;margin-bottom:4px">${txt('登入以跨裝置同步（可選）', 'Sign In to Sync Across Devices (Optional)')}</div>
          <div class="bib-muted">${txt(
            '不登入亦可完整使用全部讀經、OIA 與影片功能。登入後會自動將本機收藏與筆記合併上雲端。',
            'All Scripture, OIA, and videos work without signing in. Sign in to merge and sync your notes across devices.'
          )}</div>
          ${window.BibleomeNative && window.BibleomeNative.signInGoogle
            ? `<button class="bib-btn" id="bib-login-google">G ${txt('使用 Google 登入', 'Continue with Google')}</button>` : ''}
          ${window.BibleomeNative && window.BibleomeNative.signInApple
            ? `<button class="bib-btn" id="bib-login-apple"> ${txt('使用 Apple 登入', 'Sign in with Apple')}</button>` : ''}
          <input class="bib-input" id="bib-email-in" type="email" placeholder="${txt('輸入 Email 收取 6 位無密碼驗證碼', 'Enter email for 6-digit sign-in code')}">
          <button class="bib-btn primary" id="bib-send-otp">${txt('發送 6 位驗證碼', 'Send 6-Digit Code')}</button>
          <div id="bib-otp-box" style="display:none">
            <input class="bib-input" id="bib-otp-in" inputmode="numeric" maxlength="6" placeholder="${txt('輸入 6 位數字驗證碼', 'Enter 6-digit code')}">
            <button class="bib-btn primary" id="bib-verify-otp">${txt('驗證並登入', 'Verify & Sign In')}</button>
          </div>
        </div>
      `;
    }

    if (msgText) html += `<div class="bib-msg ${isErr ? 'err' : ''}">${msgText}</div>`;

    html += `
      <div class="bib-links">
        <a href="/me/">${txt('前往我的主頁', 'Open Me Hub')}</a>
        <a href="/privacy/">${txt('隱私權政策', 'Privacy')}</a>
        <a href="/terms/">${txt('服務條款', 'Terms')}</a>
        <a href="/support/">${txt('支援中心', 'Support')}</a>
        <a href="/account-delete/">${txt('刪除帳號', 'Delete Account')}</a>
      </div>
    `;

    sheet.innerHTML = html;
    sheet.querySelector('#bib-acct-close').onclick = closeAccountDrawer;
    sheet.querySelector('#bib-bm-cur').onclick = async () => {
      if (!auth) return;
      auth.saveLocalBookmark({
        client_key: 'bm:' + location.pathname + location.hash,
        meta: { title: document.title, url: location.pathname + location.hash }
      });
      if (user) await auth.syncNow().catch(() => {});
      renderAccountSheet(txt('已加入收藏！', 'Bookmarked!'));
    };
    sheet.querySelector('#bib-share-cur').onclick = async () => {
      const shareData = { title: document.title, url: location.href };
      try {
        if (hasNativeShare) await window.BibleomeNative.shareCurrentPage(shareData);
        else if (navigator.share) await navigator.share(shareData);
        else if (navigator.clipboard) {
          await navigator.clipboard.writeText(location.href);
          renderAccountSheet(txt('已複製連結！', 'Link copied!'));
        }
      } catch (_) {}
    };
    const remBtn = sheet.querySelector('#bib-rem-save');
    if (remBtn) {
      remBtn.onclick = async () => {
        const val = sheet.querySelector('#bib-rem-time').value || '07:30';
        localStorage.setItem('bib_daily_reminder', val);
        try {
          await window.BibleomeNative.scheduleDailyReminder(val, isEn());
          renderAccountSheet(txt(`已設定每日 ${val} 讀經提醒`, `Daily reminder set for ${val}`));
        } catch (e) { renderAccountSheet(e.message, true); }
      };
    }
    const syncBtn = sheet.querySelector('#bib-sync-now');
    if (syncBtn) syncBtn.onclick = async () => { try { await auth.syncNow(); renderAccountSheet(txt('同步完成！', 'Sync complete!')); } catch (e) { renderAccountSheet(e.message, true); } };
    const loBtn = sheet.querySelector('#bib-logout');
    if (loBtn) loBtn.onclick = async () => { await auth.logout(); renderAccountSheet(txt('已登出', 'Signed out')); };
    const delBtn = sheet.querySelector('#bib-del-acct');
    if (delBtn) {
      delBtn.onclick = () => { sheet.querySelector('#bib-del-confirm-box').style.display = 'block'; };
      sheet.querySelector('#bib-del-exec').onclick = async () => {
        if ((sheet.querySelector('#bib-del-input').value || '').trim() !== 'DELETE') {
          renderAccountSheet(txt('請完整輸入大寫 DELETE 以確認', 'Please type DELETE to confirm'), true); return;
        }
        try { await auth.deleteAccount(); renderAccountSheet(txt('帳號與所有個人資料已永久刪除。', 'Account permanently deleted.')); }
        catch (e) { renderAccountSheet(e.message, true); }
      };
    }
    const sendBtn = sheet.querySelector('#bib-send-otp');
    if (sendBtn) {
      sendBtn.onclick = async () => {
        const email = (sheet.querySelector('#bib-email-in').value || '').trim();
        if (!email) return;
        try {
          const r = await auth.sendEmailCode(email);
          sheet.querySelector('#bib-otp-box').style.display = 'block';
          const box = document.createElement('div');
          box.className = 'bib-msg';
          box.textContent = r.delivered ? txt('驗證碼已寄出，請檢查收件匣。', 'Verification code sent.') : txt('伺服器尚未設定 SMTP 寄信。', 'SMTP not yet configured.');
          sheet.querySelector('#bib-otp-box').prepend(box);
        } catch (e) { renderAccountSheet(e.message, true); }
      };
      sheet.querySelector('#bib-verify-otp').onclick = async () => {
        const email = (sheet.querySelector('#bib-email-in').value || '').trim();
        const code = (sheet.querySelector('#bib-otp-in').value || '').trim();
        try { await auth.verifyEmailCode(email, code); renderAccountSheet(txt('登入成功並已同步資料！', 'Signed in and synced!')); }
        catch (e) { renderAccountSheet(e.message, true); }
      };
    }
    const gBtn = sheet.querySelector('#bib-login-google');
    if (gBtn) gBtn.onclick = async () => { try { await window.BibleomeNative.signInGoogle(); renderAccountSheet(txt('Google 登入成功並已同步！', 'Signed in with Google!')); } catch (e) { renderAccountSheet(e.message, true); } };
    const aBtn = sheet.querySelector('#bib-login-apple');
    if (aBtn) aBtn.onclick = async () => { try { await window.BibleomeNative.signInApple(); renderAccountSheet(txt('Apple 登入成功並已同步！', 'Signed in with Apple!')); } catch (e) { renderAccountSheet(e.message, true); } };
  }

  window.BibleomeShell = {
    openAccountDrawer,
    closeAccountDrawer,
    openAiModal,
    closeAiModal,
    goUnified,
    goToCanvas,
    recordRecentStudy,
    getLastStudy,
    isNative
  };

  /* Keep sticky .picker pinned cleanly right below .shellbar (both 1-row desktop & 2-row mobile) */
  function syncShellbarHeight() {
    const sb = document.querySelector('.shellbar');
    if (!sb) return;
    const update = () => {
      const h = Math.ceil(sb.getBoundingClientRect().height);
      if (h > 0) document.documentElement.style.setProperty('--shellbar-h', h + 'px');
    };
    update();
    if (window.ResizeObserver) {
      try { new ResizeObserver(update).observe(sb); } catch (_) {}
    }
    window.addEventListener('resize', update, { passive: true });
    window.addEventListener('hashchange', () => setTimeout(update, 60), { passive: true });
  }

  function init() {
    buildTabBar();
    bindVideoMediaSession();
    injectSubpageSearchTrigger();
    ensureUnifiedScript();
    syncShellbarHeight();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
