"""Phase 2 deterministic data for Bibleome Timeline:
1. Full 66-book historical placement overlay (with Pentateuch, History, Wisdom, Major/Minor Prophets, Gospels, Pauline & General Epistles).
2. Divided Monarchy co-regency & Scripture synchronism ribbon data (Thiele vs Ussher).
"""

from __future__ import annotations

import re
from typing import Any

from chrono_solver import KINGS_TABLE, format_year

BOOK_CAT_META: dict[str, dict[str, str]] = {
    "pentateuch": {"en": "Pentateuch (Torah)", "zh": "摩西五經", "color": "#b87814"},
    "history": {"en": "Historical Books", "zh": "舊約歷史書", "color": "#1f5fa8"},
    "wisdom": {"en": "Poetry & Wisdom", "zh": "詩歌智慧書", "color": "#1b7a4a"},
    "major_prophet": {"en": "Major Prophets", "zh": "大先知書", "color": "#6b46b8"},
    "minor_prophet": {"en": "Minor Prophets (The Twelve)", "zh": "十二小先知書", "color": "#9333ea"},
    "gospel": {"en": "Gospels & Acts", "zh": "四福音與使徒行傳", "color": "#c2410c"},
    "pauline": {"en": "Pauline Epistles", "zh": "保羅書信", "color": "#0f766e"},
    "general": {"en": "General Epistles & Revelation", "zh": "普通書信與啟示錄", "color": "#4338ca"},
}

