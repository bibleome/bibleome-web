// ════════ ML-1：多語言機制 ════════
// bibleome.com = 英文、zh.bibleome.com = 中文。**一份 app 兩個 host**，
// 唔係兩份 code——分開兩份嘅話一定會 drift（呢個 project 已經因為「同一件事兩套實作」
// 中過好多次：訊號燈數字、allusion 條數、chip vs 面板）。
//
// 譯法用 gettext 風格：**中文原文本身就係 key**。
//   T('分段依據')  →  zh: 原樣回　en: 查 MSG_EN['分段依據']，冇就回中文
// 咁樣揀嘅三個理由：
//   ① 中文站 T() 係 identity ⇒ 抽字串**唔可能**整爛中文站（332 條 e2e 係咁保住嘅）
//   ② 唔使發明幾百個 key 名，亦唔會出現 key 同內容對唔上
//   ③ 未譯嘅位英文站見到中文——難睇但**唔會爛**，而且一眼睇得出仲差幾多
// 代價係 key 好長，同埋改中文字面等於改 key。後者用 lint 頂住（見 tools/i18n_audit.py）。

const LANG = (function () {
  const q = new URLSearchParams(location.search).get('lang');
  if (q) return q === 'en' ? 'en' : 'zh-HK';            // ?lang=en 俾測試同預覽用
  const h = location.hostname;
  if (/^zh\./.test(h)) return 'zh-HK';
  if (/(^|\.)bibleome\.com$/.test(h)) return 'en';
  return 'zh-HK';                                        // 本機開發 default 中文
})();

// 英文站先載 msgs-en.js（定義 window.MSG_EN）。載唔到都唔可以爆——
// 頂多係成版中文，好過白畫面。
function T(s) {
  if (LANG === 'zh-HK') return s;
  const m = (typeof MSG_EN !== 'undefined') ? MSG_EN : null;
  return (m && m[s]) || s;
}

// 帶變數嘅句子：T2('本段有 {n} 條連繫', {n: 12})
// 唔用 template literal 直接砌，因為砌完就冇咗 key，查唔到表。
function T2(s, vars) {
  let out = T(s);
  for (const k in (vars || {})) out = out.split('{' + k + '}').join(vars[k]);
  return out;
}

// 明確掛上 window：top-level `const` 喺 classic script **唔會**變成 window 屬性，
// 所以 e2e（由外層 frame 睇入去）攞唔到。呢個唔止係測試方便——
// 生產出問題嗰陣，console 打 LANG 即刻睇到個站以為自己係邊種語言。
window.LANG = LANG;
window.T = T;
window.T2 = T2;

// API 要知道用邊種語言出顯示名（書卷名、tradition_label、問題清單…）。
// 伺服器亦會按 Host 自己判斷，呢個係顯式覆寫，本機開發／?lang= 預覽靠佢。
const API_LANG = LANG;
