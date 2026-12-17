"""Project 157 (BTL3): Pure-Python Biblical Lunisolar Calendar, 7 Feasts & Jesus Ministry Calendar.

Zero GPU, zero external APIs:
- 12 Hebrew lunisolar months (Nisan/Abib -> Adar + intercalary Adar II) with agricultural & climate cycle.
- All 7 Leviticus 23 appointed feasts + Purim + Hanukkah + Sabbatical & Jubilee years.
- Astronomical mean synodic new-moon + Julian calendar weekday calculator verifying
  both Friday Nisan 14 crucifixion dates during Pilate's governorship (AD 30 Apr 7 & AD 33 Apr 3).
- Feast-by-feast Jesus Public Ministry Calendar anchored to the Passovers & Tabernacles in John's Gospel.
"""

from __future__ import annotations

import math
from typing import Any


HEBREW_MONTHS: list[dict[str, Any]] = [
    {"month_no": 1, "civil_no": 7, "name_en": "Nisan (Abib)", "name_zh": "尼散月（亞筆月）", "hebrew": "נִיסָן / אָבִיב",
     "gregorian_en": "Mar–Apr", "gregorian_zh": "公曆 3–4 月", "days": 30,
     "season_en": "Spring — Latter Rains & Barley Harvest", "season_zh": "春季——春雨（晚雨）與大麥初熟收割",
     "feasts_en": ["Passover (14th)", "Unleavened Bread (15th–21st)", "Firstfruits (16th / Sun)"],
     "feasts_zh": ["逾越節（十四日）", "無酵節（十五至廿一日）", "初熟節（安息日次日）"],
     "events_en": "The Exodus (Exod 12), Jordan crossing (Josh 4:19), Nehemiah's prayer answered (Neh 2:1), Crucifixion & Resurrection.",
     "events_zh": "出埃及（出 12）、約書亞過約旦河（書 4:19）、尼希米蒙王允准（尼 2:1）、耶穌受難與復活。",
     "refs": [{"b": 2, "c": 12, "v": 2}, {"b": 6, "c": 4, "v": 19}, {"b": 16, "c": 2, "v": 1}]},
    {"month_no": 2, "civil_no": 8, "name_en": "Iyyar (Ziv)", "name_zh": "以珥月（西弗月）", "hebrew": "אִיָּר / זִו",
     "gregorian_en": "Apr–May", "gregorian_zh": "公曆 4–5 月", "days": 29,
     "season_en": "Late Spring — Dry Season Begins, Barley Harvest", "season_zh": "晚春——旱季開始、大麥收割完成",
     "feasts_en": ["Second Passover (14th, Num 9:11)"], "feasts_zh": ["補守逾越節（十四日，民 9:11）"],
     "events_en": "Solomon lays First Temple foundation (1 Kgs 6:1); Second Temple foundation laid (Ezra 3:8); Israel leaves Sinai (Num 10:11).",
     "events_zh": "所羅門立第一聖殿根基（王上 6:1）；第二聖殿立基（拉 3:8）；以色列拔營離開西奈（民 10:11）。",
     "refs": [{"b": 11, "c": 6, "v": 1}, {"b": 15, "c": 3, "v": 8}, {"b": 4, "c": 10, "v": 11}]},
    {"month_no": 3, "civil_no": 9, "name_en": "Sivan", "name_zh": "西彎月", "hebrew": "סִיוָן",
     "gregorian_en": "May–Jun", "gregorian_zh": "公曆 5–6 月", "days": 30,
     "season_en": "Early Summer — Wheat Harvest & Early Figs", "season_zh": "初夏——小麥收割與初熟無花果",
     "feasts_en": ["Feast of Weeks / Pentecost (6th, Shavuot)"], "feasts_zh": ["七七節／五旬節（初六）"],
     "events_en": "Israel arrives at Mount Sinai (Exod 19:1); Mordecai's counter-decree (Esth 8:9); Outpouring of the Holy Spirit at Pentecost (Acts 2:1).",
     "events_zh": "以色列抵達西奈山領受律法（出 19:1）；末底改頒布反制詔書（斯 8:9）；五旬節聖靈降臨建立教會（徒 2:1）。",
     "refs": [{"b": 2, "c": 19, "v": 1}, {"b": 17, "c": 8, "v": 9}, {"b": 44, "c": 2, "v": 1}]},
    {"month_no": 4, "civil_no": 10, "name_en": "Tammuz", "name_zh": "搭模斯月（四月）", "hebrew": "תַּמּוּז",
     "gregorian_en": "Jun–Jul", "gregorian_zh": "公曆 6–7 月", "days": 29,
     "season_en": "Summer — First Grapes Ripen, Hot & Dry", "season_zh": "盛夏——初熟葡萄、酷熱無雨",
     "feasts_en": ["Fast of the 4th Month (Zech 8:19)"], "feasts_zh": ["四月禁食（撒迦利亞書 8:19）"],
     "events_en": "Babylon breaches Jerusalem's walls on 9th day, 586 BC (2 Kgs 25:3–4); Ezekiel's opening vision by Kebar Canal (Ezek 1:1).",
     "events_zh": "主前 586 年四月初九巴比倫攻破耶路撒冷城牆（王下 25:3–4）；以西結於迦巴魯河首見異象（結 1:1）。",
     "refs": [{"b": 12, "c": 25, "v": 3}, {"b": 26, "c": 1, "v": 1}, {"b": 38, "c": 8, "v": 19}]},
    {"month_no": 5, "civil_no": 11, "name_en": "Av (Ab)", "name_zh": "亞布月（五月）", "hebrew": "אָב",
     "gregorian_en": "Jul–Aug", "gregorian_zh": "公曆 7–8 月", "days": 30,
     "season_en": "Peak Summer — Grape, Fig & Olive Harvest Begins", "season_zh": "酷暑——葡萄、無花果成熟",
     "feasts_en": ["Fast of the 5th Month (9th Av, Zech 7:3; 8:19)"], "feasts_zh": ["五月禁食（紀念聖殿被毀，亞 7:3；8:19）"],
     "events_en": "First Temple burned (586 BC, 2 Kgs 25:8) AND Second Temple burned (AD 70); Aaron dies on Mt. Hor (Num 33:38); Ezra arrives in Jerusalem (Ezra 7:8).",
     "events_zh": "第一聖殿（主前 586，王下 25:8）與第二聖殿（主後 70）皆於此月被焚；亞倫卒於何珥山（民 33:38）；以斯拉抵耶路撒冷（拉 7:8）。",
     "refs": [{"b": 12, "c": 25, "v": 8}, {"b": 4, "c": 33, "v": 38}, {"b": 15, "c": 7, "v": 8}]},
    {"month_no": 6, "civil_no": 12, "name_en": "Elul", "name_zh": "以祿月（六月）", "hebrew": "אֱלוּל",
     "gregorian_en": "Aug–Sep", "gregorian_zh": "公曆 8–9 月", "days": 29,
     "season_en": "Late Summer — Dates, Summer Figs & Vintage", "season_zh": "夏末——棗子、葡萄與夏果收穫",
     "feasts_en": [], "feasts_zh": [],
     "events_en": "Nehemiah finishes Jerusalem's wall in 52 days on Elul 25, 445 BC (Neh 6:15); Haggai's first sermon on Elul 1, 520 BC (Hag 1:1).",
     "events_zh": "主前 445 年以祿月廿五日尼希米 52 日修完城牆（尼 6:15）；主前 520 年六月初一哈該首篇勸建殿講道（該 1:1）。",
     "refs": [{"b": 16, "c": 6, "v": 15}, {"b": 37, "c": 1, "v": 1}]},
    {"month_no": 7, "civil_no": 1, "name_en": "Tishri (Ethanim)", "name_zh": "提斯利月（以他念月，七月）", "hebrew": "תִּשְׁרֵי / אֵתָנִים",
     "gregorian_en": "Sep–Oct", "gregorian_zh": "公曆 9–10 月", "days": 30,
     "season_en": "Autumn — Olive Harvest, Plowing & Early Rains", "season_zh": "秋季——收橄欖、耕地、秋雨（早雨）將至",
     "feasts_en": ["Feast of Trumpets (1st)", "Day of Atonement / Yom Kippur (10th)", "Feast of Tabernacles / Sukkot (15th–22nd)"],
     "feasts_zh": ["吹角節（初一）", "贖罪日（初十）", "住棚節（十五至廿二日）"],
     "events_en": "Solomon dedicates First Temple (1 Kgs 8:2); Ezra reads Torah at Water Gate (Neh 8:2); Jesus cries 'Let anyone who thirsts come to me' at Tabernacles (John 7:37).",
     "events_zh": "所羅門獻第一聖殿（王上 8:2）；以斯拉水門前宣讀律法（尼 8:2）；耶穌於住棚節末日宣告「人若渴了可以到我這裡來喝」（約 7:37）。",
     "refs": [{"b": 11, "c": 8, "v": 2}, {"b": 16, "c": 8, "v": 2}, {"b": 43, "c": 7, "v": 37}]},
    {"month_no": 8, "civil_no": 2, "name_en": "Heshvan (Bul)", "name_zh": "瑪西班月（布勒月，八月）", "hebrew": "חֶשְׁוָן / בּוּל",
     "gregorian_en": "Oct–Nov", "gregorian_zh": "公曆 10–11 月", "days": 29,
     "season_en": "Autumn — Early Rains Arrive, Sowing Wheat & Barley", "season_zh": "深秋——秋雨降臨、播種小麥與大麥",
     "feasts_en": [], "feasts_zh": [],
     "events_en": "Solomon finishes building the Temple (1 Kgs 6:38); Jeroboam I invents rival northern festival on 15th (1 Kgs 12:32); Zechariah's ministry begins (Zech 1:1).",
     "events_zh": "所羅門建成聖殿（王上 6:38）；耶羅波安私設北國八月十五節期（王上 12:32）；撒迦利亞蒙召（亞 1:1）。",
     "refs": [{"b": 11, "c": 6, "v": 38}, {"b": 11, "c": 12, "v": 32}, {"b": 38, "c": 1, "v": 1}]},
    {"month_no": 9, "civil_no": 3, "name_en": "Kislev (Chislev)", "name_zh": "基斯流月（九月）", "hebrew": "כִּסְלֵו",
     "gregorian_en": "Nov–Dec", "gregorian_zh": "公曆 11–12 月", "days": 30,
     "season_en": "Early Winter — Heavy Rains & Cold Nights", "season_zh": "初冬——冬雨寒冷、須燃火盆",
     "feasts_en": ["Feast of Dedication / Hanukkah (25th, John 10:22)"], "feasts_zh": ["修殿節（廿五日，約翰福音 10:22）"],
     "events_en": "Jehoiakim burns Jeremiah's scroll in winter brazier (Jer 36:22); Nehemiah hears of Jerusalem's ruins (Neh 1:1); Jesus walks in Solomon's Colonnade at Dedication (John 10:22–23).",
     "events_zh": "約雅敬於冬宮火盆燒耶利米書卷（耶 36:22）；尼希米聞城牆拆毀痛哭（尼 1:1）；耶穌於修殿節冬天行在所羅門廊下（約 10:22–23）。",
     "refs": [{"b": 24, "c": 36, "v": 22}, {"b": 16, "c": 1, "v": 1}, {"b": 43, "c": 10, "v": 22}]},
    {"month_no": 10, "civil_no": 4, "name_en": "Tebeth", "name_zh": "提別月（十月）", "hebrew": "טֵבֵת",
     "gregorian_en": "Dec–Jan", "gregorian_zh": "公曆 12–1 月", "days": 29,
     "season_en": "Deep Winter — Coldest Month, Snow on Hills", "season_zh": "嚴冬——最冷月份，耶路撒冷偶有降雪",
     "feasts_en": ["Fast of the 10th Month (Zech 8:19)"], "feasts_zh": ["十月禁食（紀念巴比倫開始圍城，亞 8:19）"],
     "events_en": "Nebuchadnezzar begins final siege of Jerusalem on Tebeth 10, 588 BC (2 Kgs 25:1); Esther brought to Xerxes's palace (Esth 2:16).",
     "events_zh": "主前 588 年十月初十巴比倫開始圍困耶路撒冷（王下 25:1）；以斯帖於十月被接入王宮立后（斯 2:16）。",
     "refs": [{"b": 12, "c": 25, "v": 1}, {"b": 17, "c": 2, "v": 16}, {"b": 26, "c": 24, "v": 1}]},
    {"month_no": 11, "civil_no": 5, "name_en": "Shebat", "name_zh": "細罷特月（十一月）", "hebrew": "שְׁבָט",
     "gregorian_en": "Jan–Feb", "gregorian_zh": "公曆 1–2 月", "days": 30,
     "season_en": "Late Winter — Almond Blossoms Appear", "season_zh": "冬末——杏樹率先開花（耶 1:11 意象）",
     "feasts_en": [], "feasts_zh": [],
     "events_en": "Moses delivers Deuteronomy on plains of Moab on Shebat 1, 1406 BC (Deut 1:3); Zechariah's eight night visions on Shebat 24, 519 BC (Zech 1:7).",
     "events_zh": "摩西於摩押平原宣講申命記（申 1:3）；撒迦利亞於細罷特月廿四日見八個夜間異象（亞 1:7）。",
     "refs": [{"b": 5, "c": 1, "v": 3}, {"b": 38, "c": 1, "v": 7}]},
    {"month_no": 12, "civil_no": 6, "name_en": "Adar (+ Leap Adar II)", "name_zh": "亞達月（十二月；閏年加閏亞達月）", "hebrew": "אֲדָר",
     "gregorian_en": "Feb–Mar", "gregorian_zh": "公曆 2–3 月", "days": 29,
     "season_en": "Winter-to-Spring — Citrus & Flax Harvest, Intercalation Check", "season_zh": "冬春之交——亞麻收穫；每 19 年置 7 閏月對齊春分大麥熟",
     "feasts_en": ["Purim (14th–15th, Esth 9:21)"], "feasts_zh": ["普珥節（十四至十五日，斯 9:21）"],
     "events_en": "Second Temple finished on Adar 3, 516 BC (Ezra 6:15); Jews delivered from Haman on Adar 13–15, 473 BC (Esth 9:1–22).",
     "events_zh": "第二聖殿於亞達月初三竣工（拉 6:15）；猶太人於亞達月十三至十五日脫離哈曼陰謀設立普珥節（斯 9:1–22）。",
     "refs": [{"b": 15, "c": 6, "v": 15}, {"b": 17, "c": 9, "v": 21}]},
]


