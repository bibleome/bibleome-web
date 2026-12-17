// ════════ 小組查經 view module（UI-6b）════════
// 一份實作，兩個宿主：舊 /group/ 獨立頁 + 單頁 shell（#/group/b/c）。
// 全域名一律 G 前綴、內聯 handler 一律 gv 前綴——三個 module 同 shell 一齊載入，
// top-level `let BOOKS/CUR/MODE/D` 撞名會直接 SyntaxError，同名 function 更會靜靜哋互相覆蓋。
(function(){
const GV = { host:null, panel:null, onNav:null, inline:false };
let GBOOKS=[], GCUR={b:43,c:21,pid:null}, GMODE='teacher', GD=null;

const GV_HTML=`<div class="picker" id="gvpicker"><div class="wrap">
  <select id="selBook" title="書卷"></select>
  <select id="selCh" title="章"></select>
  <select id="selPsg" title="段落"></select>
  <span class="modebtn on" id="mT" onclick="gvSetMode('teacher')">👩‍🏫 ${T('教師版')}</span>
  <span class="modebtn" id="mS" onclick="gvSetMode('student')">📝 ${T('學生版')}</span>
  <span class="modebtn noprint" onclick="window.print()">🖨️ ${T('列印')}</span>
</div></div>
<div style="padding:14px 0 4px">
  <h1 style="font-size:24px;font-weight:850">${T('小組查經')}</h1>
  <p class="note">歸納式研經法（OIA）：<b>觀察 → 解釋 → 應用</b>。
    次序不能調動——應用基於準確的解釋，解釋基於準確的觀察。
    <br>系統交 O 同 I 嘅材料；<b>A 由你自己寫</b>。</p>
</div>
<div id="out"><div class="loading">${T('載入中…')}</div></div>`;

// 宿主入口。opts: {b,c,pid, panel(html,title), onNav(b,c,pid)}
async function groupMount(host, opts){
  opts = opts||{};
  GV.host=host; GV.panel=opts.panel||(()=>{}); GV.onNav=opts.onNav||(()=>{}); GV.inline=false;
  host.innerHTML = GV_HTML;
  if(opts.b) GCUR.b=+opts.b;
  if(opts.c) GCUR.c=+opts.c;
  GCUR.pid = opts.pid?+opts.pid:null;
  GCUR.v = opts.v?+opts.v:null;
  if(!GBOOKS.length) GBOOKS = await api('/books');
  gvInitPickers(); await gvLoadPassages();
}
async function groupGoto(b,c,pid,v){
  GCUR.b=+b; GCUR.c=+c; GCUR.pid=pid?+pid:null; GCUR.v=v?+v:null;
  gvSyncCh(); await gvLoadPassages();
}
function groupState(){ return GV.host?{b:GCUR.b,c:GCUR.c,pid:GCUR.pid}:null; }
function groupUnmount(){ GV.host=null; GD=null; }
function groupMounted(host){ return GV.host===host && !!host.querySelector('#out'); }

function gvBookOf(n){return GBOOKS.find(x=>x.no===n);}
function gvInitPickers(){
  GV.host.querySelector('#selBook').innerHTML=
    '<optgroup label="舊約">'+GBOOKS.filter(x=>x.t==='OT').map(x=>`<option value="${x.no}">${x.zh}</option>`).join('')+'</optgroup>'+
    '<optgroup label="新約">'+GBOOKS.filter(x=>x.t==='NT').map(x=>`<option value="${x.no}">${x.zh}</option>`).join('')+'</optgroup>';
  GV.host.querySelector('#selBook').value=GCUR.b;
  GV.host.querySelector('#selBook').onchange=e=>{GCUR.b=+e.target.value;GCUR.c=1;GCUR.pid=null;gvSyncCh();gvLoadPassages();};
  GV.host.querySelector('#selCh').onchange=e=>{GCUR.c=+e.target.value;GCUR.pid=null;gvLoadPassages();};
  // 換段落 ⇒ 版本鎖要清（見 GVER 註釋）
  GV.host.querySelector('#selPsg').onchange=e=>{GCUR.pid=+e.target.value;GVER=null;gvLoad();};
  gvSyncCh();
}
function gvSyncCh(){
  const bk=gvBookOf(GCUR.b); if(!bk)return;
  GV.host.querySelector('#selCh').innerHTML=Array.from({length:bk.chapters},(_,i)=>i+1)
    .map(n=>`<option value="${n}" ${n===GCUR.c?'selected':''}>${n} 章</option>`).join('');
}
async function gvLoadPassages(){
  const bk=gvBookOf(GCUR.b); if(!bk)return;
  const d=await api(`/group/passages/${bk.osis}/${GCUR.c}`);
  GV.host.querySelector('#selPsg').innerHTML=d.passages.map(p=>`<option value="${p.id}">${esc(p.label)}</option>`).join('')
    ||'<option value="">（本章冇段落）</option>';
  // 由首頁星圖／經文卡跳過嚟時會帶 ?v=，要揀返**包住嗰節**嘅段落，唔係該章第一段
  const wantV=GCUR.v||null;   // 由宿主傳入（星圖／經文卡跳過嚟會帶節）
  if(!GCUR.pid||!d.passages.find(p=>p.id===GCUR.pid)){
    const hit=wantV?d.passages.find(p=>wantV>=p.v_start&&wantV<=p.v_end):null;
    GCUR.pid=(hit||d.passages[0]||{}).id||null;
    GVER=null;                       // 換咗段落，版本鎖唔可以跟住過去
  }
  if(GCUR.pid){GV.host.querySelector('#selPsg').value=GCUR.pid;gvLoad();}
}
function gvSetMode(m){
  GMODE=m;
  // inline（喺讀經頁段落入面展開）冇教師／學生兩粒掣，所以要 null-safe
  const t=GV.host.querySelector('#mT'), st=GV.host.querySelector('#mS');
  if(t) t.className='modebtn'+(m==='teacher'?' on':'');
  if(st) st.className='modebtn'+(m==='student'?' on':'');
  gvRender();
}

// ── 訊號詳情（用 modal，因為小組查經頁冇側欄）─────────────────────
async function gvShowSig(i){
  const d=GD, s=(d.signals||[])[i]; if(!s) return;
  // 面板一律經宿主（舊頁 = modal、shell = panel stack），module 唔應該識邊種
  const box={ set innerHTML(h){ GV.panel(h, s.icon+' '+s.label.split('（')[0]); } };
  const close='';
  box.innerHTML=`<div class="loading">${T('載入中…')}</div>`;
  const pid=d.passage_id, ref=d.ref;
  try{
    const ctx={mount:h=>{box.innerHTML=h;}, chapter:d.c, tgtRef:ref,
               tgtVerses:(d.verses||[]).map(v=>({v:v.v,text:v.text}))};
    if(s.k==='allusion'){
      await xrOpenAllusions(pid,ctx);
    }else if(s.k==='xref'){
      await xrOpenXrefs(pid,ctx);
    }else if(s.k==='chiasm'){
      const g=await api(`/passage/${pid}/signals`+aiverOne(pid,'?')), ch=g.chiasm;
      box.innerHTML=`<h2 style="font-size:18px">對稱結構（Chiasm）<span class="chip cand">AI 候選</span></h2>
        <p class="note">${esc(ch.ref)}　z=${ch.z}　lift=${ch.lift}<br>系統⑤：以段落做單位，經置換檢定（z≥2）先算數。</p>
        ${ch.units.map(u=>`<div class="item" style="${u.center?'background:rgba(47,214,166,.09);border-radius:7px;padding:6px':''}">
          <b style="color:${u.center?'var(--accent2)':'var(--accent)'};width:26px;display:inline-block">${esc(u.label)}</b>
          <span class="ref">${esc(u.ref)}</span>${u.center?' <span class="chip ok">中心</span>':''}</div>`).join('')}`;
    }else if(s.k==='loss'){
      const vs=(d.verses||[]).slice().sort((a,b)=>(b.loss_pct??0)-(a.loss_pct??0));
      box.innerHTML=`<h2 style="font-size:18px">中譯損耗（系統⑥）</h2>
        <p class="note">本段平均喺全經第 <b>${s.n}</b> 百分位。損耗＝1−cos(原文, 中譯)，愈高愈值得查原文。</p>
        ${vs.map(v=>`<div class="item"><span class="ref" onclick="openVerse(${d.b},${d.c},${v.v})">
          ${d.c}:${v.v}</span><div class="vtext">${esc(v.text)}</div></div>`).join('')}`;
    }else if(s.k==='theme'){
      const t=s.label.replace('主題：','');
      box.innerHTML=`<h2 style="font-size:18px">主題定位（系統②）</h2>
        <p class="note">本段最強主題：<b>${esc(t)}</b></p>
        ${t.split('·').map(x=>`<button class="btn" style="margin:3px"
          onclick="location.href='/topic/?q='+encodeURIComponent('${esc(x)}')">睇「${esc(x)}」喺 66 卷嘅軌跡 →</button>`).join('')}`;
    }else{
      box.innerHTML=`<h2 style="font-size:18px">${esc(s.label)}</h2><p class="note">未有詳細內容。</p>`;
    }
  }catch(e){ box.innerHTML=`<div class="warnbox">載入失敗：${esc(e.message)}</div>`; }
}

// ── 舊版 AI 點講 ──────────────────────────────────────────────
// null＝睇最新未退役嗰版；數字＝鎖死喺嗰個 prompt_ver。
// ⚠️ 版本號係**逐段獨立**嘅——段落 A 有 v8 唔代表段落 B 有。
// 所以換段落一定要清返 null，否則會出現「揀咗 v4 再跳去第二段，靜靜哋乜都冇」。
let GVER = null;

function gvPickVer(v){
  GVER = (v === 'latest' || v == null || v === '') ? null : +v;
  // 同步落共享 map，令讀經頁嘅 **AI 分段**都切返同一版
  // （分段由 /chapter 出，唔經 /group——兩處各自攞數據，唔同步就會出現
  //   「面板睇緊 v4、經文中間嘅 AI 分段仍然係 v8」呢種自相矛盾）
  if (typeof aiverSet === 'function') aiverSet(GCUR.pid, GVER);
  gvLoad();
  // 讀經頁掛住嘅話順手重攞（AI 分段由 /chapter 出，要重新請求先切到版本）
  if (typeof rvReloadAi === 'function') { try { rvReloadAi(); } catch (e) {} }
}

async function gvLoad(){
  GV.host.querySelector('#out').innerHTML='<div class="loading">載入中…</div>';
  try{ GD=await api(`/group/${GCUR.pid}`+(GVER?`?ver=${GVER}`:'')); }
  catch(e){ GV.host.querySelector('#out').innerHTML=`<div class="warnbox">載入失敗：${esc(e.message)}</div>`; return; }
  GV.onNav(GCUR.b,GCUR.c,GCUR.pid);
  gvRender();
}

// 學生版：抽走答案留白（教材每課出兩份文件，呢度一鍵切換）
// ⚠️ 本來叫 TEACH()，同 i18n 嘅 T('…') 撞名——喺 IIFE 入面直接遮蔽咗全域嗰個，
// 令所有 T('字串') 變咗『問教師版係咪開住』，回傳 boolean。改名 TEACH()。
const TEACH=()=>GMODE==='teacher';
const blanks=n=>Array.from({length:n},()=>'<div class="blank"></div>').join('');

function gvRender(){
  const d=GD; if(!d) return;
  // ── AI 內容（2026-08-12 用戶要求：一次生成，填晒 OIA 三層＋迴響）──
  // 三個原則：①一律紫框 .aigen（同機器數據一眼分得出）②原文用 aiGk 貼中文
  // ③冇生成過就成個區塊唔出，唔會留一堆空標題。
  const AI = d.ai || null;
  const AGL = d.ai_gloss || {};
  const KIND = d.obs_kind_label || {};
  const aiG = t => (typeof aiGk === 'function' ? aiGk(t || '', AGL) : esc(t || ''));
  const aiRefs = rs => (rs || []).map(r =>
      `<span class="chip ok" onclick="openVerse(${r.b},${r.c},${r.v})">${esc(aiRefLabel(r))}</span>`).join('');
  const aiFoot = AI ? `<div class="note" style="margin-top:8px"><span class="mono">🤖 ${esc(AI.model)} · ${esc((AI.created_at||'').slice(0,10))}</span></div>` : '';
  const aiBox = (title, body) => body ? `<div class="gsec"><b>🤖 ${title}<span class="aisegtag sub" style="margin-left:6px">AI</span></b>
      <div class="aigen">${body}${aiFoot}</div></div>` : '';
  // 機器清單列到「有咩」，列唔到「呢個分佈本身講緊咩」。呢個係掛喺清單下面嗰一句
  // （2026-08-12 用戶要求：分段依據／七何／重複都加 AI 分析）。
  // 冇生成過、或者模型睇唔出格局就唔出——寧願空白，唔好硬砌一句廢話。
  const lnote = k => {
    const t = (AI && AI.layer_notes || {})[k];
    return t ? `<div class="aigen" style="margin-top:9px">
      <div class="mono" style="color:var(--ai);font-size:11.5px">🤖 ${T('AI 判讀')}</div>
      <div class="vtext" style="margin-top:3px">${aiG(t)}</div></div>` : '';
  };

  const cueList=Object.entries(d.cues||{}).map(([v,cs])=>
    `<div style="padding:3px 0"><b class="mono">v${v}</b> ${cs.map(c=>
      `<span class="fill">${esc(c.label||c.t)}：${esc(c.e)}</span>`).join('')}</div>`).join('');

  // 訊號 chip 之前淨係渲染，冇掛 onclick——撳落去乜都唔會發生。
  const sigs=(d.signals||[]).map((s,i)=>
    `<span class="sig ${s.level} noprint" style="cursor:pointer" onclick="gvShowSig(${i})">${s.icon} ${esc(s.label)}</span>`).join('')
    + (d.signals||[]).map(s=>`<span class="sig ${s.level} printonly">${s.icon} ${esc(s.label)}</span>`).join('');

  // 有分段線索嘅節喺經文度隔行——唔隔行嘅話，下面「分段依據」列咗 v21/v25/v26
  // 都好，讀者喺經文度完全睇唔出邊度轉，兩邊對唔返。段落首節唔使隔（佢本身就係開頭）。
  const scripture=`<div class="scripture">${(d.verses||[]).map(v=>{
    const cs=(d.cues||{})[v.v];
    const brk=cs&&cs.length&&v.v!==d.v_start;
    const lab=brk?`<span class="brklab">${cs.map(c=>esc(c.t)).join('・')}</span>`:'';
    return `<div class="vs${brk?' brk':''}">${lab}<span class="vn">${v.v}</span> <span class="vtext">${esc(v.text)}</span></div>`;
  }).join('')}</div>`;

  // ── O 觀察：機器填九成（Item 2：記言體七何預設收合＋句法縮排視圖 Mechanical Layout）──
  const isDiscourse = d.study_track === 'discourse';
  const sevenInner = `<div style="margin-top:7px">
        <div><span class="mono">${T('何人')}</span> ${(d.who||[]).length?d.who.map(x=>`<span class="fill">${esc(x)}</span>`).join(''):`<span class="note">${T('（原文冇專名——你觀察下有邊啲人？）')}</span>`}</div>
        <div style="margin-top:5px"><span class="mono">${T('何地')}</span> ${(d.where||[]).length?d.where.map(x=>`<span class="fill">${esc(x)}</span>`).join(''):`<span class="note">${T('（未標，你自己搵）')}</span>`}</div>
        <div style="margin-top:5px"><span class="mono">${T('何時')}</span> ${(d.when||[]).length?d.when.map(x=>`<span class="fill">${esc(x)}</span>`).join(''):`<span class="note">${T('（未標）')}</span>`}</div>
        <div style="margin-top:5px"><span class="mono">${T('何事')}</span> <span class="note">${T('起承轉合——你自己歸納')}</span>${blanks(2)}</div>
        <div><span class="mono">${T('何因／何果')}</span> <span class="note">${T('作者有冇講原因同後果？')}</span>${blanks(2)}</div>
      </div>${lnote('seven')}`;
  const seven = isDiscourse
    ? `<details class="gsec" id="oia-seven-discourse"><summary style="cursor:pointer;list-style:revert"><b>${T('七何（記言體：外部寫作場合，點按展開）')}</b></summary>${sevenInner}</details>`
    : `<div class="gsec"><b>${T('七何')}</b>${sevenInner}</div>`;

  const MECH_CLR = {
    inferential: '#5b8bf5',
    causal:      '#f2a33c',
    contrast:    '#e06c75',
    conditional: '#9b72e8',
    purpose:     '#2fd6a6',
    additive:    '#8a95a8',
  };
  const mechRows = Array.isArray(d.mechanical_layout) ? d.mechanical_layout : [];
  const mechLayout = mechRows.length ? `<details class="gsec" id="oia-mech-layout"${isDiscourse?' open':''}>
    <summary style="cursor:pointer;list-style:revert"><b>📐 ${T('句法縮排視圖（Mechanical Layout）')}</b>
      <span class="note" style="font-weight:400;margin-left:6px">${isDiscourse?T('記言體默認展開：以子句縮排與邏輯連接詞辨識主句與論證骨架'):T('記敘體可按需展開：以子句縮排檢視連接詞與語氣轉折')}</span>
    </summary>
    <div style="margin-top:8px;font-size:13.5px;line-height:1.75">${mechRows.map(ln=>{
      const pad = Math.min(3, Number(ln.indent||0)) * 20;
      const c = MECH_CLR[ln.kind] || '';
      const badge = ln.label ? `<span class="mono" style="display:inline-block;padding:0 5px;margin-right:6px;border-radius:4px;font-size:11px;font-weight:700;border:1px solid ${c};color:${c};background:${c}18">${esc(ln.label)}</span>` : '';
      const vtag = ln.v ? `<span class="vn" style="margin-right:6px">${ln.v}</span>` : '';
      return `<div style="padding:2px 0 2px ${pad}px;${pad?`border-left:2px solid ${c||'var(--line)'};margin-left:4px;padding-left:${pad}px`:''}">${vtag}${badge}<span class="vtext">${esc(ln.text)}</span></div>`;
    }).join('')}</div>
  </details>` : '';

  const rep=(d.repeats||[]).length?`<div class="gsec"><b>${T('表達手法：重複')}</b>
    <p class="note">${T('原文層統計（已剔除冠詞、介詞、連接詞）。重複＝作者強調。')}</p>
    ${/* 原文詞一定要帶中文（2026-08-12 用戶要求）。r.zh 由服務端統計對齊出，
         分唔出就係 null——嗰陣淨顯示音譯，唔亂譯。 */''}
    ${d.repeats.map(r=>{
        // 中文行先（貼本段語境）；統計對唔到就用 Strong's 詞典英文包底。
        // 兩樣都冇（詞典本身冇乾淨定義，約一成）就淨顯示音譯——唔會亂譯。
        // 已經係中文嘅詞（人名地名由 entities 出，例如「西門」）唔使再加註——
        // 加咗就變「西門（Simon）」，對中文讀者係噪音。
        const isZh = /[\u4e00-\u9fff]/.test(r.word);
        // 英文站行返英文註（r.en）；中文站行 r.zh，兩者都冇就淨音譯。
        // ⚠️ 之前一律 r.zh 行先——英文站就會喺英文介面貼「靈／肉體」。
        const EN = (typeof LANG!=='undefined' && LANG==='en');
        const g1 = EN ? (r.en || r.zh) : (r.zh || r.en);
        const g = isZh ? null : ((g1 && g1!==r.word) ? g1 : null);
        return `<span class="fill">${esc(r.word)}${
          g ? `<span class="gloss">（${esc(g)}）</span>` : ''} ×${r.n}</span>`;}).join('')}
    <div class="note" style="margin-top:7px">${T('作者點解重複呢啲字？')}${TEACH()?'':T('（寫低你嘅睇法）')}</div>${blanks(1)}
    ${lnote('repeats')}</div>`:'';

  // inline（喺讀經頁段落下面展開）：經文同訊號燈段落頭已經有咗，唔好出多次。
  // 順帶避開一個 bug——同時展開幾段嘅話 GD 只記得最後一段，
  // 撳早前嗰段嘅訊號燈會攞錯資料。
  const xtHi=(d.xt_verses||[]).filter(x=>(x.xt_var_pct||0)>=90);
  const notesByV={};
  (AI&&AI.divergence_notes||[]).forEach(n=>{ (notesByV[n.v]=notesByV[n.v]||[]).push(n); });
  const xtSec=xtHi.length?`<div class="gsec"><b>🔀 ${T('譯本分歧')}</b>
    <p class="note">${T('每個譯本都係一份凍結咗嘅解經判斷。分歧位＝原文真係有超過一種讀法。')}</p>
    ${xtHi.map(x=>{
      const texts=x.xt_texts||{};
      const hl=x.xt_hl||{};
      const rows=Object.keys(texts).map(k=>{
        const toks=hl[k];
        const nm=xtLabel(k);
        const body=toks?toks.map(t=>t.d?`<mark class="xthit">${esc(t.w)}</mark>`:esc(t.w)).join(' '):esc(texts[k]);
        return `<div class="xtrow"><div class="mono">${esc(nm)}</div><div class="vtext">${body}</div></div>`;
      }).join('');
      const ai=(notesByV[x.v]||[]).map(n=>`<div class="aigen" style="margin-top:8px">
        <div class="mono" style="color:var(--ai);font-size:11.5px">🤖 ${T('AI 判讀')}</div>
        <div class="vtext">${aiG(n.note||'')}</div>
        ${(n.readings||[]).map(r=>`<div class="note">${esc(r.rendering||'')}
          <span class="mono">（${(r.trans||[]).join(' / ')}）</span></div>`).join('')}
      </div>`).join('');
      return `<div class="item"><span class="ref">${d.c}:${x.v}</span>
        <span class="mono">${T2('全經第 {n} 百分位',{n:x.xt_var_pct})}</span>${rows}${ai}</div>`;
    }).join('')}</div>`:'';

  // ── 🔎 Tacit 閱讀前須知（reading_lens，選填：舊段無則不渲染）──
  const rlRaw = (TEACH() && AI && AI.reading_lens && typeof AI.reading_lens === 'object') ? AI.reading_lens : null;
  const rlRows = rlRaw ? [
    ['發言與受眾', rlRaw.speaker_addressee],
    ['預期落差與沉默', rlRaw.expectation_gap],
    ['譯本與誤讀提醒', rlRaw.trap_alert],
  ].filter(([,v]) => v && String(v).trim()) : [];
  const READING_LENS = rlRows.length ? `<div class="gsec" id="oia-reading-lens" style="background:rgba(47,214,166,.08);border:1.5px solid rgba(47,214,166,.45);border-radius:11px;padding:12px 14px;margin:10px 0 12px">
    <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin-bottom:6px">
      <b style="font-size:14.5px;color:var(--accent2)">🔎 ${T('閱讀前須知')}</b>
      <span class="aisegtag sub">Tacit</span>
    </div>
    ${rlRows.map(([k,v]) => `<div style="margin:4px 0;font-size:14px"><b class="mono" style="color:var(--accent2)">${T(k)}：</b><span>${aiG(v)}</span></div>`).join('')}
  </div>` : '';

  // ── ⚖️ 平行經文三欄對照（parallel_comparison，選填：僅有平行經文時出現）──
  const pcArr = (TEACH() && AI && Array.isArray(AI.parallel_comparison)) ? AI.parallel_comparison.filter(x => x && (x.only_here || x.only_parallel || x.editorial_shift)) : [];
  const PAR_COMP = pcArr.length ? `<div class="gsec" id="oia-par-comp" style="border-left:3.5px solid var(--accent);padding:11px 14px;margin:10px 0">
    <b>⚖️ ${T('平行經文三欄對照')} <span class="aisegtag sub" style="margin-left:4px">AI</span></b>
    ${pcArr.map(p => `<div style="margin-top:9px;padding:9px 11px;background:var(--bg2);border:1px solid var(--line);border-radius:9px">
      <div style="font-weight:700;font-size:13.5px;margin-bottom:5px;color:var(--accent)">↔ ${esc(p.parallel_ref || '')}</div>
      ${p.only_here ? `<div style="margin:3px 0;font-size:13.5px"><span class="mono" style="color:var(--accent2)">${T('僅見本段')}：</span>${aiG(p.only_here)}</div>` : ''}
      ${p.only_parallel ? `<div style="margin:3px 0;font-size:13.5px"><span class="mono" style="color:var(--warn)">${T('僅見平行段')}：</span>${aiG(p.only_parallel)}</div>` : ''}
      ${p.editorial_shift ? `<div style="margin:4px 0 0;font-size:13.5px"><b>${T('編輯改寫焦點')}：</b>${aiG(p.editorial_shift)}</div>` : ''}
    </div>`).join('')}
  </div>` : '';

  // ── 🧭 Tacit 查經技巧徽章與文體框架（meta.genre_frame + meta.craft_moves_used）──
  const aiMeta = (AI && AI.meta && typeof AI.meta === 'object') ? AI.meta : {};
  const cmUsed = Array.isArray(aiMeta.craft_moves_used) ? aiMeta.craft_moves_used.filter(Boolean) : [];
  const TACIT_META_BAR = (aiMeta.genre_frame || cmUsed.length) ? `<div class="note noprint" id="oia-tacit-bar" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:4px 0 10px">
    ${aiMeta.genre_frame ? `<span style="padding:2px 9px;border-radius:999px;background:var(--bg2);border:1px solid var(--line);font-size:12.5px">📐 ${esc(aiMeta.genre_frame)}</span>` : ''}
    ${cmUsed.length ? `<span style="font-size:12px;opacity:.85">${T('查經技巧')}：</span>` + cmUsed.map(c => `<a href="/tacit/#${encodeURIComponent(c)}" style="text-decoration:none;font-family:ui-monospace,Menlo,monospace;font-size:11.5px;padding:1px 7px;border-radius:6px;background:rgba(91,140,255,.14);border:1px solid rgba(91,140,255,.38);color:var(--accent)" title="${esc(c)}">${esc(c)}</a>`).join('') : ''}
  </div>` : '';

  const TACIT_OBS_KINDS = {voice_silence:1, parallel_diff:1, lexical_trap:1, macro_frame:1};
  const O=`<div class="oia"><h2>O　${T('觀察')} <small>${T('Observation — 作者記載咗咩事實，務求精確、詳盡、客觀')}</small></h2></div>
    ${GV.inline?'':scripture}
    ${(sigs&&!GV.inline)?`<div class="gsec"><b>🔗 ${T('正典連繫')}</b>
      <p class="note">${T('呢段同聖經其他地方點樣扣連——撳落去睇舊約迴響、邊啲經文引用緊呢段、同埋每條連繫嘅證據。')}</p>
      <div style="margin-top:7px">${sigs}</div></div>`:''}
    <div class="gsec"><b>📐 ${T('分段依據')}</b>
      <p class="note">${T('呢一段點解係咁切？原文形態學抽出嘅線索（教材八線索）。')}</p>
      ${cueList||`<span class="note">${T('本段冇偵測到線索——分段靠語義（內容）。')}</span>`}
      ${d.superscription?`<div class="note" style="margin-top:8px">📜 標題：${esc(d.superscription)}</div>`:''}
      ${lnote('cues')}
    </div>
    ${xtSec}
    ${seven}${mechLayout}${rep}
    ${READING_LENS}${PAR_COMP}
    ${aiBox(T('AI 觀察'), (AI&&AI.observations||[]).map(o=>
      `<div style="margin:6px 0">・<span class="aisegk"${TACIT_OBS_KINDS[o.kind]?' style="background:rgba(47,214,166,.16);color:var(--accent2);border:1px solid rgba(47,214,166,.45)"':''}>${esc(KIND[o.kind]||o.kind||'')}</span>
        ${aiG(o.point)}<div>${aiRefs(o.support)}</div></div>`).join('')
      + ((AI&&AI.observations||[]).length?`<p class="note" style="margin-top:8px">
        ${T('呢啲係 AI 提出嘅觀察候選，同上面機器抽嘅七何／重複詞唔同源——自己核對過先算數。')}</p>`:''))}`;

  const O_KG = `<div id="kg-oia-box" class="gsec noprint" style="display:none;margin-top:10px"></div>`;

  // ── I 解釋：機器填一半（A 類掛答案、B/C 唔掛）──
  // 問題清單 = 系統問題（掛住 AI 答案）+ AI 難點（2026-08-12 用戶要求：整合入問題清單）。
  // 之前答案同難點各自一個紫框排喺清單下面，等於叫人喺兩個地方對住睇同一條問題。
  // AI 答案一律排喺**填充線之後**——順序就係態度：你自己答完先睇 AI，唔係反過嚟。
  const qAns = a => a ? `<div class="aigen" style="margin-top:7px">
      <div class="mono" style="color:var(--ai);font-size:11.5px">🤖 ${T('AI 答案')}</div>
      <div class="vtext" style="margin:3px 0">${aiG(a.answer)}</div>${aiRefs(a.support)}</div>` : '';
  const qrow = (cls, txt, note, body) => `<div class="qrow"><div class="qcls q${cls}">${
      cls==='X'?'＋':cls}</div>
    <div style="flex:1"><div>${txt}</div>
    <div class="note" style="font-size:11.5px;margin-top:2px">${note}</div>${body}</div></div>`;

  const qs_=(d.questions||[]).map(q=>{
    const cls=q.cls;
    const note=cls==='A'?T('可查——有材料'):cls==='B'?T('未必有確定答案，要平衡各說'):T('核心信息——冇標準答案');
    return qrow(cls, esc(q.q), note, (TEACH()?'':blanks(2)) + qAns(q.ai_answer));
  }).join('')
  // 模型自己另外答嘅（配唔返落任何一條系統問題）——唔可以靜靜掉，嗰啲往往係好問題。
  + ((AI&&AI.answers_extra||[]).map(a=>
      qrow('X', '🤖 '+aiG(a.question), `${T('AI 另外提出嘅問題（唔喺系統清單入面）')}`,
           (TEACH()?'':blanks(2)) + qAns(a))).join(''))
  ;
  // 方案 B 第一步（2026-12-02）：OIA 保持純粹歸納，唔喺查經正文內貼後期宗派標籤；
  // 歷代教會、信經與宗派討論統一由底部 #theology-ext 延伸至 /theology/（DB 原有 tensions 保留唔刪）。

  const RING_CLR = {1:'#2fd6a6', 2:'#5b8bf5', 3:'#f2a33c', 4:'#b18cf2'};
  const anch=(d.anchors||[]).length?`<div class="gsec"><b>🔗 ${T('解釋錨點（以經解經）')}</b>
    <p class="note">${T('語義最近鄰 ∩ cross-ref（讀者投票）∩ 同主題。三個都中＝三重錨，最穩。')} · ${T('按同心圓由近至遠排序（同卷 → 同作者群 → 同約 → 跨約）')}</p>
    ${TEACH()?d.anchors.map(a=>{
      const rc = RING_CLR[a.ring] || 'var(--muted)';
      const rbadge = a.ring ? `<span class="mono" style="display:inline-block;padding:0 6px;margin-left:6px;border-radius:999px;font-size:11px;font-weight:700;border:1px solid ${rc};color:${rc};background:${rc}18">R${a.ring} ${esc(a.ring_label||'')}</span>` : '';
      return `<div class="item"><span class="mono">v${a.from_v} →</span>
      <span class="ref" onclick="openVerse(${a.b},${a.c},${a.v})">${esc(a.ref)}</span>${rbadge}
      <span class="mono" style="color:${a.level==='triple'?'var(--accent2)':'var(--muted)'};font-weight:700"> ${a.level==='triple'?T('三重錨'):T('雙重錨')}</span>
      <div class="vtext">${esc(a.text)}</div></div>`;
    }).join('')
      :`<p class="note">${T('（學生版：自己搵下有邊啲相關經文）')}`+blanks(3)+'</p>'}</div>`:'';

  const I=`<div class="oia"><h2>I　${T('解釋')} <small>${T('Interpretation — 呢段對當時受眾有咩意義')}</small></h2></div>
    <div class="gsec"><b>${T('問題清單')}</b>
      <p class="note"><b class="qcls qA" style="display:inline-grid;width:18px;height:18px">A</b> ${T('說明事實')}
        <b class="qcls qB" style="display:inline-grid;width:18px;height:18px;margin-left:8px">B</b> ${T('尋找原因')}
        <b class="qcls qC" style="display:inline-grid;width:18px;height:18px;margin-left:8px">C</b> ${T('發掘含義')}
        <br><span class="note">${T('出自《基本查經法》第四課。三類問題嘅可答性唔同——A 多能找到答案，B 未必有確定答案，C 同核心信息有關。')}${AI?`
        <b>${T('AI 答案一律排喺填充線之後')}</b>——${T('自己答完先睇。')}`:''}</span></p>
      ${qs_}
    </div>${anch}
    ${(()=>{
      const ci = (TEACH() && AI && AI.context_insight && typeof AI.context_insight === 'object' && (AI.context_insight.background_lens || AI.context_insight.misreading_cleared)) ? AI.context_insight : null;
      const isEnUI = (window.LANG && String(window.LANG).startsWith('en')) || location.hostname==='bibleome.com';
      const thesesTitle = ci
        ? (isEnUI ? 'I-1 Inner-Textual Theses (Grounded Strictly in Passage Text)' : 'I-1 經文內證主旨（純從本段文本與結構成立）')
        : T('主旨候選');
      const thesesHtml = aiBox(thesesTitle, (AI&&AI.theses||[]).map(x=>
        `<div style="margin:5px 0">・${aiG(x.claim)}<div>${aiRefs(x.support)}</div></div>`).join(''));
      if(!ci) return thesesHtml;
      const tags = Array.isArray(ci.source_tags) ? ci.source_tags.map(tg => `<span class="chip">${esc(tg)}</span>`).join(' ') : '';
      const ciBody = `<div style="margin:4px 0;line-height:1.55">
        ${ci.background_lens ? `<div style="margin-bottom:6px">${aiG(ci.background_lens)}</div>` : ''}
        ${ci.misreading_cleared ? `<div class="note" style="padding:5px 9px;border-left:2.5px solid #d97706;background:rgba(217,119,6,0.06);border-radius:4px;color:var(--ink,inherit)"><b>⚠️ ${isEnUI ? 'Modern Misreading Cleared' : '現代誤讀排雷'}：</b>${aiG(ci.misreading_cleared)}</div>` : ''}
        ${tags ? `<div style="margin-top:6px;display:flex;gap:5px;flex-wrap:wrap">${tags}</div>` : ''}
      </div>`;
      const ciTitle = isEnUI
        ? 'I-2 Historical & Cultural Deepening (Geo · Kinship · Chrono · Archaeology · Culture)'
        : 'I-2 時空與文化背景深化（加入地理・家譜・年曆・考古文化後所見）';
      return thesesHtml + aiBox(ciTitle, ciBody);
    })()}
`;

  // ── A 應用：機器填零。全頁最空嘅地方（教材：其對生命的震撼比列出十點更有意思）──
  const A=`<div class="oia"><h2>A　${T('應用')} <small>${T('Application — 在聖經的亮光中加以實踐')}</small></h2></div>
    <div class="applybox">
      <p class="note">${T('古為今用三步：')}<b>${T('1 理解經文對當日受眾的意義 → 2 尋找一般通則 → 3 今日處境的應用')}</b>
        <br>${T('頭兩步小組一齊傾，第三步各人自己寫。')}</p>
      ${d.principle&&TEACH()?`<div class="aigen" style="margin:10px 0">
        <span class="mono">${T('一般通則（AI 摘要，可討論、可推翻）')}</span>
        <div style="margin-top:4px">${esc(d.principle)}</div></div>`:''}
      <div style="margin-top:14px"><b>${T('應用提問')}</b>
        <span class="note">（${T('按文體')}：${esc(d.genre_label||d.genre||'—')}）</span>
        <p class="note" style="margin-top:5px">${(d.apply_prompts||[]).map(x=>'・'+esc(x)).join('<br>')}</p>
        <p class="note">${T('出自《基本查經法》第五課應用提問')}</p>
      </div>
      ${blanks(6)}
      ${/* ⚠️ AI 應用**一定要**排喺 blanks（用戶自己寫嗰度）之後。
           本 project 立場係「A 格留白，越白嘅地方越係你嘅」——
           擺喺前面就變咗代用戶應用，同教材立場相反。擺後面＝做對照partner。 */''}
      ${aiBox(T('AI 應用（睇完自己寫先好參考）'), (AI&&AI.applications||[]).map(x=>
        `<div style="margin:8px 0"><div class="mono" style="color:var(--ai)">${T('對象')}：${esc(x.for_whom||'')}</div>
          ${x.bridge?`<div class="note" style="margin:3px 0;padding:3px 8px;border-left:2.5px solid var(--accent2);font-size:13px">🌉 <b>${T('古今橋樑')}：</b>${aiG(x.bridge)}</div>`:''}
          <div style="margin:3px 0">${aiG(x.principle)}</div>
          <div class="vtext" style="margin:3px 0">❓ ${aiG(x.question)}</div>${aiRefs(x.support)}</div>`).join('')
        + ((AI&&AI.applications||[]).length?`<p class="note" style="margin-top:8px">
          ${T('AI 出嘅係開放式問題唔係指示。應用係你同神之間嘅事，呢度只係多一個角度。')}</p>`:''))}
      <div class="noprint" style="margin-top:12px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <button class="btn pri" onclick="openSOAP(${d.b},${d.c},${d.v_start},${d.passage_id})">✍️ ${T('寫低我嘅應用（SOAP）')}</button>
        <span class="note">${T('你寫嘅嘢唔會俾 AI 讀。工具唔代替禱告、聖靈同教會群體。')}</span>
      </div>
    </div>`;

  // ── 舊版 AI 點講（面板最底）────────────────────────────────
  // 得一個版本就唔出——冇得揀嘅選單淨係阻住。
  const vs = (AI && AI.versions) || [];
  const V = (vs.length > 1) ? `
    <div class="gsec noprint" style="margin-top:18px">
      <b>🕘 ${T('舊版 AI 點講')}</b>
      <p class="note">${T('每次改 prompt 或者換模型都會留低一份。撳一個版本，呢個面板嘅所有 AI 內容——觀察／主旨／難點／應用／迴響註解／AI 分段——都會一齊切返嗰版。')}</p>
      <div class="verlist">
        ${vs.map(v=>{
          const on = (GVER ? v.ver===GVER : v.ver===AI.prompt_ver);
          return `<div class="verrow${on?' on':''}" onclick="gvPickVer(${v.ver})">
            <span class="vernum">v${v.ver}</span>
            <span class="vermodel mono">${esc(v.model)}</span>
            <span class="verat mono">${esc(v.at)}</span>
            <span class="vertag">${on?('● '+T('顯示緊')):''}${
              v.ver===AI.cur_ver?(' '+T('最新')):''}${
              v.retired?(' <span style="color:var(--bad)">⚑ '+T('已退役')+'</span>'):''}</span>
          </div>`;}).join('')}
      </div>
      ${GVER?`<div class="warnbox" style="margin-top:10px">
        ${T('你而家睇緊舊版本。呢啲內容可能已經被新版取代或者修正過。')}
        <button class="btn" style="margin-left:8px" onclick="gvPickVer('latest')">↩ ${T('返最新版')}</button>
      </div>`:''}
    </div>` : '';

  // ── 💡 洞見（Insight）：完成 OIA 後最有汁嘅一點（舊段未有此欄時唔出，唔留空框）──
  const insRaw = TEACH() && AI ? AI.insight : null;
  let INSIGHT = '';
  if (insRaw) {
    if (typeof insRaw === 'string' && insRaw.trim()) {
      INSIGHT = `<div class="gsec" id="oia-insight" style="background:rgba(242,163,60,.09);border:1.5px solid rgba(242,163,60,.52);border-radius:11px;padding:13px 15px;margin:12px 0 14px">
        <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap">
          <b style="font-size:15px;color:var(--warn)">💡 ${T('洞見')}</b>
          <span class="aisegtag sub">AI</span>
          <span class="note" style="margin:0">${T('本段 OIA 最值得留意嘅一點')}</span>
        </div>
        <div class="vtext" style="margin-top:8px;line-height:1.65">${aiG(insRaw)}</div>
        ${aiFoot}
      </div>`;
    } else if (typeof insRaw === 'object' && (insRaw.headline || insRaw.body)) {
      const hl = insRaw.headline ? `<div style="font-size:15.5px;font-weight:800;line-height:1.48;margin-top:7px">${aiG(insRaw.headline)}</div>` : '';
      const bd = insRaw.body ? `<div class="vtext" style="margin-top:6px;line-height:1.68">${aiG(insRaw.body)}</div>` : '';
      const refs = (insRaw.support && insRaw.support.length) ? `<div style="margin-top:7px">${aiRefs(insRaw.support)}</div>` : '';
      INSIGHT = `<div class="gsec" id="oia-insight" style="background:rgba(242,163,60,.09);border:1.5px solid rgba(242,163,60,.52);border-radius:11px;padding:13px 15px;margin:12px 0 14px">
        <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap">
          <b style="font-size:15px;color:var(--warn)">💡 ${T('洞見')}</b>
          <span class="aisegtag sub">AI</span>
          <span class="note" style="margin:0">${T('本段 OIA 最值得留意嘅一點')}</span>
        </div>
        ${hl}${bd}${refs}${aiFoot}
      </div>`;
    }
  }

  // ── 🏷️ 雙層處境標籤（Layer 1 信仰與內心 ＋ Layer 2 現代生活處境）──
  const htArr = (TEACH() && AI && Array.isArray(AI.hashtags)) ? AI.hashtags : [];
  let HASHTAGS = '';
  if (htArr.length) {
    const srcIcon = s => s==='insight' ? '💡' : (s==='application' ? '🎯' : '✨');
    const l1Arr = htArr.filter(h => Number(h.layer || 1) !== 2);
    const l2Arr = htArr.filter(h => Number(h.layer || 1) === 2);
    const renderL1 = h => {
      const sl = h.slug || '', lb = h.label || sl, wy = h.why || '';
      return `<a class="modebtn" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px;border-radius:999px;padding:5px 11px;font-size:13px" href="/hashtags/?tags=${encodeURIComponent(sl)}" title="${esc(wy)}"><span>${srcIcon(h.source)}</span><span>#${esc(lb)}</span></a>`;
    };
    const renderL2 = h => {
      const sl = h.slug || '', lb = h.label || sl, wy = h.why || '';
      return `<a class="modebtn" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px;border-radius:999px;padding:5px 11px;font-size:13px;background:rgba(27,122,74,.11);border:1px solid rgba(27,122,74,.45);color:var(--ok,#1b7a4a);font-weight:700" href="/hashtags/?layer=2&tags=${encodeURIComponent(sl)}" title="${esc(wy)}"><span>🧭</span><span>#${esc(lb)}</span></a>`;
    };
    const l1Row = l1Arr.length ? `<div style="display:flex;align-items:center;flex-wrap:wrap;gap:7px">
      ${l2Arr.length ? `<span class="note" style="margin:0;font-size:11.5px;font-weight:700;min-width:96px">🏷️ ${T('信仰與內心處境')}</span>` : ''}
      ${l1Arr.map(renderL1).join('')}
    </div>` : '';
    const l2Row = l2Arr.length ? `<div style="display:flex;align-items:center;flex-wrap:wrap;gap:7px;${l1Arr.length ? 'margin-top:8px;padding-top:8px;border-top:1px dashed var(--line)' : ''}">
      <span class="note" style="margin:0;font-size:11.5px;font-weight:700;color:var(--ok,#1b7a4a);min-width:96px">🧭 ${T('現代生活處境')}</span>
      ${l2Arr.map(renderL2).join('')}
    </div>` : '';
    HASHTAGS = `<div class="gsec noprint" id="oia-hashtags" style="margin:10px 0 12px;padding:11px 14px;border:1px solid var(--line);border-radius:11px;background:var(--bg2)">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <b style="font-size:14px">🏷️ ${T('處境標籤')}</b>
          <span class="note" style="margin:0">${T('按人生處境與洞見橫向探索相關經文')}</span>
        </div>
        <a class="lnk" style="font-size:12.5px" href="/hashtags/">${T('探索全部處境標籤')} →</a>
      </div>
      ${l1Row}${l2Row}
    </div>`;
  }

  GV.host.querySelector('#out').innerHTML=`
    <h2 style="font-size:22px;font-weight:850;margin-top:6px">${esc(d.ref)}
      ${d.title?`<span class="note" style="font-size:14px;font-weight:600">${esc(d.title)}</span>`:''}</h2>
    <p class="note">${T('文體')}：<b>${esc(d.genre_label||d.genre||'—')}</b>　${
      TEACH()?'👩‍🏫 '+T('教師版（有材料）'):'📝 '+T('學生版（留白，自己填）')}<span id="oia-tl-chip"></span></p>
    ${TACIT_META_BAR}
    ${O}<div id="o-mesh-box" class="gsec noprint" style="display:none;margin-top:10px"></div>${O_KG}${I}${A}${INSIGHT}<div id="motif-hud-ext" class="gsec noprint" style="display:none;margin-top:12px"></div><div id="scholar-hud-ext" class="gsec noprint" style="display:none;margin-top:12px"></div>${HASHTAGS}<div id="oia-groups-ext" class="gsec noprint" style="display:none;margin-top:10px"></div><div id="theology-ext" class="gsec noprint" style="display:none;margin-top:16px"></div>${V}`;
  gvLoadKgPassage(d.passage_id);
  gvLoadTheologyJump(d.passage_id);
  gvLoadTimelineChip(d.passage_id);
  gvLoadMeshPassage(d.passage_id);
  gvLoadGroupOiaJump(d.passage_id);
  gvLoadCanonicalMotifs(d.passage_id);
  gvLoadScholarCrossovers(d.passage_id);
}

// ── 就地展開查經材料（查經模式：喺讀經頁每個段落下面）──────────────
// 用返同一份 gvLoad/gvRender，唔另寫一份 OIA renderer——
// 「同一件事兩套實作」今日已經整死過兩次（訊號燈數字、小組查經舊面板）。
async function groupInline(pid, el, opts){
  opts = opts||{};
  el.innerHTML = `<div class="oiahd">
      <b>${T('查經材料（OIA）')}</b>
      <span class="modebtn ${GMODE==='teacher'?'on':''}" onclick="gvSetMode('teacher')">👩‍🏫 ${T('教師版')}</span>
      <span class="modebtn ${GMODE==='student'?'on':''}" onclick="gvSetMode('student')">📝 ${T('學生版')}</span>
      <span class="modebtn noprint" onclick="window.print()">🖨️ ${T('列印')}</span>
    </div><div id="out"><div class="loading">${T('載入中…')}</div></div>`;
  GV.host = el; GV.inline = true;     // inline 宿主就係呢個段落容器
  GV.panel = opts.panel || (()=>{});
  GV.onNav = ()=>{};                  // inline 唔改 URL（URL 由讀經頁話事）
  GCUR.pid = pid;
  await gvLoad();
}



async function gvLoadCanonicalMotifs(pid){
  const box = GV.host && GV.host.querySelector('#motif-hud-ext');
  if(!box || !pid) return;
  try{
    const lg = (window.LANG && String(window.LANG).startsWith('en')) || location.hostname==='bibleome.com' ? 'en' : 'zh-HK';
    const isEn = lg === 'en';
    const r = await fetch(`/api/motifs/passage/${encodeURIComponent(pid)}?lang=${encodeURIComponent(lg)}&limit=3`);
    if(!r.ok) return;
    const d = await r.json();
    const motifs = d.canonical_motifs || [];
    const echoes = d.cross_lexical_echoes || [];
    if(!motifs.length && !echoes.length){ box.style.display='none'; return; }

    const stageLabel = s => {
      const m = {
        origin: isEn ? '1. Origin' : '① 源頭',
        deepening: isEn ? '2. Deepening' : '② 深化',
        fulfillment_reversal: isEn ? '3. Fulfillment / Reversal' : '③ 應驗／翻轉',
        ethics_consummation: isEn ? '4. Ethics / Consummation' : '④ 群體倫理／終末',
      };
      return m[s] || s;
    };

    const motifCards = motifs.map(m => {
      const otChips = (m.ot_bridges || []).slice(0,3).map(b =>
        `<a class="modebtn" style="text-decoration:none;font-size:11px;padding:2px 7px" href="/#/orig?strong=${encodeURIComponent(b.strong_no)}" title="${esc(b.gloss || '')}">${esc(b.strong_no)} ${esc(b.lemma || '')}</a>`
      ).join('');
      const ntChips = (m.nt_bridges || []).slice(0,3).map(b =>
        `<a class="modebtn" style="text-decoration:none;font-size:11px;padding:2px 7px" href="/#/orig?strong=${encodeURIComponent(b.strong_no)}" title="${esc(b.gloss || '')}">${esc(b.strong_no)} ${esc(b.lemma || '')}</a>`
      ).join('');

      const timelineNodes = (m.anchors || []).map(a => {
        const cur = !!a.is_current;
        const bg = cur ? 'background:var(--pri,#1f5fa8);color:#fff;border-color:var(--pri,#1f5fa8);font-weight:800' : 'background:var(--bg2);border-color:var(--line)';
        const href = `/#/study/${a.book_no}/${a.chapter}?v=${a.verse}`;
        const badge = cur ? (isEn ? ' ★ HERE' : ' ★ 本段') : '';
        return `<a style="text-decoration:none;color:inherit;display:inline-flex;flex-direction:column;gap:2px;padding:6px 10px;border:1px solid var(--line);border-radius:9px;min-width:118px;${bg}" href="${href}" title="${esc(stageLabel(a.stage))} · ${(a.strongs||[]).join(', ')}">
          <span style="font-size:10.5px;opacity:.82">${esc(stageLabel(a.stage))}</span>
          <span style="font-size:12.5px;font-weight:750">${esc(a.ref)}${badge}</span>
        </a>`;
      }).join('<span style="align-self:center;opacity:.45;font-weight:700">→</span>');

      return `<div style="margin-top:10px;padding:12px 14px;border:1px solid var(--line);border-left:4px solid #2b6cb0;border-radius:11px;background:var(--bg)">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap">
            <span style="font-size:11.5px;font-weight:800;padding:2px 8px;border-radius:999px;background:rgba(43,108,176,.13);color:#2b6cb0">🔗 ${isEn ? 'Canonical Verified' : '正典雙重驗證線'}</span>
            <a class="lnk" style="display:inline;font-size:15px;font-weight:850" href="/motifs/?id=${m.motif_id}">${esc(m.title)}</a>
            ${m.is_anchor ? `<span style="font-size:11px;font-weight:750;padding:1px 7px;border-radius:999px;background:rgba(24,121,72,.12);color:#187948">${isEn ? 'Canonical Landmark' : '正典核心錨點'}</span>` : ''}
          </div>
          <span class="note" style="margin:0;font-size:11.5px">${m.ot_books} OT + ${m.nt_books} NT ${isEn ? 'books' : '卷'} · ${m.covered_passages} ${isEn ? 'passages' : '段'}</span>
        </div>
        <div style="display:flex;align-items:center;flex-wrap:wrap;gap:5px;margin-bottom:8px">
          ${otChips}<span style="font-size:12px;font-weight:800;opacity:.6">↔ LXX ↔</span>${ntChips}
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:stretch;margin:8px 0">${timelineNodes}</div>
        <div style="font-size:13.2px;line-height:1.58;margin-top:6px">${esc(m.arc_summary || '')}</div>
        <details style="margin-top:6px">
          <summary style="cursor:pointer;font-size:12.5px;font-weight:750;color:#2b6cb0">${isEn ? 'Meaning Shift & Four-Tradition Tension ↘' : '展開語意演變重心與四傳統張力 ↘'}</summary>
          ${m.meaning_shift ? `<div style="margin-top:7px;padding:8px 10px;border-radius:8px;background:var(--bg2);font-size:13px;line-height:1.55"><b>🔄 ${isEn ? 'Meaning Shift:' : '語意重心演變：'}</b>${esc(m.meaning_shift)}</div>` : ''}
          ${m.open_tension ? `<div style="margin-top:6px;padding:8px 10px;border-radius:8px;background:rgba(194,109,10,.08);border-left:3px solid #c26d0a;font-size:13px;line-height:1.55"><b>⚖️ ${isEn ? 'Four-Tradition Open Tension:' : '四傳統詮釋張力：'}</b>${esc(m.open_tension)}</div>` : ''}
          <div style="margin-top:6px"><a class="lnk" style="font-size:12px" href="/motifs/?id=${m.motif_id}">${isEn ? 'Open Full Canonical Motif Card →' : '查看完整正典母題演變卡 →'}</a></div>
        </details>
      </div>`;
    }).join('');

    const echoCards = echoes.length ? `<div style="margin-top:10px;padding:11px 13px;border:1px solid rgba(180,116,18,.35);border-left:4px solid #b47412;border-radius:11px;background:rgba(180,116,18,.06)">
      <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin-bottom:6px">
        <span style="font-size:11.5px;font-weight:800;padding:2px 8px;border-radius:999px;background:rgba(180,116,18,.15);color:#9a5d08">💡 ${isEn ? 'OIA Cross-Lexical Deep Echoes' : 'OIA 跨詞深層呼應'}</span>
        <span class="note" style="margin:0;font-size:11.5px">${isEn ? 'Zero shared Strong\'s & zero direct cross-refs — independently surfaced via OIA deep meaning + Blind Critic audit' : '零共享原文詞、零直接串珠表——由 OIA 深層語意與反回音室盲審獨立辨識的結構呼應'}</span>
      </div>
      ${echoes.slice(0,3).map(e => `
        <div style="margin-top:6px;padding:8px 10px;border-radius:8px;background:var(--bg);border:1px solid var(--line);font-size:13px;line-height:1.5">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px">
            <a class="lnk" style="display:inline;font-weight:800" href="/#/study/${e.other_book_no}/${e.other_chapter}?v=${e.other_v_start}">💡 ${esc(e.other_ref)} · ${esc(e.other_title)}</a>
            <span style="font-size:11px;font-weight:750;color:#9a5d08">${e.cross_testament ? (isEn ? 'OT↔NT' : '跨約 OT↔NT') : (isEn ? 'Cross-Genre' : '跨卷書')} · ${'★'.repeat(Math.min(5,e.critic_score||3))}</span>
          </div>
          <div style="margin-top:3px;opacity:.92">${esc(e.reason || '')}</div>
        </div>
      `).join('')}
    </div>` : '';

    const hd = isEn
      ? '🧵 Canonical Meaning Network (Cross-Testament Evolution Timeline)'
      : '🧵 正典意思聯網（跨約語意演變時間軸）';
    const sub = isEn
      ? 'Traces how this passage\'s Hebrew/Greek lexical roots evolve from Torah/OT to NT via verified Septuagint (LXX) bridges & OIA cross-lexical echoes:'
      : '透過已核實七十士譯本（LXX）跨約詞橋與 OIA 深層語意，呈現本段經文在整本聖經 66 卷中的意思演變主線：';

    box.style.display = 'block';
    box.innerHTML = `<div style="padding:12px 14px;border:1px solid rgba(43,108,176,.32);border-radius:12px;background:var(--bg2)">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
        <div>
          <b style="font-size:14.5px">${hd}</b>
          <p class="note" style="margin:3px 0 0">${sub}</p>
        </div>
        <a class="lnk" style="font-size:12.5px;font-weight:750" href="/motifs/">${isEn ? 'Explore All Canonical Motifs →' : '探索全部正典母題 →'}</a>
      </div>
      ${motifCards}
      ${echoCards}
    </div>`;
  }catch(_){}
}

async function gvLoadScholarCrossovers(pid){
  const box = GV.host && GV.host.querySelector('#scholar-hud-ext');
  if(!box || !pid || !TEACH()) return;
  try{
    const lg = (window.LANG && String(window.LANG).startsWith('en')) || location.hostname==='bibleome.com' ? 'en' : 'zh-HK';
    const isEn = lg === 'en';
    const r = await fetch(`/api/modern/passage/${encodeURIComponent(pid)}/crossovers?lang=${encodeURIComponent(lg)}`);
    if(!r.ok) return;
    const d = await r.json();
    const items = d.items || [];
    if(!items.length){ box.style.display='none'; return; }

    const discIcon = k => ({
      psychology:'🧠', counseling:'🤝', economics:'📊',
      leadership:'🧭', sociology:'🌐', law_justice:'⚖️', philosophy:'🏛️'
    }[k] || '🔬');

    const cardsHtml = items.slice(0,3).map(x => {
      const a = x.analysis || {};
      const conv0 = (a.convergences || [])[0] || {};
      const div0 = (a.divergences || [])[0] || {};
      const mi = a.mutual_illumination || {};
      const rqs = a.reflection_questions || [];
      const srcs = Object.values(x.sources || {}).slice(0,4);
      const stars = '★'.repeat(Math.min(5, Math.max(1, Number(x.spark_score || 3))));
      const doiChips = srcs.map(s => {
        const au = (s.authors && s.authors[0]) ? s.authors[0].split(' ').slice(-1)[0] : s.source_id;
        const lbl = `[Tier ${s.evidence_tier}] ${au}${s.year ? ' ' + s.year : ''}`;
        return s.url
          ? `<a class="modebtn" style="text-decoration:none;font-size:11.5px;padding:2px 8px" href="${esc(s.url)}" target="_blank" rel="noopener" title="${esc(s.title)}">${esc(lbl)} ↗</a>`
          : `<span class="modebtn" style="font-size:11.5px;padding:2px 8px" title="${esc(s.title)}">${esc(lbl)}</span>`;
      }).join('');

      return `<div style="margin-top:10px;padding:12px 14px;border:1px solid var(--line);border-left:4px solid var(--pri,#1f5fa8);border-radius:11px;background:var(--bg)">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            <span style="font-size:12px;font-weight:800;padding:2px 9px;border-radius:999px;background:rgba(31,95,168,.12);color:var(--pri,#1f5fa8)">${discIcon(x.domain_b)} ${esc(x.domain_b_label)}</span>
            <a class="lnk" style="display:inline;font-size:12px;font-weight:700" href="/scholar/?tag=${encodeURIComponent(x.shared_slug)}">🧭 #${esc(x.slug_label)}</a>
            <span class="note" style="margin:0;font-size:11.5px">· ${esc(x.title_b)}</span>
          </div>
          <span style="font-size:11.5px;font-weight:800;color:#b47412">✨ ${x.spark_score}/5 (${stars}) · XC1–XC5 ✓</span>
        </div>
        <div style="font-size:15px;font-weight:800;line-height:1.45;margin:4px 0 8px">${esc(a.headline || '')}</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px;margin-bottom:8px">
          ${conv0.theme ? `<div style="padding:8px 10px;border-radius:8px;background:rgba(24,121,72,.08);border-left:3px solid #187948;font-size:13px;line-height:1.5">
            <div style="font-weight:800;margin-bottom:2px">🔗 ${isEn ? 'Key Convergence' : '核心相同點'}：${esc(conv0.theme)}</div>
            <div>${esc((conv0.analysis || '').slice(0, 140))}${(conv0.analysis || '').length > 140 ? '…' : ''}</div>
          </div>` : ''}
          ${div0.tension ? `<div style="padding:8px 10px;border-radius:8px;background:rgba(194,109,10,.09);border-left:3px solid #c26d0a;font-size:13px;line-height:1.5">
            <div style="font-weight:800;margin-bottom:2px">⚖️ ${isEn ? 'Key Tension' : '核心張力（防踩坑）'}：${esc(div0.tension)}</div>
            <div>${esc((div0.why_it_matters || '').slice(0, 140))}${(div0.why_it_matters || '').length > 140 ? '…' : ''}</div>
          </div>` : ''}
        </div>
        <details style="margin-top:6px">
          <summary style="cursor:pointer;font-size:12.5px;font-weight:750;color:var(--pri,#1f5fa8)">${isEn ? 'Expand Mutual Illumination, Reflection Questions & Verified DOIs ↘' : '展開雙邊盲點互照、跨界提問與實庫 DOI ↘'}</summary>
          <div style="margin-top:8px;display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px;font-size:13px;line-height:1.55">
            ${mi.a_illuminates_b ? `<div style="padding:8px 10px;border-radius:8px;background:var(--bg2)"><b>📖 → ${esc(x.domain_b_label)}：</b>${esc(mi.a_illuminates_b)}</div>` : ''}
            ${mi.b_illuminates_a ? `<div style="padding:8px 10px;border-radius:8px;background:var(--bg2)"><b>${discIcon(x.domain_b)} ${esc(x.domain_b_label)} → 📖：</b>${esc(mi.b_illuminates_a)}</div>` : ''}
          </div>
          ${rqs.length ? `<ul style="margin:8px 0 6px;padding-left:20px;font-size:13px;line-height:1.55">${rqs.map(q=>`<li>${esc(q)}</li>`).join('')}</ul>` : ''}
          ${doiChips ? `<div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:6px">${doiChips}</div>` : ''}
          ${a.safety_notice ? `<div class="note" style="margin:6px 0 0;font-size:11.5px">🛡️ ${esc(a.safety_notice)}</div>` : ''}
        </details>
      </div>`;
    }).join('');

    const hd = isEn
      ? '🔬 Cross-Disciplinary Double-Blind HUD (Scripture × Modern Empirical Research)'
      : '🔬 跨學科雙盲對碰 HUD（本段經文 × 獨立現代實證研究）';
    const sub = isEn
      ? 'Both sides were generated double-blind and collided naturally via shared life situations — 10-second summary of convergence, honest tension, and peer-reviewed DOIs:'
      : '兩邊互不知情下獨立盲跑並透過共同現代處境自然相遇；10 秒速覽核心共鳴、誠實張力與已核實 DOI：';
    const scholarHref = `/scholar/?tag=${encodeURIComponent(items[0].shared_slug)}`;
    const scholarTxt = isEn ? 'Open Full Double-Blind Audit in Scholar →' : '前往 Scholar 查看完整雙盲對照 →';

    box.style.display = 'block';
    box.innerHTML = `<div style="padding:12px 14px;border:1px solid rgba(31,95,168,.35);border-radius:12px;background:var(--bg2)">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
        <div>
          <b style="font-size:14.5px">${hd}</b>
          <p class="note" style="margin:3px 0 0">${sub}</p>
        </div>
        <a class="lnk" style="font-size:12.5px;font-weight:750" href="${scholarHref}">${scholarTxt}</a>
      </div>
      ${cardsHtml}
    </div>`;
  }catch(_){}
}


async function gvLoadTheologyJump(pid){
  const box = GV.host && GV.host.querySelector('#theology-ext');
  if(!box || !pid) return;
  try{
    const lg = (window.LANG && String(window.LANG).startsWith('en')) || location.hostname==='bibleome.com' ? 'en' : 'zh-HK';
    const d = await api(`/passage/${pid}/theology?lang=${encodeURIComponent(lg)}`);
    const chips = [];
    (d.doctrines||[]).slice(0,3).forEach(doc=>{
      chips.push(`<a class="modebtn" style="text-decoration:none" href="/theology/?tab=system&locus=${encodeURIComponent(doc.locus)}&doc=${encodeURIComponent(doc.doctrine_id)}">🏛️ ${esc(doc.title)}</a>`);
    });
    (d.tensions||[]).slice(0,3).forEach(t=>{
      chips.push(`<a class="modebtn" style="text-decoration:none" href="/theology/?tab=st&locus=${encodeURIComponent(t.locus||'')}&issue=${encodeURIComponent(t.issue_id)}">⚖️ ${esc(t.title)}</a>`);
    });
    (d.motifs||[]).slice(0,2).forEach(m=>{
      chips.push(`<a class="modebtn" style="text-decoration:none" href="/theology/?tab=bt&motif=${encodeURIComponent(m.slug)}">🌿 ${esc(m.name)}</a>`);
    });
    (d.domino_chains||[]).slice(0,1).forEach(c=>{
      chips.push(`<a class="modebtn" style="text-decoration:none" href="/theology/?tab=domino&chain=${encodeURIComponent(c.chain_id)}">🎯 ${esc(c.title || (lg==='en'?'Domino Explorer':'神學骨牌'))}</a>`);
    });
    if(chips.length){
      const hd = lg==='en'
        ? '🧭 Further Study: Theology System & Historic Traditions'
        : '🧭 延伸：神學系統與歷史教會傳統（由本段往上推演）';
      const sub = lg==='en'
        ? 'OIA stays focused on inductive study of this passage. To explore how this text connects to Biblical Theology motifs, historic creeds, and denominational traditions, continue to the Theology System:'
        : 'OIA 專注本段經文歸納；如欲探索此段喺跨卷聖經神學、歷代信經與不同宗派傳統之間嘅討論，可進入神學系統：';
      const allLink = lg==='en' ? 'Open Theology System →' : '進入完整神學系統 →';
      box.style.display = 'block';
      box.innerHTML = `<b>${hd}</b>
        <p class="note" style="margin:4px 0 10px">${sub}</p>
        <div style="display:flex;gap:7px;flex-wrap:wrap;align-items:center">${chips.join('')}
          <a class="lnk" style="display:inline;margin-left:4px;font-size:12.5px" href="/theology/">${allLink}</a>
        </div>`;
    } else {
      box.style.display = 'none';
    }
  }catch(_){}
}


async function gvLoadKgPassage(pid){
  const box = GV.host && GV.host.querySelector('#kg-oia-box');
  if(!box || !pid) return;
  try{
    const lg = (window.LANG && String(window.LANG).startsWith('en')) || location.hostname==='bibleome.com' ? 'en' : 'zh-HK';
    const d = await api(`/kg/passage/${pid}?lang=${encodeURIComponent(lg)}`);
    const ents = d.entities || [];
    if(!ents.length){ box.style.display='none'; return; }
    const icon = k => k==='person'?'👤':k==='place'?'📍':k==='group'?'👥':'🏷️';
    const chips = ents.slice(0,18).map(e=>{
      const meta = e.cross_testament ? (lg==='en'?'OT+NT':'跨約') : (e.has_gps ? 'GPS' : '');
      return `<button type="button" class="modebtn" style="cursor:pointer" onclick="gvOpenKgEntity('${esc(e.node_id).replace(/'/g,"\\'")}')">${icon(e.kind)} ${esc(e.name)}${meta?` <span style="opacity:.7;font-size:11px">${meta}</span>`:''}</button>`;
    }).join('');
    const rels = (d.internal_edges||[]).slice(0,5).map(e=>
      `<span class="note" style="display:inline-block;margin:2px 8px 2px 0">· <b>${esc(e.from_name)}</b> ${esc(e.rel_label)} <b>${esc(e.to_name)}</b></span>`
    ).join('');
    const title = lg==='en' ? '🕸️ People & Places in This Passage (Knowledge Graph)' : '🕸️ 本段人物與地點圖譜（O 觀察背景）';
    const sub = lg==='en' ? 'Tap any disambiguated person or place to inspect family tree, OT/NT footprint, and ancient GPS coordinates.' : '撳任何人物或地點可睇同名消歧、家族關係、跨約足跡及古代地理座標。';
    const foot = lg==='en' ? 'CC BY 4.0 · STEPBible TIPNR + OpenBible.info · ' : 'CC BY 4.0 · STEPBible TIPNR ＋ OpenBible.info · ';
    const expTxt = lg==='en' ? 'Entity Path Explorer →' : '實體路徑探索器 →';
    box.style.display='block';
    box.innerHTML = `<b>${title}</b>
      <p class="note" style="margin:3px 0 8px">${sub}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap">${chips}</div>
      ${rels?`<div style="margin-top:8px;padding-top:6px;border-top:1px dashed var(--line)">${rels}</div>`:''}
      <div class="note" style="margin-top:8px;font-size:11.5px">${foot}<a class="lnk" style="display:inline" href="/theology/?tab=kg">${expTxt}</a></div>`;
  }catch(_){}
}

async function gvOpenKgEntity(nodeId){
  const lg = (window.LANG && String(window.LANG).startsWith('en')) || location.hostname==='bibleome.com' ? 'en' : 'zh-HK';
  const show = (h, t) => GV.panel ? GV.panel(h, t) : null;
  show(`<div class="loading">${lg==='en'?'Loading…':'載入中…'}</div>`, lg==='en'?'Entity Profile':'實體圖譜');
  try{
    const e = await api(`/kg/entity/${encodeURIComponent(nodeId)}?lang=${encodeURIComponent(lg)}`);
    const icon = e.kind==='person'?'👤':e.kind==='place'?'📍':e.kind==='group'?'👥':'🏷️';
    const aliases = (e.aliases||[]).length ? `<div class="note" style="margin:4px 0">${lg==='en'?'Aliases':'別名'}：${esc(e.aliases.join('、'))}</div>` : '';
    const strongs = (e.strong_nos||[]).length ? `<div class="mono" style="font-size:12px;color:var(--muted);margin:4px 0">Strong's: ${esc(e.strong_nos.slice(0,8).join(', '))}</div>` : '';
    const st = e.stats || {};
    const footprint = `<div class="gsec" style="margin:10px 0"><b>${lg==='en'?'Canonical Footprint':'全經足跡'}</b>
      <p class="note" style="margin:4px 0">${lg==='en'
        ? `${st.mention_count||0} verses across ${st.book_count||0} books (OT ${st.ot_mentions||0} · NT ${st.nt_mentions||0})`
        : `共出現 <b>${st.mention_count||0}</b> 節、橫跨 <b>${st.book_count||0}</b> 卷書（舊約 ${st.ot_mentions||0} 節 · 新約 ${st.nt_mentions||0} 節）`}</p>
      <div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:6px">${(e.top_books||[]).slice(0,8).map(b=>
        `<a class="chip" style="text-decoration:none" href="/${b.study_hash}">${esc(b.book)} (${b.mentions})</a>`
      ).join('')}</div></div>`;
    const geo = (e.geo && e.geo.lat != null && e.geo.lng != null) ? `<div class="gsec" style="margin:10px 0"><b>📍 ${lg==='en'?'Ancient Geography (OpenBible.info)':'古代地理座標（OpenBible.info）'}</b>
      <p class="note" style="margin:4px 0">GPS: <code>${e.geo.lat}, ${e.geo.lng}</code>${e.geo.area?` · ${esc(e.geo.area)}`:''}
        · <a class="lnk" style="display:inline" target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${e.geo.lat}&mlon=${e.geo.lng}#map=11/${e.geo.lat}/${e.geo.lng}">${lg==='en'?'OSM ↗':'OSM ↗'}</a> · <a class="lnk" style="display:inline" href="/map/?place=${encodeURIComponent(e.node_id)}">${lg==='en'?'🗺️ Biblical Map →':'🗺️ 聖經地圖 →'}</a></p></div>` : '';
    const rels = (e.relations||[]).length ? `<div class="gsec" style="margin:10px 0"><b>🔗 ${lg==='en'?'Verified Factual Relations':'經文錨定關係'} (${e.relations.length})</b>
      ${e.relations.slice(0,20).map(r=>`<div class="item" style="padding:5px 0">
        <span class="chip">${esc(r.rel_label)}</span>
        <span class="ref" style="margin:0 6px" onclick="gvOpenKgEntity('${esc(r.target.node_id).replace(/'/g,"\\'")}')">${esc(r.target.name)}</span>
        ${(r.evidence||[]).slice(0,2).map(v=>`<a class="mono" style="font-size:11.5px;margin-left:4px" href="/${v.study_hash}">${esc(v.ref)}</a>`).join('')}
      </div>`).join('')}</div>` : '';
    const html = `<h2 style="font-size:19px;margin:0 0 4px">${icon} ${esc(e.name)} <span class="chip">${esc(e.kind_label||e.kind)}</span></h2>
      ${e.brief?`<p style="margin:4px 0 8px">${esc(e.brief)}</p>`:''}
      ${aliases}${strongs}${footprint}${geo}${rels}
      <div class="note" style="margin-top:12px;font-size:12px">
        <a class="lnk" style="display:inline" href="/theology/?tab=kg&entity=${encodeURIComponent(e.node_id)}">${lg==='en'?'Open in Entity KG Explorer →':'於完整實體圖譜開啟 →'}</a>${e.kind==='person'?` · <a class="lnk" style="display:inline" href="/tree/?root=${encodeURIComponent(e.node_id)}">${lg==='en'?'🌳 Family Tree →':'🌳 互動家譜 →'}</a>`:''}
        <br>CC BY 4.0 · STEPBible.org (Tyndale House) &amp; OpenBible.info
      </div>`;
    show(html, `${icon} ${e.name}`);
  }catch(err){
    show(`<div class="warnbox">${esc(err.message)}</div>`, 'Error');
  }
}

