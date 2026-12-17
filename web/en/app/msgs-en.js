// ════════ 英文譯文表（ML-1 起）════════
// key = 中文原文（gettext 風格，理由見 i18n.js）。
//
// 兩條規矩：
//   ① **查唔到就出中文**，唔會爆——所以未譯完都可以出街，而且一眼睇得出仲差幾多。
//   ② 譯文唔係逐字對譯。中文版好多措辭係刻意口語（廣東話），英文用返英文嘅自然講法，
//      但**語氣要一致**：呢個 project 全程避免權威口吻（唔講 "the correct reading"），
//      英文版一樣要克制。
//
// 進度：跑 `python3 tools/i18n_audit.py` 睇仲有幾多 T() key 未入表。
const MSG_EN = {
  '神學星圖（聖經神學×系統神學）': 'Theology Atlas (Biblical & Systematic)',
  '聖經互動地圖': 'Biblical Map',
  '聖經互動家譜': 'Family Tree',
  // ── Shell / 導覽 ──
  '讀經': 'Read',
  '查經': 'Study',
  '專題': 'Topics',
  '查經材料': 'Study notes',
  '查經材料（OIA）': 'Study notes (OIA)',
  '搵經文（我們在天上的父）· 書卷（羅8）· 主題（聖靈）':
    'Search a verse (Our Father in heaven) · book (Rom 8) · topic (Spirit)',
  '上下文': 'Context',
  '設定': 'Settings',
  '舊版 AI 點講': 'Previous AI versions',
  '揀一個版本，呢個面板嘅 AI 內容會切返嗰版。': 'Pick a version and the AI content in this panel switches to it.',
  '每次改 prompt 或者換模型都會留低一份。撳一個版本，呢個面板嘅所有 AI 內容——觀察／主旨／難點／應用／迴響註解／AI 分段——都會一齊切返嗰版。': 'Every prompt change or model switch leaves a snapshot. Pick a version and all AI content in this panel — observations, main point, tensions, application, echo notes and AI segmentation — switches to that version together.',
  '顯示緊': 'viewing',
  '最新': 'latest',
  '已退役': 'retired',
  '你而家睇緊舊版本。呢啲內容可能已經被新版取代或者修正過。': 'You are viewing an older version. This content may have been superseded or corrected since.',
  '返最新版': 'Back to latest',
  '閂': 'Close',
  '拉大／縮細': 'Expand / collapse',

  // ── 讀經 picker ──
  '中文': 'Chinese',
  '英文': 'English',
  '原文': 'Original',
  '譯本分歧': 'Translation split',
  '每個譯本都係一份凍結咗嘅解經判斷。分歧位＝原文真係有超過一種讀法。唔等於邊個譯錯。':
    'Each translation is a frozen exegetical decision. A split marks a real fork in the original — not that one version is “wrong”.',
  '每個譯本都係一份凍結咗嘅解經判斷。分歧位＝原文真係有超過一種讀法。':
    'Each translation is a frozen exegetical decision. A split marks a real fork in the original.',
  '各譯本喺呢節讀法分岔——原文真係有超過一種講法。':
    'The translations fork here — the original really does admit more than one reading.',
  '跨譯本方差全經第 {n} 百分位。': 'Cross-translation variance: {n}th percentile.',
  '黃色標記＝同一語言譯本之間唔同嘅詞。唔等於譯錯。':
    'Yellow marks words that differ between same-language translations. Not a verdict of error.',
  '版本': 'Translation',
  '書卷': 'Book',
  '章': 'Chapter',
  '跳去節': 'Jump to verse',
  '節…': 'Verse…',
  '第 {n} 章': 'Chapter {n}',
  '選節': 'Verse',
  '第 {n} 節': 'Verse {n}',
  '第 1–{n} 節': 'Vv. 1–{n}',
  '搵書卷…': 'Find a book…',
  '舊約': 'Old Testament',
  '新約': 'New Testament',
  '載入中…': 'Loading…',
  '呢個版本喺呢章冇經文': 'This translation has no text for',

  // ── 讀經／查經畫面 ──
  '段落視圖（撳切換傳統章視圖）': 'Paragraph view (tap for traditional chapter view)',
  '傳統章視圖（撳切換段落視圖）': 'Chapter view (tap for paragraph view)',
  '圖例：啲顏色同標籤代表咩': 'Legend: what the colours and labels mean',
  '每節左邊嗰條直線＝中譯損耗': 'The bar left of each verse = translation loss',
  '綠＝中文譯得貼近原文': 'Green = close to the original',
  '橙／紅＝差得遠，最值得查原文': 'Orange / red = further away — worth checking the original',
  '其他標籤咩意思？': 'What do the other labels mean?',
  '分段依據': 'Why it splits here',
  '應該喺邊度切?': 'Should it split elsewhere?',
  'AI 點講': 'What AI says',
  '（已生成）': ' (generated)',
  '（劇本已生成）': ' (script ready)',
  '（未生成）': ' (not yet)',
  '先自己觀察，再睇 AI 嘅解釋候選':
    'Observe it yourself first, then look at the AI’s candidate readings',

  // ── 查經材料（OIA）──
  '教師版': 'Teacher', '學生版': 'Student', '列印': 'Print',
  '正典連繫': 'Canonical links',
  '呢段同聖經其他地方點樣扣連——撳落去睇舊約迴響、邊啲經文引用緊呢段、同埋每條連繫嘅證據。':
    'How this passage connects to the rest of Scripture — tap to see Old Testament echoes, ' +
    'which texts cite it, and the evidence behind each link.',
  '呢一段點解係咁切？原文形態學抽出嘅線索（教材八線索）。':
    'Why does the passage break here? Clues drawn from the morphology of the original.',
  '本段冇偵測到線索——分段靠語義（內容）。':
    'No clues detected — this break rests on meaning rather than surface markers.',
  '七何': 'The seven questions',
  '何人': 'Who', '何地': 'Where', '何時': 'When', '何事': 'What', '何因／何果': 'Why / result',
  '（原文冇專名——你觀察下有邊啲人？）':
    '(No proper names in the original — who do you see here?)',
  '（未標，你自己搵）': '(Not marked — find it yourself)',
  '（未標）': '(Not marked)',
  '起承轉合——你自己歸納': 'The shape of the account — summarise it yourself',
  '作者有冇講原因同後果？': 'Does the author give a cause or a consequence?',
  '表達手法：重複': 'Device: repetition',
  '原文層統計（已剔除冠詞、介詞、連接詞）。重複＝作者強調。':
    'Counted on the original text (articles, prepositions and conjunctions excluded). ' +
    'Repetition marks emphasis.',
  '作者點解重複呢啲字？': 'Why does the author repeat these words?',
  '（寫低你嘅睇法）': '(write down what you see)',
  '問題清單': 'Question list',
  '可查——有材料': 'Answerable — material available',
  '未必有確定答案，要平衡各說': 'May have no settled answer — weigh the views',
  '核心信息——冇標準答案': 'Core message — no model answer',
  '有爭論': 'contested',
  '有爭論——唔止一種讀法，自己衡量': 'Contested — more than one reading; weigh it yourself',
  '解釋錨點（以經解經）': 'Interpretive anchors (Scripture interprets Scripture)',
  '語義最近鄰 ∩ cross-ref（讀者投票）∩ 同主題。三個都中＝三重錨，最穩。':
    'Semantic nearest-neighbour ∩ cross-reference (reader votes) ∩ shared theme. ' +
    'All three = triple anchor, the strongest.',
  // ── AI 內容標示 ──
  'AI 判讀': 'AI reading',
  'AI 答案': 'AI answer',
  'AI 另外提出嘅問題（唔喺系統清單入面）':
    'A question the AI raised on its own (not in the system list)',

  // ── 零狀態（landing）──
  '讓聖經的全貌': 'See the whole Bible',
  '一眼看清': 'at a glance',
  '讓每一位信徒': 'See the whole Bible',
  '都能看見聖經的全貌': 'at a glance',
  '人一次讀幾節；程式一次「讀」31,002 節。打書卷、主題、或者你而家嘅處境都得。':
    'A person reads a few verses at a time; this reads all 31,002 at once. ' +
    'Type a book, a topic, or whatever you\'re facing right now.',
  '羅馬書 8': 'Romans 8',
  '約翰福音 21': 'John 21',
  '聖靈': 'Holy Spirit',
  '羔羊救贖': 'Lamb & Redemption',
  '開一堂查經': 'Run a Bible study',
  '使用指南：每個功能點用': 'User guide: how each feature works',
  '項目簡介同功能一覽': 'About the project and what it does',
  '睇全經語義星圖（31,002 節）': 'See the semantic star map (31,002 verses)',
  '載入 31,002 節語義座標…': 'Loading semantic coordinates for 31,002 verses…',
  '{a} / {b} 節…': '{a} / {b} verses…',
  '31,002 節按語義相似度攤開——擠埋一齊＝講緊相似嘅嘢。撳任何一粒星 →':
    '31,002 verses laid out by meaning — clustered together means they say similar things. ' +
    'Tap any star →',
  '星圖載入失敗，試下 refresh。': 'The star map failed to load. Try refreshing.',

  // ── 讀經：訊號燈提示 + 面板 ──
  '和合本（繁）': 'Chinese Union (Trad.)', '和合本（簡）': 'Chinese Union (Simp.)',
  '文理和合本': 'Chinese Union (Wenli)',
  '希臘原文 SBLGNT': 'Greek — SBLGNT', '希伯來原文 WLC': 'Hebrew — WLC',
  '七十士譯本 LXX': 'Septuagint — LXX',
  '（此卷冇）': ' (not in this book)',
  '每段經文上面嘅彩色標籤就係「訊號燈」': 'The coloured tags above each passage are “signals”',
  '系統掃過全經之後，主動話你知呢段有咩值得睇：':
    'after scanning the whole Bible, they tell you what is worth a look here:',
  '引用咗舊約': 'quotes the Old Testament',
  '中譯走漏得多': 'high translation loss',
  '對稱結構': 'chiastic structure',
  '主題': 'theme',
  '常被引用': 'frequently cited',
  '實線＝有讀者投票背書': 'Solid = backed by reader votes',
  '虛線＝AI 候選': 'Dashed = algorithmic candidate',
  '撳落去睇詳情。': 'Tap for details.',
  'AI 分段': 'AI segmentation',
  'AI 分段（第 {n} 層）': 'AI segmentation (level {n})',
  'AI 候選': 'candidate',
  '舊約迴響': 'Old Testament echoes',
  '文脈落差': 'Context gap',
  '單獨讀呢節，同讀埋成段，語義差幾遠（全經第 {n} 百分位）':
    'How far this verse alone drifts from the whole passage ({n}th percentile)',
  '單獨讀呢節，同讀埋成段，意思差幾遠。':
    'How far this verse alone drifts in meaning from the whole passage.',
  '對稱結構（Chiasm）': 'Chiastic structure',
  '系統⑤：以段落做單位，經置換檢定（z≥2）先算數。':
    'System ⑤: measured per passage, and only counted after a permutation test (z ≥ 2).',
  '中心': 'centre',
  '中譯損耗（系統⑥）': 'Translation loss (System ⑥)',
  '本段平均喺全經第 {n} 百分位。': 'This passage averages the {n}th percentile Bible-wide. ',
  '損耗＝1−cos(原文, 中譯)，愈高愈值得查原文。':
    'Loss = 1 − cos(original, translation); the higher it is, the more the original repays a look.',
  '主題定位（系統②）': 'Theme placement (System ②)',
  '本段最強主題：': 'Strongest theme here: ',
  '睇「{t}」喺 66 卷嘅軌跡': 'See the trajectory of “{t}” across all 66 books',
  '未有詳細內容。': 'No details yet.',

  // ── 經文卡 ──
  '原文逐字（字級分析原子）': 'Original text word by word',
  '原文': 'Original', '音譯': 'Translit.', '詞典義': 'Lexicon',
  '翻譯損耗': 'Translation loss',
  '同原文語義距離': 'Semantic distance from the original',
  '全經第 {n} 百分位': '{n}th percentile Bible-wide',
  '值得查原文': 'worth checking the original',
  '單獨讀呢節，同讀埋成段，語義距離全經第 {n} 百分位。':
    'Read alone versus read in its passage, this verse sits at the {n}th percentile Bible-wide.',
  '建議連埋上下文一齊讀。': 'Best read together with its context.',
  '（呢個量嘅係語義距離，唔係話呢節容易被斷章取義。）':
    '(This measures semantic distance — it does not claim the verse is easily misused.)',
  '解釋錨點': 'Interpretive anchors', '以經解經': 'Scripture interprets Scripture',
  '語義最近鄰 ∩ 學者 cross-ref ∩ 同主題。三個都中＝三重錨，最穩。':
    'Semantic nearest-neighbour ∩ scholarly cross-reference ∩ shared theme. ' +
    'All three = triple anchor, the strongest.',
  '學者 cross-reference（TSK）': 'Scholarly cross-references (TSK)',
  '語義相關經文': 'Semantically related verses', 'AI 偵測': 'algorithmic',
  '書籤': 'Bookmark', '喺讀經模式打開': 'Open in reading mode',
  '喺專題睇分佈': 'See it across topics', '寫 SOAP': 'Write a SOAP',
  '已驗證引用：': 'Verified references: ',
  '攔截（未通過驗證）：': 'Blocked (failed verification): ',
  '搵唔到夠貼題嘅經文': 'No verse close enough to the question',
  '計算釋經': 'computational exegesis', '資料': 'Sources',
  '研經助手，唔係屬靈權威。AI 輸出可能有錯，引用請自行核對原文。工具唔代替禱告、聖靈同教會群體。':
    'A study aid, not a spiritual authority. AI output can be wrong — check every reference ' +
    'against the original yourself. No tool replaces prayer, the Spirit, or the church.',

  // ── 常被引用面板 ──
  '常被引用（{n} 條指向本段）': 'Frequently cited ({n} references point here)',
  '票數嚟自 openbible.info 群眾投票＝幾多讀者認同呢條連繫（負票已濾走、段內自引唔計）。':
    'Votes come from openbible.info crowd voting — how many readers affirm each link ' +
    '(negative votes filtered out; self-references within the passage excluded).',
  '下面 {n} 條全部喺圖入面': 'All {n} are in the chart below',
  '排序只係導航，冇任何一條被隱藏。': 'ordering is navigation only; nothing is hidden.',
  '每一條線＝一條連繫（共 {n} 條）。': 'Each line is one link ({n} in total). ',
  '線愈粗＝愈多讀者認同；': 'Thicker = more readers affirm it;',
  '綠＝舊約': 'green = Old Testament', '藍＝新約': 'blue = New Testament',
  '睇嘅係形狀——邊一段聖經密集咁指住呢度。':
    'Look at the shape — which part of Scripture points here most densely.',
  '睇返全部': 'show all', '邊啲書卷引用緊呢段': 'Which books cite this passage',
  '仲有 {n} 卷': '{n} more books', '全部 {n} 條': 'all {n}',
  '載入更多（仲有 {n} 條）': 'Load more ({n} remaining)',
  '最值得由邊條入手（導讀入口）': 'Where to start (guided entry points)',
  '按「讀者認同度 × 語義接近度 × 同主題」複合排序揀出嚟做起點，唔係話其他唔重要。':
    'Ranked by reader agreement × semantic closeness × shared theme, to give you a starting ' +
    'point — not a claim that the rest matter less.',
  '讀者認同度第 {n} 百分位': 'Reader agreement, {n}th percentile',
  '語義接近度第 {n} 百分位': 'Semantic closeness, {n}th percentile',
  '同主題': 'Shared theme',
  '兩段經文嘅語義距離，同其他 cross-ref 比較':
    'Semantic distance between the two passages, compared with other cross-references',
  '喺全部 cross-ref 入面嘅位置（全經中位數得 3 票）':
    'Where it sits among all cross-references (the Bible-wide median is 3 votes)',
  'AI 撮要': 'AI summary', '並排對讀': 'Read side by side',
  '來源': 'Source', '本段': 'This passage',
  '著色＝兩段共用嘅原文詞。': 'Highlighting marks original-language words shared by both.',
  '呢條連繫冇共用原文詞': 'This link shares no original-language vocabulary',
  '——唔係 bug。希伯來文同希臘文嘅字根本唔會重疊，':
    ' — that is not a bug. Hebrew and Greek words simply cannot overlap,',
  '而且好多真連繫（例如預表、應許應驗）本身就係神學呼應，字面唔撞。':
    'and many genuine links (types, promises fulfilled) are theological echoes rather than ' +
    'verbal ones.',
  '返連繫全貌': 'back to the full picture',
  '呢幾條連繫仲未有「點解相關」解釋。': 'These links have no “why they connect” note yet.',
  '連繫解釋係 AI 點講一次過做嘅——': 'Link notes are produced in one pass by What AI says — ',
  '喺查經模式撳「🤖 AI 點講（未生成）」，生成完呢度每條就會有一句話講清楚關係（神學呼應／預表／應許應驗／對照／同一事件）。':
    'in study mode, tap “🤖 What AI says (not yet)”. Once generated, each link here gets a ' +
    'one-line explanation of the relationship (theological echo, type, promise fulfilled, ' +
    'contrast, same event).',
  '呢段嘅 AI 點講係喺連繫解釋併入之前生成嘅。':
    'This passage was analysed before link notes were folded in.',
  '喺查經模式撳返「🤖 AI 點講」重新生成一次，呢度就會有。':
    'Regenerate it from “🤖 What AI says” in study mode and they will appear here.',

  // ── 引用分佈圖例 + 弧線圖 ──
  '藍＝新約 {n} 條': 'blue = New Testament, {n}',
  '綠＝舊約 {n} 條': 'green = Old Testament, {n}',
  '引用來源幾乎全部喺新約。': 'Almost all citations come from the New Testament.',
  '引用來源幾乎全部喺舊約。': 'Almost all citations come from the Old Testament.',
  '兩約都有——呢段喺正典入面前後都有呼應。':
    'Both Testaments — this passage echoes both backwards and forwards in the canon.',
  '條紋長度＝該卷嘅引用條數（同最多嗰卷比）。':
    'Bar length = number of citations from that book, relative to the highest.',
  '創世記': 'Genesis', '啟示錄': 'Revelation',

  // ── 舊約迴響面板 ──
  '先睇源頭：呢段嘅迴響其實集中喺幾卷書。撳張卡展開見晒入面每一條。':
    'Start with the sources: the echoes cluster in just a few books. Tap a card to open all of them.',
  '逐條睇（按信度分三級）': 'One by one (three confidence tiers)',
  '系統①引喻偵測（原文希臘文 × 七十士譯本掃描），三級由強到弱。全部候選都喺度，只係摺埋——':
    'System ① allusion detection (Greek original × Septuagint scan), strongest tier first. ' +
    'Every candidate is here — the weaker ones are just collapsed. ',
  '已確認': 'Confirmed', '高信度': 'High confidence', '弱候選': 'Weak candidate',
  '＝有 cross-ref 讀者投票背書；': ' = backed by reader votes on a cross-reference; ',
  '＝語義相近 ∩ cross-ref ∩ 同主題三個訊號齊中；':
    ' = semantic closeness ∩ cross-reference ∩ shared theme, all three; ',
  '＝淨係語義似，未經人手證實。': ' = semantic resemblance only, unverified by anyone.',
  '讀者已確認（{n}）': 'Reader-confirmed ({n})',
  '高信度候選（{n}）': 'High-confidence candidates ({n})',
  '三個訊號齊中': 'all three signals agree',
  '弱候選（顯示 {a} / 共 {b}）': 'Weak candidates (showing {a} of {b})',
  '展開': 'expand',
  '呢段冇任何經人確認或者三訊號齊中嘅迴響——':
    'This passage has no echo that is reader-confirmed or backed by all three signals — ',
  '淨係有演算法覺得似嘅弱候選，要自己判斷。':
    'only weak algorithmic resemblances, which you will have to judge yourself.',
  '本章': 'this chapter', '最接近': 'Closest',
  '語義第 {n} 百分位': 'semantic {n}th percentile',
  '共用原文詞': 'Shared original-language words',
  '已聚焦': 'Focused on',
  '和合本': 'Chinese Union', '希臘原文': 'Greek', '希伯來原文': 'Hebrew',

  // ── OIA 頁首 ──
  '查經材料（OIA）': 'Study notes (OIA)', '小組查經': 'Group Bible study',
  '觀察': 'Observation', '解釋': 'Interpretation', '應用': 'Application',
  'Observation — 作者記載咗咩事實，務求精確、詳盡、客觀':
    'Observation — what the author actually recorded: precise, thorough, objective',
  'Interpretation — 呢段對當時受眾有咩意義':
    'Interpretation — what this meant to its first audience',
  'Application — 在聖經的亮光中加以實踐':
    'Application — putting it into practice in the light of Scripture',
  '文體': 'Genre', '按文體': 'by genre',
  '教師版（有材料）': 'Teacher edition (with material)',
  '學生版（留白，自己填）': 'Student edition (blanks to fill in yourself)',
  '寫低我嘅應用（SOAP）': 'Write my own application (SOAP)',
  '你寫嘅嘢唔會俾 AI 讀。工具唔代替禱告、聖靈同教會群體。':
    'What you write is never read by the AI. No tool replaces prayer, the Spirit, or the church.',
  'AI 觀察': 'AI observations',
  '閱讀前須知': 'Reading Lens',
  '發言與受眾': 'Speaker & Audience',
  '預期落差與沉默': 'Expectation Gap & Silence',
  '譯本與誤讀提醒': 'Lexical & Trap Alert',
  '平行經文三欄對照': 'Parallel 3-Column Diff',
  '僅見本段': 'Only Here',
  '僅見平行段': 'Only in Parallel',
  '編輯改寫焦點': 'Editorial Shift',
  '古今橋樑': 'Text-to-Life Bridge',
  '查經技巧': 'Tacit Craft',
  '呢啲係 AI 提出嘅觀察候選，同上面機器抽嘅七何／重複詞唔同源——自己核對過先算數。':
    'These are candidate observations from the AI — a different source from the machine-extracted ' +
    'seven questions and repeated words above. Check them yourself before relying on them.',
  // ── 問題清單圖例 + A 應用層 ──
  '說明事實': 'stating facts', '尋找原因': 'seeking reasons', '發掘含義': 'drawing out meaning',
  '出自《基本查經法》第四課。三類問題嘅可答性唔同——A 多能找到答案，B 未必有確定答案，C 同核心信息有關。':
    'From Basic Bible Study Method, lesson 4. The three kinds differ in how answerable they are: ' +
    'A usually has an answer, B often has none settled, C bears on the core message.',
  '⚖ 係 AI 提出嘅難點，答案本身有爭論，所以並排列出唔同傳統嘅讀法。':
    '⚖ marks a difficulty raised by the AI: the answer itself is contested, so readings from ' +
    'different traditions are set side by side.',
  'AI 答案一律排喺填充線之後': 'AI answers always come after the blanks',
  '自己答完先睇。': 'answer it yourself first.',
  '主旨候選': 'Candidate main points',
  '古為今用三步：': 'From then to now, in three steps: ',
  '1 理解經文對當日受眾的意義 → 2 尋找一般通則 → 3 今日處境的應用':
    '1 what it meant to its first hearers → 2 the underlying principle → 3 what it asks of you today',
  '頭兩步小組一齊傾，第三步各人自己寫。':
    'Work the first two together as a group; the third each person writes alone.',
  '一般通則（AI 摘要，可討論、可推翻）':
    'Underlying principle (AI summary — open to discussion and to being overturned)',
  '應用提問': 'Application questions',
  '出自《基本查經法》第五課應用提問': 'From Basic Bible Study Method, lesson 5',
  '三重錨': 'triple anchor', '雙重錨': 'double anchor',
  '（學生版：自己搵下有邊啲相關經文）': '(Student edition: find the related passages yourself)',
  'AI 應用（睇完自己寫先好參考）': 'AI application (read it after you have written your own)',
  '聖經時間線與年曆': 'Bible Timeline & Calendar',
  '洞見': 'Key Insight',
  '本段 OIA 最值得留意嘅一點': 'The single juiciest exegetical takeaway from this passage',
  '處境標籤': 'Situation Hashtags',
  '信仰與內心處境': 'Faith & Inner Life',
  '現代生活處境': 'Modern Life Situations',
  '按人生處境與洞見橫向探索相關經文': 'Explore related passages by real-life situation & insight',
  '探索全部處境標籤': 'Browse all situation hashtags',
  '處境標籤與生活搜尋': 'Situation Hashtags & Life Search',
  '處境': 'Situation',
  '用處境分析搵相關應用同洞見': 'Analyze this situation & find relevant applications/insights',
  '對象': 'For whom',
  'AI 出嘅係開放式問題唔係指示。應用係你同神之間嘅事，呢度只係多一個角度。':
    'What the AI offers are open questions, not instructions. Application is between you and ' +
    'God — this is only one more angle on it.',

  '對觀平行': 'Synoptic Parallel',
  '新約引舊約': 'OT in NT',
  '結構共鳴': 'Structural Resonance',
  '段': ' passages',
  '所屬對觀／互文群組 OIA': 'Cross-Passage Group OIA',
  '並排對照多卷原文差異與跨段洞見': 'Compare parallel wording diffs & cross-passage insights',
  '探索全部群組 OIA': 'Explore all Group OIAs',
  '每日靈修': 'Daily Devotions',
  '聖經價值觀圖譜': 'Biblical Value Atlas',
  '七何（記言體：外部寫作場合，點按展開）': 'Seven Ws (Discourse: External Occasion — click to expand)',
  '句法縮排視圖（Mechanical Layout）': 'Mechanical Layout (Syntactic Indentation)',
  '記言體默認展開：以子句縮排與邏輯連接詞辨識主句與論證骨架': 'Expanded by default for discourse: trace main clauses & logical connectors by indentation',
  '記敘體可按需展開：以子句縮排檢視連接詞與語氣轉折': 'Expand on demand for narrative: inspect clause connectors & rhetorical pivots',
  '按同心圓由近至遠排序（同卷 → 同作者群 → 同約 → 跨約）': 'Ordered by concentric distance (Same Book → Same Author → Same Testament → Cross-Testament)',
  '查經影片': 'Study Videos',
  '電影': 'Movie',
};
