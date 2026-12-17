/* Bibleome Guest-First Auth & Cross-Device Sync Client (Project 162, BAPP2)
 * Works identically on Web/PWA (same-origin cookie + localStorage) and
 * Capacitor iOS/Android (Bearer access token + native secure storage).
 */
(function () {
  const LS_NOTES = 'bib_notes_v1';
  const LS_BOOKMARKS = 'bib_bookmarks_v1';
  const LS_ACCESS = 'bib_access_tok';
  const LS_REFRESH = 'bib_refresh_tok';
  const LS_USER = 'bib_user_v1';

  function isCapacitor() {
    return !!(window.Capacitor && typeof window.Capacitor.isNativePlatform === 'function' && window.Capacitor.isNativePlatform());
  }

  function apiBase() {
    if (window.BIBLEOME_API_BASE) return window.BIBLEOME_API_BASE;
    if (isCapacitor() || location.protocol === 'capacitor:' || location.hostname === 'localhost') {
      const lang = document.documentElement.lang || 'zh-Hant-HK';
      return lang.startsWith('en') ? 'https://bibleome.com' : 'https://zh.bibleome.com';
    }
    return '';
  }

  function currentLang() {
    return (document.documentElement.lang || '').toLowerCase().startsWith('en') ? 'en' : 'zh-HK';
  }

  function readJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function writeJson(key, val) {
    try {
      localStorage.setItem(key, JSON.stringify(val));
    } catch (_) {}
  }

  async function saveTokens(access, refresh, user) {
    if (window.BibleomeNative && window.BibleomeNative.saveTokens) {
      await window.BibleomeNative.saveTokens(access, refresh);
    }
    try {
      if (isCapacitor()) {
        if (access) localStorage.setItem(LS_ACCESS, access);
        if (refresh) localStorage.setItem(LS_REFRESH, refresh);
      } else {
        // Web/PWA relies strictly on HttpOnly; Secure; SameSite=Lax cookies — never persist tokens in localStorage
        localStorage.removeItem(LS_ACCESS);
        localStorage.removeItem(LS_REFRESH);
      }
      if (user) writeJson(LS_USER, user);
    } catch (_) {}
  }

  async function clearTokens() {
    if (window.BibleomeNative && window.BibleomeNative.clearTokens) {
      await window.BibleomeNative.clearTokens();
    }
    try {
      localStorage.removeItem(LS_ACCESS);
      localStorage.removeItem(LS_REFRESH);
      localStorage.removeItem(LS_USER);
    } catch (_) {}
  }

  async function getAccessToken() {
    if (!isCapacitor()) return '';
    if (window.BibleomeNative && window.BibleomeNative.getAccessToken) {
      const t = await window.BibleomeNative.getAccessToken();
      if (t) return t;
    }
    return localStorage.getItem(LS_ACCESS) || '';
  }

  async function getRefreshToken() {
    if (!isCapacitor()) return '';
    if (window.BibleomeNative && window.BibleomeNative.getRefreshToken) {
      const t = await window.BibleomeNative.getRefreshToken();
      if (t) return t;
    }
    return localStorage.getItem(LS_REFRESH) || '';
  }

  async function req(path, opts) {
    const o = Object.assign({ method: 'GET', headers: {} }, opts || {});
    const tok = await getAccessToken();
    if (tok) o.headers['Authorization'] = 'Bearer ' + tok;
    if (o.body && typeof o.body === 'object') {
      o.headers['Content-Type'] = 'application/json';
      o.body = JSON.stringify(o.body);
    }
    const base = apiBase();
    if (!base) o.credentials = 'same-origin';
    const resp = await fetch(base + path, o);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const err = new Error(data.detail || 'HTTP ' + resp.status);
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  function getLocalNotes() {
    return readJson(LS_NOTES, []);
  }

  function getLocalBookmarks() {
    return readJson(LS_BOOKMARKS, []);
  }

  function saveLocalBookmark(item) {
    const list = getLocalBookmarks();
    const now = Date.now();
    const key = item.client_key || ('bm:' + (location.hash || '/'));
    const entry = Object.assign({ kind: 'bookmark', deleted: false, updated_at_ms: now }, item, { client_key: key });
    const idx = list.findIndex((x) => x.client_key === key);
    if (idx >= 0) list[idx] = entry;
    else list.unshift(entry);
    writeJson(LS_BOOKMARKS, list);
    return entry;
  }

  function saveLocalNote(clientKey, content, meta) {
    const list = getLocalNotes();
    const now = Date.now();
    const entry = Object.assign(
      { client_key: clientKey, content: content, deleted: false, updated_at_ms: now },
      meta || {}
    );
    const idx = list.findIndex((x) => x.client_key === clientKey);
    if (idx >= 0) list[idx] = entry;
    else list.unshift(entry);
    writeJson(LS_NOTES, list);
    return entry;
  }

  async function syncNow() {
    const payload = {
      notes: getLocalNotes(),
      bookmarks: getLocalBookmarks(),
      lang: currentLang()
    };
    // Use POST /api/user/sync so both same-origin Web & Capacitor CORS work cleanly
    const res = await req('/api/user/sync', { method: 'POST', body: payload });
    if (Array.isArray(res.notes)) writeJson(LS_NOTES, res.notes.filter((n) => !n.deleted));
    if (Array.isArray(res.bookmarks)) writeJson(LS_BOOKMARKS, res.bookmarks.filter((b) => !b.deleted));
    return res;
  }

  async function getMe() {
    try {
      const res = await req('/api/auth/me', { method: 'GET' });
      if (res && res.authenticated && res.user) {
        writeJson(LS_USER, res.user);
        return res.user;
      }
    } catch (_) {}
    const ref = await getRefreshToken();
    if (ref || !isCapacitor()) {
      try {
        const rr = await req('/api/auth/refresh', { method: 'POST', body: ref ? { refresh_token: ref } : {} });
        if (rr && rr.ok) {
          await saveTokens(rr.access_token, rr.refresh_token, rr.user);
          return rr.user;
        }
      } catch (_) {
        await clearTokens();
      }
    }
    return null;
  }

  async function sendEmailCode(email) {
    return req('/api/auth/email/send-code', { method: 'POST', body: { email: email.trim(), lang: currentLang() } });
  }

  async function verifyEmailCode(email, code) {
    const res = await req('/api/auth/email/verify-code', {
      method: 'POST',
      body: { email: email.trim(), code: code.trim(), lang: currentLang() }
    });
    await saveTokens(res.access_token, res.refresh_token, res.user);
    await syncNow().catch(() => {});
    return res;
  }

  async function loginWithOAuth(provider, idToken, displayName) {
    const res = await req('/api/auth/' + provider, {
      method: 'POST',
      body: { id_token: idToken, display_name: displayName || '', lang: currentLang() }
    });
    await saveTokens(res.access_token, res.refresh_token, res.user);
    await syncNow().catch(() => {});
    return res;
  }

  async function logout() {
    const ref = await getRefreshToken();
    await req('/api/auth/logout', { method: 'POST', body: { refresh_token: ref } }).catch(() => {});
    await clearTokens();
  }

  async function deleteAccount() {
    await req('/api/user/account/delete', { method: 'POST', body: { confirm: 'DELETE' } });
    await clearTokens();
    localStorage.removeItem(LS_NOTES);
    localStorage.removeItem(LS_BOOKMARKS);
  }

  window.BibleomeAuth = {
    isCapacitor: isCapacitor,
    getMe: getMe,
    getCachedUser: function () { return readJson(LS_USER, null); },
    getLocalNotes: getLocalNotes,
    getLocalBookmarks: getLocalBookmarks,
    saveLocalBookmark: saveLocalBookmark,
    saveLocalNote: saveLocalNote,
    syncNow: syncNow,
    sendEmailCode: sendEmailCode,
    verifyEmailCode: verifyEmailCode,
    loginWithOAuth: loginWithOAuth,
    logout: logout,
    deleteAccount: deleteAccount
  };
})();