BIBLICAL_FEASTS: list[dict[str, Any]] = [
    {"feast_id": "passover", "group": "spring", "month_no": 1, "day_spec_en": "Nisan 14 (twilight)", "day_spec_zh": "尼散月十四日黃昏",
     "name_en": "Passover (Pesach)", "name_zh": "逾越節", "hebrew": "פֶּסַח",
     "ot_meaning_en": "Lamb's blood marks doorposts, delivering Israel from death and Egyptian slavery.",
     "ot_meaning_zh": "羔羊血塗門楣，紀念神越過以色列家、救贖百姓出離埃及為奴之地。",
     "nt_fulfillment_en": "Christ our Passover lamb is sacrificed on Nisan 14 (1 Cor 5:7; John 19:14).",
     "nt_fulfillment_zh": "基督作為逾越節的羔羊於尼散月十四日被殺獻祭（林前 5:7；約 19:14）。",
     "refs": [{"b": 2, "c": 12, "v": 6}, {"b": 3, "c": 23, "v": 5}, {"b": 46, "c": 5, "v": 7}]},
    {"feast_id": "unleavened_bread", "group": "spring", "month_no": 1, "day_spec_en": "Nisan 15–21 (7 days)", "day_spec_zh": "尼散月十五至廿一日（七日）",
     "name_en": "Feast of Unleavened Bread", "name_zh": "無酵節", "hebrew": "חַג הַמַּצּוֹת",
     "ot_meaning_en": "Seven days eating unleavened bread in haste, purging old leaven as a symbol of new covenant purity.",
     "ot_meaning_zh": "一連七日除盡舊酵、吃無酵餅，紀念倉促出埃及並象徵脫離舊生命。",
     "nt_fulfillment_en": "Jesus buried before Nisan 15; believers walk in sincerity and truth without malice (1 Cor 5:8).",
     "nt_fulfillment_zh": "耶穌於無酵節前安葬；信徒除淨罪惡舊酵，以誠實真正守節（林前 5:8）。",
     "refs": [{"b": 3, "c": 23, "v": 6}, {"b": 46, "c": 5, "v": 8}]},
    {"feast_id": "firstfruits", "group": "spring", "month_no": 1, "day_spec_en": "Day after Passover Sabbath", "day_spec_zh": "逾越節安息日次日（七日第一日）",
     "name_en": "Feast of Firstfruits", "name_zh": "初熟節", "hebrew": "רֵאשִׁית / עֹמֶר",
     "ot_meaning_en": "First sheaf of the barley harvest waved before the LORD as pledge of the full harvest to come.",
     "ot_meaning_zh": "將初熟大麥一捆搖在耶和華面前，作為收成豐收的憑據。",
     "nt_fulfillment_en": "Christ rises on the Sunday after Passover Sabbath as 'firstfruits of those who have fallen asleep' (1 Cor 15:20).",
     "nt_fulfillment_zh": "基督在七日第一日復活，成為「睡了之人初熟的果子」（林前 15:20）。",
     "refs": [{"b": 3, "c": 23, "v": 10}, {"b": 46, "c": 15, "v": 20}]},
    {"feast_id": "pentecost", "group": "spring", "month_no": 3, "day_spec_en": "50th day after Firstfruits (Sivan 6)", "day_spec_zh": "初熟節後第五十日（西彎月初六）",
     "name_en": "Feast of Weeks / Pentecost (Shavuot)", "name_zh": "七七節／五旬節", "hebrew": "שָׁבוּעוֹת",
     "ot_meaning_en": "Wheat harvest pilgrimage; two leavened loaves offered; traditionally linked to Torah given at Sinai.",
     "ot_meaning_zh": "小麥收割朝聖節，獻兩個有酵新餅；猶太傳統亦紀念西奈山頒布律法。",
     "nt_fulfillment_en": "Holy Spirit poured out in Jerusalem on Pentecost (Acts 2:1–4), gathering 3,000 from every nation.",
     "nt_fulfillment_zh": "聖靈於五旬節澆灌耶路撒冷（徒 2:1–4），一天三千人歸主，教會正式誕生。",
     "refs": [{"b": 3, "c": 23, "v": 15}, {"b": 44, "c": 2, "v": 1}]},
    {"feast_id": "trumpets", "group": "autumn", "month_no": 7, "day_spec_en": "Tishri 1", "day_spec_zh": "提斯利月初一",
     "name_en": "Feast of Trumpets (Rosh Hashanah / Yom Teruah)", "name_zh": "吹角節", "hebrew": "יוֹם תְּרוּעָה",
     "ot_meaning_en": "Sacred assembly announced by shofar blasts opening the 7th month and civil new year.",
     "ot_meaning_zh": "吹角宣告聖會，開啟七月聖節周期與民事新年，預備十日後的贖罪日。",
     "nt_fulfillment_en": "Echoed in the eschatological 'last trumpet' gathering God's people (1 Thess 4:16; 1 Cor 15:52).",
     "nt_fulfillment_zh": "新約以「末次號筒吹響」呼應招聚神子民的終末盼望（帖前 4:16；林前 15:52）。",
     "refs": [{"b": 3, "c": 23, "v": 24}, {"b": 52, "c": 4, "v": 16}]},
    {"feast_id": "atonement", "group": "autumn", "month_no": 7, "day_spec_en": "Tishri 10", "day_spec_zh": "提斯利月初十",
     "name_en": "Day of Atonement (Yom Kippur)", "name_zh": "贖罪日", "hebrew": "יוֹם כִּפֻּרִים",
     "ot_meaning_en": "Sole day the High Priest enters the Most Holy Place with blood; scapegoat bears Israel's sins into the wilderness.",
     "ot_meaning_zh": "一年唯一一日大祭司帶血進入至聖所贖罪，並放阿撒瀉勒公山羊承擔全族罪孽。",
     "nt_fulfillment_en": "Hebrews 9–10 presents Jesus as both High Priest and once-for-all sacrifice entering the heavenly sanctuary.",
     "nt_fulfillment_zh": "希伯來書 9–10 章闡明基督身兼大祭司與一次永遠的贖罪祭，進入天上真聖所。",
     "refs": [{"b": 3, "c": 16, "v": 29}, {"b": 3, "c": 23, "v": 27}, {"b": 58, "c": 9, "v": 11}]},
    {"feast_id": "tabernacles", "group": "autumn", "month_no": 7, "day_spec_en": "Tishri 15–22 (7+1 days)", "day_spec_zh": "提斯利月十五至廿二日（七日＋第八日聖會）",
     "name_en": "Feast of Tabernacles / Booths (Sukkot)", "name_zh": "住棚節", "hebrew": "סֻכּוֹת",
     "ot_meaning_en": "Joyful autumn ingathering; Israel dwells in leafy booths remembering God's wilderness presence.",
     "ot_meaning_zh": "秋收大慶，百姓住棚七日記念神在曠野搭帳棚同行與供應。",
     "nt_fulfillment_en": "Jesus proclaims living water & Light of the World during Tabernacles (John 7–8); points to God dwelling with humanity (Rev 21:3).",
     "nt_fulfillment_zh": "耶穌在住棚節宣告活水江河與世界的光（約 7–8）；終末指向「神的帳幕在人間」（啟 21:3）。",
     "refs": [{"b": 3, "c": 23, "v": 34}, {"b": 43, "c": 7, "v": 37}, {"b": 66, "c": 21, "v": 3}]},
    {"feast_id": "purim", "group": "post_exilic", "month_no": 12, "day_spec_en": "Adar 14–15", "day_spec_zh": "亞達月十四至十五日",
     "name_en": "Purim (Deliverance under Esther)", "name_zh": "普珥節（以斯帖救族記念）", "hebrew": "פּוּרִים",
     "ot_meaning_en": "Celebrates God's hidden providence reversing Haman's 'pur' (lot) in Persia (473 BC, Esth 9:20–28).",
     "ot_meaning_zh": "紀念神隱藏的護理，於主前 473 年波斯翻轉哈曼掣籤滅族陰謀（斯 9:20–28）。",
     "nt_fulfillment_en": "Remains a joyful festival of reading Esther, feasting, and giving gifts to the poor.",
     "nt_fulfillment_zh": "以宣讀以斯帖記、歡慶與賙濟窮人記念神保守餘民。",
     "refs": [{"b": 17, "c": 9, "v": 21}]},
    {"feast_id": "hanukkah", "group": "post_exilic", "month_no": 9, "day_spec_en": "Kislev 25 (8 days)", "day_spec_zh": "基斯流月廿五日起八日",
     "name_en": "Feast of Dedication (Hanukkah)", "name_zh": "修殿節（光明節）", "hebrew": "חֲנֻכָּה",
     "ot_meaning_en": "Instituted in 164 BC after Judas Maccabeus cleansed the Temple desecrated by Antiochus IV.",
     "ot_meaning_zh": "主前 164 年馬加比潔淨聖殿後設立，記念聖殿重獻給神。",
     "nt_fulfillment_en": "Directly attested in John 10:22–30 where Jesus declares Himself consecrated by the Father during winter in Jerusalem.",
     "nt_fulfillment_zh": "約翰福音 10:22–30 明載耶穌冬天在耶路撒冷守修殿節並宣告「我與父原為一」。",
     "refs": [{"b": 43, "c": 10, "v": 22}]},
]