# (book_no, osis, name_en, name_zh, category, era, y_start, y_end, key_ch, ctx_en, ctx_zh)
BIBLE_66_BOOKS: list[tuple[int, str, str, str, str, str, int, int, int, str, str]] = [
    (1, "Gen", "Genesis", "創世記", "pentateuch", "patriarchs", -2166, -1805, 12,
     "Creation to Joseph's death in Egypt; written by Moses in wilderness (c. 1446–1406 BC)",
     "創世至約瑟卒於埃及；摩西曠野時期整理成書（約主前 1446–1406）"),
    (2, "Exod", "Exodus", "出埃及記", "pentateuch", "exodus_wilderness", -1446, -1445, 12,
     "Deliverance from Egypt, Passover & Sinai Covenant under Moses",
     "出埃及、逾越節與西乃山立約（摩西帶領）"),
    (3, "Lev", "Leviticus", "利未記", "pentateuch", "exodus_wilderness", -1445, -1445, 23,
     "One month at Mount Sinai: sacrifices, priesthood & Leviticus 23 feasts",
     "西乃山下一個月內頒布：獻祭、祭司與利未記 23 章七大節期"),
    (4, "Num", "Numbers", "民數記", "pentateuch", "exodus_wilderness", -1445, -1406, 14,
     "38 years of wilderness wandering from Sinai to the Plains of Moab",
     "由西乃出發至摩押平原 38 年曠野歷程"),
    (5, "Deut", "Deuteronomy", "申命記", "pentateuch", "exodus_wilderness", -1406, -1406, 6,
     "Moses's farewell covenant renewal speeches on the Plains of Moab",
     "摩西臨終於摩押平原向新一代重申聖約"),
    (6, "Josh", "Joshua", "約書亞記", "history", "judges", -1406, -1375, 1,
     "Conquest and tribal allotment of Canaan under Joshua",
     "約書亞率軍過約旦河攻佔並分得迦南地"),
    (7, "Judg", "Judges", "士師記", "history", "judges", -1375, -1075, 2,
     "Cycles of apostasy and deliverance: Othniel, Deborah, Gideon, Samson",
     "士師循環時期：俄陀聶、底波拉、基甸、參孫"),
    (8, "Ruth", "Ruth", "路得記", "history", "judges", -1140, -1100, 1,
     "Moabite ancestress of King David during the days of the Judges",
     "士師秉政年間，大衛曾祖母路得與波阿斯的故事"),
    (9, "1Sam", "1 Samuel", "撒母耳記上", "history", "united_monarchy", -1105, -1010, 16,
     "Samuel, King Saul, and the anointing & rise of David",
     "撒母耳、掃羅作王、大衛受膏與逃亡"),
    (10, "2Sam", "2 Samuel", "撒母耳記下", "history", "united_monarchy", -1010, -970, 7,
     "King David's 40-year reign and the Davidic Covenant (2 Sam 7)",
     "大衛作王四十年、定都耶路撒冷與大衛之約（撒下 7）"),
    (11, "1Kgs", "1 Kings", "列王紀上", "history", "divided_monarchy", -970, -853, 12,
     "Solomon's Temple, Kingdom Split (931 BC), Elijah & Ahab",
     "所羅門建殿、南北國分裂（主前 931）、以利亞與亞哈"),
    (12, "2Kgs", "2 Kings", "列王紀下", "history", "divided_monarchy", -853, -561, 17,
     "Elisha, Fall of Samaria (722 BC), Hezekiah, Josiah & Fall of Jerusalem (586 BC)",
     "以利沙、撒瑪利亞亡（722）、希西家、約西亞至耶路撒冷被毀（586）"),
    (13, "1Chr", "1 Chronicles", "歷代志上", "history", "exile_return", -1010, -970, 17,
     "Post-exilic priestly retelling of Adam through David's reign (compiled c. 450–400 BC)",
     "被擄歸回後（約主前 450–400）以聖殿視角重述亞當至大衛王朝"),
    (14, "2Chr", "2 Chronicles", "歷代志下", "history", "exile_return", -970, -538, 36,
     "Solomon's Temple through Judah's kings to Cyrus's return decree (538 BC)",
     "所羅門建殿至猶大諸王，以古列王歸回詔書（主前 538）作結"),
    (15, "Ezra", "Ezra", "以斯拉記", "history", "exile_return", -538, -458, 1,
     "First return (Zerubbabel, 538 BC), Second Temple (516 BC) & Ezra (458 BC)",
     "所羅巴伯歸回（538）、第二聖殿竣工（516）與以斯拉歸回（458）"),
    (16, "Neh", "Nehemiah", "尼希米記", "history", "exile_return", -445, -432, 2,
     "Rebuilding Jerusalem's wall in 52 days under Artaxerxes I (445 BC)",
     "亞達薛西一世第 20 年（主前 445）尼希米 52 日重建城牆"),
    (17, "Esth", "Esther", "以斯帖記", "history", "exile_return", -483, -473, 4,
     "Susa under Xerxes I (Ahasuerus); deliverance of the Jews & origin of Purim",
     "波斯王亞哈隨魯（薛西斯一世）在位年間，書珊城神蹟與普珥節起源"),
    (18, "Job", "Job", "約伯記", "wisdom", "patriarchs", -2000, -1800, 1,
     "Patriarchal-era setting in Uz; wisdom meditation on righteous suffering",
     "烏斯地列祖時期背景；探討義人受苦與神的主權"),
    (19, "Ps", "Psalms", "詩篇", "wisdom", "united_monarchy", -1010, -450, 23,
     "Core Davidic liturgy (c. 1010–970 BC) expanded through post-exilic Temple worship",
     "以大衛王朝（主前 1010–970）為核心，延續至歸回後聖殿敬拜詩集"),
    (20, "Prov", "Proverbs", "箴言", "wisdom", "united_monarchy", -970, -700, 1,
     "Wisdom of Solomon (970–931 BC) with additional anthology copied by Hezekiah's men (Prov 25:1)",
     "所羅門智慧箴言（970–931），後由希西家謄錄員補輯（箴 25:1）"),
    (21, "Eccl", "Ecclesiastes", "傳道書", "wisdom", "united_monarchy", -940, -931, 1,
     "Qoheleth's late-life reflections on meaning 'under the sun'",
     "傳道者晚年反思日光之下的勞碌與敬畏神"),
    (22, "Song", "Song of Solomon", "雅歌", "wisdom", "united_monarchy", -965, -945, 2,
     "Solomonic lyric celebration of covenant love",
     "所羅門時期歌頌盟約愛情的抒情詩"),
    (23, "Isa", "Isaiah", "以賽亞書", "major_prophet", "divided_monarchy", -740, -680, 6,
     "Judah under Uzziah, Jotham, Ahaz & Hezekiah (Syro-Ephraimite crisis & Sennacherib 701 BC)",
     "猶大王烏西雅、約坦、亞哈斯、希西家時期（含主前 701 西拿基立圍城）"),
    (24, "Jer", "Jeremiah", "耶利米書", "major_prophet", "divided_monarchy", -627, -582, 1,
     "Judah's final 45 years: Josiah, Jehoiakim, Zedekiah & the 586 BC fall of Jerusalem",
     "猶大末代四十五年：約西亞、約雅敬、西底家至 586 年聖殿被毀"),
    (25, "Lam", "Lamentations", "耶利米哀歌", "major_prophet", "exile_return", -586, -585, 3,
     "Five acrostic laments written immediately after Jerusalem's destruction (586 BC)",
     "主前 586 年耶路撒冷傾覆後寫成之五首離合體哀歌"),
    (26, "Ezek", "Ezekiel", "以西結書", "major_prophet", "exile_return", -593, -571, 1,
     "Deported with Jehoiachin (597 BC); prophesied by the Kebar Canal in Babylon",
     "主前 597 年隨約雅斤被擄，於巴比倫迦巴魯河邊說預言 22 年"),
    (27, "Dan", "Daniel", "但以理書", "major_prophet", "exile_return", -605, -536, 1,
     "Deported in 605 BC; served across Babylon (Nebuchadnezzar, Belshazzar) & Persia (Cyrus)",
     "主前 605 年首批被擄，歷經尼布甲尼撒、伯沙撒至波斯古列王"),
    (28, "Hos", "Hosea", "何西阿書", "minor_prophet", "divided_monarchy", -755, -715, 1,
     "Northern Kingdom Israel during Jeroboam II through the fall of Samaria (722 BC)",
     "北國耶羅波安二世末葉至主前 722 年撒瑪利亞陷落前後"),
    (29, "Joel", "Joel", "約珥書", "minor_prophet", "divided_monarchy", -835, -800, 2,
     "Locust plague & Day of the LORD in Judah (early view: Joash c. 835 BC; alternate post-exilic)",
     "猶大蝗災與耶和華的日子（早期說：約阿施年間約 835；另有歸回後說）"),
    (30, "Amos", "Amos", "阿摩司書", "minor_prophet", "divided_monarchy", -762, -755, 5,
     "Shepherd from Tekoa prophesying against prosperous Northern Israel (Jeroboam II & Uzziah)",
     "提哥亞牧人赴北國宣講公義（猶大烏西雅、以色列耶羅波安二世，鄰近 763 日食）"),
    (31, "Obad", "Obadiah", "俄巴底亞書", "minor_prophet", "exile_return", -586, -580, 1,
     "Oracle against Edom for betraying Jerusalem (586 BC; alternate 845 BC under Jehoram)",
     "責備以東趁耶路撒冷遭劫落井下石（主前 586；另有主前 845 約蘭說）"),
    (32, "Jonah", "Jonah", "約拿書", "minor_prophet", "divided_monarchy", -780, -760, 1,
     "Prophet of Gath-hepher (2 Kgs 14:25, Jeroboam II) sent to Assyrian capital Nineveh",
     "北國耶羅波安二世年間先知（王下 14:25），奉差往亞述首都尼尼微"),
    (33, "Mic", "Micah", "彌迦書", "minor_prophet", "divided_monarchy", -735, -700, 5,
     "Contemporary of Isaiah under Jotham, Ahaz & Hezekiah; prophesies Bethlehem Messiah",
     "與以賽亞同時代（約坦、亞哈斯、希西家），預言彌賽亞生於伯利恆"),
    (34, "Nah", "Nahum", "那鴻書", "minor_prophet", "divided_monarchy", -650, -612, 1,
     "Between fall of Thebes (663 BC) and fall of Nineveh (612 BC) during Manasseh/Josiah",
     "寫於底比斯陷落（663）與尼尼微傾覆（612）之間（瑪拿西／約西亞時期）"),
    (35, "Hab", "Habakkuk", "哈巴谷書", "minor_prophet", "divided_monarchy", -609, -605, 2,
     "Eve of Babylon's invasion under Jehoiakim (just before 605 BC Carchemish)",
     "約雅敬年間、巴比倫主前 605 年入侵前夕，探討「義人必因信得生」"),
    (36, "Zeph", "Zephaniah", "西番雅書", "minor_prophet", "divided_monarchy", -630, -622, 3,
     "Prophesied under young King Josiah before the 622 BC Torah reform",
     "猶大王約西亞早年（622 年宗教改革前），警告猶大與尼尼微"),
    (37, "Hag", "Haggai", "哈該書", "minor_prophet", "exile_return", -520, -520, 1,
     "Four dated sermons in Darius I Year 2 (Aug–Dec 520 BC) restarting the Second Temple",
     "波斯王大流士第 2 年（主前 520 年 8–12 月）四篇精確記日信息，激勵復建聖殿"),
    (38, "Zech", "Zechariah", "撒迦利亞書", "minor_prophet", "exile_return", -520, -518, 9,
     "Co-worker of Haggai (Darius I Years 2–4, 520–518 BC); night visions & Messianic King",
     "與哈該同工（大流士第 2–4 年，主前 520–518），記八異象與謙和君王預言"),
    (39, "Mal", "Malachi", "瑪拉基書", "minor_prophet", "exile_return", -435, -425, 3,
     "Contemporary of Nehemiah's second term (c. 433 BC); final Old Testament prophetic voice",
     "約與尼希米二次返京同期（主前 435–425），舊約最後一位先知"),
    (40, "Matt", "Matthew", "馬太福音", "gospel", "new_testament", 55, 65, 5,
     "Apostolic Gospel presenting Jesus as Davidic Messiah & new Moses (c. AD 55–65)",
     "呈現耶穌為大衛後裔彌賽亞與天國君王（約主後 55–65）"),
    (41, "Mark", "Mark", "馬可福音", "gospel", "new_testament", 55, 65, 1,
     "Earliest fast-paced Gospel preserving Peter's eyewitness testimony in Rome (c. AD 55–65)",
     "節奏最明快，保存使徒彼得在羅馬見證（約主後 55–65）"),
    (42, "Luke", "Luke", "路加福音", "gospel", "new_testament", 60, 62, 3,
     "Orderly historical account anchored to Augustus & Tiberius Year 15 (Luke 3:1)",
     "嚴謹考據史實，以亞古士督與提庇留第 15 年（路 3:1）精確錨定"),
    (43, "John", "John", "約翰福音", "gospel", "new_testament", 85, 95, 1,
     "Eyewitness theological Gospel structuring Jesus's 3-year ministry by Passovers & Feasts",
     "老約翰以弗所成書，按逾越節、住棚節與修殿節精確勾勒耶穌三年傳道"),
    (44, "Acts", "Acts", "使徒行傳", "gospel", "new_testament", 30, 62, 2,
     "Pentecost (AD 30/33) through Paul's 3 missionary journeys to Roman house arrest (AD 62)",
     "由五旬節聖靈降臨、保羅三次宣教旅程至主後 62 年羅馬軟禁"),
    (45, "Rom", "Romans", "羅馬書", "pauline", "new_testament", 57, 57, 8,
     "Written from Corinth near end of Paul's 3rd Missionary Journey under Nero (AD 57)",
     "尼祿在位 · 保羅第三次宣教旅程末於哥林多寫成（主後 57）"),
    (46, "1Cor", "1 Corinthians", "哥林多前書", "pauline", "new_testament", 55, 55, 13,
     "Written from Ephesus during Paul's 3-year stay on his 3rd Journey (Spring AD 55)",
     "保羅第三次宣教旅程駐以弗所期間寫成（主後 55 年春）"),
    (47, "2Cor", "2 Corinthians", "哥林多後書", "pauline", "new_testament", 55, 56, 5,
     "Written from Macedonia on Paul's 3rd Journey shortly after 1 Corinthians (AD 55–56)",
     "保羅第三次宣教旅程經馬其頓寫成（主後 55–56）"),
    (48, "Gal", "Galatians", "加拉太書", "pauline", "new_testament", 48, 49, 2,
     "Earliest Pauline letter (South Galatia view, AD 48–49 just before Jerusalem Council)",
     "保羅最早書信（南加拉太說：主後 48–49 耶路撒冷大會前夕）"),
    (49, "Eph", "Ephesians", "以弗所書", "pauline", "new_testament", 60, 62, 2,
     "Prison Epistle written during Paul's first Roman house arrest (Acts 28, AD 60–62)",
     "監獄書信 · 保羅首度羅馬軟禁期間寫成（徒 28，主後 60–62）"),
    (50, "Phil", "Philippians", "腓立比書", "pauline", "new_testament", 61, 62, 2,
     "Prison Epistle of joy written from Rome near end of house arrest (AD 61–62)",
     "監獄書信 · 羅馬軟禁末期寫給腓立比教會之喜樂書信（主後 61–62）"),
    (51, "Col", "Colossians", "歌羅西書", "pauline", "new_testament", 60, 62, 1,
     "Prison Epistle affirming Christ's cosmic supremacy (sent with Philemon, AD 60–62)",
     "監獄書信 · 論基督超越萬有，與腓利門書同送（主後 60–62）"),
    (52, "1Thess", "1 Thessalonians", "帖撒羅尼迦前書", "pauline", "new_testament", 50, 51, 4,
     "Written from Corinth during Paul's 2nd Missionary Journey (Gallio inscription era, AD 50–51)",
     "保羅第二次宣教旅程於哥林多寫成（迦流碑文同期，主後 50–51）"),
    (53, "2Thess", "2 Thessalonians", "帖撒羅尼迦後書", "pauline", "new_testament", 51, 51, 2,
     "Follow-up from Corinth clarifying the Day of the Lord (AD 51)",
     "數月後於哥林多續寫，澄清主再來之日（主後 51）"),
    (54, "1Tim", "1 Timothy", "提摩太前書", "pauline", "new_testament", 63, 65, 3,
     "Pastoral Epistle after Paul's release from first Roman imprisonment (AD 63–65)",
     "教牧書信 · 保羅首度羅馬獲釋後寫給駐以弗所的提摩太（主後 63–65）"),
    (55, "2Tim", "2 Timothy", "提摩太後書", "pauline", "new_testament", 66, 67, 4,
     "Paul's final testament in Mamertine prison under Nero shortly before martyrdom (AD 66–67)",
     "教牧書信 · 尼祿大逼迫下保羅殉道前最後遺書（主後 66–67）"),
    (56, "Titus", "Titus", "提多書", "pauline", "new_testament", 63, 65, 2,
     "Pastoral Epistle to Titus organizing churches in Crete (AD 63–65)",
     "教牧書信 · 寫給駐革哩底的提多建立教會秩序（主後 63–65）"),
    (57, "Phlm", "Philemon", "腓利門書", "pauline", "new_testament", 60, 62, 1,
     "Prison Epistle interceding for Onesimus sent alongside Colossians (AD 60–62)",
     "監獄書信 · 為阿尼西母代求，與歌羅西書同期（主後 60–62）"),
    (58, "Heb", "Hebrews", "希伯來書", "general", "new_testament", 64, 69, 11,
     "Written before the AD 70 destruction of the Temple (present-tense sacrifices, Heb 10:1–2)",
     "寫於主後 70 年聖殿被毀前（聖殿獻祭仍在進行），論基督為更美大祭司"),
    (59, "Jas", "James", "雅各書", "general", "new_testament", 45, 49, 2,
     "Early Jewish-Christian wisdom epistle by James, leader of the Jerusalem church (AD 45–49)",
     "耶路撒冷教會柱石雅各寫給散居十二支派之早期實踐書信（約主後 45–49）"),
    (60, "1Pet", "1 Peter", "彼得前書", "general", "new_testament", 62, 64, 2,
     "Written from Rome ('Babylon') encouraging believers facing Neronian hostility (AD 62–64)",
     "彼得在羅馬（「巴比倫」）寫成，勉勵尼祿時期受苦信徒（主後 62–64）"),
    (61, "2Pet", "2 Peter", "彼得後書", "general", "new_testament", 64, 67, 1,
     "Peter's farewell warning against false teachers prior to martyrdom under Nero (AD 64–67)",
     "彼得殉道前遺書，警戒假師傅與堅守主再來應許（主後 64–67）"),
    (62, "1John", "1 John", "約翰一書", "general", "new_testament", 85, 95, 4,
     "Written from Ephesus combating early Docetism & affirming God is love (AD 85–95)",
     "老約翰駐以弗所寫成，駁斥幻影說並宣告神就是愛（約主後 85–95）"),
    (63, "2John", "2 John", "約翰二書", "general", "new_testament", 85, 95, 1,
     "Brief letter balancing truth and hospitality against false teachers (AD 85–95)",
     "提醒教會在愛心接待與真理分辨之間持守平衡（約主後 85–95）"),
    (64, "3John", "3 John", "約翰三書", "general", "new_testament", 85, 95, 1,
     "Personal note commending Gaius and rebuking Diotrephes (AD 85–95)",
     "稱讚忠心接待同工的該猶並責備好為首的丟特腓（約主後 85–95）"),
    (65, "Jude", "Jude", "猶大書", "general", "new_testament", 65, 80, 1,
     "Urgent call by Jesus's brother to contend for the faith once delivered (AD 65–80)",
     "主弟兄猶大勸勉信徒為從前一次交付聖徒的真道竭力爭辯（主後 65–80）"),
    (66, "Rev", "Revelation", "啟示錄", "general", "new_testament", 95, 96, 1,
     "John exiled on Patmos under Emperor Domitian; letters to 7 Asian churches & New Creation",
     "豆米仙皇帝統治下約翰被放逐拔摩海島，記七教會書信與新天新地（主後 95–96）"),
]


