// ════════ 專題 view module（UI-6b）════════
// 一份實作，兩個宿主：舊 /topic/ 獨立頁 + 單頁 shell（#/topic?q=…）。
// 全域名 T 前綴、內聯 handler tv 前綴——同 read／group／shell 分開（見 view-read.js 頂註）。
(function(){
const TV = { host:null, panel:null, onNav:null, embedded:false };
let TD=null, TFILTER=null, TENT=null, TACIDX=-1, TACLIST=[];

// 單頁 shell 有統一 omnibox，呢度就唔應該再有第二個輸入框（2026-08-11 用戶要求）。
// 但舊 /topic/ 獨立頁冇 omnibox，佢仲要靠呢個框——所以係 embedded 開關，唔係直接刪。
// 人物／地名自動完成掛喺呢個 input 度，embedded 模式改由 omnibox 負責入口。
function tvHtml(){
  const head = TV.embedded
    ? `<div style="padding:14px 0 4px">
         <h1 style="font-size:24px;font-weight:850">✨ 專題</h1>
         <p class="note">喺<b>上面個輸入框</b>打主題（聖靈）、命題（信徒可以失落救恩）、
           或者你嘅處境（我份工做到好攰）——31,002 節同時比對。或者撳下面任何一個主題。</p>
       </div>`
    : `<div style="padding:16px 0 6px">
         <h1 style="font-size:26px;font-weight:850">✨ 專題</h1>
         <p class="note">輸入<b>主題</b>（聖靈）、<b>命題</b>（信徒可以失落救恩）、或者<b>你嘅處境</b>（我份工做到好攰）。
           <br>31,002 節同時比對——出 66 卷熱圖、啟示漸進曲線、同貼題經文。</p>
       </div>
       <div style="display:flex;gap:8px;flex-wrap:wrap">
         <div class="acwrap">
           <input id="q" placeholder="主題／命題／處境／人名地名…" style="width:100%"
                  autocomplete="off" autocapitalize="off" spellcheck="false">
           <div id="ac"></div>
         </div>
         <button class="btn pri" id="send" onclick="tvRun()">搜尋</button>
       </div>`;
  return head + `
  <div class="themebar" id="quick"></div>
  <div id="heat"></div>
  <div id="status" class="note" style="text-align:center;margin-top:8px"></div>
  <div id="out"></div>
  ${TV.embedded?'<input type="hidden" id="q">':''}`;
}

// 宿主入口。opts: {q, panel(html,title), onNav(q)}
async function topicMount(host, opts){
  opts = opts||{};
  TV.host=host; TV.panel=opts.panel||(()=>{}); TV.onNav=opts.onNav||(()=>{});
  TV.embedded = !!opts.embedded;
  host.innerHTML = tvHtml();
  if(!TV.embedded) tvBind();          // embedded 冇真輸入框，冇嘢好綁
  const th=await api('/themes');
  host.querySelector('#quick').innerHTML=
    th.themes.map(t=>`<span class="tpill" onclick="tvPlayTheme('${t}',this)">${t}</span>`).join('')+
    ['因信稱義','浪子回頭','信徒可以失落救恩'].map(x=>
      `<span class="tpill" onclick="tvSetQ('${x}')">${x}</span>`).join('');
  host.querySelector('#status').textContent='打個題目，或者撳一個主題睇佢喺 66 卷點樣分佈。';
  if(opts.q){ host.querySelector('#q').value=opts.q; await tvRun(true); }
}
async function topicGoto(q){
  if(!q) return;
  TV.host.querySelector('#q').value=q;
  await tvRun(true);
}
function tvSetQ(x){ TV.host.querySelector('#q').value=x; tvRun(true); }
function topicState(){ return TV.host?{q:TV.host.querySelector('#q').value.trim()}:null; }
function topicUnmount(){ TV.host=null; TD=null; }
function topicMounted(host){ return TV.host===host && !!host.querySelector('#q'); }

// ── 人物／地名自動完成 ───────────────────────────────────────
// 一次過載入 2,000 幾個實體再喺前端 filter——打字唔會有網絡延遲。
// 第一次 focus 先載，唔拖慢首次開頁。
const TKIND={person:['👤','人物'],place:['📍','地名'],divine:['✨','神名'],
            people:['👥','族群'],ambiguous:['👤','人／地'],unknown:['•','專名']};

async function tvLoadEnt(){
  if(TENT) return TENT;
  try{ const d=await api('/entities'); TENT=d.items||[]; }catch(e){ TENT=[]; }
  return TENT;
}


function tvAcRender(){
  const box=TV.host.querySelector('#ac');
  if(!TACLIST.length){ box.style.display='none'; return; }
  const term=TV.host.querySelector('#q').value.trim();
  box.innerHTML=`<div class="hd">人物／地名 — 撳一個，或者繼續打你自己嘅題目</div>`+
    TACLIST.map((x,i)=>{
      const [ic,kn]=TKIND[x.k]||['•',''];
      const hl=esc(x.z).replace(esc(term),`<b>${esc(term)}</b>`);
      return `<div class="it${i===TACIDX?' on':''}" onmousedown="tvAcPick(${i})">
        <span>${ic}</span>
        <span><span class="zh">${hl}</span>
          ${x.e?`<span class="en"> ${esc(x.e)}</span>`:''}
          ${x.s==='inferred'?'<span class="q"> ?</span>':''}</span>
        <span class="cnt">${kn}・${x.v} 節</span></div>`;}).join('');
  box.style.display='block';
}
function tvAcPick(i){
  const x=TACLIST[i]; if(!x) return;
  TV.host.querySelector('#q').value=x.z; tvAcClose(); tvRun(true);
}
function tvAcClose(){ TV.host.querySelector('#ac').style.display='none'; TACIDX=-1; TACLIST=[]; }

function tvBind(){
 const q=TV.host.querySelector('#q');
 q.addEventListener('focus',tvLoadEnt);
 q.addEventListener('input',async()=>{
  const t=TV.host.querySelector('#q').value.trim();
  if(t.length<1){ tvAcClose(); return; }
  const E=await tvLoadEnt();
  const low=t.toLowerCase();
  // 排序：中文開頭 > 中文包含 > 英文/音譯；同級按出現節數（重要人物排前）
  const rank=x=>{
    if(x.z&&x.z.startsWith(t)) return 0;
    if(x.z&&x.z.includes(t)) return 1;
    if((x.e||'').toLowerCase().startsWith(low)) return 2;
    if((x.e||'').toLowerCase().includes(low)||(x.t||'').toLowerCase().includes(low)) return 3;
    return 9;
  };
  TACLIST=E.map(x=>[rank(x),x]).filter(r=>r[0]<9)
          .sort((a,b)=>a[0]-b[0]||b[1].v-a[1].v).slice(0,12).map(r=>r[1]);
  TACIDX=-1; tvAcRender();
 });
q.addEventListener('blur',()=>setTimeout(tvAcClose,120));
q.onkeydown=e=>{
  const open=TV.host.querySelector('#ac').style.display==='block';
  if(open&&(e.key==='ArrowDown'||e.key==='ArrowUp')){
    e.preventDefault();
    TACIDX=(TACIDX+(e.key==='ArrowDown'?1:-1)+TACLIST.length+1)%(TACLIST.length+1)-0;
    if(TACIDX>=TACLIST.length) TACIDX=-1;
    if(TACIDX<-1) TACIDX=TACLIST.length-1;
    tvAcRender(); return;
  }
  if(e.key==='Escape'){ tvAcClose(); return; }
  if(e.key==='Enter'){
    if(open&&TACIDX>=0){ e.preventDefault(); tvAcPick(TACIDX); return; }
    tvAcClose(); tvRun();
  }
 };
}

// 星圖已由 66 卷熱圖取代（2026-08-07）——手機闊 591px，66 卷每卷得 8px，
// 31,002 粒點根本睇唔出嘢。熱圖每格有書名，唔使解釋都睇得明。
// 星圖保留喺首頁做視覺入口（嗰度係裝飾用途，唔需要讀數）。

async function tvPlayTheme(t,el){
  [...TV.host.querySelectorAll('.tpill')].forEach(x=>x.classList.remove('on')); el.classList.add('on');
  TV.host.querySelector('#q').value=t; tvRun(true);
}

// ── 查詢：分流（A-6）＋ 星圖 ＋ 曲線 ──────────────────────
// forceRational：由主題掣／實體自動完成入嚟嘅，係**研究意圖**唔係心事，
// 一定要行理性路。之前撳「聖靈」會跌落 classify_path 嘅預設（affective），
// 出咗「有人行過呢條路」——完全唔啱。
async function tvRun(forceRational){
  const text=TV.host.querySelector('#q').value.trim(); if(!text) return;
  TV.onNav(text);
  TV.host.querySelector('#status').textContent='計算緊（全經 31,002 節逐節比對）…';
  let r=null;
  try{ r=await apiPost('/resonance',{text}); }catch(e){}
  if(r&&r.crisis){ tvRenderCrisis(r); return; }
  if(r&&r.path==='affective'&&!forceRational){   // 陪伴路：唔出曲線、唔出應用建議
    TV.host.querySelector('#status').textContent='';
    TV.host.querySelector('#out').innerHTML=tvAffectiveHTML(r.hits);
    return;
  }
  let d;
  try{ d=await api('/topic?q='+encodeURIComponent(text)); }
  catch(e){ TV.host.querySelector('#out').innerHTML=`<div class="warnbox">出錯：${esc(e.message)}</div>`; return; }
  if(!d.grounded){ TV.host.querySelector('#status').textContent=''; TV.host.querySelector('#out').innerHTML=refusalHTML(d.message); return; }
  TD=d; TFILTER=null; TV.host.querySelector('#status').textContent=`貼題度 ${d.top1}　突出度 ${d.margin}`;
  tvRender();
}

// ── 66 卷熱圖 ─────────────────────────────────────────────
// 之前用 31,002 點嘅星圖，喺手機上完全睇唔到嘢（每卷得 8px 闊）。
// 改成每卷一格、格上有書名——唔使解釋都睇得明「呢個題目集中喺邊幾卷」。
// 用 lift（比該卷平時亮幾多倍）唔用 volume——2026-08-07 用戶報告
// 「詩篇什麼主題都是常亮」。實測詩篇佔全經 7.9% 節數但攞走 top1% 嘅 38%，
// 因為泛靈修語言同任何屬靈題目都有中等 cosine。volume 排名等於卷書長度排名，冇資訊。
function tvRenderHeat(){
  const d=TD; if(!d||!d.curve) return;
  const mx=Math.max(...d.curve.map(c=>c.lift||0),1.6);
  const cell=c=>{
    const L=c.lift||0;
    const r=Math.max(0,Math.min(1,(L-1)/(mx-1)));     // lift 1.0 = 平時水準 = 唔亮
    // 色階要跟主題：深色模式由深藍→亮綠；淺色模式由淺灰→深綠，
    // 否則淺色底用返深色格會變成一版黑格，反而更難睇。
    const lt=document.documentElement.classList.contains('light');
    const bg=L<1.15?'var(--hair)'
      :(lt?`hsla(${168-r*26},${34+r*46}%,${92-r*46}%,1)`
         :`hsla(${200-r*58},${40+r*50}%,${15+r*40}%,${0.32+r*0.68})`);
    const fg=L<1.15?'var(--muted)'
      :(lt?(r>0.5?'#ffffff':'#14313f'):(r>0.62?'#08101f':'#dce6ff'));
    return `<div class="hcell${TFILTER===c.b?' on':''}" style="background:${bg};color:${fg}"
      onclick="tvPickBook(${c.b})"
      title="${esc(c.zh)}：${c.volume} 節貼題，平時大約 ${c.exp} 節 → ${L} 倍">
      <div class="bn">${esc(c.zh.replace(/記$|書$|福音$/,'').slice(0,3))}</div>
      <div class="hn">${L>=1.15?'×'+L.toFixed(1):''}</div></div>`;};
  const ot=d.curve.filter(c=>c.t==='OT'), nt=d.curve.filter(c=>c.t==='NT');
  const top=[...d.curve].sort((a,b)=>b.lift-a.lift).slice(0,3);
  TV.host.querySelector('#heat').innerHTML=`
    <p class="note" style="margin:2px 0 8px">「${esc(d.query)}」嘅<b>特徵卷</b>：
      ${top.map(c=>`<b style="color:var(--accent2)">${esc(c.zh)}</b>×${c.lift.toFixed(1)}`).join('　')}</p>
    <div class="hsec">舊約 39 卷</div><div class="hgrid">${ot.map(cell).join('')}</div>
    <div class="hsec">新約 27 卷</div><div class="hgrid">${nt.map(cell).join('')}</div>
    <div class="hlegend">
      <span>平時水準</span>
      <i style="background:linear-gradient(90deg,rgba(255,255,255,.05),hsla(200,50%,25%,.6),hsla(142,90%,55%,1))"></i>
      <span>遠高於平時</span></div>
    <p class="note" style="font-size:12px;margin-top:6px">
      數字＝該卷貼題經文係<b>佢自己平時嘅幾多倍</b>，唔係絕對數量。
      咁計係因為詩篇佔全經 7.9% 節數卻攞走 top 1% 嘅 38%——
      直接比數量嘅話，乜嘢主題都係詩篇第一，等於冇講嘢。撳一格睇嗰卷經文。</p>`;
}

function tvRender(){
  tvRenderHeat();
  const d=TD, W=1100,H=300,PL=44,PB=56,PT=14;
  const mx=Math.max(...d.curve.map(c=>c.volume),1);
  const mxd=Math.max(...d.curve.map(c=>c.density)), mnd=Math.min(...d.curve.map(c=>c.density));
  const X=i=>PL+i*(W-PL-20)/(d.curve.length-1);
  const Yd=v=>H-PB-((v-mnd)/(mxd-mnd+1e-9))*(H-PB-PT);
  const ntStart=d.curve.findIndex(c=>c.t==='NT');
  const bars=d.curve.map((c,i)=>{const h=(c.volume/mx)*(H-PB-PT);
    return `<rect x="${X(i)-4}" y="${H-PB-h}" width="8" height="${h}" rx="2"
      fill="${TFILTER===c.b?'var(--accent2)':'var(--accent)'}" opacity="${TFILTER&&TFILTER!==c.b?.35:.85}"
      style="cursor:pointer" onclick="tvPickBook(${c.b})"><title>${c.zh}：${c.volume} 節</title></rect>`;}).join('');
  const line=d.curve.map((c,i)=>`${X(i)},${Yd(c.density)}`).join(' ');
  const labels=d.curve.map((c,i)=>i%3===0||i===d.curve.length-1
    ? `<text x="${X(i)}" y="${H-PB+8}" fill="var(--muted)" font-size="9"
       transform="rotate(-60 ${X(i)} ${H-PB+8})" text-anchor="end">${esc(c.zh)}</text>`:'').join('');
  const hits=(TFILTER?d.hits.filter(h=>h.b===TFILTER):d.hits);
  TV.host.querySelector('#out').innerHTML=`
    <div class="pane" style="margin-top:12px">
      <h3>啟示漸進曲線 — 「${esc(d.query)}」</h3>
      <p class="note">柱＝<b>份量</b>（該卷超過全經 99 百分位嘅節數）；線＝<b>濃度</b>（平均 cos）。
        呢度係<b>絕對數量</b>，所以長卷（詩篇）必然突出——想知<b>邊卷最有特徵</b>睇上面熱圖。
        <b>撳柱可以 filter 下面經文</b>。</p>
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">
        <rect x="${X(ntStart)-6}" y="${PT}" width="${W-20-X(ntStart)+6}" height="${H-PB-PT}" fill="#5b8cff" opacity="0.05"/>
        <line x1="${X(ntStart)-6}" y1="${PT}" x2="${X(ntStart)-6}" y2="${H-PB}" stroke="#4a5a85" stroke-dasharray="4,3"/>
        <text x="${X(ntStart)-12}" y="${PT+12}" fill="var(--accent2)" font-size="11" text-anchor="end">◀ 舊約</text>
        <text x="${X(ntStart)}" y="${PT+12}" fill="var(--accent2)" font-size="11">新約 ▶</text>
        ${bars}<polyline points="${line}" fill="none" stroke="#f2a33c" stroke-width="1.8" opacity=".85"/>
        ${labels}
      </svg>
      ${TFILTER?`<p class="note">已 filter：<b>${esc(d.curve.find(c=>c.b===TFILTER).zh)}</b>
        <span class="chip cand" onclick="tvPickBook(null)">✕ 清除</span></p>`:''}
    </div>
    <h3 style="margin-top:16px">相關經文（${hits.length}）</h3>
    ${hits.map(h=>`<div class="scripture" style="cursor:pointer" onclick="openVerse(${h.b},${h.c},${h.v})">
      <span class="ref">${esc(h.ref)}</span> <span class="mono">cos ${h.cos}</span>
      <div class="vtext">${esc(h.text)}</div></div>`).join('')||'<p class="note">呢卷冇貼題經文。</p>'}
    <div class="warnbox" style="margin-top:16px">呢度量度嘅係「<b>幾多經文喺語義上貼近你嘅輸入</b>」，
      唔係「呢個講法啱唔啱」。重大教義請諮詢你嘅牧者同信仰群體。</div>`;
}
function tvPickBook(b){TFILTER=(TFILTER===b?null:b);tvRender();
  document.getElementById('heat').scrollIntoView({behavior:'smooth',block:'nearest'});}

// ── A-6 共嗚感通：陪伴路（由全經共鳴併入）─────────────────
function tvAffectiveHTML(hits){
  const poetry=(hits||[]).filter(h=>h.ctx&&h.ctx.genre==='詩歌智慧');
  const list=(poetry.length>=3?poetry:(hits||[])).slice(0,6);
  if(!list.length) return '';
  return `<h3 style="text-align:center;margin-top:18px">有人行過呢條路</h3>
  <p class="note" style="text-align:center;max-width:620px;margin:0 auto 14px">
    以下唔係答案，係同路人。聖經入面呢啲人喺相似嘅處境下，向神講過呢啲說話。</p>`+
  list.map(h=>{const c=h.ctx||{};
    return `<div class="scripture" style="margin-bottom:12px">
      <span class="ref" style="cursor:pointer" onclick="openVerse(${h.b},${h.c},${h.v})">${esc(h.ref)}</span>
      ${c.superscription?`<div class="note" style="margin-top:4px">📜 作者處境：${esc(c.superscription)}</div>`:''}
      <div class="vtext" style="margin-top:6px">${esc(h.text)}</div>
      ${c.turning_text?`<div style="margin-top:9px;padding-left:10px;border-left:3px solid var(--accent2)">
        <span class="note">同一段落，寫到 ${c.range.split(':')[0]}:${c.turning_verse} 轉咗：</span>
        <div class="vtext">${esc(c.turning_text)}</div></div>`:''}
      ${c.range?`<div class="note" style="margin-top:7px">呢節喺 ${esc(c.range)} 之內${c.title?'——'+esc(c.title):''}</div>`:''}
    </div>`;}).join('')+
  `<div style="text-align:center;margin-top:18px">
     <button class="btn pri" onclick="openSOAP(${list[0].b},${list[0].c},${list[0].v},null)">✍️ 寫低你嘅回應</button>
     <p class="note" style="margin-top:8px">呢度冇建議你做咩。工具唔代替禱告、聖靈同教會群體。</p></div>`;
}
function tvRenderCrisis(d){
  TV.host.querySelector('#status').textContent='';
  TV.host.querySelector('#out').innerHTML=`<div class="warnbox" style="max-width:640px;margin:20px auto;font-size:16px">
    <p style="margin-bottom:12px">${esc(d.message)}</p>
    <div style="display:grid;gap:8px;margin:14px 0">
    ${d.resources.map(r=>`<div><b>${esc(r.name)}</b> — <a href="tel:${r.tel.replace(/ /g,'')}"
        style="color:var(--accent2);font-weight:700">${esc(r.tel)}</a></div>`).join('')}
    </div><p class="note">${esc(d.note)}</p></div>`;
}


Object.assign(window, { topicMount, topicGoto, topicState, topicUnmount, topicMounted,
  tvRun, tvPlayTheme, tvPickBook, tvAcPick, tvSetQ });
})();