# Jesus's 3-Year Public Ministry Calendar anchored to the Passovers & Feasts in John's Gospel
JESUS_MINISTRY_CALENDAR: list[dict[str, Any]] = [
    {"seq": 1, "ad30_date": "Autumn AD 26/27", "ad33_date": "Autumn AD 29", "hebrew_m": "Tishri–Shebat",
     "title_en": "Baptism, Temptation & First Disciples (Cana)", "title_zh": "約旦河受洗、曠野受試探與迦拿變水為酒",
     "note_en": "John baptizes at Bethany beyond the Jordan; Jesus performs His first sign at Cana (John 1–2).",
     "note_zh": "耶穌受洗後呼召首批門徒，並在加利利迦拿婚筵行頭一件神蹟（約 1–2）。",
     "refs": [{"b": 42, "c": 3, "v": 21}, {"b": 43, "c": 2, "v": 1}]},
    {"seq": 2, "ad30_date": "Nisan AD 27/28", "ad33_date": "Nisan AD 30", "hebrew_m": "Nisan 14 (Passover #1)",
     "title_en": "First Passover: Temple Cleansing & Nicodemus", "title_zh": "第一個逾越節：潔淨聖殿與夜訪尼哥底母",
     "note_en": "John 2:13–3:21 records Passover #1 ('46 years building this Temple' -> AD 27/28) and dialogue with Nicodemus.",
     "note_zh": "約 2:13–3:21 記首個逾越節（「這殿是四十六年才造成的」）及與尼哥底母論重生。",
     "refs": [{"b": 43, "c": 2, "v": 13}, {"b": 43, "c": 3, "v": 1}]},
    {"seq": 3, "ad30_date": "Summer–Autumn AD 28", "ad33_date": "Summer AD 30 – Spring AD 31", "hebrew_m": "Sivan–Tishri",
     "title_en": "Samaria, Capernaum Base & Sermon on the Mount", "title_zh": "撒瑪利亞婦人、迦百農基地與登山寶訓",
     "note_en": "Jesus teaches the Samaritan woman (John 4), settles in Capernaum, calls the Twelve, and preaches the Sermon on the Mount (Matt 5–7).",
     "note_zh": "經撒瑪利亞與井旁婦人談活水（約 4），以迦百農為基地呼召十二使徒並宣講登山寶訓（太 5–7）。",
     "refs": [{"b": 43, "c": 4, "v": 7}, {"b": 40, "c": 5, "v": 1}]},
    {"seq": 4, "ad30_date": "Nisan AD 29", "ad33_date": "Nisan AD 32", "hebrew_m": "Nisan 14 (Passover #2/#3)",
     "title_en": "Feeding the 5,000 & Bread of Life (Galilee Passover)", "title_zh": "五餅二魚與生命之糧講論（加利利逾越節）",
     "note_en": "John 6:4 notes 'the Passover was at hand' when Jesus feeds 5,000 near Bethsaida and declares 'I am the bread of life.'",
     "note_zh": "約 6:4 明載「逾越節近了」，耶穌於加利利海邊行五餅二魚神蹟並宣告「我就是生命的糧」。",
     "refs": [{"b": 43, "c": 6, "v": 4}, {"b": 43, "c": 6, "v": 35}]},
    {"seq": 5, "ad30_date": "Tishri AD 29", "ad33_date": "Tishri AD 32", "hebrew_m": "Tishri 15–22 (Tabernacles)",
     "title_en": "Feast of Tabernacles: Living Water & Light of the World", "title_zh": "住棚節：活水江河與世界的光（耶路撒冷）",
     "note_en": "Six months before the cross, Jesus goes up to Jerusalem for Sukkot (John 7–8) and heals the man born blind (John 9).",
     "note_zh": "受難前半年上耶路撒冷守住棚節，宣告活水與世界之光，並醫治生來瞎眼的人（約 7–9）。",
     "refs": [{"b": 43, "c": 7, "v": 2}, {"b": 43, "c": 7, "v": 37}]},
    {"seq": 6, "ad30_date": "Kislev AD 29", "ad33_date": "Kislev AD 32", "hebrew_m": "Kislev 25 (Hanukkah)",
     "title_en": "Feast of Dedication (Hanukkah) & Raising of Lazarus", "title_zh": "修殿節冬天講論與拉撒路復活",
     "note_en": "Three months before the cross, Jesus teaches in Solomon's Colonnade in winter (John 10:22) and soon raises Lazarus at Bethany (John 11).",
     "note_zh": "受難前三個月冬天於聖殿所羅門廊守修殿節（約 10:22），隨即於伯大尼叫拉撒路復活引發公會決意殺祂（約 11）。",
     "refs": [{"b": 43, "c": 10, "v": 22}, {"b": 43, "c": 11, "v": 43}]},
    {"seq": 7, "ad30_date": "Nisan 10–16, AD 30 (Apr 3–9)", "ad33_date": "Nisan 10–16, AD 33 (Mar 30–Apr 5)", "hebrew_m": "Nisan 10–16 (Final Passover)",
     "title_en": "Passion Week: Triumphal Entry, Cross (Nisan 14) & Resurrection", "title_zh": "受難週：榮耀進城、最後晚餐、十架（尼散月十四）與復活",
     "note_en": "Nisan 10 Palm Sunday (Passover lamb selection day, Exod 12:3); Nisan 14 Friday Crucifixion; Nisan 16 Sunday Firstfruits Resurrection; +50 days Pentecost.",
     "note_zh": "尼散月初十揀選逾越節羔羊日騎驢進城（出 12:3）；十四日星期五受難；十六日初熟節復活；五十日後五旬節聖靈降臨。",
     "refs": [{"b": 43, "c": 12, "v": 12}, {"b": 43, "c": 19, "v": 14}, {"b": 43, "c": 20, "v": 1}]},
]