# Key Divided Monarchy Co-regency bands (visible in Thiele mode; explains why raw reign sums exceed 345 years!)
COREGENCIES: list[dict[str, Any]] = [
    {"id": "cr_jehoshaphat", "kingdom": "judah", "start": -872, "end": -870,
     "label_en": "Asa + Jehoshaphat (872–870 BC)", "label_zh": "亞撒＋約沙法共治（872–870）",
     "note_en": "Asa's foot disease in his 39th year (1 Kgs 15:23; 2 Chr 16:12) led to co-regency with Jehoshaphat.",
     "note_zh": "亞撒作王第 39 年腳患重病（王上 15:23；代下 16:12），立約沙法攝政共治。"},
    {"id": "cr_jehoram_j", "kingdom": "judah", "start": -853, "end": -848,
     "label_en": "Jehoshaphat + Jehoram (853–848 BC)", "label_zh": "約沙法＋約蘭共治（853–848）",
     "note_en": "Before marching with Ahab to Ramoth-gilead (853 BC), Jehoshaphat installed Jehoram as co-regent (2 Kgs 8:16).",
     "note_zh": "約沙法於主前 853 年赴基列拉末助戰前立子約蘭共治（王下 8:16「約沙法還在位」）。"},
    {"id": "cr_azariah", "kingdom": "judah", "start": -792, "end": -767,
     "label_en": "Amaziah + Uzziah/Azariah (792–767 BC, 24 yrs)", "label_zh": "亞瑪謝＋烏西雅共治（792–767，24 年）",
     "note_en": "When Jehoash of Israel captured Amaziah (2 Kgs 14:13), Judah crowned 16-year-old Uzziah while Amaziah still lived.",
     "note_zh": "北國約阿施俘虜亞瑪謝後（王下 14:13），猶大眾民立 16 歲烏西雅為王，形成 24 年最長重疊期。"},
    {"id": "cr_jotham", "kingdom": "judah", "start": -750, "end": -740,
     "label_en": "Uzziah + Jotham (750–740 BC)", "label_zh": "烏西雅＋約坦共治（750–740）",
     "note_en": "Uzziah was struck with leprosy; Jotham governed the palace and people (2 Kgs 15:5).",
     "note_zh": "烏西雅患大痲瘋隔離，由兒子約坦管理家事、治理國民（王下 15:5）。"},
    {"id": "cr_hezekiah", "kingdom": "judah", "start": -729, "end": -715,
     "label_en": "Ahaz + Hezekiah (729–715 BC)", "label_zh": "亞哈斯＋希西家共治（729–715）",
     "note_en": "Synchronizes both 2 Kgs 18:10 (Samaria 722 BC = Hezekiah yr 6) and 2 Kgs 18:13 (Sennacherib 701 BC = sole yr 14).",
     "note_zh": "同時解開兩條經文鐵釘：722 年撒瑪利亞亡＝希西家共治第 6 年，701 年西拿基立圍城＝獨治第 14 年。"},
    {"id": "cr_manasseh", "kingdom": "judah", "start": -697, "end": -686,
     "label_en": "Hezekiah + Manasseh (697–686 BC)", "label_zh": "希西家＋瑪拿西共治（697–686）",
     "note_en": "11-year co-regency reconciles Manasseh's 55-year reign with Hezekiah's death (686 BC) and Josiah's accession (640 BC).",
     "note_zh": "11 年共治使瑪拿西 55 年作王總數精準銜接希西家卒（686）與約西亞登基（640）。"},
    {"id": "cr_jeroboam2", "kingdom": "israel", "start": -793, "end": -782,
     "label_en": "Jehoash + Jeroboam II (793–782 BC)", "label_zh": "約阿施＋耶羅波安二世共治（793–782）",
     "note_en": "12-year northern co-regency before Jehoash fought Judah, explaining Jeroboam II's 41 years.",
     "note_zh": "北國約阿施出征猶大前立子耶羅波安二世共治 12 年，合理解開其 41 年在位數。"},
    {"id": "cr_pekah", "kingdom": "israel", "start": -752, "end": -740,
     "label_en": "Rival reign: Menahem vs Pekah (752–740 BC)", "label_zh": "北國分裂對立：米拿現 vs 比加（752–740）",
     "note_en": "Pekah counted his 20-year reign from 752 BC in Gilead/Transjordan before assassinating Pekahiah in 740 BC.",
     "note_zh": "比加於主前 752 年在河東自立起算其 20 年任期，後於 740 年奪取撒瑪利亞。"},
]