Object.assign(window, { groupMount, groupInline, groupGoto, groupState, groupUnmount, groupMounted,
  gvSetMode, gvShowSig, gvLoad, gvRender, gvLoadPassages, gvPickVer, gvOpenKgEntity });
})();

async function gvLoadTimelineChip(pid){
  const el = GV.host && GV.host.querySelector('#oia-tl-chip');
  if(!el || !pid) return;
  try{
    const lg = (window.LANG && String(window.LANG).startsWith('en')) || location.hostname==='bibleome.com' ? 'en' : 'zh-HK';
    const r = await fetch(`/api/timeline/passage/${pid}?lang=${encodeURIComponent(lg)}`);
    if(!r.ok) return;
    const d = await r.json();
    const ev = (d.events && d.events[0]) || null;
    if(ev){
      el.innerHTML = ` <a class="modebtn noprint" style="text-decoration:none;font-size:12px;padding:2px 8px;margin-left:6px" href="/timeline/?event=${encodeURIComponent(ev.event_id)}">⏳ ${esc(ev.year_label)} · ${esc(ev.title)} →</a>`;
    } else if(d.era && d.era_label){
      el.innerHTML = ` <a class="modebtn noprint" style="text-decoration:none;font-size:12px;padding:2px 8px;margin-left:6px" href="/timeline/?era=${encodeURIComponent(d.era)}">⏳ ${esc(d.era_label)} →</a>`;
    }
  }catch(_){}
}