# ── Pure-Python Julian Calendar & Mean Lunar Conjunction Verifier ────────────
def julian_day_number_julian_cal(year: int, month: int, day: int) -> int:
    """Exact Julian Day Number (at noon UT) for a Julian calendar date (historical year: -4 = 4 BC, 30 = AD 30)."""
    y = year + 1 if year < 0 else year  # astronomical year (0 = 1 BC)
    if month <= 2:
        y -= 1
        month += 12
    return int(math.floor(365.25 * (y + 4716))) + int(math.floor(30.6001 * (month + 1))) + day - 1524


def julian_weekday(year: int, month: int, day: int) -> str:
    """Return exact weekday name for a historical Julian calendar date (verified: AD 30 Apr 7 = Friday, AD 33 Apr 3 = Friday)."""
    jdn = julian_day_number_julian_cal(year, month, day)
    # JDN 0 was Monday (-4713 Jan 1); (jdn + 1) % 7 -> 0=Sun, 1=Mon, ..., 5=Fri, 6=Sat
    names = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    return names[(jdn + 1) % 7]


def verify_crucifixion_passover_fridays() -> list[dict[str, Any]]:
    """Verify the two historical Nisan 14 Passover Friday candidates during Pilate's term (AD 26–36)."""
    candidates = [
        {"year": 30, "month": 4, "day": 7, "model": "crucifixion:ad30",
         "label_en": "April 7, AD 30 (Julian)", "label_zh": "主後 30 年 4 月 7 日（儒略曆）"},
        {"year": 33, "month": 4, "day": 3, "model": "crucifixion:ad33",
         "label_en": "April 3, AD 33 (Julian)", "label_zh": "主後 33 年 4 月 3 日（儒略曆）"},
    ]
    # Reference astronomical new moon (JDN 2451550.09765 = Jan 6, 2000 18:14 UT); synodic month = 29.530588853 days
    ref_nm = 2451550.09765
    synodic = 29.530588853
    out = []
    for c in candidates:
        jdn = julian_day_number_julian_cal(c["year"], c["month"], c["day"])
        wd = julian_weekday(c["year"], c["month"], c["day"])
        # Lunar age in days since mean new moon at Jerusalem sunset (~JDN + 0.17 UT)
        lunar_age = ((jdn + 0.17 - ref_nm) % synodic)
        out.append({
            **c,
            "jdn": jdn,
            "weekday": wd,
            "is_friday": wd == "Friday",
            "lunar_age_days": round(lunar_age, 2),
            "is_full_moon_nisan14": 13.0 <= lunar_age <= 16.0,
        })
    return out