# Explicit Scripture synchronisms connecting North (Israel) <-> South (Judah)
SYNCHRONISMS: list[dict[str, Any]] = [
    {"id": "sync_split", "year_thiele": -931, "year_ussher": -975,
     "israel_id": "k_jeroboam1", "judah_id": "k_rehoboam",
     "ref_en": "1 Kgs 12:19–20", "ref_zh": "王上 12:19–20",
     "text_en": "Kingdom Split: Jeroboam I (North) & Rehoboam (South) begin simultaneously",
     "text_zh": "王國分裂：耶羅波安一世（北）與羅波安（南）同年登基"},
    {"id": "sync_ahab_asa", "year_thiele": -874, "year_ussher": -918,
     "israel_id": "k_ahab", "judah_id": "k_asa",
     "ref_en": "1 Kgs 16:29", "ref_zh": "王上 16:29",
     "text_en": "Ahab begins reigning in Asa's 38th year",
     "text_zh": "猶大王亞撒第 38 年，亞哈登基作以色列王"},
    {"id": "sync_jehoshaphat_ahab", "year_thiele": -870, "year_ussher": -914,
     "israel_id": "k_ahab", "judah_id": "k_jehoshaphat",
     "ref_en": "1 Kgs 22:41", "ref_zh": "王上 22:41",
     "text_en": "Jehoshaphat sole reign begins in Ahab's 4th year",
     "text_zh": "以色列王亞哈第 4 年，約沙法正式登基作猶大王"},
    {"id": "sync_jehu_841", "year_thiele": -841, "year_ussher": -884,
     "israel_id": "k_jehu", "judah_id": "k_athaliah",
     "ref_en": "2 Kgs 9:24–27", "ref_zh": "王下 9:24–27",
     "text_en": "Double Regicide Iron Peg (841 BC): Jehu kills Joram (Israel) & Ahaziah (Judah) same day",
     "text_zh": "雙王同日被殺鐵釘（主前 841）：耶戶同日擊殺北國約蘭與南國亞哈謝"},
    {"id": "sync_joash_jehu", "year_thiele": -835, "year_ussher": -878,
     "israel_id": "k_jehu", "judah_id": "k_joash_j",
     "ref_en": "2 Kgs 12:1", "ref_zh": "王下 12:1",
     "text_en": "Boy-king Joash crowned in Jehu's 7th year",
     "text_zh": "耶戶第 7 年，七歲約阿施於耶路撒冷登基"},
    {"id": "sync_jeroboam2_amaziah", "year_thiele": -782, "year_ussher": -825,
     "israel_id": "k_jeroboam2", "judah_id": "k_amaziah",
     "ref_en": "2 Kgs 14:23", "ref_zh": "王下 14:23",
     "text_en": "Jeroboam II sole reign begins in Amaziah's 15th year",
     "text_zh": "猶大王亞瑪謝第 15 年，耶羅波安二世正式獨治北國"},
    {"id": "sync_samaria_722", "year_thiele": -722, "year_ussher": -721,
     "israel_id": "k_hoshea", "judah_id": "k_hezekiah",
     "ref_en": "2 Kgs 18:10", "ref_zh": "王下 18:10",
     "text_en": "Fall of Samaria (722 BC): Hoshea yr 9 = Hezekiah yr 6",
     "text_zh": "撒瑪利亞陷落（主前 722）：北國何細亞第 9 年 ＝ 猶大希西家第 6 年"},
]