async function gvLoadMeshPassage(pid){
  const box = GV.host && GV.host.querySelector('#o-mesh-box');
  if(!box || !pid) return;
  try{
    const lg = (window.LANG && String(window.LANG).startsWith('en')) || location.hostname==='bibleome.com' ? 'en' : 'zh-HK';
    const isEn = lg === 'en';
    const [mRes, rRes] = await Promise.allSettled([
      fetch(`/api/mesh/passage/${pid}?lang=${encodeURIComponent(lg)}`).then(r => r.ok ? r.json() : null),
      fetch(`/api/passage/${pid}/realia?lang=${encodeURIComponent(lg)}&limit=3`).then(r => r.ok ? r.json() : null),
    ]);
    const d = (mRes.status === 'fulfilled' && mRes.value) ? mRes.value : {};
    const rd = (rRes.status === 'fulfilled' && rRes.value) ? rRes.value : {};
    const evs = d.events || [];
    const ppl = d.people || [];
    const plc = d.places || [];
    const tl = d.timeline || null;
    const realia = rd.items || [];
    if(!evs.length && !tl && !ppl.length && !plc.length && !realia.length){ box.style.display='none'; return; }

    const hd = isEn
      ? '🧭 Historical & Cultural Bridge (After O → Before I): Time · Place · People · Archaeology & Culture'
      : '🧭 O → I 歷史時空與文化背景橋樑（純文本觀察 O 之後 → 進入解釋 I 之前）';
    const pills = [];
    if(tl){
      pills.push(`<a class="modebtn" style="text-decoration:none" href="/timeline/?event=${encodeURIComponent(tl.event_id)}">⏳ ${esc(tl.year_label)} · ${esc(tl.title)}</a>`);
    } else if(d.era && d.era_label){
      pills.push(`<a class="modebtn" style="text-decoration:none" href="/timeline/?era=${encodeURIComponent(d.era)}">⏳ ${esc(d.era_label)}</a>`);
    }
    ppl.slice(0,6).forEach(p=>{
      pills.push(`<a class="modebtn" style="text-decoration:none" href="/tree/?root=${encodeURIComponent(p.node_id)}">🌳 ${esc(p.name)}</a>`);
    });
    plc.slice(0,5).forEach(pl=>{
      pills.push(`<a class="modebtn" style="text-decoration:none" href="/map/?place=${encodeURIComponent(pl.node_id)}">🗺️ ${esc(pl.name)}</a>`);
    });

    const evHtml = evs.map(ev=>{
      const aL = (ev.actors||[]).slice(0,4).map(a=>`<a class="chip" style="text-decoration:none" href="/tree/?root=${encodeURIComponent(a.node_id)}">👤 ${esc(a.name)}</a>`).join(' ');
      const pL = (ev.places||[]).slice(0,3).map(pl=>`<a class="chip" style="text-decoration:none" href="/map/?place=${encodeURIComponent(pl.node_id)}">📍 ${esc(pl.name)}</a>`).join(' ');
      const tlL = ev.timeline_event_id ? `<a class="chip" style="text-decoration:none" href="/timeline/?event=${encodeURIComponent(ev.timeline_event_id)}">⏳ ${esc(ev.year_label)}</a>` : '';
      return `<div style="margin-top:8px;padding:8px 10px;border:1px solid var(--line);border-left:3px solid var(--accent,#1f5fa8);border-radius:8px;background:var(--bg)">
        <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap">
          <b>✨ ${esc(ev.title)}</b>
          <span class="note" style="font-size:11.5px">${esc(ev.event_type_label)} · ${esc(ev.verse_span)}</span>
        </div>
        <div class="note" style="margin:3px 0 5px;color:var(--ink,inherit)">${esc(ev.summary)}</div>
        <div style="display:flex;gap:5px;flex-wrap:wrap">${tlL} ${aL} ${pL}</div>
      </div>`;
    }).join('');

    const sphLabel = (s) => {
      const m = isEn ? {
        egyptian: 'Ancient Egypt', ane_mesopotamian: 'ANE / Mesopotamia',
        canaanite_israelite: 'Canaan & Israel', persian: 'Persian Empire',
        second_temple_jewish: '2nd-Temple Jewish', greco_roman: 'Greco-Roman', general: 'Biblical World'
      } : {
        egyptian: '古埃及文化', ane_mesopotamian: '古近東／美索不達米亞',
        canaanite_israelite: '迦南與以色列', persian: '波斯帝國',
        second_temple_jewish: '第二聖殿猶太文化', greco_roman: '希臘羅馬文化', general: '古代世界'
      };
      return m[s] || s;
    };
    const catLabel = (c) => {
      const m = isEn ? {
        realia: '🏺 Realia', inscription: '🪨 Inscription', institution: '⚖️ Institution',
        cultural_code: '🎭 Culture', anti_myth: '🛡️ Anti-Myth'
      } : {
        realia: '🏺 考古實物', inscription: '🪨 一線銘文', institution: '⚖️ 古代制度',
        cultural_code: '🎭 時代文化', anti_myth: '🛡️ 假考古排雷'
      };
      return m[c] || c;
    };

    let realiaHtml = '';
    if(realia.length){
      const cards = realia.map(it => {
        const tierBadge = it.consensus_tier === 'tier_2'
          ? `<span class="chip" style="background:#fef3c7;color:#92400e;border-color:#f59e0b">${isEn ? 'Tier 2 · Hypothesis' : 'Tier 2 · 學界假說／晚期旁證'}</span>`
          : `<span class="chip" style="background:#ecfdf5;color:#065f46;border-color:#10b981">${isEn ? 'Tier 1 · Consensus' : 'Tier 1 · 學界共識'}</span>`;
        const bdr = it.category === 'anti_myth' ? '#dc2626' : (it.category === 'cultural_code' ? '#7c3aed' : '#b45309');
        const imgHtml = it.image_url ? `<a href="${esc(it.image_url)}" target="_blank" rel="noopener" style="flex:0 0 88px"><img src="${esc(it.image_url)}" alt="${esc(it.title)}" loading="lazy" style="width:88px;height:88px;object-fit:cover;border-radius:7px;border:1px solid var(--line)"></a>` : '';
        const svcHtml = it.shared_vs_contrast ? `<div class="note" style="margin-top:4px;color:var(--ink,inherit)"><b>${isEn ? 'Shared vs. Contrast' : '共用語境 × 文本差異'}：</b>${esc(it.shared_vs_contrast)}</div>` : '';
        const trapHtml = it.modern_misreading_trap ? `<div class="note" style="margin-top:4px;color:#92400e"><b>⚠️ ${isEn ? 'Misreading Guard' : '現代誤讀排雷'}：</b>${esc(it.modern_misreading_trap)}</div>` : '';
        const srcs = (it.provenance && Array.isArray(it.provenance.primary_sources)) ? it.provenance.primary_sources.slice(0,2).join(' · ') : '';
        const cred = it.image_credit ? ` · ${it.image_credit}` : '';
        return `<div style="margin-top:8px;padding:9px 11px;border:1px solid var(--line);border-left:3px solid ${bdr};border-radius:8px;background:var(--bg);display:flex;gap:11px;align-items:flex-start;flex-wrap:wrap">
          ${imgHtml}
          <div style="flex:1;min-width:220px">
            <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:4px">
              <span class="chip">${catLabel(it.category)}</span>
              <span class="chip">${esc(sphLabel(it.culture_sphere))}</span>
              ${tierBadge}
            </div>
            <div style="font-weight:700;font-size:13.5px;margin-bottom:3px">${esc(it.title)}</div>
            <div class="note" style="color:var(--ink,inherit);line-height:1.5">${esc(it.material_fact)}</div>
            ${svcHtml}
            ${trapHtml}
            ${srcs ? `<div class="note" style="margin-top:4px;font-size:11.5px;opacity:.85">📚 ${esc(srcs)}${esc(cred)}</div>` : ''}
          </div>
        </div>`;
      }).join('');
      realiaHtml = `<details style="margin-top:9px" open>
        <summary style="cursor:pointer;font-weight:700;font-size:13.5px">🏛️ ${isEn ? `Archaeology & Ancient Cultural Context (${realia.length}, 0% GPU · I-Layer Only)` : `考古實物與古代文化背景（${realia.length} 條 · 0% GPU 實證 · 嚴禁入 O 層）`}</summary>
        ${cards}
      </details>`;
    }

    box.style.display = 'block';
    box.innerHTML = `<b>${hd}</b>
      ${pills.length ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">${pills.join('')}</div>` : ''}
      ${evHtml}
      ${realiaHtml}`;
  }catch(_){}
}


async function gvLoadGroupOiaJump(pid){
  const box = GV.host && GV.host.querySelector('#oia-groups-ext');
  if(!box || !pid) return;
  try{
    const lg = (window.LANG && String(window.LANG).startsWith('en')) || location.hostname==='bibleome.com' ? 'en' : 'zh-HK';
    const d = await api(`/passage/${pid}/groups?lang=${encodeURIComponent(lg)}`);
    const grps = (d && Array.isArray(d.groups)) ? d.groups : [];
    if(!grps.length){ box.style.display='none'; return; }
    const typeLbl = t => t==='synoptic' ? T('對觀平行') : (t==='ot_in_nt' ? T('新約引舊約') : T('結構共鳴'));
    const chips = grps.slice(0,5).map(g =>
      `<a class="modebtn" style="text-decoration:none;display:inline-flex;align-items:center;gap:5px;border-radius:999px;padding:5px 11px;font-size:13px" href="/groups/?gid=${g.group_id}"><span>${g.has_ai?'✨':'🔗'}</span><span>${esc(typeLbl(g.group_type))}：${esc(g.title)}（${g.member_count}${T('段')}）</span></a>`
    ).join('');
    box.style.display = 'block';
    box.style.padding = '11px 14px';
    box.style.border = '1px solid var(--line)';
    box.style.borderRadius = '11px';
    box.style.background = 'var(--bg2)';
    box.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px">
      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
        <b style="font-size:14px">🔗 ${T('所屬對觀／互文群組 OIA')}</b>
        <span class="note" style="margin:0">${T('並排對照多卷原文差異與跨段洞見')}</span>
      </div>
      <a class="lnk" style="font-size:12.5px" href="/groups/">${T('探索全部群組 OIA')} →</a>
    </div><div style="display:flex;flex-wrap:wrap;gap:7px">${chips}</div>`;
  }catch(_e){}
}