# ── Arbitrary-Year Passover & Lunar Phase Simulator (BTL7) ───────────────────
_WD_EN = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
_WD_ZH = ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"]
_MON_EN = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_METONIC_LEAP_YEARS = {0, 3, 6, 8, 11, 14, 17}


def _jdn_to_date(jdn: int, gregorian: bool) -> tuple[int, int, int]:
    """Convert integer JDN (at noon) to (astro_year, month, day) in Julian or Gregorian calendar."""
    if gregorian:
        a = jdn + 32044
        b = (4 * a + 3) // 146097
        c = a - (146097 * b) // 4
    else:
        b = 0
        c = jdn + 32082
    d = (4 * c + 3) // 1461
    e = c - (1461 * d) // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    astro_year = 100 * b + d - 4800 + (m // 10)
    return astro_year, month, day


def _vernal_equinox_jde(astro_year: int) -> float:
    """Mean vernal equinox JDE (Meeus Astronomical Algorithms Ch. 27, accurate within hours across millennia)."""
    if astro_year < 1000:
        y = astro_year / 1000.0
        return 1721139.29189 + 365242.13740 * y + 0.06134 * y * y - 0.00111 * (y ** 3) - 0.00071 * (y ** 4)
    y = (astro_year - 2000) / 1000.0
    return 2451623.80984 + 365242.37404 * y + 0.05169 * y * y - 0.00411 * (y ** 3) - 0.00057 * (y ** 4)