def get_66_books(lang: str = "zh-HK") -> dict[str, Any]:
    is_en = lang == "en"
    cats = [
        {"key": k, "label": v["en"] if is_en else v["zh"], "color": v["color"]}
        for k, v in BOOK_CAT_META.items()
    ]
    books = []
    for b_no, osis, n_en, n_zh, cat, era, ys, ye, ch, c_en, c_zh in BIBLE_66_BOOKS:
        cm = BOOK_CAT_META[cat]
        yr_lbl = format_year(ys, lang=lang) if ys == ye else f"{format_year(ys, lang=lang)} – {format_year(ye, lang=lang)}"
        books.append({
            "book_no": b_no,
            "osis": osis,
            "name": n_en if is_en else n_zh,
            "category": cat,
            "category_label": cm["en"] if is_en else cm["zh"],
            "color": cm["color"],
            "era": era,
            "year_start": ys,
            "year_end": ye,
            "year_label": yr_lbl,
            "key_chapter": ch,
            "context": c_en if is_en else c_zh,
        })
    return {"lang": lang, "total": len(books), "categories": cats, "books": books}


def _parse_reign_years(s: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)\s*yr", s)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+)\s*mo", s)
    if m:
        return round(int(m.group(1)) / 12.0, 2)
    return 0.2


