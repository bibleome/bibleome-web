// ════════ 讀經 view module（UI-6a／6b）════════
// 一份實作，兩個宿主：舊 /read/ 獨立頁 + 單頁 shell（#/read/b/c）。
//
// ⚠️ 一定要 IIFE 包住：三個 view module 同 shell 一齊載入嘅時候，top-level `let BOOKS/CUR/MODE`
// 會直接 SyntaxError，而同名 function（render／bookOf）更衰——會靜靜哋互相覆蓋，冇任何報錯。
// 實測過一個真 bug：read 嘅 go(章數) 被 shell 嘅 go(hash) 覆蓋，撳左欄章號 → hash 變咗「#3」。
// 所以內聯 onclick 用到嘅 handler 一律 rv 前綴，再明確 export 出去。
(function(){
// ════════ 讀經 view module（UI-6a 單頁化）════════
// 一份實作，兩個宿主：舊 /read/ 獨立頁 + 新單頁 shell（#/read/b/c）。
// 今日已經連續撞到兩次「同一件事兩套實作各自 drift」（訊號燈數字對唔上、小組查經留喺舊面板），
// 所以單頁化第一原則：**唔可以複製多份 read 出嚟**。宿主只提供「畫喺邊、面板點開、URL 點寫」。
const RV = { host:null, panel:null, title:null, onNav:null };
// 上下文面板：模組唔識宿主用側欄定 modal，一律經 RV.panel 出去
const SIDE = { set innerHTML(h){ RV.panel(h); } };
function RVTITLE(t){ RV.title && RV.title(t); }

const TRANS=[
 {k:'cut',    n:'和合本（繁）', c:'all', t:1, g:'zh'},
 {k:'cus',    n:'和合本（簡）', c:'all', t:1, g:'zh'},
 {k:'chiunl', n:'文理和合本',   c:'all', t:1, g:'zh'},
 {k:'web',    n:'WEB',          c:'all', g:'en'},
 {k:'kjv',    n:'KJV',          c:'all', g:'en'},
 {k:'asv',    n:'ASV',          c:'all', g:'en'},
 {k:'ylt',    n:'YLT',          c:'all', g:'en'},
 {k:'darby',  n:'Darby',        c:'all', g:'en'},
 {k:'bbe',    n:'BBE',          c:'all', g:'en'},
 {k:'webster',n:'Webster',      c:'all', g:'en'},
 {k:'sblgnt', n:'希臘原文 SBLGNT', c:'NT', t:1, g:'orig'},
 {k:'wlc',    n:'希伯來原文 WLC',   c:'OT', t:1, g:'orig'},
 {k:'lxx',    n:'七十士譯本 LXX',   c:'OT', t:1, g:'orig'},
];
const TR_DEFAULT = (typeof LANG!=='undefined' && LANG==='en') ? 'web' : 'cut';
function transList(){
  if (typeof LANG==='undefined' || LANG!=='en') return TRANS;
  const order = ['web','kjv','asv','ylt','darby','bbe','webster','sblgnt','wlc','lxx','cut','cus','chiunl'];
  return order.map(k=>TRANS.find(x=>x.k===k)).filter(Boolean);
}
async function loadTransFromApi(){
  // 選單跟 DB 有嘅譯本走——未入庫嘅唔好出嚟等人揀到 404。
  try{
    const d=await api('/translations');
    if(!d.items||!d.items.length) return;
    const keep=d.items.map(x=>({k:x.k,n:x.n,c:x.c==='NT'?'NT':x.c==='OT'?'OT':'all',g:x.g}));
    if(keep.length) TRANS.splice(0, TRANS.length, ...keep);
  }catch(e){}
}
let BOOKS=[], CUR={b:45,c:8,tr:TR_DEFAULT}, DATA=null, MODE='seg', WANT_V=null;

const RV_HTML=`<div class="picker" id="rvpicker"><div class="wrap">
  <select id="selTr" title="${T('版本')}"></select>
  <select id="selBook" title="${T('書卷')}"></select>
  <select id="selCh" title="${T('章')}"></select>
  <select id="selV" title="${T('跳去節')}"><option value="">${T('選節')}</option></select>
  <span class="navbtn" id="prev" onclick="rvStep(-1)">‹</span>
  <span class="navbtn" id="next" onclick="rvStep(1)">›</span>
</div></div>
<div class="rvlayout"><div class="pane left sticky" id="rvleft">
    <input id="bksearch" placeholder="${T('搵書卷…')}" style="font-size:13px;padding:7px 10px;margin-bottom:8px">
    <div class="bklist" id="bklist"></div><div class="chs" id="chs"></div></div>
  <div class="pane" id="main"><div class="loading">${T('載入中…')}</div></div></div>`;

// 宿主入口。opts: {b,c,tr,v, panel(html), title(t), onNav(b,c,tr), compact}
async function readMount(host, opts){
  opts = opts||{};
  RV.host=host; RV.panel=opts.panel||(()=>{}); RV.title=opts.title||null; RV.onNav=opts.onNav||(()=>{});
  host.innerHTML = RV_HTML;
  if(opts.compact) host.querySelector('#rvleft').style.display='none';
  if(opts.b) CUR.b=+opts.b;
  if(opts.c) CUR.c=+opts.c;
  if(opts.tr) CUR.tr=opts.tr;
  WANT_V = opts.v?+opts.v:null;
  SMODE='study';           // 讀經鏡頭已刪——唔再睇 opts.mode
  if(!BOOKS.length) BOOKS = await api('/books');
  await loadTransFromApi();
  initPickers(); drawBooks(); await load();
  const si=host.querySelector('#bksearch'); if(si) si.oninput=e=>drawBooks(e.target.value);
}
// 換位置唔使重新 mount（shell 由 #/read/45/8 去 #/read/43/21）
async function readGoto(b,c,tr,v){
  CUR.b=+b; CUR.c=+c; if(tr)CUR.tr=tr; WANT_V=v?+v:null;
  syncTrans(); drawBooks(); await load();
}
function rvToggleMode(){ MODE=(MODE==='seg'?'ch':'seg'); render(); }
function readActive(){ return RV.host?{b:CUR.b,c:CUR.c,tr:CUR.tr}:null; }
function readState(){ return {b:CUR.b,c:CUR.c,tr:CUR.tr,data:DATA}; }
// 宿主換鏡頭（畫布被第二個 view 覆蓋）之後一定要叫呢個。
// 唔叫嘅話 RV.host 仲指住個 canvas，下次 readGoto() 會靜靜地 render 落一個
// 已經唔存在嘅 #main —— 畫面乜都唔出，但又冇報錯（e2e 就係咁揪到）。
function readUnmount(){ RV.host=null; DATA=null; }
function readMounted(host){ return RV.host===host && !!host.querySelector('#main'); }

function bookOf(n){return BOOKS.find(b=>b.no===n);}
// 書卷顯示名。/api/books 兩個名都帶落嚟，揀邊個係前端嘅事——
// 唔好喺 API 度決定，因為同一份回應要俾中英兩站用（?lang= 預覽會即時切換）。
function bkName(b){ if(!b) return ''; return (typeof LANG!=='undefined'&&LANG==='en')?(b.en||b.zh):(b.zh||b.en); }
function initPickers(){
  RV.host.querySelector('#selBook').innerHTML=
    `<optgroup label="${T('舊約')}">`+BOOKS.filter(b=>b.t==='OT').map(b=>`<option value="${b.no}">${bkName(b)}</option>`).join('')+'</optgroup>'+
    `<optgroup label="${T('新約')}">`+BOOKS.filter(b=>b.t==='NT').map(b=>`<option value="${b.no}">${bkName(b)}</option>`).join('')+'</optgroup>';
  RV.host.querySelector('#selBook').onchange=e=>{CUR.b=+e.target.value;CUR.c=1;syncTrans();refresh();};
  RV.host.querySelector('#selCh').onchange=e=>{CUR.c=+e.target.value;refresh();};
  RV.host.querySelector('#selV').onchange=e=>{const v=e.target.value;if(v)rvJumpVerse(+v);};
  RV.host.querySelector('#selTr').onchange=e=>{CUR.tr=e.target.value;refresh();};
  syncTrans();
}
function syncTrans(){
  const t=bookOf(CUR.b)?.t||'OT';
  const list=transList();
  const opt=x=>{
    const ok=(x.c==='all'||x.c===t);
    const nm = x.t ? T(x.n) : x.n;
    return `<option value="${x.k}" ${ok?'':'disabled'} ${x.k===CUR.tr?'selected':''}>${nm}${ok?'':T('（此卷冇）')}</option>`;
  };
  const sel=RV.host.querySelector('#selTr');
  if(list.length>8){
    const GL={zh:T('中文'),en:T('英文'),orig:T('原文')};
    // 組次序**唔可以寫死**——寫死 ['zh','en','orig'] 嘅話，transList() 為英文站
    // 排嘅次序會被完全丟棄。而家有 13 個譯本，即係永遠行呢條分組路徑，
    // 所以嗰段英文排序由頭到尾係死代碼（2026-08-14 e2e 揪到：英文站第一個
    // option 係 CUV Traditional）。跟 list 走 ⇒ transList() 係單一真相來源。
    const groups=[...new Set(list.map(x=>x.g))];
    sel.innerHTML=groups.map(g=>{
      const items=list.filter(x=>x.g===g);
      return items.length?`<optgroup label="${GL[g]||g}">${items.map(opt).join('')}</optgroup>`:'';
    }).join('');
  }else{
    sel.innerHTML=list.map(opt).join('');
  }
  if(!TRANS.find(x=>x.k===CUR.tr&&(x.c==='all'||x.c===t))){
    CUR.tr=TR_DEFAULT;sel.value=TR_DEFAULT;}
}
function syncPickers(){
  const bk=bookOf(CUR.b); if(!bk)return;
  RV.host.querySelector('#selBook').value=CUR.b;
  RV.host.querySelector('#selCh').innerHTML=Array.from({length:bk.chapters},(_,i)=>i+1)
    .map(n=>`<option value="${n}" ${n===CUR.c?'selected':''}>${T2('第 {n} 章',{n})}</option>`).join('');
  RV.host.querySelector('#prev').className='navbtn'+(CUR.b===1&&CUR.c===1?' dim':'');
  RV.host.querySelector('#next').className='navbtn'+(CUR.b===66&&CUR.c===bk.chapters?' dim':'');
}
function rvStep(d){
  const bk=bookOf(CUR.b);
  let b=CUR.b,c=CUR.c+d;
  if(c<1){b--;if(b<1)return;c=bookOf(b).chapters;}
  else if(c>bk.chapters){b++;if(b>66)return;c=1;}
  CUR.b=b;CUR.c=c;syncTrans();refresh();
}
function refresh(){drawBooks();load();RV.onNav(CUR.b,CUR.c,CUR.tr);}

function drawBooks(f=''){
  // 搜尋要中英同時中——雙語讀者打邊種都應該搵到，冇理由英文站打「羅馬書」搵唔到。
  RV.host.querySelector('#bklist').innerHTML=BOOKS.filter(b=>!f||b.zh.includes(f)
      ||(b.en||'').toLowerCase().includes(f.toLowerCase())||b.osis.toLowerCase().includes(f.toLowerCase()))
    .map(b=>`<div class="bkitem ${b.no===CUR.b?'on':''}" onclick="rvPick(${b.no})">${bkName(b)}</div>`).join('');
  const bk=bookOf(CUR.b);
  if(bk)RV.host.querySelector('#chs').innerHTML=Array.from({length:bk.chapters},(_,i)=>i+1)
    .map(n=>`<div class="ch ${n===CUR.c?'on':''}" onclick="rvGo(${n})">${n}</div>`).join('');
  syncPickers();
}
function rvPick(b){CUR.b=b;CUR.c=1;syncTrans();refresh();}
function rvGo(c){CUR.c=c;refresh();}
function rvJumpVerse(v){
  const el=RV.host.querySelector('#v'+v); if(!el)return;
  el.scrollIntoView({behavior:'smooth',block:'center'});
  [...RV.host.querySelectorAll('.vs')].forEach(x=>x.classList.remove('hl')); el.classList.add('hl');
}

async function load(){
  RV.host.querySelector('#main').innerHTML=`<div class="loading">${T('載入中…')}</div>`;
  // aiverParam()：查經材料面板揀咗舊版嘅段落，AI 分段都要出返嗰版（見 common.js AIVER）
  try{ DATA=await api(`/chapter/${CUR.b}/${CUR.c}?trans=${CUR.tr}`+aiverParam()); }
  catch(e){
    RV.host.querySelector('#main').innerHTML=`<div class="warnbox">${T('呢個版本喺呢章冇經文')}　${esc(bkName(bookOf(CUR.b)))} ${CUR.c}
      （${esc(e.message)}）。已自動轉返和合本。</div>`;
    CUR.tr=TR_DEFAULT; syncTrans();
    DATA=await api(`/chapter/${CUR.b}/${CUR.c}?trans=${TR_DEFAULT}`+aiverParam());
  }
  render();
  const maxV=DATA.verses.length?DATA.verses[DATA.verses.length-1].v:0;
  const vSel=RV.host.querySelector('#selV');
  vSel.innerHTML=`<option value="">${maxV?T2('第 1–{n} 節',{n:maxV}):T('選節')}</option>`+
    DATA.verses.map(v=>`<option value="${v.v}">${T2('第 {n} 節',{n:v.v})}</option>`).join('');
  if(WANT_V){vSel.value=String(WANT_V);rvJumpVerse(WANT_V);WANT_V=null;}
}

// 讀經模式 vs 查經模式（2026-08-11 用戶要求：兩者合併做同一頁）
//   read  = 淨係經文 + 分段。訊號燈／損耗溫度計／一譯多字／圖例全部收起——
//           呢啲係研究工具，讀經嗰陣係雜訊。
//   study = 讀經模式 + 全部功能 + 每段可以展開 OIA 查經材料。
// 唔係兩份 render，係同一份加一個 flag——分開寫嘅話一定會 drift（今日已經中過兩次）。
// 2026-08-18：讀經鏡頭已刪，SMODE 恆為 'study'。
// 保留呢幾個 function 唔刪，係因為 view-group / one.html 都 call 緊佢哋——
// 一次過拆晒等於同時改幾個 module，風險大過留住一個恆真嘅 flag。
// ⚠️ default 由 'read' 改做 'study'：之前如果有路徑冇傳 mode，就會靜靜咁
//    收起訊號燈同 OIA，用家以為功能冇咗（呢個病喺舊書籤度中過）。
let SMODE='study';
function readSetMode(m){ SMODE='study'; if(DATA) render(); }
function readMode(){ return 'study'; }
function studyOn(){ return true; }

function render(){
  const d=DATA, orig=(CUR.tr==='sblgnt'||CUR.tr==='wlc'||CUR.tr==='lxx');
  const head=`<h1 class="bt">${esc(bkName(d.book))} ${d.chapter}
      <span class="mono" style="font-size:13px">${esc((x=>x?(x.t?T(x.n):x.n):CUR.tr)(TRANS.find(t=>t.k===CUR.tr)))}</span></h1>
    <div style="display:flex;gap:12px;align-items:center;margin-bottom:6px;flex-wrap:wrap">
      <span class="chview" onclick="rvToggleMode()">
        ${MODE==='seg'?'📑 '+T('段落視圖（撳切換傳統章視圖）'):'📜 '+T('傳統章視圖（撳切換段落視圖）')}</span>
      ${studyOn()?`<span class="chview" onclick="rvShowLegend()">❓ ${T('圖例：啲顏色同標籤代表咩')}</span>`:''}</div>
    ${studyOn()?`<div class="lgd">
      <b>${T('每節左邊嗰條直線＝中譯損耗')}</b>
      <span class="lgdbar"></span>
      <span>${T('綠＝中文譯得貼近原文')}　·　${T('橙／紅＝差得遠，最值得查原文')}</span>
      <span class="lgdmore" onclick="rvShowLegend()">${T('其他標籤咩意思？')}</span>
    </div>`+maybeHint():''}`;
  if(MODE==='ch'){RV.host.querySelector('#main').innerHTML=head+d.verses.map((v,i)=>vrow(v,orig,i===0?v.v:-1)).join('');return;}
  const segs=d.passages.map(p=>{
    const vs=d.verses.filter(v=>v.v>=p.v_start&&v.v<=p.v_end);
    const sigs=studyOn()?p.signals.map((s,i)=>
      `<span class="sig ${s.level}" onclick="rvShowSignal(${p.id},${i})">${s.icon} ${esc(s.label)}</span>`).join(''):'';
    // I-6：每一刀講得出理由（教材 oia.md 第3課八線索，原文形態學抽取）
    const cue=(studyOn()&&(p.cues||[]).length)
      ? `<div class="cuebar">📐 ${T('分段依據')}：${p.cues.map(c=>
          `<span class="cuetag" title="${esc(c.e||'')}">${esc(c.label||c.t)}</span>`).join('')}
         <span class="cueev">${esc((p.cues[0]||{}).e||'')}</span></div>` : '';
    // ⚠️ 呢個係查經模式嘅**主功能**，唔可以做成一行細字躲喺 chip 堆入面——
    // 2026-08-11 用戶睇住個掣都問「OIA 嘅工具喺邊？」。改做獨立一行嘅實色掣。
    const tools=studyOn()
      ? `<span class="mono" style="cursor:pointer;margin-left:auto" onclick="rvReportSeg(${p.id},this)">⚑ ${T('應該喺邊度切?')}</span>`
      : '';
    // 🤖 AI 點講（IA-8）刻意排喺 OIA **後面**、而且係次要色掣：
    // 教材立場係人自己觀察先，AI 出嘅係「解釋候選」唔係答案。
    // 掣嘅次序就係我哋主張嘅次序——唔可以俾 AI 搶咗第一粒。
    const oiabtn=studyOn()
      ? `<div class="oiabar"><button class="btn pri oiabtn" onclick="rvStudy(${p.id},this)">
           📋 ${T('查經材料（OIA）')}</button>
         <button class="btn movbtn" data-pid="${p.id}" onclick="rvMovie(${p.id})">🎥 ${T('電影')}${
             p.movie_status === 'rendered' ? T('（已生成）')
             : (p.movie_status === 'script_ready' || p.has_movie) ? T('（劇本已生成）')
             : ''}</button>
         <button class="btn aibtn" data-pid="${p.id}" onclick="rvAi(${p.id})">🤖 ${T('AI 點講')}${
             p.has_ai ? T('（已生成）') : T('（未生成）')}</button>
         ${/* 🎬 影片排最後：睇片係最被動嘅一種——教材立場係先自己觀察、再睇 AI 候選，
              睇片放喺最尾先唔會搶咗前兩步。內容一樣係 AI點講嗰份 grounding，冇新解經。*/''}
         <button class="btn vidbtn" data-pid="${p.id}" onclick="rvVideo(${p.id})">🎬 ${T('影片')}${
             p.has_video ? T('（已生成）') : ''}</button>
         <span class="note" style="margin:0">${T('先自己觀察，再睇 AI 嘅解釋候選')}</span></div>`
      : '';
    // AI 分段（IA-8 v4）：喺演算法分段之內再細分。演算法睇連接詞／詞彙重疊／語義距離，
    // AI 睇語意點推進、文體有冇轉、邊個喺講嘢——係兩種唔同嘅證據，所以視覺上要分得清楚
    // （紫色＝AI，同灰色嘅演算法「分段依據」唔同色）。ver 3 以前生成嘅冇 segments，
    // 嗰陣就當冇分段照舊畫，唔會爆。
    const aiseg = studyOn() ? (p.ai_segments || null) : null;
    // ⚠️ 經文**只喺葉節點**畫。有子項嘅節點如果都畫經文，同一節就會出兩次。
    // 判斷方法：下一項嘅 level 大過自己 = 有子項。
    // 驗證器已經保證葉節點啱啱好鋪滿本段，所以「只畫葉」= 一節不多一節不少。
    const body = aiseg && aiseg.length
      ? aiseg.map((a,i)=>{
          const lv=a.level||1;
          const leaf=!(aiseg[i+1] && (aiseg[i+1].level||1)>lv);
          return `<div class="aiseg lv${lv}">
            <div class="aisegh" title="${esc(a.why||'')}">
              ${/* AI 出處係硬規則——**每一層**都要標明，唔可以因為想少啲雜訊就慳。
                    用家捲到中間睇到一個 L2 標題，佢要即刻知道呢個係 AI 切嘅唔係經文本身有嘅。
                    深層用短標記（🤖 + 點）保持輕，但一樣係明示。*/''}
              ${lv===1?`<span class="aisegtag">🤖 ${T('AI 分段')}</span>`
                      :`<span class="aisegtag sub" title="${T2('AI 分段（第 {n} 層）',{n:lv})}">🤖 AI${'·'.repeat(lv-1)}</span>`}
              <span class="aisegk">${esc(a.basis_label||'')}</span>
              <span class="aisegref">${d.chapter}:${a.v_start}-${a.v_end}</span>
              <b>${aiGk(a.title||'', p.ai_gloss)}</b></div>
            ${(a.why?`<div class="aisegwhy">${aiGk(a.why, p.ai_gloss)}</div>`:'')}
            ${leaf?vs.filter(v=>v.v>=a.v_start&&v.v<=a.v_end).map(v=>vrow(v,orig,a.v_start)).join(''):''}
          </div>`;}).join('')
      : vs.map(v=>vrow(v,orig,p.v_start)).join('');
    return `<div class="seg" id="p${p.id}"><div class="seghead">
      <span class="segref">${d.chapter}:${p.v_start}-${p.v_end}</span>${sigs}${tools}</div>
      ${oiabtn}${cue}${body}</div>`;}).join('');
  RV.host.querySelector('#main').innerHTML=head+(segs||d.verses.map((v,i)=>vrow(v,orig,i===0?v.v:-1)).join(''));
}

// 查經材料 → 同訊號燈一樣入**浮動方塊**（2026-08-11 用戶要求三粒掣一致）。
// 原本係就地展開，會將下面經文推低——同訊號燈嘅行為唔一致，讀緊經文會跳位。
// 一樣係用返 view-group.js 同一份實作（groupInline），唔另寫 OIA renderer。
// IA-8：AI 點講入返同一個浮動方塊（同 OIA、訊號燈一致）。
// 實作全部喺 common.js openAi()，兩個宿主（單頁 shell ／舊 /read/）共用一份。
function rvAi(pid){ openAi(pid, RV.panel); }
function rvVideo(pid){ openVideo(pid, RV.panel); }
function rvMovie(pid){ openMovie(pid, RV.panel); }

// AI 點講導航卡要直接帶人去睇——唔可以淨係寫「去迴響面板睇」然後叫佢自己搵。
// 呢兩個係 rvShowSignal 入面同一段邏輯抽出嚟，兩處共用，唔會 drift。
async function rvOpenPanel(pid, which){
  const p=DATA && DATA.passages.find(x=>x.id===pid);
  if(!p) return;
  const ref=`${bkName(DATA.book)} ${DATA.chapter}:${p.v_start}-${p.v_end}`;
  const ctx=xrCtx(pid,p,ref);
  RVTITLE(which==='allusion' ? '🔗 '+T('舊約迴響') : '📊 '+T('常被引用'));
  SIDE.innerHTML=`<div class="loading">${T('載入中…')}</div>`;
  if(which==='allusion') await xrOpenAllusions(pid,ctx);
  else await xrOpenXrefs(pid,ctx);
}

async function rvStudy(pid, el){
  const ref = DATA ? `${bkName(DATA.book)} ${DATA.chapter}` : T('查經材料');
  RV.panel(`<div id="oiahost"><div class="loading">${T('載入中…')}</div></div>`, `📋 ${T('查經材料（OIA）')}`);
  const host = document.getElementById('oiahost');
  if(!host) return;
  try{ await groupInline(pid, host, {panel:RV.panel}); }
  catch(e){ host.innerHTML=`<div class="warnbox">攞唔到查經材料：${esc(e.message)}</div>`; }
}

function markSame(html, items, b, c, v){
  if(!items||!items.length) return html;
  const slot=[];
  items.forEach((it,gi)=>{
    const w=it.zh;
    if(!w||html.indexOf(w)<0) return;
    slot.push([w,gi,it]);
    html=html.split(w).join(`\u0000${slot.length-1}\u0000`);
  });
  slot.forEach(([w,gi,it],i)=>{
    let k=0;
    html=html.split(`\u0000${i}\u0000`).map((part,j)=>{
      if(j===0) return part;
      // 對得上位就逐個標返原文音譯；對唔上就淨標記號唔亂配
      // 對得上位 → 寫實邊個原文字；對唔上 → 列曬候選加「?」，
      // 唔好出個冇人識嘅符號扮神秘（之前用「⇄」，用戶即刻問「點解出咗箭頭」）。
      const wd=it.aligned?it.words[k]:null; k++;
      const cand=[...new Set((it.words||[]).map(x=>x.translit||x.strong))].slice(0,3);
      const cls=wd?` tag n${Math.min(3,k)}`:' tag amb';
      const tag=wd?`<span class="sztag">${esc(wd.translit||wd.strong)}</span>`
                  :`<span class="sztag amb">${esc(cand.join('/'))}?</span>`;
      return `<span class="szh${cls}" onclick="event.stopPropagation();rvShowSame(${b},${c},${v},${gi})"
        >${esc(w)}</span>${tag}`+part;
    }).join('');
  });
  return html;
}

function vrow(v,orig,segStart){
  if(!studyOn()){   // 讀經模式：淨經文＋節號＋分段位
    const cs0=v.cues||[], brk0=cs0.length&&v.v!==segStart;
    return `<div class="vs${brk0?' brk':''}" id="v${v.v}">
      <span class="vn" onclick="openVerse(${CUR.b},${CUR.c},${v.v})">${v.v}</span>
      <span class="vt ${orig?'gk':''}">${esc(v.text)}</span></div>`;
  }
  // I-2b 文脈落差（**唔可以**叫引用風險／斷章取義，見 bibleome_i.md I-2 §負面結果）
  const gap=v.ctx_gap_pct?`<span class="ctxgap" title="${T2('單獨讀呢節，同讀埋成段，語義差幾遠（全經第 {n} 百分位）',{n:v.ctx_gap_pct})}">◐ ${T('文脈落差')}</span>`:'';
  // 段內有線索就隔行——同小組查經一致。段落首節唔隔（佢本身就係開頭）。
  const cs=v.cues||[];
  const brk=cs.length&&v.v!==segStart;
  const lab=brk?`<span class="brklab">${cs.map(c=>esc(c.t)).join('・')}</span>`:'';
  return `<div class="vs${brk?' brk':''}" id="v${v.v}">${lab}
    <span class="vn" onclick="openVerse(${CUR.b},${CUR.c},${v.v})">${v.v}</span>${gap}
    <span class="therm" onclick="event.stopPropagation();rvShowLegend(${v.loss_pct??-1})"
      style="background:${lossColor(v.loss_pct)}" title="中譯損耗第 ${v.loss_pct??'—'} 百分位——撳睇解釋"></span>
    <span class="vt ${orig?'gk':''}" onclick="openVerse(${CUR.b},${CUR.c},${v.v})"
      >${markSame(esc(v.text), v.same_zh, CUR.b, CUR.c, v.v)}</span></div>`;
}

// 連繫面板嘅實作喺 common.js（讀經頁同小組查經頁共用一份），呢度只提供「畫喺邊、目標段落係乜」
function xrCtx(pid,p,ref){
  return {mount:h=>{SIDE.innerHTML=h;},
          chapter:DATA.chapter, tgtRef:ref,
          tgtVerses:DATA.verses.filter(v=>v.v>=p.v_start&&v.v<=p.v_end)};
}

async function rvShowSignal(pid,i){
  const p=DATA.passages.find(x=>x.id===pid), s=p.signals[i];
  const side=SIDE; side.innerHTML=`<div class="loading">${T('載入中…')}</div>`;
  RVTITLE(s.icon+' '+s.label.split('（')[0]);
  const ref=`${bkName(DATA.book)} ${DATA.chapter}:${p.v_start}-${p.v_end}`;
  const ctx=xrCtx(pid,p,ref);
  if(s.k==='allusion'){
    await xrOpenAllusions(pid,ctx);
  }else if(s.k==='chiasm'){
    const g=await api(`/passage/${pid}/signals`+aiverOne(pid,'?')), ch=g.chiasm;
    side.innerHTML=`<h3>${T('對稱結構（Chiasm）')}<span class="chip cand">${T('AI 候選')}</span></h3>
      <p class="note">${esc(ch.ref)}　z=${ch.z}　lift=${ch.lift}<br>${T('系統⑤：以段落做單位，經置換檢定（z≥2）先算數。')}</p>
      ${ch.units.map(u=>`<div class="item" style="${u.center?'background:rgba(47,214,166,.09);border-radius:7px;padding:6px':''}">
        <b style="color:${u.center?'var(--accent2)':'var(--accent)'};width:26px;display:inline-block">${esc(u.label)}</b>
        <span class="ref">${esc(u.ref)}</span>${u.center?`<span class="chip ok">${T('中心')}</span>`:''}</div>`).join('')}`;
  }else if(s.k==='loss'){
    const vs=DATA.verses.filter(v=>v.v>=p.v_start&&v.v<=p.v_end).sort((a,b)=>(b.loss_pct??0)-(a.loss_pct??0));
    side.innerHTML=`<h3>${T('中譯損耗（系統⑥）')}</h3>
      <p class="note">${T2('本段平均喺全經第 {n} 百分位。',{n:s.n})}${T('損耗＝1−cos(原文, 中譯)，愈高愈值得查原文。')}</p>
      ${vs.map(v=>`<div class="item"><span class="ref" onclick="openVerse(${CUR.b},${CUR.c},${v.v})">
        ${DATA.chapter}:${v.v}</span> <span class="mono" style="color:${lossColor(v.loss_pct)}">第 ${v.loss_pct} 百分位</span>
        <div class="vtext">${esc(v.text)}</div></div>`).join('')}`;
  }else if(s.k==='theme'){
    side.innerHTML=`<h3>${T('主題定位（系統②）')}</h3><p class="note">${T('本段最強主題：')}<b>${esc(s.label.replace('主題：',''))}</b></p>
      ${s.label.replace('主題：','').split('·').map(t=>
        `<button class="btn" style="margin:3px" onclick="location.href='/topic/?q='+encodeURIComponent('${esc(t)}')">
          ${T2('睇「{t}」喺 66 卷嘅軌跡',{t:esc(t)})} →</button>`).join('')}`;
  }else if(s.k==='xref'){
    await xrOpenXrefs(pid,ctx);
  }else if(s.k==='xt'){
    const g=await api(`/passage/${pid}/signals`+aiverOne(pid,'?'));
    const vs=g.xt||[];
    side.innerHTML=`<h3>${T('譯本分歧')}</h3>
      <p class="note">${T('每個譯本都係一份凍結咗嘅解經判斷。分歧位＝原文真係有超過一種讀法。唔等於邊個譯錯。')}</p>
      ${vs.map(x=>xtBlock(x, DATA.chapter)).join('')||`<p class="note">${T('未有詳細內容。')}</p>`}
      ${aiVerBar(pid, g.ai_versions, ()=>rvShowSignal(pid, i))}`;
  }else if(s.k==='person'||s.k==='bmlamb'||s.k==='bmlvar'){
    // BibleML（BML-14）：三種燈共用一個 fetch，因為佢哋全部由同一個 endpoint 出。
    await rvShowBml(s, p);
  }else{
    side.innerHTML=`<h3>${esc(s.label)}</h3><p class="note">${T('未有詳細內容。')}</p>`;
  }
}

// BibleML 信號面板。點解三種燈共用：一個 request 攞晒，省一次來回；
// 而且三者要一齊睇先有意義（人稱轉變同歧義往往落喺同一節）。
async function rvShowBml(s, p){
  const side=SIDE;
  const g=await api(`/bibleml/${CUR.b}/${CUR.c}?v1=${p.v_start}&v2=${p.v_end}&view=signals`);
  const vlink=v=>`<span class="ref" onclick="openVerse(${CUR.b},${CUR.c},${v})">${DATA.chapter}:${v}</span>`;
  const vtext=v=>{const x=DATA.verses.find(y=>y.v===v);return x?`<div class="vtext">${esc(x.text)}</div>`:'';};
  let h='';

  if(s.k==='person'){
    h=`<h3>${T('人稱／單複數轉換')}<span class="chip ok">${T('原文事實')}</span></h3>
      <p class="note">${T('原文分得到「你」同「你哋」，中文分到、英文分唔到。原文轉人稱嗰陣，通常唔係隨口——係講緊對象變咗。')}</p>
      ${(g.person_shifts||[]).map(x=>`<div class="item">${vlink(x.v)}
        <span class="chip ${x.same_verse?'ok':'cand'}">${x.same_verse?T('同節內'):T('跨節')}</span>
        <div>${esc(x.text)}</div>${vtext(x.v)}</div>`).join('')
        ||`<p class="note">${T('未有詳細內容。')}</p>`}`;

  }else if(s.k==='bmlamb'){
    const want=s.level==='confirmed'?['confirmed']:['hollow','hollow-weak'];
    const rows=[];
    Object.keys(g.by_verse||{}).forEach(v=>(g.by_verse[v]||[]).forEach(r=>{
      if(r.kind==='ambiguity'&&want.indexOf(r.status)>=0) rows.push([+v,r]);
    }));
    rows.sort((a,b)=>a[0]-b[0]||(a[1].pos_start||0)-(b[1].pos_start||0));
    h=`<h3>${T('原文歧義')}<span class="chip ${s.level==='confirmed'?'ok':'cand'}">${
        s.level==='confirmed'?T('有譯者分歧為證'):T('演算法候選')}</span></h3>
      <p class="note">${T('原文本身有超過一種讀法。譯本每次都要揀一個——揀咗就凍結咗，讀者見唔到有得揀。呢度攤開返。')}</p>
      ${rows.map(([v,r])=>{
        const pl=r.payload||{}, ev=pl.evidence;
        return `<div class="item">${vlink(v)} <span class="mono">${esc(r.sub||'')}</span>
          ${(pl.words||[]).length?`<div class="gk">${esc((pl.words||[]).join(' ／ '))}</div>`:''}
          ${pl.why?`<div>${esc(pl.why)}</div>`:''}
          ${ev?`<div class="note">${T('英譯分歧')}：${esc((ev.upper||[]).join('/'))} vs ${esc((ev.lower||[]).join('/'))}</div>`:''}
        </div>`}).join('')||`<p class="note">${T('未有詳細內容。')}</p>`}`;

  }else{
    const rows=[];
    Object.keys(g.by_verse||{}).forEach(v=>(g.by_verse[v]||[]).forEach(r=>{
      if(r.kind==='variant') rows.push([+v,r]);
    }));
    rows.sort((a,b)=>a[0]-b[0]);
    h=`<h3>${T('抄本傳統分歧')}<span class="chip cand">${T('演算法候選')}</span></h3>
      <p class="note">${T('唔同抄本傳統喺呢度唔一樣——即係話「原文係咩」本身有爭議，喺翻譯之前已經存在。實際讀法要查 apparatus。')}</p>
      ${rows.map(([v,r])=>`<div class="item">${vlink(v)}
        <div>${esc((r.payload||{}).why||'')}</div>${vtext(v)}</div>`).join('')
        ||`<p class="note">${T('未有詳細內容。')}</p>`}`;
  }

  // 損耗特徵（BML-14 #3）——三種燈都值得見到，因為佢答緊「呢節中文接唔接得住」
  const lf=g.loss_features||{};
  const lfv=Object.keys(lf).sort((a,b)=>a-b);
  if(lfv.length){
    h+=`<h3 style="margin-top:18px">${T('中文接唔接得住？')}</h3>
      <p class="note">${T('原文有嘅區分，目標語表達唔表達到——BibleML 逐節答。')}</p>
      ${lfv.map(v=>`<div class="item">${vlink(+v)} ${lf[v].map(f=>
        `<span class="chip ${f.status==='keep'?'ok':'cand'}" title="${esc(f.label)}">
          ${f.icon} ${esc(f.verdict)}</span>`).join(' ')}</div>`).join('')}`;
  }
  side.innerHTML=h;
}
function xtBlock(x, ch){
  const hl=x.xt_hl||{};
  const texts=x.xt_texts||x.texts||{};
  const keys=Object.keys(texts);
  const rows=keys.map(k=>{
    const toks=hl[k];
    const body=toks
      ? toks.map(t=>t.d?`<mark class="xthit">${esc(t.w)}</mark>`:esc(t.w)).join(' ')
      : esc(texts[k]);
    return `<div class="xtrow"><div class="mono">${esc(xtLabel(k))}</div>
      <div class="vtext">${body}</div></div>`;
  }).join('');
  const ai=(x.divergence||[]).map(rd=>`
    <div class="aigen" style="margin-top:8px">
      <div class="mono" style="color:var(--ai);font-size:11.5px">🤖 ${T('AI 判讀')}</div>
      <div class="vtext">${esc(rd.note||'')}</div>
      ${(rd.readings||[]).map(r=>`<div class="note">${esc(r.rendering||'')}
        <span class="mono">（${(r.trans||[]).join(' / ')}）</span>
        ${r.represents?` — ${esc(r.represents)}`:''}</div>`).join('')}
    </div>`).join('');
  return `<div class="item"><span class="ref">${ch}:${x.v}</span>
    <span class="mono">${T2('全經第 {n} 百分位',{n:x.xt_var_pct??'—'})}</span>
    ${rows}${ai}</div>`;
}
// 圖例（2026-08-07：用戶報告「橙色都沒有說明是什麼意思」）
// 章首本來有一行細灰字，但碌到章中間就睇唔到，手機亦冇 hover tooltip。
// 所以條色帶本身要撳得——喺你見到佢嗰一刻就答到你。
// 一譯多字詳情。命名鐵律（同 I-2b）：講「原文係唔同字」呢個事實，
// **唔可以**寫成「譯錯」「漏咗」「意思唔同」——判斷交返俾讀者。
async function rvShowSame(b,c,v,idx){
  const vv=(DATA.verses||[]).find(x=>x.v===v);
  const it=((vv||{}).same_zh||[])[idx];
  const zh=it&&it.zh; if(!zh) return;
  RVTITLE('⇄ 一譯多字');
  const side=SIDE; side.innerHTML=`<div class="loading">${T('載入中…')}</div>`;
  let d; try{ d=await api(`/samezh/${b}/${c}/${v}?zh=${encodeURIComponent(zh)}`); }
  catch(e){ side.innerHTML=`<div class="warnbox">攞唔到：${esc(e.message)}</div>`; return; }
  // 每個原文字一隻色，令「邊節轉咗字」一眼睇得出
  const CL=['var(--accent)','var(--accent2)','var(--ai)','var(--warn)'];
  const CI={}; d.words.forEach((w,i)=>CI[w.strong]=CL[i%CL.length]);
  side.innerHTML=`
    <h3 style="margin-top:0">「${esc(d.zh)}」喺呢段用咗 ${d.words.length} 個唔同嘅原文字</h3>
    <p class="note">${DATA.chapter}:${d.v_start}-${d.v_end}　和合本全部譯做「${esc(d.zh)}」，
      所以淨睇中文分唔出邊處用邊個。</p>
    ${d.words.map(w=>`<div class="szw" style="border-left:4px solid ${CI[w.strong]}">
      <div><span class="og">${esc(w.orig||'')}</span>
        <span class="tr">${esc(w.translit||'')}　${esc(w.strong)}</span></div>
      <div class="gl">和合本通常譯做 ${(w.glosses||[]).map(g=>`<b>${esc(g)}</b>`).join('、')||'—'}</div>
      <div class="tr">全經 ${w.n_verses} 節</div>
      <div class="tr" style="margin-top:4px">英文義：${esc(w.def_en||'')}</div>
    </div>`).join('')}
    ${(it&&!it.aligned)?`<div class="warnbox" style="margin:10px 0">
      呢節「${esc(zh)}」<b>對唔返位</b>：原文有 ${it.words.length} 個字，
      中文只出現 ${(((DATA.verses||[]).find(x=>x.v===v)||{}).text||'').split(zh).length-1} 次「${esc(zh)}」
      —— 即係其中一個原文字，和合本用咗<b>第二個講法</b>譯（例如約 21:17 嘅
      οἶδας 譯做「無所不知」）。冇辦法靠次序斷定邊個係邊個，所以標曬候選加「?」，
      唔會亂配。</div>`:''}
    <h3>逐節用邊個</h3>
    <div class="szmap">${d.usage.map(u=>`
      <div class="szord${u.cur?' cur':''}">
        <span class="uv">${DATA.chapter}:${u.v}</span>
        ${u.strongs.map(sn=>`<span class="ub" style="background:${CI[sn]}">${
          esc((d.words.find(w=>w.strong===sn)||{}).translit||sn)}</span>`).join('')}
        ${u.cur?'<span class="tr"> ◀ 你而家睇緊</span>':''}
      </div>`).join('')}</div>
    <div class="warnbox" style="margin-top:12px">
      呢度講嘅係<b>「原文用咗唔同嘅字」呢個事實</b>，唔係話和合本譯錯，
      亦唔代表兩個字意思一定唔同——中文本身好多時就係咁講。
      有冇分別、有幾大分別，係你解經嘅工作，工具唔會替你答。</div>`;
}

function rvShowLegend(pct){
  const has=typeof pct==='number'&&pct>=0;
  RVTITLE('🌡️ 圖例');
  SIDE.innerHTML=`
    ${has?`<div class="pane" style="margin-bottom:12px">
      <h3 style="margin-top:0">你撳嗰節</h3>
      <p>中譯損耗喺全經排 <b style="color:${lossColor(pct)};font-size:19px">第 ${pct} 百分位</b>
        ${pct>=95?'——<b>全經前 5%</b>，好值得查原文。':pct>=75?'——偏高。':pct<=25?'——好低，中文譯得幾貼。':'——中等。'}</p></div>`:''}
    <h3>每節左邊嗰條直線</h3>
    <p><b>中譯損耗</b>：呢節中文同原文喺語義上差幾遠。用原文同中譯嘅向量距離逐節計出嚟，
      再換算成全經百分位。</p>
    <div class="lgdscale">
      <div><span class="sw" style="background:${lossColor(10)}"></span>綠　譯得貼近，照讀冇問題</div>
      <div><span class="sw" style="background:${lossColor(55)}"></span>黃　有啲嘢冇完全帶過</div>
      <div><span class="sw" style="background:${lossColor(95)}"></span>橙／紅　差得遠，<b>最值得查原文</b></div>
    </div>
    <p class="note">高損耗<b>唔等於譯錯</b>。多數係原文一個字帶住中文冇對應詞嘅意思
      （語氣、時態、雙關、字根呼應），譯者唯有取捨。呢盞燈只係話你知「呢度有嘢取捨咗」，
      唔係話邊個譯法啱。</p>
    <h3 style="margin-top:18px">其他標籤</h3>
    <div class="lgdscale">
      <div><span class="ctxgap">◐ ${T('文脈落差')}</span>　${T('單獨讀呢節，同讀埋成段，意思差幾遠。')}
        <b>唔係</b>話你斷章取義，只係提你呢節脫離上下文會走樣。</div>
      <div><span class="cuetag">介詞</span>　<b>分段依據</b>：機器喺原文形態學搵到嘅分段線索
        （連接詞、對象轉換、地點時間轉換…）。呢一刀係點解切喺度嘅理由。</div>
      <div><span class="sig conf">📊 常被引用</span>　有幾多條 cross-ref 指向呢段。</div>
      <div><span class="sig conf">🔀 ${T('譯本分歧')}</span>　${T('各譯本喺呢節讀法分岔——原文真係有超過一種講法。')}</div>
      <div><span class="szh tag n1">愛</span><span class="sztag">agapáō</span>　<b>一譯多字</b>：
        呢一段入面，和合本用同一個中文詞譯咗<b>唔同嘅原文字</b>。
        字旁細字＝<b>呢一個</b>係邊個原文，底線顏色分開唔同字。撳落去睇成段點樣分佈。</div>
      <div><span class="szh tag amb">知道</span><span class="sztag amb">eídō/ginṓskō?</span>　
        <b>虛線加「?」</b>＝知道有幾個原文字，但中文出現次數同原文對唔返
        （其中一個譯咗做第二個講法），冇辦法斷定邊個係邊個 → 列曬候選，唔亂配。</div>
    </div>
    <p class="note" style="margin-top:14px">全部數字都係機器量出嚟嘅<b>觀察</b>，唔係解經結論。
      點樣解、點樣應用，係你嘅工作。</p>`;
}


// 首次到訪：解釋訊號燈係咩（睇過就唔再出）
function maybeHint(){
  if(localStorage.getItem('bib_hint_sig')) return '';
  return `<div class="hint"><span class="x" onclick="localStorage.setItem('bib_hint_sig','1');this.parentElement.remove()">✕</span>
    💡 <b>${T('每段經文上面嘅彩色標籤就係「訊號燈」')}</b>——${T('系統掃過全經之後，主動話你知呢段有咩值得睇：')}<br>
    🔗 ${T('引用咗舊約')}　🌡️ ${T('中譯走漏得多')}　🔀 ${T('譯本分歧')}　🔄 ${T('對稱結構')}　🏷️ ${T('主題')}　📊 ${T('常被引用')}<br>
    <b style="color:var(--accent2)">${T('實線＝有讀者投票背書')}</b>　<b style="color:var(--warn)">${T('虛線＝AI 候選')}</b>　·　${T('撳落去睇詳情。')}</div>`;
}

async function rvReportSeg(pid,el){
  try{await apiPost('/feedback/segmentation',{passage_id:pid,note:''});el.textContent='✅ 已回報';}
  catch(e){el.textContent='回報失敗';}
}

// 揀咗舊版 AI 之後，讀經頁要重攞一次 /chapter（AI 分段喺嗰度出）。
// 唔可以叫 refresh()——佢冇 export，view-group 見唔到，之前寫 typeof refresh
// 會永遠 false，靜靜哋唔生效（呢種「檢查存在就當冇事」最難察覺）。
function rvReloadAi(){ if(RV.host) load(); }

Object.assign(window, { readMount, readGoto, readState, readUnmount, readMounted, readActive,
  rvReloadAi,
  readSetMode, readMode, rvStudy, rvAi, rvVideo, rvMovie, rvOpenPanel,
  rvStep, rvPick, rvGo, rvShowSignal, rvShowSame, rvShowLegend, rvReportSeg, rvJumpVerse, rvToggleMode });
})();