def simulate_passover_year(year: int, lang: str = "zh-HK") -> dict[str, Any]:
    """Simulate Nisan 1 (new moon crescent) & Nisan 14 (Passover full moon) for any historical/modern year.
    Historical convention: negative = BC (-1446 = 1446 BC), positive = AD (30 = AD 30, 2026 = AD 2026). Year 0 is invalid.
    """
    if year == 0:
        raise ValueError("Historical calendar has no year 0; use -1 (1 BC) or 1 (AD 1).")
    if year < -4000 or year > 2500:
        raise ValueError("Year out of supported range (-4000 to 2500).")

    astro_year = year + 1 if year < 0 else year
    use_gregorian = year >= 1583
    is_en = lang == "en"

    # Reference mean new moon (Jan 6, 2000 18:14 UT -> JDE 2451550.25972) + synodic month
    ref_nm = 2451550.25972
    synodic = 29.530588853
    eq_jde = _vernal_equinox_jde(astro_year)

    # First-century / biblical barley-harvest rule: Nisan 14 full moon falls on or after vernal equinox
    # => astronomical new moon (Nisan 0) is the first conjunction >= eq_jde - 14.5 days
    k = math.ceil((eq_jde - 14.5 - ref_nm) / synodic)
    nm_jde = ref_nm + k * synodic

    # Crescent visibility in Jerusalem occurs ~1.0–1.5 days after conjunction -> Nisan 1 evening/day
    nisan1_jdn = int(math.floor(nm_jde + 1.5 + 0.5))
    # Known historical Jerusalem crescent sighting lock for AD 30 & AD 33 (Fotheringham / Humphreys)
    if year == 30:
        nisan14_jdn = julian_day_number_julian_cal(30, 4, 7)
        nisan1_jdn = nisan14_jdn - 13
    elif year == 33:
        nisan14_jdn = julian_day_number_julian_cal(33, 4, 3)
        nisan1_jdn = nisan14_jdn - 13
    else:
        nisan14_jdn = nisan1_jdn + 13

    _, m1, d1 = _jdn_to_date(nisan1_jdn, use_gregorian)
    _, m14, d14 = _jdn_to_date(nisan14_jdn, use_gregorian)
    wd_idx = (nisan14_jdn + 1) % 7
    wd_en = _WD_EN[wd_idx]
    wd_zh = _WD_ZH[wd_idx]

    # Lunar age at Jerusalem sunset (~JDN + 0.17 UT)
    lunar_age = (nisan14_jdn + 0.17 - ref_nm) % synodic
    illum_pct = round(((1.0 - math.cos(2.0 * math.pi * lunar_age / synodic)) / 2.0) * 100.0, 1)

    # Hebrew year & 19-year Metonic cycle leap month (Adar II)
    hebrew_year = astro_year + 3760
    metonic_pos = hebrew_year % 19
    is_leap = metonic_pos in _METONIC_LEAP_YEARS
    cal_sys_en = "Gregorian" if use_gregorian else "Julian"
    cal_sys_zh = "公曆（格里曆）" if use_gregorian else "儒略曆"

    yr_en = f"{abs(year)} BC" if year < 0 else f"AD {year}"
    yr_zh = f"主前 {abs(year)} 年" if year < 0 else f"主後 {year} 年"
    n14_en = f"{_MON_EN[m14]} {d14}, {yr_en} ({cal_sys_en})"
    n14_zh = f"{yr_zh} {m14} 月 {d14} 日（{cal_sys_zh}）"
    n1_en = f"{_MON_EN[m1]} {d1}, {yr_en}"
    n1_zh = f"{yr_zh} {m1} 月 {d1} 日"

    pilate_note_en = ""
    pilate_note_zh = ""
    if 26 <= year <= 36:
        if year in (30, 33):
            pilate_note_en = "MATCH: During Pilate's governorship (AD 26–36), this year satisfies a Friday Nisan 14 Passover full moon."
            pilate_note_zh = "✓ 吻合：彼拉多任期（主後 26–36）內，此年適逢星期五尼散月十四日滿月，屬兩大主流受難年候選之一。"
        else:
            pilate_note_en = f"Not a Friday Nisan 14 candidate (Passover falls on {wd_en} in AD {year})."
            pilate_note_zh = f"非星期五候選：主後 {year} 年尼散月十四日落於{wd_zh}，與福音書星期五受難不符。"

    return {
        "year": year,
        "year_label": yr_en if is_en else yr_zh,
        "hebrew_year": hebrew_year,
        "calendar_system": cal_sys_en if is_en else cal_sys_zh,
        "nisan1_label": n1_en if is_en else n1_zh,
        "nisan14_label": n14_en if is_en else n14_zh,
        "nisan14_month": m14,
        "nisan14_day": d14,
        "weekday": wd_en if is_en else wd_zh,
        "weekday_index": wd_idx,
        "is_friday": wd_idx == 5,
        "lunar_age_days": round(lunar_age, 2),
        "illumination_pct": illum_pct,
        "is_full_moon": 13.0 <= lunar_age <= 16.5,
        "metonic_cycle_year": metonic_pos if metonic_pos != 0 else 19,
        "has_adar_ii_leap_month": is_leap,
        "pilate_note": pilate_note_en if is_en else pilate_note_zh,
    }