def get_monarchy_ribbon(lang: str = "zh-HK", monarchy: str = "thiele") -> dict[str, Any]:
    is_en = lang == "en"
    use_ussher = monarchy == "ussher"
    israel = []
    judah = []
    for k in KINGS_TABLE:
        if k.kingdom not in ("israel", "judah"):
            continue
        ys = k.ussher_start if use_ussher else k.thiele_start
        ye = k.ussher_end if use_ussher else k.thiele_end
        item = {
            "event_id": k.eid,
            "kingdom": k.kingdom,
            "name": k.name_en if is_en else k.name_zh,
            "short_name": (k.name_en if is_en else k.name_zh).split("（")[0].split(" (")[0],
            "year_start": ys,
            "year_end": ye,
            "year_label": f"{format_year(ys, lang=lang)} – {format_year(ye, lang=lang)}",
            "reign_bible": k.reign_bible,
            "reign_years": _parse_reign_years(k.reign_bible),
            "sync_note": k.sync_en if is_en else k.sync_zh,
            "coreg_note": (k.coreg_note_en if is_en else k.coreg_note_zh) if not use_ussher else "",
            "summary": k.summary_en if is_en else k.summary_zh,
        }
        if k.kingdom == "israel":
            israel.append(item)
        else:
            judah.append(item)

    coregs = []
    if not use_ussher:
        for cr in COREGENCIES:
            coregs.append({
                "id": cr["id"],
                "kingdom": cr["kingdom"],
                "start": cr["start"],
                "end": cr["end"],
                "label": cr["label_en"] if is_en else cr["label_zh"],
                "note": cr["note_en"] if is_en else cr["note_zh"],
            })

    syncs = []
    for s in SYNCHRONISMS:
        yr = s["year_ussher"] if use_ussher else s["year_thiele"]
        syncs.append({
            "id": s["id"],
            "year": yr,
            "year_label": format_year(yr, lang=lang),
            "israel_id": s["israel_id"],
            "judah_id": s["judah_id"],
            "ref": s["ref_en"] if is_en else s["ref_zh"],
            "text": s["text_en"] if is_en else s["text_zh"],
        })

    min_y = min(k["year_start"] for k in israel + judah)
    max_y = max(k["year_end"] for k in israel + judah)
    raw_sum_j = sum(k["reign_years"] for k in judah)
    raw_sum_i = sum(k["reign_years"] for k in israel)
    actual_span_j = max(k["year_end"] for k in judah) - min(k["year_start"] for k in judah)
    actual_span_i = max(k["year_end"] for k in israel) - min(k["year_start"] for k in israel)

    return {
        "lang": lang,
        "monarchy": monarchy,
        "min_year": min_y,
        "max_year": max_y,
        "stats": {
            "israel_count": len(israel),
            "judah_count": len(judah),
            "israel_raw_sum": raw_sum_i,
            "israel_actual_span": actual_span_i,
            "judah_raw_sum": raw_sum_j,
            "judah_actual_span": actual_span_j,
            "coregency_count": len(coregs),
        },
        "israel": israel,
        "judah": judah,
        "coregencies": coregs,
        "synchronisms": syncs,
    }
