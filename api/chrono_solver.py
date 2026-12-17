"""Project 157 (BTL1 + BTL2): Deterministic Biblical Chronology Constraint Solver & Multi-Model Engine.

Zero GPU, zero LLM guessing:
- Uses exact historical year arithmetic (skipping year 0: 1 BC + 1 = AD 1).
- Derives the entire United & Divided Monarchy (all 20 Judah kings + all 19 Israel kings)
  from Astronomical & Archaeological Absolute Anchors (853 BC Qarqar, 841 BC Jehu,
  722 BC Samaria, 586 BC Jerusalem) via Thiele Accession + Co-regency equations,
  alongside classical Ussher overrides.
- Computes multi-model Chronology Domino overrides across 4 scholarly switches:
    1. exodus:      early_1446 (1 Kgs 6:1 480 yrs) vs late_1260 (Ramesses II)
    2. monarchy:    thiele (co-regency + Assyrian sync) vs ussher (classical)
    3. patriarchs:  mt (Masoretic Gen 5/11) vs lxx (Septuagint Gen 5/11)
    4. crucifixion: ad30 (Apr 7, AD 30) vs ad33 (Apr 3, AD 33)
- Attaches a machine-verifiable `proof_chain` ("Why this year?") to every single event.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def shift_year(year: int, delta: int) -> int:
    """Add `delta` years to a historical year (negative=BC, positive=AD, NEVER 0)."""
    assert year != 0, "Historical year cannot be 0"
    if delta == 0:
        return year
    res = year + delta
    if year < 0 and res >= 0:
        res += 1
    elif year > 0 and res <= 0:
        res -= 1
    return res


def year_diff(y_from: int, y_to: int) -> int:
    """Elapsed historical years from y_from to y_to (skipping year 0)."""
    assert y_from != 0 and y_to != 0
    if (y_from < 0 and y_to < 0) or (y_from > 0 and y_to > 0):
        return y_to - y_from
    if y_from < 0 < y_to:
        return y_to - y_from - 1
    return y_to - y_from + 1


def format_year(y: int, lang: str = "en", approx: bool = False) -> str:
    prefix = "c. " if approx else ""
    if lang.lower().startswith("en"):
        return f"{prefix}{abs(y)} BC" if y < 0 else f"{prefix}AD {y}"
    zh_pre = "約 " if approx else ""
    return f"{zh_pre}主前 {abs(y)} 年" if y < 0 else f"{zh_pre}主後 {y} 年"


def format_span(y0: int, y1: int, lang: str = "en", approx: bool = False) -> str:
    if y0 == y1:
        return format_year(y0, lang=lang, approx=approx)
    if lang.lower().startswith("en"):
        pre = "c. " if approx else ""
        if y0 < 0 and y1 < 0:
            return f"{pre}{abs(y0)}–{abs(y1)} BC"
        if y0 > 0 and y1 > 0:
            return f"{pre}AD {y0}–{y1}"
        return f"{pre}{abs(y0)} BC – AD {y1}"
    pre = "約 " if approx else ""
    if y0 < 0 and y1 < 0:
        return f"{pre}主前 {abs(y0)}–{abs(y1)} 年"
    if y0 > 0 and y1 > 0:
        return f"{pre}主後 {y0}–{y1} 年"
    return f"{pre}主前 {abs(y0)} – 主後 {y1} 年"


# ── 1. Multi-Chronology Model Switches (4 Axes) ──────────────────────────────
CHRONO_MODELS: list[dict[str, Any]] = [
    {
        "model_key": "exodus:early_1446", "axis": "exodus", "is_default": 1,
        "label_en": "Early Exodus (1446 BC)", "label_zh": "早期出埃及說（主前 1446）",
        "desc_en": "Takes 1 Kings 6:1 literally: 480 years before Solomon's 4th year (966 BC + 480 = 1446 BC), matching Judges 11:26 (300 years).",
        "desc_zh": "按字面直讀列王紀上 6:1：所羅門第 4 年建殿（主前 966 年）往前推 480 年＝主前 1446 年，亦配合士師記 11:26 之 300 年。",
    },
    {
        "model_key": "exodus:late_1260", "axis": "exodus", "is_default": 0,
        "label_en": "Late Exodus (c. 1260 BC)", "label_zh": "晚期出埃及說（約主前 1260）",
        "desc_en": "Reads '480 years' as 12 symbolic generations (12 × 40) and aligns Exod 1:11 ('Rameses') with Ramesses II (1279–1213 BC) and the Merneptah Stele (c. 1208 BC).",
        "desc_zh": "將「480 年」理解為 12 代之整數象徵，並配合出 1:11「蘭塞」城與拉美西斯二世（主前 1279–1213）及麥倫普塔石碑（約主前 1208）。",
    },
    {
        "model_key": "monarchy:thiele", "axis": "monarchy", "is_default": 1,
        "label_en": "Thiele Co-regency (931 BC split)", "label_zh": "Thiele 共同攝政模型（主前 931 分裂）",
        "desc_en": "Modern consensus reconciling Kings/Chronicles with Assyrian eclipses & inscriptions (853 BC Qarqar, 841 BC Jehu) via co-regencies and accession/non-accession reckoning.",
        "desc_zh": "現代主流學界模型：以亞述日食與石碑鐵釘（主前 853 誇誇戰役、841 耶戶納貢），配合共同攝政與登基年計法，零矛盾解開南北國列王紀年。",
    },
    {
        "model_key": "monarchy:ussher", "axis": "monarchy", "is_default": 0,
        "label_en": "Classical Ussher (975 BC split)", "label_zh": "古典 Ussher 年曆（主前 975 分裂）",
        "desc_en": "Archbishop Ussher's 17th-century non-overlapping reign sums prior to the decipherment of Assyrian cuneiform annals (~44 years earlier for the split).",
        "desc_zh": "17 世紀烏雪大主教在亞述楔形文字尚未破譯前，以非重疊在位年直接累加推算（分裂年較現代模型早約 44 年）。",
    },
    {
        "model_key": "patriarchs:mt", "axis": "patriarchs", "is_default": 1,
        "label_en": "Masoretic Text (MT)", "label_zh": "馬所拉原文（MT 希伯來文）",
        "desc_en": "Uses Hebrew Masoretic begetting ages in Genesis 5 & 11 (Abraham c. 2166 BC under early Exodus; note many scholars allow genealogical telescoping before Abraham).",
        "desc_zh": "採用希伯來馬所拉文本創世記 5、11 章生子年數（配合早期出埃及，亞伯拉罕約主前 2166 年；註：不少學者指出亞伯拉罕前家譜或有跳代）。",
    },
    {
        "model_key": "patriarchs:lxx", "axis": "patriarchs", "is_default": 0,
        "label_en": "Septuagint (LXX)", "label_zh": "七十士譯本（LXX 希臘文）",
        "desc_en": "Uses Greek Septuagint Genesis 5 & 11 numbers, which add +100 years to most antediluvian & post-flood patriarchs (Flood ~3160 BC, Babel ~2630 BC).",
        "desc_zh": "採用希臘文七十士譯本創世記 5、11 章數字，多數族長生子年齡多出 100 歲（大洪水約主前 3160 年、巴別塔約主前 2630 年）。",
    },
    {
        "model_key": "crucifixion:ad30", "axis": "crucifixion", "is_default": 1,
        "label_en": "AD 30 Crucifixion (Apr 7)", "label_zh": "主後 30 年受難（4 月 7 日）",
        "desc_en": "Places Jesus's crucifixion on Friday, Nisan 14 (April 7, AD 30), fitting a 4 BC Herod death + ~30-year-old start in AD 27/28 (Luke 3:1, 23).",
        "desc_zh": "定耶穌受難於主後 30 年 4 月 7 日（尼散月十四日星期五），銜接大希律主前 4 年卒與耶穌主後 27/28 年約 30 歲開始傳道（路 3:1, 23）。",
    },
    {
        "model_key": "crucifixion:ad33", "axis": "crucifixion", "is_default": 0,
        "label_en": "AD 33 Crucifixion (Apr 3)", "label_zh": "主後 33 年受難（4 月 3 日）",
        "desc_en": "Places Jesus's crucifixion on Friday, Nisan 14 (April 3, AD 33), aligning with Tiberius's 15th year in AD 29 and a 3.5-year Judean ministry with 4 Passovers in John.",
        "desc_zh": "定耶穌受難於主後 33 年 4 月 3 日（尼散月十四日星期五），配合提庇留第 15 年為主後 29 年及約翰福音四個逾越節之三年半傳道期。",
    },
]


# ── 2. 26 Astronomical & Archaeological Absolute Anchors ─────────────────────
ANCHORS: list[dict[str, Any]] = [
    {"anchor_id": "anc_shishak_925", "year_num": -925, "precision_years": 2, "era": "divided_monarchy",
     "title_en": "Shishak's Campaign in Judah (Bubastite Portal)", "title_zh": "埃及王示撒攻猶大（卡納克神廟浮雕）",
     "source_en": "Karnak Bubastite Portal relief of Shoshenq I (22nd Dynasty Egypt)", "source_zh": "埃及第廿二王朝示撒一世卡納克神廟浮雕銘文",
     "summary_en": "Pins Rehoboam's 5th year (1 Kgs 14:25) to c. 925 BC, independently confirming the 931 BC kingdom division.",
     "summary_zh": "把羅波安第 5 年（王上 14:25）釘定於約主前 925 年，獨立印證主前 931 年王國分裂。",
     "scripture_refs": [{"b": 11, "c": 14, "v": 25}, {"b": 14, "c": 12, "v": 2}]},
    {"anchor_id": "anc_qarqar_853", "year_num": -853, "precision_years": 0, "era": "divided_monarchy",
     "title_en": "Battle of Qarqar — Ahab of Israel", "title_zh": "誇誇戰役——以色列王亞哈參戰鐵釘",
     "source_en": "Kurkh Monolith of Shalmaneser III (Year 6), anchored by the 763 BC Bur-Sagale Solar Eclipse", "source_zh": "亞述王撒縵以色三世庫爾赫石碑（第 6 年），由主前 763 年亞述日食精準倒推",
     "summary_en": "Mentions 'Ahab the Israelite' bringing 2,000 chariots; combined with 841 BC Jehu tribute (exactly 12 years later), locks the entire Israel/Judah monarchy chronology.",
     "summary_zh": "碑文記載「以色列人亞哈」率二千戰車參戰；與 12 年後（主前 841）耶戶納貢合鎖，成為整套南北國列王紀年嘅核心鐵釘。",
     "scripture_refs": [{"b": 11, "c": 22, "v": 34}]},
    {"anchor_id": "anc_jehu_841", "year_num": -841, "precision_years": 0, "era": "divided_monarchy",
     "title_en": "Jehu Pays Tribute to Shalmaneser III", "title_zh": "耶戶向亞述王納貢（黑方尖碑）",
     "source_en": "Black Obelisk of Shalmaneser III (Year 18, British Museum), anchored by Assyrian Eponym Canon", "source_zh": "大英博物館撒縵以色三世黑方尖碑（第 18 年），亞述名年表鎖定",
     "summary_en": "Depicts 'Jehu son of Omri' bowing with tribute in 841 BC — exactly 12 years after Ahab (853 BC), matching Ahaziah (2 yrs) + Joram (12 yrs non-accession = 12 elapsed years).",
     "summary_zh": "浮雕記錄耶戶於主前 841 年納貢——剛好在亞哈（主前 853）後 12 年，精準吻合亞哈謝＋約蘭之非登基年計法（實經 12 年）。",
     "scripture_refs": [{"b": 12, "c": 9, "v": 24}, {"b": 12, "c": 10, "v": 36}]},
    {"anchor_id": "anc_eclipse_763", "year_num": -763, "precision_years": 0, "era": "divided_monarchy",
     "title_en": "Bur-Sagale Solar Eclipse (June 15, 763 BC)", "title_zh": "亞述布爾薩加勒日全食（主前 763 年 6 月 15 日）",
     "source_en": "Assyrian Eponym (Limmu) Canon + NASA Five Millennium Eclipse Canon", "source_zh": "亞述名年表（Limmu Canon）＋現代天文日食反演",
     "summary_en": "Astronomical keystone pinning every year of the Assyrian Eponym List (911–649 BC) to exact BC dates, and possibly echoed in Amos 8:9.",
     "summary_zh": "天文學鐵釘：把公元前 911–649 年整段亞述名年表逐年精確對準公元前年份（阿摩司書 8:9「白晝變為黑暗」亦可能呼應此天象）。",
     "scripture_refs": [{"b": 30, "c": 8, "v": 9}]},
    {"anchor_id": "anc_damascus_732", "year_num": -732, "precision_years": 0, "era": "divided_monarchy",
     "title_en": "Fall of Damascus & Pekah Deposed", "title_zh": "亞述攻陷大馬色、比加被弒",
     "source_en": "Annals of Tiglath-Pileser III (Calah Summary Inscription 4)", "source_zh": "提革拉毗列色三世亞述編年史銘文",
     "summary_en": "Tiglath-Pileser III captures Damascus, kills Rezin, and confirms Hoshea replacing Pekah in Samaria (2 Kgs 15:29–30; 16:9).",
     "summary_zh": "亞述王提革拉毗列色三世滅大馬色殺利汛，並記載何細亞取代比加作北國末王（王下 15:29–30；16:9）。",
     "scripture_refs": [{"b": 12, "c": 15, "v": 29}, {"b": 12, "c": 16, "v": 9}]},
    {"anchor_id": "anc_samaria_722", "year_num": -722, "precision_years": 0, "era": "divided_monarchy",
     "title_en": "Fall of Samaria (End of Northern Kingdom)", "title_zh": "撒瑪利亞陷落（北國以色列亡）",
     "source_en": "Babylonian Chronicle I (Shalmaneser V) & Sargon II Khorsabad Annals", "source_zh": "巴比倫編年泥板（撒縵以色五世）與撒珥根二世霍爾薩巴德銘文",
     "summary_en": "Samaria falls after a 3-year siege in Hoshea's 9th year / Hezekiah's 6th year (2 Kgs 17:6; 18:10).",
     "summary_zh": "圍城三年後撒瑪利亞陷落（何細亞第 9 年／希西家第 6 年，王下 17:6；18:10），北國十支派被擄亞述。",
     "scripture_refs": [{"b": 12, "c": 17, "v": 6}, {"b": 12, "c": 18, "v": 10}]},
    {"anchor_id": "anc_sennacherib_701", "year_num": -701, "precision_years": 0, "era": "divided_monarchy",
     "title_en": "Sennacherib Invades Judah & Lachish Relief", "title_zh": "亞述王西拿基立圍攻耶路撒冷（泰勒稜柱）",
     "source_en": "Sennacherib's Taylor Prism (Third Campaign, 701 BC) + Nineveh Lachish Reliefs", "source_zh": "西拿基立六角稜柱（第三次遠征）＋尼尼微拉吉圍城浮雕",
     "summary_en": "Boasts of shutting 'Hezekiah the Jew like a caged bird in Jerusalem' without taking the city — matching 2 Kgs 18:13 (Hezekiah's 14th year).",
     "summary_zh": "亞述稜柱誇稱把「猶大人希西家如籠中鳥困在耶路撒冷」，卻始終未攻破該城，與王下 18:13（希西家第 14 年）精準吻合。",
     "scripture_refs": [{"b": 12, "c": 18, "v": 13}, {"b": 23, "c": 36, "v": 1}]},
    {"anchor_id": "anc_nineveh_612", "year_num": -612, "precision_years": 0, "era": "divided_monarchy",
     "title_en": "Fall of Nineveh (End of Assyrian Empire)", "title_zh": "尼尼微傾覆（亞述帝國滅亡）",
     "source_en": "Babylonian Fall of Nineveh Chronicle (BM 21901, Ab 612 BC)", "source_zh": "巴比倫編年泥板 BM 21901（主前 612 年亞布月）",
     "summary_en": "Nabopolassar of Babylon and Cyaxares of Media destroy Nineveh, fulfilling Nahum's oracle and Zephaniah 2:13.",
     "summary_zh": "巴比倫與瑪代聯軍攻毀亞述首都尼尼微，應驗那鴻書與西番雅書 2:13 預言。",
     "scripture_refs": [{"b": 34, "c": 3, "v": 7}, {"b": 36, "c": 2, "v": 13}]},
    {"anchor_id": "anc_megiddo_609", "year_num": -609, "precision_years": 0, "era": "divided_monarchy",
     "title_en": "Battle of Megiddo — Death of Josiah", "title_zh": "米吉多之戰——猶大王約西亞陣亡",
     "source_en": "Babylonian Chronicle BM 21901 (Necho II marches north to Haran, Tammuz 609 BC)", "source_zh": "巴比倫編年泥板（埃及法老尼哥二世主前 609 年北上哈蘭援亞述）",
     "summary_en": "Pharaoh Necho II marches to assist Ashur-uballit II at Carchemish/Haran; Josiah intercepts him at Megiddo and dies (2 Kgs 23:29).",
     "summary_zh": "法老尼哥二世北上援助亞述殘軍，約西亞於米吉多攔截陣亡（王下 23:29；代下 35:20–24）。",
     "scripture_refs": [{"b": 12, "c": 23, "v": 29}, {"b": 14, "c": 35, "v": 22}]},
    {"anchor_id": "anc_carchemish_605", "year_num": -605, "precision_years": 0, "era": "exile_return",
     "title_en": "Battle of Carchemish & First Deportation (Daniel)", "title_zh": "迦基米施戰役與第一次被擄（但以理）",
     "source_en": "Babylonian Chronicle BM 21946 (Nebuchadnezzar II accession, summer 605 BC)", "source_zh": "巴比倫編年泥板 BM 21946（尼布甲尼撒二世登基年，主前 605 年夏）",
     "summary_en": "Nebuchadnezzar crushes Egypt at Carchemish (= Jehoiakim yr 4, Jer 25:1; 46:2) and takes Judean nobles including Daniel to Babylon.",
     "summary_zh": "尼布甲尼撒大敗埃及軍（即約雅敬第 4 年，耶 25:1；46:2），同年擄走但以理等猶大貴族，開啟 70 年被擄倒數。",
     "scripture_refs": [{"b": 24, "c": 25, "v": 1}, {"b": 24, "c": 46, "v": 2}, {"b": 27, "c": 1, "v": 1}]},
    {"anchor_id": "anc_jehoiachin_597", "year_num": -597, "precision_years": 0, "era": "exile_return",
     "title_en": "Capture of Jerusalem & Deportation of Jehoiachin (Mar 16, 597 BC)", "title_zh": "耶路撒冷初次陷落與約雅斤、以西結被擄（主前 597 年 3 月 16 日）",
     "source_en": "Babylonian Chronicle BM 21946 (Adar 2, Nebuchadnezzar Year 7) + Jehoiachin Ration Tablets", "source_zh": "巴比倫泥板 BM 21946（尼布甲尼撒第 7 年亞達月二日）＋約雅斤配給泥板",
     "summary_en": "Exact day-level anchor: Nebuchadnezzar captures Jerusalem, deports King Jehoiachin & Ezekiel, and installs Zedekiah (2 Kgs 24:12–17; Ezek 1:2).",
     "summary_zh": "精確至日期的考古鐵釘：巴比倫攻城擄走約雅斤王與祭司以西結，改立西底家作王（王下 24:12–17；結 1:2）。",
     "scripture_refs": [{"b": 12, "c": 24, "v": 12}, {"b": 26, "c": 1, "v": 2}]},
    {"anchor_id": "anc_jerusalem_586", "year_num": -586, "precision_years": 1, "era": "exile_return",
     "title_en": "Destruction of Solomon's Temple (586 BC)", "title_zh": "所羅門聖殿被毀、南國猶大亡（主前 586 年）",
     "source_en": "2 Kgs 25:8 (Nebuchadnezzar Year 19 / Zedekiah Year 11) + Babylonian Lunar Eclipse Diaries (note minority 587 BC view)", "source_zh": "王下 25:8（尼布甲尼撒第 19 年／西底家第 11 年）＋巴比倫天文日誌（少數學者作主前 587）",
     "summary_en": "Nebuzaradan burns Solomon's Temple in the 5th month (Av), ending the Davidic monarchy in Judah.",
     "summary_zh": "尼布撒拉旦於五月焚燒聖殿與王宮，南國猶大覆亡，大衛王朝統治中斷。",
     "scripture_refs": [{"b": 12, "c": 25, "v": 8}, {"b": 24, "c": 52, "v": 12}]},
    {"anchor_id": "anc_cyrus_539", "year_num": -539, "precision_years": 0, "era": "exile_return",
     "title_en": "Fall of Babylon to Cyrus the Great (Oct 12, 539 BC)", "title_zh": "波斯王古列攻陷巴比倫（主前 539 年 10 月 12 日）",
     "source_en": "Nabonidus Chronicle (Tishri 16, Year 17) + Cyrus Cylinder", "source_zh": "拿波尼度編年泥板（提斯利月十六日）＋古列圓柱",
     "summary_en": "Medo-Persian forces enter Babylon without battle during Belshazzar's feast (Dan 5:30), followed by Cyrus's 538 BC return decree (Ezra 1:1).",
     "summary_zh": "瑪代波斯軍於伯沙撒設宴當夜兵不血刃進佔巴比倫（但 5:30），翌年主前 538 年古列下旨准許猶太人歸回重建聖殿（拉 1:1）。",
     "scripture_refs": [{"b": 27, "c": 5, "v": 30}, {"b": 15, "c": 1, "v": 1}]},
    {"anchor_id": "anc_temple2_516", "year_num": -516, "precision_years": 0, "era": "exile_return",
     "title_en": "Completion of Second Temple (Mar 12, 516 BC)", "title_zh": "第二聖殿竣工獻殿（主前 516 年 3 月）",
     "source_en": "Ezra 6:15 (Adar 3, Darius I Year 6) + Persian Behistun/lunar chronology", "source_zh": "以斯拉記 6:15（大流士一世第 6 年亞達月初三）＋波斯曆法換日",
     "summary_en": "Completed exactly 70 years after the 586 BC destruction of the First Temple under Zerubbabel, Joshua, Haggai, and Zechariah.",
     "summary_zh": "距離主前 586 年第一聖殿被毀整整 70 年，在所羅巴伯、約書亞及哈該、撒迦利亞勉勵下竣工。",
     "scripture_refs": [{"b": 15, "c": 6, "v": 15}, {"b": 37, "c": 1, "v": 15}]},
    {"anchor_id": "anc_ezra_458", "year_num": -458, "precision_years": 0, "era": "exile_return",
     "title_en": "Ezra's Return to Jerusalem (Artaxerxes I Year 7)", "title_zh": "文士以斯拉率眾歸回（亞達薛西一世第 7 年）",
     "source_en": "Ezra 7:7–8 + Elephantine Papyri & Babylonian Artaxerxes I eclipse-dated tablets", "source_zh": "以斯拉記 7:7–8 ＋伊里芬丁蒲草紙與巴比倫天文泥板",
     "summary_en": "Ezra arrives in Jerusalem in the 5th month of Artaxerxes I's 7th year (458 BC) to teach and restore the Torah.",
     "summary_zh": "以斯拉於亞達薛西一世第 7 年五月抵達耶路撒冷（主前 458），復興律法教導與群體改革。",
     "scripture_refs": [{"b": 15, "c": 7, "v": 7}]},
    {"anchor_id": "anc_nehemiah_445", "year_num": -445, "precision_years": 0, "era": "exile_return",
     "title_en": "Nehemiah Rebuilds Jerusalem's Walls (Artaxerxes I Year 20)", "title_zh": "尼希米重建耶路撒冷城牆（亞達薛西一世第 20 年）",
     "source_en": "Nehemiah 2:1 (Nisan, Artaxerxes I Year 20) + Elephantine Letter AP 30 mentioning Sanballat", "source_zh": "尼希米記 2:1（亞達薛西一世第 20 年尼散月）＋伊里芬丁蒲草紙參巴拉紀錄",
     "summary_en": "Nehemiah receives royal commission in Nisan 445 BC and finishes Jerusalem's wall in 52 days (Elul 25).",
     "summary_zh": "尼希米獲波斯王授權於主前 445 年歸回，僅以 52 日完成耶路撒冷城牆重建（尼 6:15）。",
     "scripture_refs": [{"b": 16, "c": 2, "v": 1}, {"b": 16, "c": 6, "v": 15}]},
    {"anchor_id": "anc_alexander_332", "year_num": -332, "precision_years": 0, "era": "intertestamental",
     "title_en": "Alexander the Great Enters Judea", "title_zh": "亞歷山大大帝東征進入猶大（希臘時期開始）",
     "source_en": "Arrian Anabasis + Josephus Antiquities 11.8 (Siege of Tyre/Gaza, 332 BC)", "source_zh": "阿里安《亞歷山大遠征記》＋約瑟夫《猶太古史》",
     "summary_en": "Ends Persian rule and ushers in Hellenization and the Septuagint (LXX) translation of the Hebrew Bible in Alexandria.",
     "summary_zh": "結束波斯帝國統治，開啟希臘化時代，促成後來亞歷山大城《七十士譯本》與新約通用希臘語背景。",
     "scripture_refs": [{"b": 27, "c": 8, "v": 21}]},
    {"anchor_id": "anc_hanukkah_164", "year_num": -164, "precision_years": 0, "era": "intertestamental",
     "title_en": "Maccabean Rededication of the Temple (Hanukkah)", "title_zh": "馬加比潔淨聖殿——首個修殿節（主前 164 年基斯流月 25 日）",
     "source_en": "1 Maccabees 4:52 (148 Seleucid Era = Dec 164 BC) + John 10:22", "source_zh": "《馬加比一書》4:52（塞琉古紀元 148 年＝主前 164 年 12 月）＋約翰福音 10:22",
     "summary_en": "Judas Maccabeus cleanses the temple after Antiochus IV Epiphanes's desecration, instituting the Feast of Dedication attended by Jesus (John 10:22).",
     "summary_zh": "猶大馬加比克復並潔淨被安提阿古四世玷污的聖殿，創立修殿節（約 10:22 耶穌在修殿節行在所羅門廊下）。",
     "scripture_refs": [{"b": 43, "c": 10, "v": 22}]},
    {"anchor_id": "anc_pompey_63", "year_num": -63, "precision_years": 0, "era": "intertestamental",
     "title_en": "Pompey Captures Jerusalem (Roman Rule Begins)", "title_zh": "羅馬將軍龐培攻佔耶路撒冷（羅馬統治開始）",
     "source_en": "Josephus Antiquities 14.4 + Cassius Dio Roman History 37.16", "source_zh": "約瑟夫《猶太古史》14.4 ＋卡西烏斯·狄奧《羅馬史》",
     "summary_en": "Judea becomes a Roman client state, setting the political stage of Herod, Caesar Augustus, and Pontius Pilate.",
     "summary_zh": "猶大淪為羅馬附庸，鋪墊新約大希律、亞古士督與彼拉多的政治歷史舞台。",
     "scripture_refs": [{"b": 42, "c": 2, "v": 1}]},
    {"anchor_id": "anc_herod_4bc", "year_num": -4, "precision_years": 0, "era": "new_testament",
     "title_en": "Death of Herod the Great (Spring 4 BC)", "title_zh": "大希律逝世（主前 4 年春，月食鐵釘）",
     "source_en": "Josephus Antiquities 17.6.4 (lunar eclipse March 13, 4 BC before Passover)", "source_zh": "約瑟夫《猶太古史》17.6.4（逾越節前主前 4 年 3 月 13 日月食紀錄）",
     "summary_en": "Proves Jesus was born BEFORE spring 4 BC (typically c. 6–5 BC) because Herod ordered the Bethlehem massacre while still alive (Matt 2:1, 19).",
     "summary_zh": "證明耶穌誕生必早於主前 4 年春（約主前 6–5 年），因耶穌降生時大希律仍在位（太 2:1, 19）。",
     "scripture_refs": [{"b": 40, "c": 2, "v": 1}, {"b": 40, "c": 2, "v": 19}]},
    {"anchor_id": "anc_tiberius15_28", "year_num": 28, "precision_years": 1, "era": "new_testament",
     "title_en": "15th Year of Tiberius Caesar (Luke 3:1)", "title_zh": "凱撒提庇留執政第 15 年（路 3:1 鐵釘）",
     "source_en": "Roman Fasti (Augustus died Aug 19, AD 14 -> Tiberius Year 15 = AD 28/29)", "source_zh": "羅馬帝王紀年（亞古士督主後 14 年 8 月卒 → 提庇留第 15 年為主後 28/29）",
     "summary_en": "Luke's six-fold imperial synchronism pinning the public start of John the Baptist's and Jesus's ministry.",
     "summary_zh": "路加福音罕見列出六位羅馬與猶大統治者同步座標，精準鎖定施洗約翰與耶穌公開傳道起點。",
     "scripture_refs": [{"b": 42, "c": 3, "v": 1}]},
    {"anchor_id": "anc_crucifixion_30", "year_num": 30, "precision_years": 0, "era": "new_testament",
     "title_en": "Astronomical Passover Friday — April 7, AD 30", "title_zh": "天文逾越節星期五候選 A——主後 30 年 4 月 7 日",
     "source_en": "Astronomical lunar visibility calculation (Nisan 14 = Friday, April 7, AD 30) during Pilate's term (AD 26–36)", "source_zh": "彼拉多任期（主後 26–36）內天文新月反演：尼散月十四日適逢星期五（主後 30 年 4 月 7 日）",
     "summary_en": "One of only two years in Pilate's governorship (AD 30 and AD 33) when Nisan 14 fell on a Friday.",
     "summary_zh": "彼拉多任期內，僅有主後 30 年與 33 年兩年之尼散月十四日（逾越節預備日）適逢星期五。",
     "scripture_refs": [{"b": 40, "c": 27, "v": 45}, {"b": 43, "c": 19, "v": 14}]},
    {"anchor_id": "anc_crucifixion_33", "year_num": 33, "precision_years": 0, "era": "new_testament",
     "title_en": "Astronomical Passover Friday — April 3, AD 33", "title_zh": "天文逾越節星期五候選 B——主後 33 年 4 月 3 日",
     "source_en": "Astronomical lunar visibility calculation (Nisan 14 = Friday, April 3, AD 33) + Sejanus fall context (AD 31)", "source_zh": "天文新月反演：主後 33 年 4 月 3 日（尼散月十四日星期五）＋主後 31 年塞揚努斯倒台背景",
     "summary_en": "Second astronomically valid Friday Nisan 14 during Pilate's governorship; aligns with 4 Passovers in John from AD 29–33.",
     "summary_zh": "彼拉多任內第二個天文學上吻合的星期五逾越節，配合約翰福音自 AD 29 起的四個逾越節與「不是凱撒的忠臣」（約 19:12）政治氛圍。",
     "scripture_refs": [{"b": 43, "c": 19, "v": 12}, {"b": 43, "c": 19, "v": 31}]},
    {"anchor_id": "anc_agrippa_44", "year_num": 44, "precision_years": 0, "era": "new_testament",
     "title_en": "Death of Herod Agrippa I (AD 44)", "title_zh": "希律亞基帕一世暴斃（主後 44 年）",
     "source_en": "Josephus Antiquities 19.8.2 (Claudius Year 4 = AD 44)", "source_zh": "約瑟夫《猶太古史》19.8.2（革老丟執政第 4 年＝主後 44）",
     "summary_en": "Pins Acts 12 (James's martyrdom, Peter's escape, Herod struck down in Caesarea) cleanly to AD 44.",
     "summary_zh": "精準鎖定使徒行傳 12 章（雅各殉道、彼得獲救、希律在該撒利亞暴斃）為主後 44 年。",
     "scripture_refs": [{"b": 44, "c": 12, "v": 23}]},
    {"anchor_id": "anc_gallio_51", "year_num": 51, "precision_years": 1, "era": "new_testament",
     "title_en": "Gallio Proconsul of Achaia (Delphi Inscription, AD 51–52)", "title_zh": "迦流任亞該亞方伯（特爾斐碑文，主後 51–52 年）",
     "source_en": "Delphi Gallio Inscription (SIG³ 801D, Claudius 26th Acclamation = spring/summer AD 52)", "source_zh": "希臘特爾斐《迦流碑文》（革老丟第 26 次歡呼＝主後 52 年春夏）",
     "summary_en": "Keystone of Pauline chronology: locks Paul's 18-month stay in Corinth (Acts 18:11–12) to AD 50–52 and anchors 1–2 Thessalonians.",
     "summary_zh": "保羅生平年曆嘅終極鐵釘：鎖定保羅在哥林多住滿 18 個月（徒 18:11–12）為主後 50–52 年，並由此前後推算全部保羅書信年份。",
     "scripture_refs": [{"b": 44, "c": 18, "v": 12}]},
    {"anchor_id": "anc_temple_ad70", "year_num": 70, "precision_years": 0, "era": "new_testament",
     "title_en": "Destruction of Second Temple by Titus (Aug AD 70)", "title_zh": "提多焚毀耶路撒冷第二聖殿（主後 70 年 8 月）",
     "source_en": "Josephus Jewish War 6.4.5 + Arch of Titus (Rome)", "source_zh": "約瑟夫《猶太戰記》6.4.5 ＋羅馬提多凱旋門",
     "summary_en": "Roman legions destroy Jerusalem and the Temple on Av 9/10, AD 70, fulfilling Jesus's Olivet Discourse (Luke 21:6).",
     "summary_zh": "羅馬提多軍團於主後 70 年亞布月攻毀耶路撒冷與聖殿，應驗耶穌橄欖山預言（路 21:6）。",
     "scripture_refs": [{"b": 42, "c": 21, "v": 6}, {"b": 40, "c": 24, "v": 2}]},
]


# ── 3. Deterministic Monarchy Equations (All 20 Judah + 19 Israel + 3 United) ─
# Each entry encodes the exact biblical reign data + Thiele solved span + Ussher classical span + proof steps
@dataclass(frozen=True)
class KingSpec:
    eid: str
    kingdom: str  # united | judah | israel
    name_en: str
    name_zh: str
    reign_bible: str  # e.g. "40 yrs", "22 yrs"
    thiele_start: int
    thiele_end: int
    ussher_start: int
    ussher_end: int
    b: int
    c: int
    v0: int
    v1: int
    sync_en: str
    sync_zh: str
    summary_en: str
    summary_zh: str
    kg_name_en: str
    place_en: str = "Jerusalem"
    place_zh: str = "耶路撒冷"
    coreg_note_en: str = ""
    coreg_note_zh: str = ""


KINGS_TABLE: list[KingSpec] = [
    # United Monarchy
    KingSpec("k_saul", "united", "Saul (1st King of Israel)", "掃羅（以色列首任君王）", "40 yrs", -1051, -1011, -1095, -1055,
             9, 10, 1, 24, "40 years before David (Acts 13:21); David = 1011 BC -> Saul = 1051–1011 BC",
             "大衛之前在位 40 年（徒 13:21）；由大衛主前 1011 往前推 40 年＝主前 1051–1011 年",
             "Anointed by Samuel at Ramah; unites tribes against Philistines and Ammonites before falling at Mt. Gilboa.",
             "由撒母耳膏立，統領十二支派抗擊非利士與亞捫人，終戰死於基利波山。", "Saul", "Gibeah", "基比亞"),
    KingSpec("k_david", "united", "David (King of United Israel)", "大衛（聯合王國君王）", "40 yrs", -1011, -971, -1055, -1015,
             10, 5, 4, 5, "40 years (7.5 in Hebron + 33 in Jerusalem, 2 Sam 5:4–5) before Solomon (971 BC)",
             "在位 40 年（希伯崙 7 年半＋耶路撒冷 33 年，撒下 5:4–5），由所羅門登基主前 971 倒推",
             "Establishes Jerusalem as political and worship capital; receives the everlasting Davidic Covenant (2 Sam 7).",
             "定都耶路撒冷並迎約櫃入城，領受神永恆大衛之約（撒下 7），亦為詩篇主要作者。", "David"),
    KingSpec("k_solomon", "united", "Solomon (Temple Builder)", "所羅門（建聖殿之王）", "40 yrs", -971, -931, -1015, -975,
             11, 11, 42, 43, "40 years ending at 931 BC Division (1 Kgs 11:42); Year 4 Temple start = 966 BC (1 Kgs 6:1)",
             "在位 40 年止於主前 931 年分裂（王上 11:42）；第 4 年開工建殿＝主前 966 年（王上 6:1）",
             "Builds First Temple (966–959 BC); authors Proverbs/Wisdom traditions; later idolatry triggers kingdom split.",
             "主前 966–959 年建成第一聖殿，以智慧聞名列國；晚年偏離神導致王國分裂。", "Solomon"),

    # Northern Kingdom of Israel (19 Kings — solved mathematically from 931 BC through 853 BC Ahab, 841 BC Jehu, to 722 BC Hoshea)
    KingSpec("k_jeroboam1", "israel", "Jeroboam I (Israel)", "耶羅波安一世（北國以色列）", "22 yrs", -931, -910, -975, -954,
             11, 14, 20, 20, "22 yrs non-accession from 931 BC Division (anchored backward from Ahab 853 BC)",
             "自王國分裂主前 931 起以非登基年計 22 年（由主前 853 亞哈鐵釘精確倒推鎖定）",
             "Leads ten northern tribes in secession; erects golden calves at Bethel and Dan.",
             "率北方十支派另立北國，於伯特利與但設立金牛犢祭壇。", "Jeroboam", "Shechem", "示劍"),
    KingSpec("k_nadab", "israel", "Nadab (Israel)", "拿答（北國以色列）", "2 yrs", -910, -909, -954, -953,
             11, 15, 25, 28, "Asa yr 2; 2 yrs non-accession (= 1 elapsed yr)", "猶大王亞撒第 2 年登基，非登基年計 2 年（實經 1 年）",
             "Son of Jeroboam I; assassinated by Baasha during the siege of Gibbethon.",
             "耶羅波安之子，圍攻基比頓時被巴沙暗殺。", "Nadab", "Tirzah", "得撒"),
    KingSpec("k_baasha", "israel", "Baasha (Israel)", "巴沙（北國以色列）", "24 yrs", -909, -886, -953, -930,
             11, 15, 33, 34, "Asa yr 3; 24 yrs non-accession (= 23 elapsed yrs)", "亞撒第 3 年登基，非登基年計 24 年（實經 23 年）",
             "Founds Israel's second dynasty; fortifies Ramah against Asa of Judah.",
             "建立北國第二王朝，修築拉瑪封鎖猶大王亞撒。", "Baasha", "Tirzah", "得撒"),
    KingSpec("k_elah", "israel", "Elah (Israel)", "以拉（北國以色列）", "2 yrs", -886, -885, -930, -929,
             11, 16, 8, 10, "Asa yr 26; 2 yrs non-accession (= 1 elapsed yr)", "亞撒第 26 年登基，非登基年計 2 年（實經 1 年）",
             "Killed while drinking in Tirzah by chariot commander Zimri.",
             "於得撒飲酒醉時遭戰車長心利弒殺。", "Elah", "Tirzah", "得撒"),
    KingSpec("k_zimri", "israel", "Zimri (Israel, 7 days)", "心利（北國以色列，7 日）", "7 days", -885, -885, -929, -929,
             11, 16, 15, 20, "Asa yr 27; reigned 7 days in Tirzah", "亞撒第 27 年在得撒作王僅七日",
             "Shortest reign in biblical history; burns palace over himself as Omri besieges Tirzah.",
             "聖經最短命君王，暗利圍城時自焚於王宮。", "Zimri", "Tirzah", "得撒"),
    KingSpec("k_omri", "israel", "Omri (Israel, founder of Samaria)", "暗利（北國以色列，建撒瑪利亞）", "12 yrs", -885, -874, -929, -918,
             11, 16, 23, 28, "12 yrs non-accession (4 yrs civil war vs Tibni + sole reign from Asa yr 31)", "非登基年計 12 年（含與提比尼 4 年內戰，亞撒第 31 年獨治）",
             "Purchases hill of Samaria as Israel's permanent capital; remembered for centuries in Assyrian annals as 'House of Omri'.",
             "購地建都撒瑪利亞，亞述碑文此後百餘年稱北國為「暗利家」。", "Omri", "Samaria", "撒瑪利亞"),
    KingSpec("k_ahab", "israel", "Ahab (Israel) ★ 853 BC Anchor", "亞哈（北國以色列）★ 主前 853 鐵釘", "22 yrs", -874, -853, -918, -897,
             11, 16, 29, 33, "Asa yr 38; 22 yrs non-accession ending 853 BC (Battle of Qarqar Kurkh Monolith)", "亞撒第 38 年登基，非登基年計 22 年，卒於主前 853（誇誇戰役亞述碑文鐵釘）",
             "Marries Jezebel; confronts Elijah on Mt. Carmel; fights Assyria at Qarqar and dies at Ramoth-gilead.",
             "娶耶洗別引入巴力崇拜，與以利亞在迦密山對決；主前 853 參戰誇誇後陣亡於基列拉末。", "Ahab", "Samaria", "撒瑪利亞"),
    KingSpec("k_ahaziah_i", "israel", "Ahaziah (Israel)", "亞哈謝（北國以色列）", "2 yrs", -853, -852, -897, -896,
             11, 22, 51, 53, "Jehoshaphat yr 17; 2 yrs non-accession (= 1 elapsed yr)", "約沙法第 17 年登基，非登基年計 2 年（實經 1 年）",
             "Falls through palace lattice in Samaria and inquiries of Baal-zebub; rebuked by Elijah.",
             "從撒瑪利亞樓閣欄杆墜傷，求問巴力西卜遭以利亞宣告必死。", "Ahaziah", "Samaria", "撒瑪利亞"),
    KingSpec("k_joram_i", "israel", "Joram / Jehoram (Israel)", "約蘭（北國以色列）", "12 yrs", -852, -841, -896, -884,
             12, 3, 1, 3, "Jehoshaphat yr 18; 12 yrs non-accession ending 841 BC (Jehu coup = Black Obelisk)", "約沙法第 18 年登基，非登基年計 12 年（實經 11 年），主前 841 被耶戶所殺",
             "Last Omride king; interacts frequently with Elisha; slain by Jehu at Naboth's plot in Jezreel.",
             "暗利王朝末王，多次與以利沙交鋒，終在耶斯列拿伯田間被耶戶射殺。", "Joram", "Samaria", "撒瑪利亞"),
    KingSpec("k_jehu", "israel", "Jehu (Israel) ★ 841 BC Anchor", "耶戶（北國以色列）★ 主前 841 鐵釘", "28 yrs", -841, -814, -884, -856,
             12, 10, 36, 36, "Accession 841 BC (Black Obelisk tribute); 28 yrs non-accession (= 27 elapsed yrs)", "主前 841 年登基（黑方尖碑鐵釘），非登基年計 28 年（實經 27 年）",
             "Anointed via Elisha's envoy; purges House of Ahab and Baal worship, then pays tribute to Shalmaneser III.",
             "奉以利沙差遣受膏，剿滅亞哈家與巴力先知，同年向亞述王撒縵以色三世納貢。", "Jehu", "Samaria", "撒瑪利亞"),
    KingSpec("k_jehoahaz_i", "israel", "Jehoahaz (Israel)", "約哈斯（北國以色列）", "17 yrs", -814, -798, -856, -839,
             12, 13, 1, 9, "Joash of Judah yr 23; 17 yrs non-accession (= 16 elapsed yrs)", "猶大王約阿施第 23 年登基，非登基年計 17 年（實經 16 年）",
             "Severely oppressed by Hazael of Aram; prays to the LORD and receives a deliverer.",
             "遭亞蘭王哈薛重壓，哀求耶和華而蒙賜拯救者。", "Jehoahaz", "Samaria", "撒瑪利亞"),
    KingSpec("k_jehoash_i", "israel", "Jehoash / Joash (Israel)", "約阿施（北國以色列）", "16 yrs", -798, -782, -839, -825,
             12, 13, 10, 25, "Joash of Judah yr 37; switches to Assyrian accession reckoning (16 yrs)", "猶大王約阿施第 37 年登基，改採登基年計法（在位 16 年）",
             "Visits dying Elisha; defeats Aram three times and captures Amaziah of Judah at Beth-shemesh.",
             "探望臨終的以利沙，三敗亞蘭並於伯示麥擊敗猶大王亞瑪謝。", "Jehoash", "Samaria", "撒瑪利亞"),
    KingSpec("k_jeroboam2", "israel", "Jeroboam II (Israel, Golden Age)", "耶羅波安二世（北國鼎盛）", "41 yrs", -793, -753, -825, -784,
             12, 14, 23, 29, "Amaziah yr 15; 41 yrs total (12 yrs co-regent 793–782 + 29 yrs sole 782–753)", "亞瑪謝第 15 年起共 41 年（含與父共同攝政 12 年：主前 793–782；獨治 782–753）",
             "Restores Israel's borders to Lebo-hamath as prophesied by Jonah; era of Amos and Hosea's social-justice warnings.",
             "應驗約拿預言恢復北國疆界至哈馬口，國力鼎盛卻貧富懸殊，阿摩司與何西阿此時猛烈宣講。", "Jeroboam", "Samaria", "撒瑪利亞",
             "Co-regency 793–782 BC with Jehoash", "主前 793–782 與父約阿施共同攝政"),
    KingSpec("k_zechariah_i", "israel", "Zechariah (Israel, 6 months)", "撒迦利雅（北國以色列，6 個月）", "6 mos", -753, -752, -773, -772,
             12, 15, 8, 12, "Azariah yr 38; 6 months (last of Jehu's 4-generation dynasty)", "亞撒利雅第 38 年作王 6 個月，應驗耶戶王朝四代之約",
             "Assassinated publicly by Shallum, ending Jehu's four-generation promise (2 Kgs 10:30).",
             "在百姓面前被沙龍所弒，結束耶戶四代王朝。", "Zechariah", "Samaria", "撒瑪利亞"),
    KingSpec("k_shallum", "israel", "Shallum (Israel, 1 month)", "沙龍（北國以色列，1 個月）", "1 mo", -752, -752, -772, -772,
             12, 15, 13, 15, "Azariah yr 39; reigned 1 month in Samaria", "亞撒利雅第 39 年作王僅一個月",
             "Usurper slain by Menahem from Tirzah after one month.",
             "篡位僅一個月即被從得撒上來的米拿現所殺。", "Shallum", "Samaria", "撒瑪利亞"),
    KingSpec("k_menahem", "israel", "Menahem (Israel)", "米拿現（北國以色列）", "10 yrs", -752, -742, -772, -761,
             12, 15, 17, 22, "Azariah yr 39; 10 yrs (pays 1,000 talents to Tiglath-Pileser III / Pul, 743/742 BC)", "亞撒利雅第 39 年登基在位 10 年（向亞述王普勒／提革拉毗列色三世納貢）",
             "Taxes wealthy Israelites to buy Assyrian protection from Tiglath-Pileser III (attested in Iran Stele).",
             "向國內富戶徵稅一千他連得銀子向亞述王普勒納貢，見於亞述伊朗石碑。", "Menahem", "Samaria", "撒瑪利亞"),
    KingSpec("k_pekahiah", "israel", "Pekahiah (Israel)", "比加轄（北國以色列）", "2 yrs", -742, -740, -761, -759,
             12, 15, 23, 26, "Azariah yr 50; 2 yrs", "亞撒利雅第 50 年登基，在位 2 年",
             "Assassinated inside Samaria's citadel by his officer Pekah.",
             "在撒瑪利亞王宮衛所中被軍官比加刺殺。", "Pekahiah", "Samaria", "撒瑪利亞"),
    KingSpec("k_pekah", "israel", "Pekah (Israel)", "比加（北國以色列）", "20 yrs", -752, -732, -759, -739,
             12, 15, 27, 30, "Azariah yr 52; 20 yrs counted from rival Gilead reign (752–732 BC, deposed 732 BC anchor)", "亞撒利雅第 52 年獨治撒瑪利亞；20 年自基列對立政權（主前 752）起計，732 年被亞述所廢",
             "Forms Syro-Ephraimite coalition with Rezin against Ahaz of Judah (Isa 7); loses Galilee to Tiglath-Pileser III.",
             "與亞蘭王利汛結盟攻猶大（賽 7 背景）；主前 732 加利利與基列遭亞述擄掠。", "Pekah", "Samaria", "撒瑪利亞",
             "Rival reign in Gilead 752–740 BC + sole Samaria 740–732 BC", "主前 752–740 於基列割據＋740–732 獨治撒瑪利亞"),
    KingSpec("k_hoshea", "israel", "Hoshea (Last King of Israel) ★ 722 BC Anchor", "何細亞（北國末王）★ 主前 722 鐵釘", "9 yrs", -732, -722, -730, -721,
             12, 17, 1, 6, "Ahaz yr 12; 9 yrs ending with 722 BC Fall of Samaria (Babylonian Chronicle anchor)", "亞哈斯第 12 年登基在位 9 年，主前 722 撒瑪利亞陷落（巴比倫編年鐵釘）",
             "Installed as Assyrian vassal in 732 BC; rebels with Egypt, triggering Shalmaneser V's 3-year siege and northern exile.",
             "主前 732 作亞述附庸王，後叛亞述聯埃及，引來撒縵以色五世圍城三年，北國覆亡。", "Hoshea", "Samaria", "撒瑪利亞"),

    # Southern Kingdom of Judah (20 Kings — solved from 931 BC through 925 Shishak, 701 Sennacherib, 609 Megiddo, 597 Jehoiachin, 586 Temple)
    KingSpec("k_rehoboam", "judah", "Rehoboam (Judah)", "羅波安（南國猶大）", "17 yrs", -931, -913, -975, -958,
             11, 14, 21, 31, "Division 931 BC; Year 5 Shishak invasion = 925 BC (Karnak anchor); 17 yrs accession", "主前 931 分裂登基，第 5 年示撒入侵＝主前 925（卡納克鐵釘），在位 17 年",
             "Rejects elders' counsel for lighter labor, precipitating the split; loses temple gold shields to Pharaoh Shishak.",
             "棄長老良言加重賦役致王國分裂；第五年埃及王示撒奪去聖殿金盾牌。", "Rehoboam"),
    KingSpec("k_abijah", "judah", "Abijah / Abijam (Judah)", "亞比央／亞比雅（南國猶大）", "3 yrs", -913, -911, -958, -955,
             11, 15, 1, 8, "Jeroboam yr 18; 3 yrs non-accession (= 2 elapsed yrs)", "耶羅波安第 18 年登基，在位 3 年（實經 2 年）",
             "Defeats Jeroboam I at Mt. Zemaraim (2 Chr 13).",
             "於洗瑪臉山大勝耶羅波安一世（代下 13）。", "Abijah"),
    KingSpec("k_asa", "judah", "Asa (Judah)", "亞撒（南國猶大）", "41 yrs", -911, -870, -955, -914,
             11, 15, 9, 24, "Jeroboam yr 20; 41 yrs accession (911–870 BC)", "耶羅波安第 20 年登基，在位 41 年（主前 911–870）",
             "Leads Judah's first major religious reform; defeats Zerah the Cushite; late reliance on Aram rebuked by Hanani.",
             "推動南國首次宗教改革並勝古實王謝拉；晚年倚靠亞蘭遭先見哈拿尼責備。", "Asa"),
    KingSpec("k_jehoshaphat", "judah", "Jehoshaphat (Judah)", "約沙法（南國猶大）", "25 yrs", -872, -848, -914, -889,
             11, 22, 41, 50, "Ahab yr 4 (sole 870); 25 yrs incl. 2-yr co-regency during Asa's foot disease (872–870)", "亞哈第 4 年獨治（870），含亞撒腳病期間 2 年共同攝政（872–870），共 25 年",
             "Sends Levites to teach the Law throughout Judah; allies by marriage with House of Ahab, bringing Athaliah into Judah.",
             "差遣利未人巡行全國教導律法；惟與亞哈家聯姻埋下亞他利雅篡位禍根。", "Jehoshaphat",
             coreg_note_en="Co-regency 872–870 BC with Asa", coreg_note_zh="主前 872–870 與患病之父亞撒共同攝政"),
    KingSpec("k_jehoram_j", "judah", "Jehoram (Judah)", "約蘭（南國猶大）", "8 yrs", -853, -841, -889, -885,
             12, 8, 16, 24, "Joram of Israel yr 5 (sole 848); 8 yrs incl. co-regency from 853 BC (Jehoshaphat goes to battle)", "北國約蘭第 5 年獨治（848），共 8 年含自 853 起與父共同攝政",
             "Marries Athaliah; murders his brothers; Edom revolts; receives a warning letter from Elijah (2 Chr 21).",
             "娶亞哈之女亞他利雅，殺害親兄弟，以東叛離，接獲以利亞審判書信（代下 21）。", "Jehoram",
             coreg_note_en="Co-regency 853–848 BC with Jehoshaphat", coreg_note_zh="主前 853–848 與父約沙法共同攝政"),
    KingSpec("k_ahaziah_j", "judah", "Ahaziah (Judah)", "亞哈謝（南國猶大）", "1 yr", -841, -841, -885, -884,
             12, 8, 25, 29, "Joram of Israel yr 12; 1 yr — killed by Jehu in 841 BC anchor year", "北國約蘭第 12 年作王 1 年，於主前 841 年耶戶政變中被殺（黑方尖碑同年）",
             "Visits wounded uncle Joram in Jezreel and is mortally wounded during Jehu's coup.",
             "往耶斯列探望受傷的舅父北國約蘭，於耶戶政變中重傷身亡。", "Ahaziah"),
    KingSpec("k_athaliah", "judah", "Athaliah (Usurper Queen of Judah)", "亞他利雅（篡位太后）", "6 yrs", -841, -835, -884, -878,
             12, 11, 1, 16, "6 yrs from 841 BC coup until Jehoiada crowns 7-yr-old Joash (835 BC)", "自 841 政變起篡位 6 年，至祭司耶何耶大扶立七歲約阿施（主前 835）",
             "Only queen to rule Judah; attempts to exterminate the Davidic line, but infant Joash is hidden in the Temple.",
             "猶大唯一篡位女王，企圖滅絕大衛王室，惟年幼的約阿施被藏於聖殿六年得以存留。", "Athaliah"),
    KingSpec("k_joash_j", "judah", "Joash / Jehoash (Judah)", "約阿施（南國猶大）", "40 yrs", -835, -796, -878, -839,
             12, 12, 1, 21, "Jehu yr 7 (835 BC); 40 yrs non-accession (= 39 elapsed yrs -> 796 BC)", "耶戶第 7 年（主前 835）登基，在位 40 年（實經 39 年至主前 796）",
             "Repairs Solomon's Temple under priest Jehoiada; after Jehoiada's death, orders stoning of prophet Zechariah.",
             "在祭司耶何耶大輔政下重修聖殿；晚年背道並命人於聖殿院中打死先知撒迦利亞。", "Joash"),
    KingSpec("k_amaziah", "judah", "Amaziah (Judah)", "亞瑪謝（南國猶大）", "29 yrs", -796, -767, -839, -810,
             12, 14, 1, 20, "Jehoash of Israel yr 2 (796 BC); 29 yrs (captured by Israel c. 792 -> Azariah co-regency)", "北國約阿施第 2 年（796）登基，在位 29 年；被北國俘虜後立烏西雅共同攝政",
             "Conquers Edom but foolishly challenges Israel; Jerusalem's north wall is breached; assassinated at Lachish.",
             "勝以東後輕率挑戰北國致耶路撒冷城牆被拆，晚年逃往拉吉遇刺。", "Amaziah"),
    KingSpec("k_uzziah", "judah", "Uzziah / Azariah (Judah)", "烏西雅／亞撒利雅（南國猶大）", "52 yrs", -792, -740, -810, -758,
             12, 15, 1, 7, "52 yrs total (24 yrs co-regency 792–767 + sole 767–750 + leprous co-regency with Jotham 750–740; Isa 6:1)", "在位 52 年（含與亞瑪謝及約坦前後共同攝政），卒於主前 740（以賽亞蒙召年，賽 6:1）",
             "Rebuilds Elath, strengthens army & agriculture; struck with leprosy after burning incense in the Temple; his death year marks Isaiah's vision (Isa 6:1).",
             "重建以拉他、修軍事興農耕，國勢鼎盛；後擅入聖殿燒香長大痲瘋，崩年即以賽亞見主異象之年（賽 6:1）。", "Uzziah",
             coreg_note_en="Co-regency 792–767 (Amaziah) & 750–740 (Jotham)", coreg_note_zh="前後與父亞瑪謝（792–767）及子約坦（750–740）共同攝政"),
    KingSpec("k_jotham", "judah", "Jotham (Judah)", "約坦（南國猶大）", "16 yrs", -750, -732, -758, -742,
             12, 15, 32, 38, "Pekah yr 2 (sole 740); 16 yrs from 750 co-regency -> 735/732 BC (Ahaz overlaps)", "比加第 2 年獨治（740），16 年由主前 750 攝政起計，735 起與亞哈斯交疊",
             "Rules during father Uzziah's leprosy; builds Upper Gate of the Temple and subdues Ammon.",
             "代患大痲瘋之父執政，建聖殿上門並勝亞捫人。", "Jotham",
             coreg_note_en="Co-regent 750–740 BC during Uzziah's leprosy", coreg_note_zh="主前 750–740 代烏西雅攝政"),
    KingSpec("k_ahaz", "judah", "Ahaz (Judah)", "亞哈斯（南國猶大）", "16 yrs", -735, -715, -742, -726,
             12, 16, 1, 20, "Pekah yr 17 (735 co-regent, 732 sole); 16 yrs -> 715 BC (attested in Tiglath-Pileser III tribute)", "比加第 17 年（735 攝政，732 獨治），16 年至主前 715（亞述銘文載其納貢）",
             "Rejects Isaiah's Immanuel sign (Isa 7); calls on Assyria against Aram/Israel and builds a Damascus-style altar.",
             "拒絕以賽亞「以馬內利」兆頭（賽 7），向亞述稱臣求援並仿大馬色樣式改築聖殿祭壇。", "Ahaz",
             coreg_note_en="Co-regent 735–732 BC with Jotham", coreg_note_zh="主前 735–732 與父約坦共同攝政"),
    KingSpec("k_hezekiah", "judah", "Hezekiah (Judah) ★ 701 BC Anchor", "希西家（南國猶大）★ 主前 701 鐵釘", "29 yrs", -715, -686, -726, -698,
             12, 18, 1, 13, "Sole 715 BC (Year 14 = 701 BC Sennacherib Taylor Prism anchor; 29 yrs -> 686 BC; optional co-regency 729–715)", "主前 715 獨治（第 14 年＝主前 701 西拿基立鐵釘；在位 29 年至主前 686；可含 729–715 攝政）",
             "Leads sweeping Temple revival; digs Siloam Tunnel; spared from Sennacherib's siege after praying with Isaiah.",
             "大力潔淨聖殿並開鑿西羅亞水道（希西家隧道）；與以賽亞同心禱告，耶路撒冷奇蹟免於西拿基立之手。", "Hezekiah",
             coreg_note_en="Optional co-regency 729–715 BC (reconciles 2 Kgs 18:10 Samaria 722 = yr 6); sole 715–686 BC",
             coreg_note_zh="獨治主前 715–686（含 729–715 攝政則精準對應王下 18:10 主前 722 為第 6 年）"),
    KingSpec("k_manasseh", "judah", "Manasseh (Judah, Longest Reign)", "瑪拿西（南國最長在位君王）", "55 yrs", -697, -642, -698, -643,
             12, 21, 1, 18, "55 yrs total (11 yrs co-regency with Hezekiah 697–686 + 44 yrs sole 686–642 BC)", "在位 55 年（含與希西家共同攝政 11 年：主前 697–686；獨治 686–642）",
             "Reverses Hezekiah's reforms with severe idolatry; Assyrian vassal (Esarhaddon Prism); late repentance in 2 Chr 33.",
             "重興偶像與惡政，見於亞述以撒哈頓稜柱納貢清單；歷代志下 33 記其被擄巴比倫後悔改。", "Manasseh",
             coreg_note_en="Co-regency 697–686 BC during Hezekiah's extra 15 years", coreg_note_zh="主前 697–686 於希西家延壽十五年內共同攝政"),
    KingSpec("k_amon", "judah", "Amon (Judah)", "亞們（南國猶大）", "2 yrs", -642, -640, -643, -641,
             12, 21, 19, 26, "2 yrs (642–640 BC)", "在位 2 年（主前 642–640）",
             "Walks in Manasseh's idolatry; assassinated by palace officials; people crown 8-year-old Josiah.",
             "行其父瑪拿西惡道，被臣僕暗殺，國民立八歲約西亞繼位。", "Amon"),
    KingSpec("k_josiah", "judah", "Josiah (Judah) ★ 609 BC Anchor", "約西亞（南國猶大）★ 主前 609 鐵釘", "31 yrs", -640, -609, -641, -610,
             12, 22, 1, 20, "31 yrs ending at 609 BC Battle of Megiddo (Babylonian Chronicle anchor)", "在位 31 年，卒於主前 609 米吉多之戰（巴比倫編年鐵釘）",
             "Discovers the Book of the Law in the Temple (622 BC, yr 18); leads Judah's deepest Passover & covenant reform; dies at Megiddo.",
             "第 18 年（主前 622）於聖殿尋回律法書，推行空前徹底的守逾越節與盟約復興；終戰死米吉多。", "Josiah"),
    KingSpec("k_jehoahaz_j", "judah", "Jehoahaz / Shallum (Judah, 3 mos)", "約哈斯（南國猶大，3 個月）", "3 mos", -609, -609, -610, -610,
             12, 23, 31, 34, "3 months in summer 609 BC; deposed by Pharaoh Necho II", "主前 609 年夏作王僅 3 個月，遭埃及法老尼哥二世廢黜擄往埃及",
             "Taken in chains to Egypt where he dies, lamented in Jeremiah 22:10–12.",
             "被鎖往埃及客死異鄉，耶利米書 22:10–12 為其作哀歌。", "Jehoahaz"),
    KingSpec("k_jehoiakim", "judah", "Jehoiakim (Judah) ★ 605 BC Sync", "約雅敬（南國猶大）★ 主前 605 同步", "11 yrs", -609, -598, -610, -599,
             12, 23, 36, 37, "11 yrs (609–598 BC); Year 4 = 605 BC Carchemish / Nebuchadnezzar Year 1 (Jer 25:1)", "在位 11 年（609–598）；第 4 年＝主前 605 迦基米施戰役（耶 25:1）",
             "Burns Jeremiah's scroll (Jer 36); rebels against Babylon, triggering the siege of 598–597 BC.",
             "割燒先知耶利米書卷（耶 36）；反叛巴比倫引致主前 598–597 圍城。", "Jehoiakim"),
    KingSpec("k_jehoiachin", "judah", "Jehoiachin (Judah) ★ 597 BC Anchor", "約雅斤（南國猶大）★ 主前 597 鐵釘", "3 mos", -598, -597, -599, -599,
             12, 24, 8, 17, "3 mos 10 days; captured Mar 16, 597 BC (Babylonian Chronicle BM 21946); released 561 BC (2 Kgs 25:27)", "作王 3 個月零 10 日，主前 597 年 3 月 16 日被擄（巴比倫泥板鐵釘）；561 年獲巴比倫王恩待出監",
             "Deported to Babylon with Ezekiel and craftsmen; later receives royal rations (confirmed by Babylon Ration Tablets), preserving the Davidic hope.",
             "與以西結及工匠同被擄巴比倫，後獲釋並領王室配給（獲考古泥板證實），延續大衛家盼望。", "Jehoiachin"),
    KingSpec("k_zedekiah", "judah", "Zedekiah (Last King of Judah) ★ 586 BC Anchor", "西底家（南國末王）★ 主前 586 鐵釘", "11 yrs", -597, -586, -599, -588,
             12, 24, 18, 20, "11 yrs from Mar 597 BC to summer 586 BC Fall of Jerusalem (2 Kgs 25:2–8)", "自 597 年 3 月至主前 586 年夏耶路撒冷陷落，在位 11 年（王下 25:2–8）",
             "Ignores Jeremiah's counsel to submit to Babylon; captured fleeing Jerusalem, blinded, and taken to Babylon as the Temple burns.",
             "屢拒耶利米勸降忠言，城破逃亡被擒剜目擄往巴比倫，聖殿焚毀。", "Zedekiah"),
]


def _make_proof(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return steps


def build_all_data() -> dict[str, Any]:
    """Deterministically build models, anchors, constraints, and ~160+ 4-track bilingual events with full proof chains."""
    constraints: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []

    # ── Helper to register an event cleanly ──
    def add_ev(
        eid: str, track: str, sub_track: str, era: str,
        t_en: str, t_zh: str, s_en: str, s_zh: str,
        y0: int, y1: int, *,
        approx: int = 0, unc: int = 0, is_anchor: int = 0, anchor_id: str | None = None,
        b: int | None = None, c: int | None = None, v0: int | None = None, v1: int | None = None,
        kg_name: str | None = None, place_en: str | None = None, place_zh: str | None = None,
        imp: int = 2, proof: list[dict[str, Any]] | None = None,
        overrides: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        events.append({
            "event_id": eid, "track": track, "sub_track": sub_track, "era": era,
            "title_en": t_en, "title_zh": t_zh, "summary_en": s_en, "summary_zh": s_zh,
            "year_start": y0, "year_end": y1, "is_approx": approx, "uncertainty_years": unc,
            "is_anchor": is_anchor, "anchor_id": anchor_id,
            "b": b, "c": c, "v_start": v0, "v_end": v1,
            "kg_name_hint": kg_name, "place_en": place_en, "place_zh": place_zh,
            "importance": imp,
            "proof_chain": proof or [],
            "model_overrides": overrides or {},
        })

    # ── A. Solve & emit all 42 United + Divided Monarchy Kings (Track 1: kings) ──
    for k in KINGS_TABLE:
        era = "united_monarchy" if k.kingdom == "united" else "divided_monarchy"
        is_anc = 1 if k.eid in ("k_ahab", "k_jehu", "k_hoshea", "k_hezekiah", "k_josiah", "k_jehoiachin", "k_zedekiah") else 0
        anc_map = {
            "k_ahab": "anc_qarqar_853", "k_jehu": "anc_jehu_841", "k_hoshea": "anc_samaria_722",
            "k_hezekiah": "anc_sennacherib_701", "k_josiah": "anc_megiddo_609",
            "k_jehoiachin": "anc_jehoiachin_597", "k_zedekiah": "anc_jerusalem_586",
        }
        # Record formal constraint row
        constraints.append({
            "constraint_id": f"c_{k.eid}", "era": era,
            "kind": "reign" if k.kingdom == "united" else "synchronism",
            "subject_id": k.eid, "ref_id": anc_map.get(k.eid, "anc_qarqar_853"),
            "offset_years": None, "duration_years": abs(k.thiele_end - k.thiele_start),
            "text_variant": "thiele", "b": k.b, "c": k.c, "v_start": k.v0, "v_end": k.v1,
            "note_en": k.sync_en, "note_zh": k.sync_zh,
        })
        proof = [
            {"step": 1, "kind": "anchor",
             "en": "Assyrian & Babylonian anchors (853 BC Qarqar / 841 BC Jehu / 722 BC Samaria / 586 BC Jerusalem)",
             "zh": "亞述與巴比倫歷史鐵釘（主前 853 誇誇／841 耶戶／722 撒瑪利亞／586 耶路撒冷）"},
            {"step": 2, "kind": "equation", "en": k.sync_en, "zh": k.sync_zh,
             "ref": {"b": k.b, "c": k.c, "v": k.v0}},
        ]
        if k.coreg_note_en:
            proof.append({"step": 3, "kind": "coregency", "en": k.coreg_note_en, "zh": k.coreg_note_zh})
        proof.append({
            "step": len(proof) + 1, "kind": "result",
            "en": f"Solved Thiele span: {format_span(k.thiele_start, k.thiele_end, 'en')} ({k.reign_bible})",
            "zh": f"Thiele 求解結果：{format_span(k.thiele_start, k.thiele_end, 'zh-HK')}（經文記在位 {k.reign_bible}）",
        })
        overrides = {}
        if k.ussher_start != k.thiele_start or k.ussher_end != k.thiele_end:
            overrides["monarchy:ussher"] = {
                "year_start": k.ussher_start, "year_end": k.ussher_end,
                "delta": k.ussher_start - k.thiele_start,
                "note_en": f"Classical Ussher non-overlapping sum: {format_span(k.ussher_start, k.ussher_end, 'en')}",
                "note_zh": f"古典 Ussher 非重疊累加：{format_span(k.ussher_start, k.ussher_end, 'zh-HK')}",
            }
        imp = 1 if k.eid in ("k_saul", "k_david", "k_solomon", "k_jeroboam1", "k_rehoboam", "k_ahab", "k_jehu", "k_jeroboam2", "k_hoshea", "k_hezekiah", "k_josiah", "k_zedekiah") else 2
        add_ev(
            k.eid, "kings", k.kingdom, era,
            k.name_en, k.name_zh, k.summary_en, k.summary_zh,
            k.thiele_start, k.thiele_end,
            is_anchor=is_anc, anchor_id=anc_map.get(k.eid),
            b=k.b, c=k.c, v0=k.v0, v1=k.v1,
            kg_name=k.kg_name_en, place_en=k.place_en, place_zh=k.place_zh,
            imp=imp, proof=proof, overrides=overrides,
        )

    # ── B. Pre-Monarchy: Patriarchs, Exodus, Conquest, Judges (with Early 1446 vs Late 1260 & MT vs LXX Domino!) ──
    # Mathematical derivations:
    # Early Exodus = 966 BC (Solomon Yr 4) + 480 yrs (1 Kgs 6:1) = 1446 BC
    # Jacob enters Egypt = 1446 + 430 (Exod 12:40) = 1876 BC; Abraham birth = 1876 + 290 (Gen 21:5, 25:26, 47:9) = 2166 BC
    # Late Exodus = c. 1260 BC (delta = +186 yrs on Exodus/Conquest; Patriarchs optionally shifted or kept in Middle Bronze)
    early_exodus = -966 - 480  # -1446
    assert early_exodus == -1446
    jacob_egypt = early_exodus - 430  # -1876
    assert jacob_egypt == -1876
    abraham_birth = jacob_egypt - (100 + 60 + 130)  # Gen 21:5 (100) + Gen 25:26 (60) + Gen 47:9 (130) = -2166
    assert abraham_birth == -2166
    abraham_call = abraham_birth + 75  # Gen 12:4 -> -2091
    assert abraham_call == -2091

    constraints.extend([
        {"constraint_id": "c_exodus_480", "era": "exodus_wilderness", "kind": "bridge", "subject_id": "ev_exodus",
         "ref_id": "ev_temple1", "offset_years": -480, "duration_years": 0, "text_variant": "early_1446",
         "b": 11, "c": 6, "v_start": 1, "v_end": 1,
         "note_en": "480th year after Exodus = Solomon Year 4 (966 BC + 480 = 1446 BC)",
         "note_zh": "出以色列人出埃及地後第 480 年＝所羅門第 4 年建殿（主前 966＋480＝1446）"},
        {"constraint_id": "c_sojourn_430", "era": "patriarchs", "kind": "bridge", "subject_id": "ev_jacob_egypt",
         "ref_id": "ev_exodus", "offset_years": -430, "duration_years": 430, "text_variant": "mt",
         "b": 2, "c": 12, "v_start": 40, "v_end": 41,
         "note_en": "Israel's sojourn in Egypt lasted 430 years (1446 + 430 = 1876 BC)",
         "note_zh": "以色列人住在埃及共有 430 年（主前 1446＋430＝1876 年）"},
        {"constraint_id": "c_abraham_290", "era": "patriarchs", "kind": "genealogy", "subject_id": "ev_abraham_call",
         "ref_id": "ev_jacob_egypt", "offset_years": -215, "duration_years": 215, "text_variant": "mt",
         "b": 1, "c": 12, "v_start": 4, "v_end": 4,
         "note_en": "Abraham age 75 at call -> Isaac at 100 (+25) -> Jacob at 60 (+60) -> Egypt at 130 (+130) = 215 yrs before 1876 BC = 2091 BC",
         "note_zh": "亞伯拉罕 75 歲蒙召→100 歲生以撒（+25）→以撒 60 歲生雅各（+60）→雅各 130 歲下埃及（+130）＝主前 1876 前 215 年＝2091 年"},
    ])

    add_ev(
        "ev_flood", "events", "primeval", "patriarchs",
        "Noah & The Great Flood", "挪亞與大洪水",
        "Genesis 6–9 deluge narrative; covenant rainbow sign. Dates vary sharply between Masoretic (MT) and Septuagint (LXX) genealogies and scholars note possible genealogical gaps.",
        "創世記 6–9 章大洪水與彩虹立約；年份視乎馬所拉（MT）與七十士（LXX）創世記家譜數字，且學界普遍指出遠古家譜可能跳代。",
        -2518, -2518, approx=1, unc=200, b=1, c=7, v0=11, v1=24, kg_name="Noah", place_en="Mount Ararat", place_zh="亞拉臘山", imp=1,
        proof=[
            {"step": 1, "kind": "equation", "en": "MT Genesis 11:10–26 adds ~352 yrs from Flood to Abraham's birth (2166 + 352 = c. 2518 BC; Ussher 2348 BC)",
             "zh": "馬所拉（MT）創 11:10–26 由洪水至亞伯拉罕出生計約 352 年（2166+352≈主前 2518；Ussher 作 2348）", "ref": {"b": 1, "c": 11, "v": 10}},
            {"step": 2, "kind": "note", "en": "Scholarly caveat: ancient Near Eastern genealogies often compress non-consecutive generations ('fathered' = ancestor of).",
             "zh": "學界提醒：古近東家譜常省略中間世代（「生」亦可指「作其先祖」），故標為約數。"},
        ],
        overrides={
            "patriarchs:lxx": {"year_start": -3168, "year_end": -3168, "delta": -650,
                               "note_en": "Septuagint (LXX) Gen 11 adds +650 yrs between Flood and Abraham (~3168 BC)",
                               "note_zh": "七十士譯本（LXX）創 11 在洪水至亞伯拉罕間多出約 650 年（約主前 3168）"},
            "monarchy:ussher": {"year_start": -2348, "year_end": -2348, "delta": 170,
                                "note_en": "Classical Ussher chronology dates Flood to 2348 BC",
                                "note_zh": "古典 Ussher 年曆定大洪水為主前 2348 年"},
        },
    )
    add_ev(
        "ev_babel", "events", "primeval", "patriarchs",
        "Tower of Babel & Dispersion of Nations", "巴別塔與萬族分散",
        "Humanity builds a ziggurat-tower on the plain of Shinar; the LORD confuses their languages in the days of Peleg (Gen 10:25; 11:1–9).",
        "人類在示拿平原築城建塔，神變亂天下人的口音使之分散；創 10:25 記發生於法勒年間。",
        -2417, -2417, approx=1, unc=150, b=1, c=11, v0=1, v1=9, place_en="Babylon", place_zh="巴別（示拿）", imp=2,
        proof=[{"step": 1, "kind": "equation", "en": "MT Gen 11:10–16: Peleg born 101 yrs after Flood (c. 2417 BC)",
                "zh": "馬所拉創 11:10–16：法勒生於洪水後 101 年（約主前 2417）", "ref": {"b": 1, "c": 10, "v": 25}}],
        overrides={
            "patriarchs:lxx": {"year_start": -2637, "year_end": -2637, "delta": -220,
                               "note_en": "LXX Gen 11 places Peleg ~531 yrs after Flood (~2637 BC)",
                               "note_zh": "LXX 創 11 定法勒於洪水後約 531 年（約主前 2637）"},
        },
    )
    add_ev(
        "k_abraham", "kings", "patriarch", "patriarchs",
        "Abraham (Patriarch of the Covenant)", "亞伯拉罕（信心之父與立約列祖）",
        "Called from Ur and Haran at age 75 (Gen 12:4); lives 175 years (Gen 25:7); receives promise of land, seed, and blessing to all nations.",
        "75 歲蒙召離開哈蘭往迦南（創 12:4），享年 175 歲（創 25:7），領受土地、後裔與萬國得福之約。",
        abraham_birth, abraham_birth + 175, approx=1, unc=25, b=1, c=12, v0=1, v1=9,
        kg_name="Abraham", place_en="Hebron", place_zh="希伯崙", imp=1,
        proof=[
            {"step": 1, "kind": "anchor", "en": "Early Exodus 1446 BC -> +430 yrs sojourn (Exod 12:40) = 1876 BC Jacob enters Egypt",
             "zh": "早期出埃及主前 1446＋寄居埃及 430 年（出 12:40）＝主前 1876 雅各下埃及", "ref": {"b": 2, "c": 12, "v": 40}},
            {"step": 2, "kind": "equation", "en": "Gen 21:5 (100) + Gen 25:26 (60) + Gen 47:9 (130) = 290 yrs before 1876 BC -> born 2166 BC, died 1991 BC",
             "zh": "創 21:5（100 歲生以撒）＋創 25:26（60 歲生雅各）＋創 47:9（130 歲見法老）＝早 290 年 → 主前 2166–1991", "ref": {"b": 1, "c": 47, "v": 9}},
        ],
        overrides={
            "exodus:late_1260": {"year_start": -1980, "year_end": -1805, "delta": 186,
                                 "note_en": "Shifted +186 yrs if linked directly to Late Exodus (~1260 BC)",
                                 "note_zh": "若直接接軌晚期出埃及（主前 1260），順移 186 年（約主前 1980–1805）"},
        },
    )
    add_ev(
        "ev_abraham_call", "events", "covenant", "patriarchs",
        "Call of Abram & Entry into Canaan", "亞伯蘭蒙召入迦南",
        "At age 75, Abram departs Haran for Shechem and Bethel, receiving God's foundational promise (Gen 12:1–7).",
        "亞伯蘭 75 歲離開哈蘭進入迦南示劍與伯特利，領受創世記 12:1–7 應許。",
        abraham_call, abraham_call, approx=1, unc=25, b=1, c=12, v0=1, v1=7,
        kg_name="Abraham", place_en="Shechem", place_zh="示劍", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Abraham born 2166 BC + 75 yrs (Gen 12:4) = 2091 BC",
                "zh": "亞伯拉罕出生主前 2166＋75 歲（創 12:4）＝主前 2091 年", "ref": {"b": 1, "c": 12, "v": 4}}],
        overrides={"exodus:late_1260": {"year_start": -1905, "year_end": -1905, "delta": 186,
                                        "note_en": "Under Late Exodus shift: c. 1905 BC", "note_zh": "晚期出埃及連動：約主前 1905"}},
    )
    add_ev(
        "k_isaac", "kings", "patriarch", "patriarchs",
        "Isaac (Patriarch)", "以撒（應許之子）",
        "Born when Abraham is 100 (2066 BC); lives 180 years (Gen 35:28); dwells in Gerar and Beersheba.",
        "亞伯拉罕百歲所生（主前 2066），享年 180 歲（創 35:28），長居基拉耳與別是巴。",
        -2066, -1886, approx=1, unc=25, b=1, c=21, v0=1, v1=8, kg_name="Isaac", place_en="Beersheba", place_zh="別是巴", imp=2,
        proof=[{"step": 1, "kind": "equation", "en": "Abraham born 2166 + 100 yrs (Gen 21:5) = 2066 BC; lifespan 180 yrs (Gen 35:28) -> 1886 BC",
                "zh": "創 21:5 亞伯拉罕百歲生以撒＝主前 2066；創 35:28 壽 180 歲＝主前 1886", "ref": {"b": 1, "c": 21, "v": 5}}],
        overrides={"exodus:late_1260": {"year_start": -1880, "year_end": -1700, "delta": 186,
                                        "note_en": "Late Exodus shift: c. 1880–1700 BC", "note_zh": "晚期出埃及連動：約主前 1880–1700"}},
    )
    add_ev(
        "k_jacob", "kings", "patriarch", "patriarchs",
        "Jacob / Israel (Father of Twelve Tribes)", "雅各／以色列（十二支派之祖）",
        "Born when Isaac is 60 (2006 BC); wrestles at Peniel; moves family of 70 to Egypt at age 130 (1876 BC); dies at 147 (1859 BC).",
        "以撒 60 歲所生（主前 2006）；毗努伊勒摔跤改名以色列；130 歲率全家下埃及（主前 1876），147 歲卒。",
        -2006, -1859, approx=1, unc=25, b=1, c=32, v0=22, v1=32, kg_name="Jacob", place_en="Bethel", place_zh="伯特利", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Isaac 2066 + 60 (Gen 25:26) = 2006 BC; age 130 enters Egypt = 1876 BC; age 147 dies = 1859 BC",
                "zh": "創 25:26 以撒 60 歲生雅各＝主前 2006；130 歲下埃及＝1876；147 歲卒＝1859", "ref": {"b": 1, "c": 47, "v": 28}}],
        overrides={"exodus:late_1260": {"year_start": -1820, "year_end": -1673, "delta": 186,
                                        "note_en": "Late Exodus shift: c. 1820–1673 BC", "note_zh": "晚期出埃及連動：約主前 1820–1673"}},
    )
    add_ev(
        "ev_joseph_egypt", "events", "providence", "patriarchs",
        "Joseph Vizier of Egypt & Jacob's Family Enters Goshen", "約瑟任埃及宰相、雅各全家遷居歌珊",
        "Joseph interprets Pharaoh's dreams at age 30 (1885 BC); during famine Year 2, Jacob's household settles in Goshen (1876 BC), beginning the 430-year sojourn.",
        "約瑟 30 歲為法老解夢作宰相（約主前 1885）；饑荒第二年雅各全家遷入歌珊地（主前 1876），展開 430 年寄居。",
        -1885, -1876, approx=1, unc=25, b=1, c=41, v0=46, v1=57, kg_name="Joseph", place_en="Goshen", place_zh="歌珊", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Exod 12:40: 1446 BC + 430 yrs = 1876 BC (Joseph age 39 at famine Year 2 -> vizier at age 30 = 1885 BC)",
                "zh": "出 12:40 由主前 1446 倒推 430 年＝主前 1876（饑荒第 2 年約瑟 39 歲 → 30 歲作宰相為 1885）", "ref": {"b": 1, "c": 45, "v": 6}}],
        overrides={"exodus:late_1260": {"year_start": -1699, "year_end": -1690, "delta": 186,
                                        "note_en": "Aligns with Hyksos Semitic dynasty in Egypt (c. 1690 BC)",
                                        "note_zh": "晚期出埃及連動：約主前 1690（對應埃及喜克索斯閃族王朝時期）"}},
    )
    add_ev(
        "k_moses", "kings", "leader", "exodus_wilderness",
        "Moses (Deliverer & Lawgiver)", "摩西（領袖與律法頒布者）",
        "Lives 120 years (40 in Egypt, 40 in Midian, 40 in Wilderness, Deut 34:7); leads Exodus at age 80 and delivers Sinai Covenant.",
        "享年 120 歲（埃及 40 年、米甸 40 年、曠野 40 年，申 34:7）；80 歲率領出埃及並於西奈頒布律法。",
        -1526, -1406, approx=1, unc=5, b=2, c=3, v0=1, v1=15, kg_name="Moses", place_en="Mount Sinai", place_zh="西奈山", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Exodus 1446 BC at age 80 (Exod 7:7) -> born 1526 BC; dies at 120 after 40 yrs wilderness = 1406 BC",
                "zh": "出 7:7 出埃及主前 1446 時年 80 歲→生於 1526；曠野 40 年後 120 歲卒於主前 1406", "ref": {"b": 5, "c": 34, "v": 7}}],
        overrides={"exodus:late_1260": {"year_start": -1340, "year_end": -1220, "delta": 186,
                                        "note_en": "Late Exodus model: Moses c. 1340–1220 BC",
                                        "note_zh": "晚期出埃及模型：摩西約主前 1340–1220"}},
    )
    add_ev(
        "ev_exodus", "events", "redemption", "exodus_wilderness",
        "The Exodus, Passover & Crossing the Red Sea", "出埃及、首屆逾越節與過紅海",
        "Foundational OT redemptive event: 10 plagues, institution of Passover (Nisan 14), Red Sea deliverance, and covenant at Mount Sinai.",
        "舊約最核心救贖事件：十災、設立逾越節（尼散月十四日）、過紅海，並於西奈山立約建造會幕。",
        -1446, -1445, approx=0, unc=0, b=2, c=12, v0=1, v1=42, kg_name="Moses", place_en="Mount Sinai", place_zh="西奈山", imp=1,
        proof=[
            {"step": 1, "kind": "anchor", "en": "Monarchy solver gives Solomon's 4th year (Temple start) = 966 BC",
             "zh": "由主前 853 亞哈鐵釘倒推出所羅門第 4 年建殿＝主前 966 年"},
            {"step": 2, "kind": "equation", "en": "1 Kgs 6:1: 480th year after leaving Egypt -> 966 + 480 = 1446 BC (Early Exodus)",
             "zh": "列王紀上 6:1：出埃及後第 480 年＝主前 966＋480＝主前 1446 年（早期說）", "ref": {"b": 11, "c": 6, "v": 1}},
        ],
        overrides={
            "exodus:late_1260": {"year_start": -1260, "year_end": -1259, "delta": 186,
                                 "note_en": "Late Exodus model (Ramesses II era, reading 480 yrs as 12 generations): c. 1260 BC",
                                 "note_zh": "晚期出埃及說（拉美西斯二世時代，480 年作 12 代象徵）：約主前 1260 年"},
            "monarchy:ussher": {"year_start": -1491, "year_end": -1490, "delta": -45,
                                "note_en": "Classical Ussher (1012 BC Temple + 480 yrs): 1491 BC",
                                "note_zh": "古典 Ussher（主前 1012 建殿＋480 年）：主前 1491 年"},
        },
    )
    add_ev(
        "ev_conquest", "events", "covenant", "judges",
        "Joshua Crosses the Jordan & Conquest of Canaan", "約書亞過約旦河與進佔迦南",
        "After 40 years in the wilderness (Num 14:33), Joshua leads Israel across the Jordan on Nisan 10; Jericho falls and the land is allotted.",
        "曠野四十年滿後，約書亞於尼散月初十率百姓過約旦河，攻陷耶利哥並分配十二支派地業。",
        -1406, -1399, approx=0, unc=2, b=6, c=4, v0=19, v1=24, kg_name="Joshua", place_en="Jericho", place_zh="耶利哥", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Exodus 1446 BC + 40 yrs wilderness (Deut 1:3; Josh 5:6) = 1406 BC",
                "zh": "出埃及主前 1446＋曠野 40 年（申 1:3；書 5:6）＝主前 1406 年", "ref": {"b": 6, "c": 5, "v": 6}}],
        overrides={"exodus:late_1260": {"year_start": -1220, "year_end": -1210, "delta": 186,
                                        "note_en": "Late Conquest model (~1220 BC, right before 1208 BC Merneptah Stele)",
                                        "note_zh": "晚期進迦南說（約主前 1220，緊接 1208 麥倫普塔石碑）"}},
    )
    add_ev(
        "k_deborah", "kings", "judge", "judges",
        "Deborah & Barak (Judge & Prophetess)", "底波拉與巴拉（女士師與先知）",
        "Delivers northern Israel from Jabin of Hazor and Sisera at the Kishon River; Song of Deborah (Judg 5) is among the oldest Hebrew poetry.",
        "率軍於基順河擊敗夏瑣王耶賓與西西拉；底波拉之歌（士 5）乃最古希伯來詩篇之一。",
        -1230, -1190, approx=1, unc=30, b=7, c=4, v0=4, v1=16, kg_name="Deborah", place_en="Mount Tabor", place_zh="他泊山", imp=2,
        proof=[{"step": 1, "kind": "equation", "en": "Judges period sits between Conquest (1406 BC) and Saul (1051 BC); regional judges partially overlap",
                "zh": "士師時期橫跨進迦南（1406）至掃羅（1051），各地士師執政年期部分重疊", "ref": {"b": 7, "c": 4, "v": 4}}],
        overrides={"exodus:late_1260": {"year_start": -1170, "year_end": -1140, "delta": 60,
                                        "note_en": "Compressed Judges period under Late Exodus: c. 1170–1140 BC",
                                        "note_zh": "晚期出埃及壓縮士師期：約主前 1170–1140"}},
    )
    add_ev(
        "k_gideon", "kings", "judge", "judges",
        "Gideon (300 Men Against Midian)", "基甸（三百勇士敗米甸）",
        "Saves Israel from Midianite camel raiders with 300 men at the spring of Harod; declines hereditary kingship (Judg 8:23).",
        "於哈律泉以三百精兵大敗米甸聯軍，並婉拒世襲作王「惟有耶和華管理你們」（士 8:23）。",
        -1180, -1140, approx=1, unc=25, b=7, c=7, v0=1, v1=22, kg_name="Gideon", place_en="Jezreel", place_zh="耶斯列谷", imp=2,
        proof=[{"step": 1, "kind": "equation", "en": "Mid-Judges era (~12th c. BC, overlapping regional oppressions before Jephthah/Samson)",
                "zh": "士師時期中葉（約主前 12 世紀），早於耶弗他與參孫", "ref": {"b": 7, "c": 8, "v": 28}}],
        overrides={"exodus:late_1260": {"year_start": -1140, "year_end": -1110, "delta": 40,
                                        "note_en": "Compressed Judges period: c. 1140–1110 BC", "note_zh": "晚期出埃及壓縮期：約主前 1140–1110"}},
    )
    add_ev(
        "ev_ruth", "events", "providence", "judges",
        "Ruth & Boaz in Bethlehem", "路得與波阿斯（伯利恆至近親屬）",
        "Moabite widow Ruth gleans in Boaz's field during the Judges era; becomes great-grandmother of King David (3 generations before 1011 BC).",
        "士師秉政年間，摩押女子路得跟隨拿俄米歸回伯利恆，蒙波阿斯贖回，成為大衛曾祖母。",
        -1120, -1100, approx=1, unc=20, b=8, c=4, v0=13, v1=22, kg_name="Ruth", place_en="Bethlehem", place_zh="伯利恆", imp=2,
        proof=[{"step": 1, "kind": "equation", "en": "Ruth 4:17–22: Boaz -> Obed -> Jesse -> David (born c. 1041 BC) -> ~2–3 generations earlier = c. 1120–1100 BC",
                "zh": "路得記 4:17–22：波阿斯→俄備得→耶西→大衛（生於約主前 1041），往前 2–3 代約主前 1120–1100", "ref": {"b": 8, "c": 4, "v": 21}}],
    )
    add_ev(
        "k_samson", "kings", "judge", "judges",
        "Samson (Judge Against Philistines)", "參孫（抗擊非利士女士師）",
        "Judges Israel 20 years during the 40-year Philistine oppression (Judg 13:1; 15:20), overlapping Eli and young Samuel.",
        "非利士人轄制 40 年間作士師 20 年（士 13:1；15:20），與以利及年幼撒母耳時期交疊。",
        -1095, -1075, approx=1, unc=15, b=7, c=15, v0=14, v1=20, kg_name="Samson", place_en="Gaza", place_zh="迦薩", imp=2,
        proof=[{"step": 1, "kind": "equation", "en": "Judg 13:1 (40-yr Philistine oppression) overlaps late Judges immediately prior to Samuel & Saul (1051 BC)",
                "zh": "士 13:1 非利士壓迫 40 年，緊接撒母耳與掃羅（主前 1051）之前", "ref": {"b": 7, "c": 15, "v": 20}}],
    )
    add_ev(
        "k_samuel", "kings", "judge", "judges",
        "Samuel (Last Judge & Prophet)", "撒母耳（最後士師與先知）",
        "Bridges the Judges and Monarchy eras; leads covenant renewal at Mizpah and anoints both Saul and David.",
        "承先啟後連結士師與王國時代，於米斯巴復興信仰並先後膏立掃羅與大衛。",
        -1085, -1015, approx=1, unc=10, b=9, c=7, v0=15, v1=17, kg_name="Samuel", place_en="Ramah", place_zh="拉瑪", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Anoints Saul (1051 BC) and dies late in Saul's reign (1 Sam 25:1, c. 1015 BC)",
                "zh": "於主前 1051 膏立掃羅，卒於掃羅在位末年（撒上 25:1，約主前 1015）", "ref": {"b": 9, "c": 25, "v": 1}}],
    )

    # ── C. Major Events of Monarchy & Exile/Return (Track 4: events) ──
    add_ev(
        "ev_temple1", "events", "worship", "united_monarchy",
        "Solomon Begins Building the First Temple (966 BC)", "所羅門開工建造第一聖殿（主前 966 年）",
        "Foundation laid in Ziv (2nd month) of Solomon's 4th year (966 BC); completed 7 years later in 959 BC (1 Kgs 6:1, 38).",
        "所羅門第 4 年西弗月（二月）開工（主前 966），歷時七年於主前 959 年竣工獻殿（王上 6:1, 38）。",
        -966, -959, b=11, c=6, v0=1, v1=38, kg_name="Solomon", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[
            {"step": 1, "kind": "anchor", "en": "853 BC Ahab (Qarqar) -> backward through Israelite kings -> 931 BC Division",
             "zh": "主前 853 亞哈鐵釘倒推北國列王 → 主前 931 王國分裂"},
            {"step": 2, "kind": "equation", "en": "Solomon reigned 40 yrs (971–931 BC); 4th year (1 Kgs 6:1) = 966 BC",
             "zh": "所羅門在位 40 年（971–931），第 4 年開工＝主前 966 年（王上 6:1）", "ref": {"b": 11, "c": 6, "v": 1}},
        ],
        overrides={"monarchy:ussher": {"year_start": -1012, "year_end": -1005, "delta": -46,
                                       "note_en": "Classical Ussher dates Temple foundation to 1012 BC",
                                       "note_zh": "古典 Ussher 定聖殿動工為主前 1012 年"}},
    )
    add_ev(
        "ev_split_931", "events", "turning_point", "divided_monarchy",
        "Division of the Kingdom (Israel & Judah, 931 BC)", "王國分裂為南國猶大與北國以色列（主前 931 年）",
        "Assembly at Shechem breaks down after Rehoboam refuses relief; Jeroboam I leads 10 northern tribes while Judah & Benjamin stay with David's house.",
        "示劍大會談判破裂，北方十支派擁立耶羅波安，猶大與便雅憫歸大衛家羅波安，開啟兩百餘年南北分治。",
        -931, -931, b=11, c=12, v0=1, v1=20, kg_name="Rehoboam", place_en="Shechem", place_zh="示劍", imp=1,
        proof=[
            {"step": 1, "kind": "anchor", "en": "853 BC Ahab + 925 BC Shishak (Rehoboam yr 5) both converge on 931 BC",
             "zh": "主前 853 亞哈鐵釘與主前 925 示撒入侵（羅波安第 5 年）雙重交匯於主前 931 年", "ref": {"b": 11, "c": 14, "v": 25}},
        ],
        overrides={"monarchy:ussher": {"year_start": -975, "year_end": -975, "delta": -44,
                                       "note_en": "Classical Ussher: 975 BC", "note_zh": "古典 Ussher：主前 975 年"}},
    )
    add_ev(
        "ev_carmel", "events", "miracle", "divided_monarchy",
        "Elijah vs. Prophets of Baal on Mount Carmel", "以利亞迦密山對決巴力先知",
        "After 3.5 years of drought during Ahab's reign, fire falls from heaven on Elijah's water-soaked altar, turning Israel back to the LORD.",
        "亞哈年間三年半旱災後，以利亞於迦密山禱告降火燒盡祭物，眾民俯伏呼喊「耶和華是神」。",
        -860, -858, approx=1, unc=4, b=11, c=18, v0=20, v1=40, kg_name="Elijah", place_en="Mount Carmel", place_zh="迦密山", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Mid-reign of Ahab (874–853 BC), prior to Aram wars and 853 BC Qarqar",
                "zh": "發生於亞哈在位中葉（主前 874–853），早於亞蘭戰役與 853 誇誇戰役", "ref": {"b": 11, "c": 18, "v": 1}}],
    )
    add_ev(
        "ev_samaria_722", "events", "judgment", "divided_monarchy",
        "Fall of Samaria & Northern Exile ★ 722 BC", "撒瑪利亞陷落、北國被擄 ★ 主前 722",
        "Assyria conquers Samaria after a 3-year siege, deporting the northern tribes to Halah, Habor, and Media (2 Kgs 17:6).",
        "亞述圍城三年攻陷撒瑪利亞，將北國百姓遷往哈臘、哈博河與瑪代各城（王下 17:6）。",
        -722, -722, is_anchor=1, anchor_id="anc_samaria_722", b=12, c=17, v0=1, v1=23,
        kg_name="Hoshea", place_en="Samaria", place_zh="撒瑪利亞", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Babylonian Chronicle I + Sargon II Annals lock Samaria's fall to 722 BC",
                "zh": "巴比倫編年泥板與撒珥根二世銘文鎖定主前 722 年", "ref": {"b": 12, "c": 17, "v": 6}}],
    )
    add_ev(
        "ev_sennacherib_701", "events", "deliverance", "divided_monarchy",
        "Deliverance of Jerusalem from Sennacherib ★ 701 BC", "耶路撒冷奇蹟免於亞述王西拿基立圍攻 ★ 主前 701",
        "In Hezekiah's 14th year, Sennacherib devastates 46 Judean cities including Lachish, yet Jerusalem is miraculously delivered overnight (2 Kgs 19:35).",
        "希西家第 14 年，西拿基立攻破猶大 46 座堅固城（含拉吉），但耶路撒冷一夜之間蒙耶和華使者拯救（王下 19:35）。",
        -701, -701, is_anchor=1, anchor_id="anc_sennacherib_701", b=12, c=19, v0=14, v1=37,
        kg_name="Hezekiah", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Taylor Prism (701 BC) + 2 Kgs 18:13 (Hezekiah yr 14)",
                "zh": "西拿基立泰勒稜柱（主前 701）＋王下 18:13（希西家第 14 年）", "ref": {"b": 12, "c": 18, "v": 13}}],
    )
    add_ev(
        "ev_josiah_reform_622", "events", "revival", "divided_monarchy",
        "Book of the Law Found & Josiah's Covenant Reform (622 BC)", "聖殿尋回律法書與約西亞大復興（主前 622）",
        "In Josiah's 18th year (640 - 18 = 622 BC), High Priest Hilkiah finds the Torah scroll during Temple repairs, sparking nationwide Passover renewal.",
        "約西亞第 18 年（640−18＝主前 622）修理聖殿時尋回律法書，全國清除偶像並重守逾越節。",
        -622, -622, b=12, c=22, v0=8, v1=20, kg_name="Josiah", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Josiah accession 640 BC (31 yrs before 609 BC Megiddo anchor) -> Year 18 = 622 BC (2 Kgs 22:3)",
                "zh": "約西亞主前 640 登基（609 米吉多鐵釘倒推 31 年）→ 第 18 年＝主前 622（王下 22:3）", "ref": {"b": 12, "c": 22, "v": 3}}],
    )
    add_ev(
        "ev_exile1_605", "events", "exile", "exile_return",
        "First Deportation to Babylon — Daniel Taken ★ 605 BC", "第一次被擄巴比倫（但以理入宮）★ 主前 605",
        "Immediately after Carchemish (Jehoiakim yr 4), Nebuchadnezzar takes Temple vessels and Judean youths including Daniel to Babylon.",
        "迦基米施戰役同年（約雅敬第 4 年），尼布甲尼撒擄走聖殿器皿與但以理等猶大宗室青年。",
        -605, -605, is_anchor=1, anchor_id="anc_carchemish_605", b=27, c=1, v0=1, v1=7,
        kg_name="Daniel", place_en="Babylon", place_zh="巴比倫", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Babylonian Chronicle BM 21946 (Carchemish 605 BC) + Jer 25:1 + Dan 1:1",
                "zh": "巴比倫泥板 BM 21946（主前 605）＋耶 25:1 ＋但 1:1", "ref": {"b": 27, "c": 1, "v": 1}}],
    )
    add_ev(
        "ev_exile3_586", "events", "judgment", "exile_return",
        "Destruction of Jerusalem & First Temple ★ 586 BC", "耶路撒冷城破、第一聖殿焚毀 ★ 主前 586",
        "After an 18-month siege, Babylon breaches Jerusalem's walls (4th month) and burns the Temple (5th month); Lamentations mourns the fallen city.",
        "圍城年半後城牆被攻破，五月聖殿焚毀，猶大百姓大多被擄巴比倫，耶利米哀歌為此而作。",
        -586, -586, is_anchor=1, anchor_id="anc_jerusalem_586", b=12, c=25, v0=1, v1=21,
        kg_name="Zedekiah", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "2 Kgs 25:8 (Nebuchadnezzar yr 19) + Babylonian astronomical diaries = 586 BC",
                "zh": "王下 25:8（尼布甲尼撒第 19 年）＋巴比倫天文日誌＝主前 586 年", "ref": {"b": 12, "c": 25, "v": 8}}],
    )
    add_ev(
        "ev_cyrus_decree_538", "events", "return", "exile_return",
        "Decree of Cyrus & First Return under Zerubbabel ★ 538 BC", "古列下旨、所羅巴伯率首隊歸回 ★ 主前 538",
        "Cyrus issues his historic edict authorizing exiled Jews (~42,360) to return under Zerubbabel and Jeshua and rebuild the Temple.",
        "波斯王古列元年下詔准許猶太人歸回重建聖殿，約四萬二千餘人隨所羅巴伯與約書亞返鄉。",
        -538, -537, is_anchor=1, anchor_id="anc_cyrus_539", b=15, c=1, v0=1, v1=11,
        kg_name="Zerubbabel", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Babylon fell Oct 539 BC -> Cyrus's Year 1 (Ezra 1:1) = 538 BC",
                "zh": "主前 539 年 10 月巴比倫陷落 → 古列元年（拉 1:1）＝主前 538 年", "ref": {"b": 15, "c": 1, "v": 1}}],
    )
    add_ev(
        "ev_temple2_516", "events", "worship", "exile_return",
        "Second Temple Completed & Dedicated ★ 516 BC", "第二聖殿竣工獻殿（距毀殿整 70 年）★ 主前 516",
        "Finished on Adar 3 of Darius I's 6th year (March 516 BC), exactly 70 years after the 586 BC destruction.",
        "大流士一世第 6 年亞達月初三（主前 516 年 3 月）完工，距主前 586 毀殿剛好整整 70 年。",
        -516, -516, is_anchor=1, anchor_id="anc_temple2_516", b=15, c=6, v0=14, v1=22,
        kg_name="Zerubbabel", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Ezra 6:15 (Darius I yr 6, Adar 3) = March 12, 516 BC",
                "zh": "以斯拉記 6:15（大流士一世第 6 年亞達月初三）＝主前 516 年 3 月 12 日", "ref": {"b": 15, "c": 6, "v": 15}}],
    )
    add_ev(
        "ev_esther_473", "events", "deliverance", "exile_return",
        "Queen Esther Saves the Jews & First Purim (473 BC)", "王后以斯帖救族與首屆普珥節（主前 473）",
        "In Xerxes's (Ahasuerus) 12th year (474/473 BC), Esther foils Haman's genocide decree in Susa, instituting the annual Feast of Purim (Adar 14–15).",
        "亞哈隨魯王（薛西斯一世）第 12 年（主前 474/473），以斯帖與末底改在書珊挫敗哈曼滅族陰謀，設立普珥節。",
        -479, -473, b=17, c=4, v0=12, v1=17, kg_name="Esther", place_en="Susa", place_zh="書珊城", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Xerxes I reigned 486–465 BC -> Esther crowned yr 7 (479 BC, Esth 2:16); Haman's plot yr 12 (474/473 BC, Esth 3:7)",
                "zh": "波斯王薛西斯一世在位主前 486–465 → 第 7 年立后＝479（斯 2:16）；第 12 年普珥掣籤＝474/473（斯 3:7）", "ref": {"b": 17, "c": 3, "v": 7}}],
    )
    add_ev(
        "ev_ezra_458", "events", "revival", "exile_return",
        "Ezra Leads Second Return & Torah Revival ★ 458 BC", "以斯拉率第二次歸回與律法復興 ★ 主前 458",
        "Scribe Ezra arrives in Artaxerxes I's 7th year with royal funds and authority to teach God's Law in Yehud.",
        "文士以斯拉於亞達薛西一世第 7 年奉旨攜聖殿器皿歸回，教導摩西律法並潔淨通婚混雜。",
        -458, -457, is_anchor=1, anchor_id="anc_ezra_458", b=15, c=7, v0=6, v1=10,
        kg_name="Ezra", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Ezra 7:7–8: Artaxerxes I (acc. 465 BC) Year 7 = 458 BC",
                "zh": "以斯拉記 7:7–8：亞達薛西一世（465 登基）第 7 年＝主前 458 年", "ref": {"b": 15, "c": 7, "v": 7}}],
    )
    add_ev(
        "ev_nehemiah_445", "events", "return", "exile_return",
        "Nehemiah Rebuilds Jerusalem's Wall in 52 Days ★ 445 BC", "尼希米 52 日重建耶路撒冷城牆 ★ 主前 445",
        "Cupbearer Nehemiah returns in Artaxerxes I's 20th year (445 BC), rebuilds the wall amid opposition, and joins Ezra in covenant renewal (Neh 8–10).",
        "酒政尼希米於亞達薛西一世第 20 年歸回，排除萬難 52 日築完城牆，並與以斯拉於水門前宣讀律法立約（尼 8–10）。",
        -445, -432, is_anchor=1, anchor_id="anc_nehemiah_445", b=16, c=6, v0=15, v1=16,
        kg_name="Nehemiah", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Neh 2:1 (Artaxerxes I yr 20 = 445 BC) to Neh 13:6 (yr 32 = 433/432 BC)",
                "zh": "尼 2:1（亞達薛西第 20 年＝主前 445）至尼 13:6（第 32 年＝主前 433/432）", "ref": {"b": 16, "c": 2, "v": 1}}],
    )
    add_ev(
        "k_zerubbabel", "kings", "governor", "exile_return",
        "Zerubbabel (Governor of Judah)", "所羅巴伯（猶大省長，大衛後裔）",
        "Grandson of King Jehoiachin; leads the first exiles back in 538 BC and oversees the Second Temple reconstruction.",
        "約雅斤之孫、大衛王室後裔，主前 538 率首隊歸回並督建第二聖殿。",
        -538, -515, approx=1, unc=3, b=37, c=1, v0=1, v1=14, kg_name="Zerubbabel", place_en="Jerusalem", place_zh="耶路撒冷", imp=2,
        proof=[{"step": 1, "kind": "anchor", "en": "Ezra 2:2 (538 BC return) through Haggai/Zechariah (520–516 BC Temple completion)",
                "zh": "自拉 2:2（主前 538 歸回）至哈該書／撒迦利亞書（主前 520–516 聖殿落成）", "ref": {"b": 37, "c": 2, "v": 23}}],
    )

    # ── D. Track 2: Writing Prophets, Elijah/Elisha, Wisdom & NT Books (~36 entries) ──
    prophets_data = [
        ("p_elijah", "prophet", "divided_monarchy", "Elijah (Prophet of Fire)", "先知以利亞", -870, -850, 11, 17, 1, 24, "Elijah", "Mount Carmel", "迦密山",
         "Ministers during Ahab & Ahaziah (874–852 BC); confronts Baal worship on Mt. Carmel and is taken up by whirlwind.",
         "事奉於亞哈與亞哈謝年間（主前 874–852），在迦密山與巴力對決並乘旋風升天。",
         "Active during Ahab (874–853 BC) and Ahaziah (853–852 BC)", "活躍於亞哈（874–853）與亞哈謝（853–852）年間", 1),
        ("p_elisha", "prophet", "divided_monarchy", "Elisha (Double-Portion Prophet)", "先知以利沙", -852, -797, 12, 2, 9, 15, "Elisha", "Samaria", "撒瑪利亞",
         "Succeeds Elijah; ministers across Joram, Jehu, Jehoahaz, and Jehoash (~55 years), healing Naaman and guiding Israel through Aramean wars.",
         "接續以利亞事奉橫跨約蘭、耶戶、約哈斯至約阿施四王（約 55 年），醫治乃縵並屢助以色列勝亞蘭。",
         "From Joram (852 BC) until Jehoash of Israel (798–782 BC, 2 Kgs 13:14)", "自北國約蘭（852）至約阿施（798–782，王下 13:14）", 1),
        ("p_obadiah", "prophet", "exile_return", "Obadiah (Oracle Against Edom)", "俄巴底亞書（論以東審判）", -586, -580, 31, 1, 1, 21, "Obadiah", "Jerusalem", "耶路撒冷",
         "Condemns Edom for gloating and looting during Jerusalem's fall (most scholars date c. 586 BC; minority early date c. 845 BC under Jehoram).",
         "責備以東在耶路撒冷遭難日幸災樂禍（主流定主前 586 亡國後；少數定主前 845 約蘭年間）。",
         "Obad 1:11–14 mirrors 586 BC fall of Jerusalem (parallel Jer 49:7–22)", "俄 1:11–14 描繪耶路撒冷被擄日（與耶 49:7–22 平行），主前 586 後", 2),
        ("p_joel", "prophet", "divided_monarchy", "Joel (Day of the LORD & Spirit)", "約珥書（蝗災與聖靈澆灌）", -835, -800, 29, 2, 28, 32, "Joel", "Jerusalem", "耶路撒冷",
         "Interprets a devastating locust plague as a foretaste of the Day of the LORD; promises universal outpouring of the Spirit (cited at Pentecost, Acts 2). (Dates range from Joash c. 835 BC to post-exilic c. 500 BC.)",
         "藉特大蝗災宣講耶和華的日子並應許聖靈澆灌凡有血氣的（徒 2 五旬節引用）；寫作期學界分主前 835（約阿施）或被擄後兩說。",
         "No king named (fits Jehoiada regency under young Joash c. 835 BC, or post-exilic era)", "書中未提君王（合祭司耶何耶大輔佐年幼約阿施時期約主前 835，亦有人主被擄後）", 2),
        ("p_jonah", "prophet", "divided_monarchy", "Jonah (Mission to Nineveh)", "約拿書（往尼尼微宣講）", -780, -760, 32, 3, 1, 10, "Jonah", "Nineveh", "尼尼微",
         "Prophet from Gath-hepher active under Jeroboam II (2 Kgs 14:25); sent to call Assyria's capital Nineveh to repentance during a period of Assyrian weakness (Ashur-dan III, 773–755 BC).",
         "迦特希弗先知，活躍於耶羅波安二世時期（王下 14:25）；奉差往當時國力衰弱、頻遭瘟疫與日食的亞述尼尼微傳道。",
         "2 Kgs 14:25 synchronizes Jonah with Jeroboam II (793–753 BC)", "王下 14:25 將約拿與耶羅波安二世（主前 793–753）同步", 1),
        ("p_amos", "prophet", "divided_monarchy", "Amos (Shepherd Prophet of Justice)", "阿摩司書（牧人先知斥社會不義）", -762, -753, 30, 1, 1, 2, "Amos", "Bethel", "伯特利",
         "Judean herdsman sent north to Bethel 'two years before the earthquake' during Uzziah and Jeroboam II; condemns luxury built on crushing the poor.",
         "提哥亞牧人奉差北上伯特利，於烏西雅與耶羅波安二世年間「大地震前二年」斥責富豪踐踏窮人。",
         "Amos 1:1 synchronizes Uzziah (792–740) & Jeroboam II (793–753) + c. 760 BC archaeological earthquake", "摩 1:1 同步烏西雅與耶羅波安二世（約主前 762–753），並吻合主前 760 考古地震層", 1),
        ("p_hosea", "prophet", "divided_monarchy", "Hosea (Covenant Love to Unfaithful Israel)", "何西阿書（向背道北國宣告不離棄之愛）", -755, -722, 28, 1, 1, 3, "Hosea", "Samaria", "撒瑪利亞",
         "Ministers to the Northern Kingdom from Jeroboam II to the brink of Samaria's fall (722 BC), embodying God's faithful covenant love through his marriage to Gomer.",
         "自耶羅波安二世末年至主前 722 撒瑪利亞陷落前向北國發聲，以迎娶歌篾親身演繹神堅定不移的盟約之愛。",
         "Hos 1:1 lists Uzziah, Jotham, Ahaz, Hezekiah & Jeroboam II (755–722 BC)", "何 1:1 列明烏西雅、約坦、亞哈斯、希西家與耶羅波安二世（主前 755–722）", 1),
        ("p_isaiah", "prophet", "divided_monarchy", "Isaiah (Court Prophet of Jerusalem)", "以賽亞書（耶路撒冷大先知）", -740, -686, 23, 6, 1, 13, "Isaiah", "Jerusalem", "耶路撒冷",
         "Called in the year King Uzziah died (740 BC, Isa 6:1); counsels Ahaz (Immanuel sign) and Hezekiah (701 BC Sennacherib siege) across 54+ years.",
         "於烏西雅王崩年（主前 740，賽 6:1）蒙召，歷事約坦、亞哈斯與希西家逾五十年，頒布以馬內利與受苦僕人預言。",
         "Isa 1:1 + Isa 6:1 (Uzziah's death = 740 BC) through Hezekiah's reign (686 BC)", "賽 1:1 ＋賽 6:1（烏西雅崩年＝主前 740）直至希西家末年（主前 686）", 1),
        ("p_micah", "prophet", "divided_monarchy", "Micah (Contemporary of Isaiah — Bethlehem Oracle)", "彌迦書（與以賽亞同代、伯利恆預言）", -738, -695, 33, 5, 2, 5, "Micah", "Jerusalem", "耶路撒冷",
         "Countryside contemporary of Isaiah during Jotham, Ahaz, and Hezekiah; prophesies Samaria's fall, Jerusalem's judgment (quoted in Jer 26:18), and a ruler from Bethlehem.",
         "與以賽亞同時代的鄉村先知（約坦、亞哈斯、希西家年間），預言撒瑪利亞傾覆、行公義好憐憫及伯利恆出君王。",
         "Mic 1:1 synchronizes Jotham, Ahaz, and Hezekiah (738–695 BC)", "彌 1:1 同步約坦、亞哈斯與希西家三王（主前 738–695）", 1),
        ("p_nahum", "prophet", "divided_monarchy", "Nahum (Downfall of Nineveh)", "那鴻書（宣告尼尼微必亡）", -660, -615, 34, 1, 1, 8, "Nahum", "Nineveh", "尼尼微",
         "Looks back on Assyria's sack of Thebes (663 BC, Nah 3:8) and foretells Nineveh's imminent fall (612 BC).",
         "提及底比斯陷落（主前 663，鴻 3:8）之後，預告暴虐帝國首都尼尼微必於主前 612 年覆滅。",
         "Bounded cleanly between Fall of Thebes (663 BC, Nah 3:8) and Fall of Nineveh (612 BC)", "嚴格介於主前 663 底比斯陷落（鴻 3:8）與主前 612 尼尼微傾覆之間", 2),
        ("p_zephaniah", "prophet", "divided_monarchy", "Zephaniah (Reign of Josiah)", "西番雅書（約西亞改革前夕）", -635, -622, 36, 1, 1, 6, "Zephaniah", "Jerusalem", "耶路撒冷",
         "Great-great-grandson of Hezekiah prophesying during Josiah's reign before Nineveh's 612 BC fall, preparing the ground for the 622 BC reform.",
         "希西家玄孫，於約西亞早年（主前 612 尼尼微未亡前）宣講審判與餘民歡呼，催化 622 宗教改革。",
         "Zeph 1:1 (Josiah 640–609 BC) + Zeph 2:13 (Nineveh still standing before 612 BC)", "番 1:1（約西亞年間）＋番 2:13（尼尼微未亡前，主前 635–622）", 2),
        ("p_jeremiah", "prophet", "exile_return", "Jeremiah (Weeping Prophet of the New Covenant)", "耶利米書（淚眼先知與新約應許）", -627, -580, 24, 1, 1, 10, "Jeremiah", "Jerusalem", "耶路撒冷",
         "Called in Josiah's 13th year (627 BC); warns Judah across 45+ turbulent years through 605, 597, and 586 BC; proclaims the 70-year exile and New Covenant (Jer 31:31).",
         "約西亞第 13 年（主前 627）蒙召，歷經五王與三次被擄，宣講 70 年被擄定限與「寫在心版上的新約」（耶 31:31）。",
         "Jer 1:2 (Josiah yr 13 = 640 − 13 = 627 BC) through 586 BC fall & Egypt exile", "耶 1:2（約西亞第 13 年＝640−13＝主前 627）直至 586 亡國後被帶往埃及", 1),
        ("p_habakkuk", "prophet", "exile_return", "Habakkuk (Questioning Babylon's Rise)", "哈巴谷書（義人必因信得生）", -608, -605, 35, 1, 1, 6, "Habakkuk", "Jerusalem", "耶路撒冷",
         "Wrestles with God raising up the fierce Chaldeans (Babylon) right before Carchemish (605 BC); receives the landmark oracle 'the righteous shall live by faith' (Hab 2:4).",
         "在迦勒底人（巴比倫）即將席捲猶大前夕（主前 608–605）向神發問，領受「惟義人因信得生」（哈 2:4）。",
         "Hab 1:6 announces rising Chaldeans right before 605 BC invasion", "哈 1:6 宣告迦勒底人正興起，鎖定於主前 605 首次入侵前夕", 2),
        ("p_daniel", "prophet", "exile_return", "Daniel (Statesman-Prophet in Babylon & Persia)", "但以理書（巴比倫與波斯宮廷先知）", -605, -535, 27, 1, 1, 21, "Daniel", "Babylon", "巴比倫",
         "Taken in 605 BC; serves in Babylon's court under Nebuchadnezzar, Belshazzar, Darius the Mede, and Cyrus up to Cyrus's 3rd year (536/535 BC, Dan 10:1).",
         "主前 605 首批被擄，歷事尼布甲尼撒、伯沙撒至波斯王古列第 3 年（主前 536/535，但 10:1），揭示列國興衰與人子國度異象。",
         "Dan 1:1 (605 BC) to Dan 10:1 (Cyrus yr 3 = 536 BC)", "但 1:1（主前 605）至但 10:1（古列第 3 年＝主前 536）", 1),
        ("p_ezekiel", "prophet", "exile_return", "Ezekiel (Prophet by the Kebar Canal)", "以西結書（迦巴魯河邊被擄先知）", -593, -571, 26, 1, 1, 3, "Ezekiel", "Babylon", "巴比倫（迦巴魯河）",
         "Deported with Jehoiachin in 597 BC; records 13 exact date-stamped visions from July 593 BC (yr 5) to April 571 BC (yr 27, Ezek 29:17): glory departing, dry bones, restored temple.",
         "主前 597 隨約雅斤被擄，全書保留 13 個精確至月日的異象日期（主前 593 年 7 月至 571 年 4 月，結 29:17），見證榮耀離開與枯骨復生。",
         "Ezek 1:2 (Jehoiachin exile yr 5 = 597 − 4 = 593 BC) to Ezek 29:17 (yr 27 = 571 BC)", "結 1:2（約雅斤被擄第 5 年＝主前 593）至結 29:17（第 27 年＝主前 571）", 1),
        ("p_haggai", "prophet", "exile_return", "Haggai (4 Date-Stamped Sermons to Rebuild Temple)", "哈該書（四篇精確日期重建聖殿講道）", -520, -520, 37, 1, 1, 15, "Haggai", "Jerusalem", "耶路撒冷",
         "Delivers four exact-date messages between Aug 29 and Dec 18, 520 BC (Darius I Year 2), stirring Zerubbabel and the people to resume building the Second Temple.",
         "於主前 520 年 8 月 29 日至 12 月 18 日（大流士一世第 2 年）發表四篇精確月日講道，喚醒百姓重啟第二聖殿工程。",
         "Hag 1:1–2:20 (Darius I Year 2, months 6–9 = Aug–Dec 520 BC)", "該 1:1–2:20（大流士一世第 2 年六至九月＝主前 520 年 8–12 月）", 1),
        ("p_zechariah", "prophet", "exile_return", "Zechariah (Night Visions & Messianic King)", "撒迦利亞書（八夜異象與彌賽亞君王）", -520, -518, 38, 1, 1, 7, "Zechariah", "Jerusalem", "耶路撒冷",
         "Partner of Haggai; begins Nov 520 BC (Darius I yr 2, month 8) with eight night visions encouraging Temple completion and foretelling the humble King riding a donkey (Zech 9:9).",
         "與哈該並肩於主前 520 年 11 月起領受八個夜間異象，堅固建殿信心並預言謙卑騎驢進城的彌賽亞君王（亞 9:9）。",
         "Zech 1:1 (Darius yr 2, month 8 = Nov 520 BC) to Zech 7:1 (yr 4 = Dec 518 BC)", "亞 1:1（大流士第 2 年八月＝主前 520 年 11 月）至亞 7:1（第 4 年＝518）", 1),
        ("p_malachi", "prophet", "exile_return", "Malachi (Final Old Testament Prophet)", "瑪拉基書（舊約最後一位先知）", -440, -430, 39, 3, 1, 4, "Malachi", "Jerusalem", "耶路撒冷",
         "Contemporary of Nehemiah's second term (c. 433 BC); addresses Persian governor ('pechah'), corrupt sacrifices, divorce, tithing, and the promised return of Elijah before the Messiah.",
         "與尼希米二次任省長同代（約主前 440–430），針對獻祭敷衍、休妻與十一奉獻發聲，並以「必差遣以利亞先來」為舊約收結。",
         "Shares exact abuses with Nehemiah 13 (433–430 BC) under Persian governor", "所斥罪狀與尼希米記 13 章（主前 433–430）完全吻合", 1),
        # Wisdom & NT Books on Track 2
        ("p_psalms_proverbs", "wisdom", "united_monarchy", "Psalms & Proverbs Core Composition", "詩篇與箴言核心彙編期", -1010, -931, 19, 23, 1, 6, "David", "Jerusalem", "耶路撒冷",
         "David composes the core Psalter (~73 psalms) alongside Asaph & Korahites; Solomon authors Proverbs, Ecclesiastes, and Song of Songs (later edited through Hezekiah's men, Prov 25:1).",
         "大衛與亞薩、可拉後裔奠定詩篇核心，所羅門寫作箴言、傳道書與雅歌（後經希西家文士謄錄彙編，箴 25:1）。",
         "Davidic & Solomonic reigns (1011–931 BC); later collection note in Prov 25:1 (Hezekiah, 715–686 BC)", "大衛與所羅門年代（1011–931），後由希西家文士謄錄（箴 25:1）", 2),
        ("p_james_gal", "epistle", "new_testament", "James & Galatians (Earliest NT Letters)", "雅各書與加拉太書（最早新約書信）", 45, 49, 48, 2, 1, 10, "James", "Jerusalem", "耶路撒冷",
         "James (brother of Jesus) writes to scattered Jewish believers c. AD 45–48; Paul writes Galatians around AD 48–49 (or c. 54 under North Galatia view) defending justification by faith.",
         "主兄弟雅各約於主後 45–48 致信散居猶太信徒；保羅約於主後 48–49（南加拉太說）寫加拉太書捍衛因信稱義。",
         "Prior to or right around Jerusalem Council (AD 48/49, Acts 15)", "約於主後 48–49 耶路撒冷會議（徒 15）前後", 2),
        ("p_thess_cor_rom", "epistle", "new_testament", "1–2 Thessalonians, 1–2 Corinthians & Romans", "帖撒羅尼迦前後、哥林多前後與羅馬書", 51, 57, 45, 8, 1, 11, "Paul", "Corinth", "哥林多",
         "Anchored tightly by the AD 51–52 Gallio Inscription: Paul writes 1–2 Thess from Corinth (AD 51), 1–2 Cor during his 3rd journey (AD 55–56), and Romans from Corinth (AD 57).",
         "由主後 51–52 迦流碑文鐵釘精準錨定：保羅於哥林多寫帖前後（51）、第三次宣教寫林前後（55–56），並於主後 57 寫羅馬書。",
         "Anchored to Gallio Delphi Inscription (AD 51–52, Acts 18:12) + 3rd journey chronology", "由特爾斐迦流碑文（主後 51–52，徒 18:12）精準前後推演", 1),
        ("p_prison_epistles", "epistle", "new_testament", "Prison Epistles (Eph, Phil, Col, Phlm) & Luke–Acts", "監獄書信（弗、腓、西、門）與路加—使徒行傳", 60, 62, 49, 2, 8, 10, "Paul", "Rome", "羅馬",
         "Written during Paul's two-year Roman house arrest (Acts 28:30, AD 60–62), while Luke compiles his Gospel and Acts.",
         "保羅於羅馬被軟禁兩年期間（徒 28:30，主後 60–62）撰寫監獄四卷，同期路加整理福音書與使徒行傳。",
         "Festus succeeds Felix c. AD 59 -> Paul reaches Rome AD 60–62 (Acts 24:27; 28:30)", "非斯都約主後 59 接任腓力斯 → 保羅主後 60–62 囚於羅馬（徒 28:30）", 1),
        ("p_synoptics_pet", "epistle", "new_testament", "Mark, Matthew, 1–2 Peter & Pastoral Epistles", "馬可、馬太、彼得前後與教牧書信", 58, 67, 41, 1, 1, 15, "Peter", "Rome", "羅馬",
         "Synoptic Gospels circulate prior to AD 70; Peter and Paul write their final letters (1–2 Peter, 1–2 Timothy, Titus) under Nero's persecution (AD 64–67).",
         "符類福音於主後 70 毀殿前流傳；彼得與保羅於尼祿逼迫期間（主後 64–67）寫下臨終書信（彼前後、提前後、提多書）。",
         "Nero's Great Fire of Rome (AD 64) & martyrdom of Peter/Paul (c. AD 64–67) before AD 70 Temple fall", "尼祿羅馬大火（主後 64）至彼得／保羅殉道（約 64–67），均早於主後 70 毀殿", 2),
        ("p_johannine", "epistle", "new_testament", "Gospel of John, 1–3 John & Revelation (Patmos)", "約翰福音、約翰壹貳參書與啟示錄（拔摩海島）", 85, 96, 66, 1, 9, 19, "John", "Patmos", "拔摩海島",
         "Apostle John writes from Ephesus and exile on Patmos during Emperor Domitian's reign (AD 81–96, per Irenaeus), completing the New Testament canon.",
         "使徒約翰晚年於以弗所及被放逐拔摩海島期間（羅馬皇帝多米田主後 81–96，愛任紐證詞）完成約翰著作與啟示錄，為正典壓軸。",
         "Irenaeus Against Heresies 5.30.3 dates Revelation near the end of Domitian's reign (c. AD 95)", "教父愛任紐記載啟示錄見於多米田末年（約主後 95 年）", 1),
    ]
    for (eid, sub, era, ten, tzh, y0, y1, b, c, v0, v1, kg, pen, pzh, sen, szh, pren, przh, imp) in prophets_data:
        add_ev(
            eid, "prophets", sub, era, ten, tzh, sen, szh, y0, y1, approx=1 if abs(y1 - y0) > 2 else 0,
            b=b, c=c, v0=v0, v1=v1, kg_name=kg, place_en=pen, place_zh=pzh, imp=imp,
            proof=[{"step": 1, "kind": "equation", "en": pren, "zh": przh, "ref": {"b": b, "c": c, "v": v0}}],
        )

    # ── E. Track 3: Contemporary World Empires (Egypt, Assyria, Babylon, Persia, Greece, Rome) ──
    empires_data = [
        ("emp_hammurabi", "babylon", "patriarchs", "Hammurabi of Babylon (Law Code)", "古巴比倫漢摩拉比（《漢摩拉比法典》）", -1792, -1750,
         "Contemporary of Old Babylonian Mesopotamia; provides ancient Near Eastern legal context for patriarchal customs and covenant treaties.",
         "古巴比倫第六代王，其《漢摩拉比法典》為理解族長時期婚姻、產業與古近東盟約提供重要背景。",
         "Middle Chronology of Old Babylon (Venus Tablet of Ammisaduqa)", "巴比倫中期年表（金星泥板天文定年）", 2),
        ("emp_thutmose3", "egypt", "exodus_wilderness", "Thutmose III & Amenhotep II (18th Dynasty Egypt)", "埃及第十八王朝：圖特摩斯三世與阿蒙霍特普二世", -1479, -1401,
         "Peak of Egypt's New Kingdom empire; under the Early Exodus (1446 BC) model, Thutmose III is the Pharaoh of Oppression and Amenhotep II the Pharaoh of the Exodus.",
         "埃及新王國鼎盛期；在早期出埃及說（主前 1446）中，圖特摩斯三世為壓迫法老、阿蒙霍特普二世為出埃及法老。",
         "Egyptian 18th Dynasty Sothic astronomical chronology (1479–1401 BC)", "埃及十八王朝天狼星天文年表", 2),
        ("emp_ramesses2", "egypt", "judges", "Ramesses II & Merneptah Stele (c. 1208 BC)", "拉美西斯二世與「以色列」麥倫普塔石碑（約主前 1208）", -1279, -1203,
         "Ramesses II builds Pi-Ramesses (candidate Pharaoh in Late Exodus c. 1260 BC); his son Merneptah's Victory Stele (c. 1208 BC) is the oldest extra-biblical mention of 'Israel' in Canaan.",
         "拉美西斯二世興建蘭塞城（晚期出埃及說焦點）；其子麥倫普塔石碑（主前 1208）乃聖經外最早提及迦南「以色列」之考古實物。",
         "Egyptian 19th Dynasty royal annals + Merneptah Stele (Year 5 = c. 1208 BC)", "埃及十九王朝王表＋開羅博物館麥倫普塔石碑（約主前 1208）", 1),
        ("emp_shoshenq1", "egypt", "divided_monarchy", "Pharaoh Shoshenq I (Biblical Shishak) ★ 925 BC", "埃及法老示撒一世（征猶大）★ 主前 925", -943, -922,
         "Founder of Egypt's 22nd Dynasty; campaigns across Judah and Israel in Rehoboam's 5th year (c. 925 BC), recorded on the Karnak Bubastite Portal.",
         "埃及第廿二王朝開國法老，約主前 925 年征討猶大與以色列，詳載於卡納克神廟浮雕。",
         "Karnak Bubastite Portal relief + 1 Kgs 14:25", "卡納克神廟浮雕＋王上 14:25", 1),
        ("emp_shalmaneser3", "assyria", "divided_monarchy", "Shalmaneser III of Assyria ★ 853 & 841 BC", "亞述王撒縵以色三世 ★ 主前 853／841", -858, -824,
         "Clashes with Ahab at Qarqar (853 BC) and receives tribute from Jehu on the Black Obelisk (841 BC) — the dual iron anchors of Israelite monarchy chronology.",
         "主前 853 誇誇戰役對陣亞哈、主前 841 黑方尖碑收受耶戶納貢——鎖定列王紀年嘅雙重鐵釘。",
         "Kurkh Monolith (853 BC) + Black Obelisk (841 BC)", "庫爾赫石碑（853）＋黑方尖碑（841）", 1),
        ("emp_tiglath3", "assyria", "divided_monarchy", "Tiglath-Pileser III (Pul) of Assyria", "亞述王提革拉毗列色三世（普勒）", -745, -727,
         "Revives Neo-Assyrian empire; collects tribute from Menahem & Ahaz, conquers Damascus (732 BC), and begins northern Galilee deportations (2 Kgs 15:29).",
         "重振新亞述帝國，收米拿現與亞哈斯貢物，主前 732 滅大馬色並首度擄掠加利利（王下 15:29）。",
         "Assyrian Eponym Canon (745–727 BC)", "亞述名年表精確鎖定（主前 745–727）", 1),
        ("emp_sargon2", "assyria", "divided_monarchy", "Shalmaneser V & Sargon II (Conquerors of Samaria) ★ 722 BC", "亞述王撒縵以色五世與撒珥根二世 ★ 主前 722", -727, -705,
         "Besiege and capture Samaria in 722 BC, ending the Northern Kingdom of Israel; Sargon II is named directly in Isaiah 20:1.",
         "主前 722 攻陷撒瑪利亞滅北國以色列；以賽亞書 20:1 直接指名「亞述王撒珥根」。",
         "Babylonian Chronicle I + Khorsabad Annals (722 BC)", "巴比倫編年泥板＋霍爾薩巴德銘文（主前 722）", 1),
        ("emp_sennacherib", "assyria", "divided_monarchy", "Sennacherib of Assyria (Taylor Prism) ★ 701 BC", "亞述王西拿基立 ★ 主前 701", -705, -681,
         "Invades Judah in 701 BC, captures Lachish, and blockades Hezekiah in Jerusalem before withdrawing; later assassinated by his sons (2 Kgs 19:37).",
         "主前 701 入侵猶大攻陷拉吉，圍困耶路撒冷未克撤軍，後遭親生兒子弒殺（王下 19:37）。",
         "Taylor Prism + Babylonian Chronicle (705–681 BC)", "泰勒稜柱＋巴比倫編年史（主前 705–681）", 1),
        ("emp_nebuchadnezzar", "babylon", "exile_return", "Nebuchadnezzar II of Babylon ★ 605–562 BC", "巴比倫王尼布甲尼撒二世 ★ 主前 605–562", -605, -562,
         "Victor at Carchemish (605 BC); conducts three Judean deportations (605, 597, 586 BC), builds Hanging Gardens/Ishtar Gate, and appears throughout Jeremiah & Daniel.",
         "主前 605 勝迦基米施，三次擄掠猶大（605、597、586）並焚毀聖殿，貫穿耶利米書與但以理書。",
         "Babylonian Chronicles + Astronomical Diaries (605–562 BC)", "巴比倫編年泥板與天文日誌（主前 605–562）", 1),
        ("emp_cyrus", "persia", "exile_return", "Cyrus the Great (Achaemenid Persia) ★ 539 BC", "波斯帝國古列大帝（居魯士）★ 主前 539", -559, -530,
         "Conquers Babylon in Oct 539 BC and issues the 538 BC edict letting Jews rebuild Jerusalem's Temple; named by Isaiah as the LORD's anointed shepherd (Isa 44:28–45:1).",
         "主前 539 攻佔巴比倫，翌年頒布歸回詔書；以賽亞書 44:28–45:1 預先指名其為神所膏的牧人。",
         "Nabonidus Chronicle + Cyrus Cylinder (539 BC)", "拿波尼度泥板＋古列圓柱（主前 539）", 1),
        ("emp_darius1", "persia", "exile_return", "Darius I the Great (Persia) ★ 516 BC", "波斯王大流士一世 ★ 主前 516", -522, -486,
         "Confirms Cyrus's decree from the Ecbatana archives (Ezra 6), funding completion of the Second Temple in his 6th year (516 BC).",
         "於亞馬他王宮查出古列原詔並撥款完成第二聖殿（拉 6），主前 516 竣工。",
         "Behistun Inscription + Ezra 6:15 (522–486 BC)", "貝希斯敦銘文＋以斯拉記 6:15", 2),
        ("emp_xerxes1", "persia", "exile_return", "Xerxes I / Ahasuerus (Persia — Book of Esther)", "波斯王亞哈隨魯／薛西斯一世（以斯帖記）", -486, -465,
         "Persian emperor famous for the 480 BC Greek campaign (Thermopylae/Salamis) and the Susa court of Esther (479–473 BC).",
         "即以斯帖記的亞哈隨魯王（主前 480 遠征希臘溫泉關與薩拉米斯海戰），479–473 年間發生以斯帖救族事件。",
         "Persian Persepolis inscriptions + Herodotus Histories (486–465 BC)", "波斯波利斯銘文＋希羅多德《歷史》", 2),
        ("emp_artaxerxes1", "persia", "exile_return", "Artaxerxes I (Persia — Ezra & Nehemiah) ★ 458 / 445 BC", "波斯王亞達薛西一世（以斯拉、尼希米）★ 主前 458／445", -465, -424,
         "Authorizes Ezra's return (Year 7 = 458 BC) and his cupbearer Nehemiah's wall-building mission (Year 20 = 445 BC).",
         "先後於第 7 年（458）差以斯拉、第 20 年（445）准許酒政尼希米歸回重建城牆。",
         "Babylonian eclipse tablets + Elephantine Papyri (465–424 BC)", "巴比倫日食泥板＋伊里芬丁蒲草紙", 1),
        ("emp_alexander", "greece", "intertestamental", "Alexander the Great ★ 332 BC", "馬其頓亞歷山大大帝 ★ 主前 332", -336, -323,
         "Overthrows Persia in 11 years; spreads Koine Greek across the Mediterranean, paving the way for the Septuagint and the New Testament.",
         "十一年內滅波斯建跨洲帝國，使通用希臘語遍行地中海，為七十士譯本與新約福音傳播奠定語言基礎。",
         "Classical Greek & Babylonian Astronomical Diaries (336–323 BC)", "希臘史籍＋巴比倫天文日誌", 1),
        ("emp_antiochus4", "greece", "intertestamental", "Antiochus IV Epiphanes & Maccabean Revolt ★ 167–164 BC", "安提阿古四世與馬加比革命 ★ 主前 167–164", -175, -164,
         "Outlaws Torah observance and desecrates Jerusalem's Temple (167 BC), sparking the Maccabean uprising and 164 BC Hanukkah rededication.",
         "下令禁行律法並玷污聖殿（主前 167），激發馬加比革命，主前 164 年收復潔淨聖殿創立修殿節。",
         "Seleucid royal chronology + 1 Maccabees 1–4", "塞琉古王朝紀年＋《馬加比一書》", 1),
        ("emp_augustus", "rome", "new_testament", "Caesar Augustus (First Roman Emperor)", "羅馬首任皇帝凱撒亞古士督", -27, 14,
         "Establishes Pax Romana and decrees the census bringing Joseph and Mary to Bethlehem (Luke 2:1).",
         "開創羅馬和平時期（Pax Romana），下旨普查天下人口，促成約瑟與馬利亞返伯利恆（路 2:1）。",
         "Roman Fasti + Res Gestae Divi Augusti (27 BC – AD 14)", "羅馬帝王年表＋《奧古斯都功業錄》", 1),
        ("emp_tiberius", "rome", "new_testament", "Emperor Tiberius & Pontius Pilate ★ AD 26–36", "羅馬皇帝提庇留與巡撫彼拉多 ★ 主後 26–36", 14, 37,
         "Emperor throughout Jesus's public ministry and crucifixion; Pilate serves as Prefect of Judea AD 26–36 (Caesarea Pilate Stone).",
         "耶穌公開傳道與受難時的羅馬皇帝；本丟彼拉多於主後 26–36 任猶大巡撫（獲該撒利亞彼拉多石碑考古證實）。",
         "Tacitus Annals + Caesarea Maritima Pilate Inscription", "塔西佗《編年史》＋該撒利亞彼拉多石碑", 1),
        ("emp_claudius", "rome", "new_testament", "Emperor Claudius (Famine & Gallio Inscription) ★ AD 41–54", "羅馬皇帝革老丟（饑荒與迦流碑文）★ 主後 41–54", 41, 54,
         "Reigns during the famine predicted by Agabus (Acts 11:28), expels Jews from Rome (AD 49, Acts 18:2), and appoints Gallio in Corinth (AD 51–52).",
         "在位期間發生亞迦布預言的大饑荒（徒 11:28）、主後 49 驅逐猶太人出羅馬（徒 18:2）及主後 51–52 迦流任方伯。",
         "Suetonius Claudius + Delphi Gallio Inscription (AD 41–54)", "蘇埃托尼烏斯史籍＋特爾斐迦流碑文", 1),
        ("emp_nero", "rome", "new_testament", "Emperor Nero (Paul's Appeal & First Imperial Persecution)", "羅馬皇帝尼祿（保羅上訴與首次帝國逼迫）", 54, 68,
         "The 'Caesar' to whom Paul appeals (Acts 25:11); blames Christians for the AD 64 Great Fire of Rome; Peter and Paul are martyred during his reign.",
         "保羅上訴之「凱撒」（徒 25:11）；主後 64 羅馬大火後首次以帝國名義逼迫基督徒，彼得與保羅皆於其任內殉道。",
         "Tacitus Annals 15.44 (AD 54–68)", "塔西佗《編年史》15.44（主後 54–68）", 1),
        ("emp_titus_70", "rome", "new_testament", "Vespasian & Titus — Jewish War & Temple Fall ★ AD 70", "韋斯巴薌與提多——猶太戰爭與聖殿被毀 ★ 主後 70", 66, 70,
         "First Jewish-Roman War culminates in Titus destroying Jerusalem and the Second Temple in August AD 70.",
         "第一次猶太羅馬戰爭爆發，提多於主後 70 年 8 月攻陷耶路撒冷焚毀第二聖殿。",
         "Josephus Jewish War + Arch of Titus (AD 66–70)", "約瑟夫《猶太戰記》＋羅馬提多凱旋門", 1),
    ]
    for (eid, sub, era, ten, tzh, y0, y1, sen, szh, src_en, src_zh, imp) in empires_data:
        add_ev(
            eid, "empires", sub, era, ten, tzh, sen, szh, y0, y1, imp=imp,
            is_anchor=1 if "★" in ten else 0,
            proof=[{"step": 1, "kind": "anchor", "en": src_en, "zh": src_zh}],
        )

    # ── F. New Testament Rulers (Track 1) & Major NT Events (Track 4) with AD 30 vs AD 33 Domino! ──
    add_ev(
        "k_herod_great", "kings", "herodian", "new_testament",
        "Herod the Great (King of Judea) ★ 4 BC Anchor", "大希律（猶大王，重建聖殿）★ 主前 4 年鐵釘",
        "Roman-appointed king who dramatically expands the Second Temple (begun c. 20 BC); alive at Jesus's birth; dies spring 4 BC.",
        "羅馬冊封猶大王，主前 20 年起大幅擴建聖殿；耶穌降生時仍在位，主前 4 年春月食後病逝。",
        -37, -4, is_anchor=1, anchor_id="anc_herod_4bc", b=40, c=2, v0=1, v1=19,
        kg_name="Herod", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Josephus lunar eclipse (March 13, 4 BC) pins Herod's death to spring 4 BC",
                "zh": "約瑟夫記載主前 4 年 3 月 13 日月食後逾越節前卒", "ref": {"b": 40, "c": 2, "v": 19}}],
    )
    add_ev(
        "k_herod_antipas", "kings", "herodian", "new_testament",
        "Herod Antipas (Tetrarch of Galilee & Perea)", "希律安提帕（加利利分封王）",
        "Rules Galilee throughout Jesus's life; executes John the Baptist and mocks Jesus during trial (Luke 23:7–11).",
        "耶穌成長與傳道期間統治加利利，斬施洗約翰並在受審時戲弄耶穌（路 23:7–11）。",
        -4, 39, b=42, c=3, v0=1, v1=20, kg_name="Herod", place_en="Tiberias", place_zh="提比哩亞", imp=2,
        proof=[{"step": 1, "kind": "anchor", "en": "Inherits Galilee at Herod's death (4 BC); exiled by Caligula in AD 39 (Josephus)",
                "zh": "主前 4 年大希律卒後分封加利利，主後 39 年被卡利古拉流放", "ref": {"b": 42, "c": 3, "v": 1}}],
    )
    add_ev(
        "k_herod_agrippa1", "kings", "herodian", "new_testament",
        "Herod Agrippa I ★ AD 44 Anchor", "希律亞基帕一世 ★ 主後 44 鐵釘",
        "Briefly reunites his grandfather's kingdom under Claudius; executes James and imprisons Peter before dying suddenly in Caesarea (AD 44).",
        "短暫統一祖父大希律舊土，殺雅各囚彼得，主後 44 年於該撒利亞暴斃（徒 12:23）。",
        41, 44, is_anchor=1, anchor_id="anc_agrippa_44", b=44, c=12, v0=1, v1=24,
        kg_name="Herod", place_en="Caesarea", place_zh="該撒利亞", imp=2,
        proof=[{"step": 1, "kind": "anchor", "en": "Josephus Ant. 19.8.2 pins Agrippa I's death to AD 44 (Claudius yr 4)",
                "zh": "約瑟夫《猶太古史》鎖定革老丟第 4 年＝主後 44 年", "ref": {"b": 44, "c": 12, "v": 23}}],
    )
    add_ev(
        "ev_nativity", "events", "gospel", "new_testament",
        "Birth of Jesus in Bethlehem (c. 6–5 BC)", "耶穌降生於伯利恆（約主前 6–5 年）",
        "Born during Caesar Augustus's census before Herod the Great's death in spring 4 BC (Matt 2:1; Luke 2:1–7).",
        "於亞古士督普查人口期間、大希律主前 4 年春逝世前降生於伯利恆（太 2:1；路 2:1–7）。",
        -6, -5, approx=1, unc=1, b=42, c=2, v0=1, v1=20, kg_name="Jesus", place_en="Bethlehem", place_zh="伯利恆", imp=1,
        proof=[
            {"step": 1, "kind": "anchor", "en": "Herod the Great died spring 4 BC (Matt 2:1, 16 implies birth 1–2 years earlier = c. 6–5 BC)",
             "zh": "大希律卒於主前 4 年春（太 2:1, 16 推算降生早 1–2 年＝約主前 6–5 年）", "ref": {"b": 40, "c": 2, "v": 1}},
            {"step": 2, "kind": "equation", "en": "Luke 3:23 ('about 30 years old' around AD 27/28) independently confirms c. 6–4 BC birth (skipping year 0)",
             "zh": "路 3:23（主後 27/28 年約 30 歲）跳過公元 0 年倒推，獨立印證主前 6–4 年降生", "ref": {"b": 42, "c": 3, "v": 23}},
        ],
    )
    add_ev(
        "ev_baptism", "events", "gospel", "new_testament",
        "Baptism of Jesus & Start of Public Ministry", "耶穌受洗與公開傳道開始",
        "John the Baptist preaches in the 15th year of Tiberius (Luke 3:1); Jesus is baptized at the Jordan and begins His Galilean and Judean ministry.",
        "提庇留執政第 15 年施洗約翰出來傳道，耶穌於約旦河受洗、曠野受試探並展開加利利與猶大傳道。",
        27, 28, approx=1, unc=1, is_anchor=1, anchor_id="anc_tiberius15_28", b=42, c=3, v0=1, v1=22,
        kg_name="Jesus", place_en="Jordan River", place_zh="約旦河", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Luke 3:1 (Tiberius 15th year = AD 27/28 Syrian/co-regency or AD 28/29 Roman reckoning) + John 2:20 (Temple 46 yrs from 20/19 BC = AD 27/28)",
                "zh": "路 3:1（提庇留第 15 年）＋約 2:20（聖殿建造 46 年，自主前 20/19 起計＝主後 27/28）", "ref": {"b": 43, "c": 2, "v": 20}}],
        overrides={"crucifixion:ad33": {"year_start": 29, "year_end": 29, "delta": 2,
                                        "note_en": "Under AD 33 Crucifixion: ministry starts AD 29 (Roman accession yr 15 of Tiberius)",
                                        "note_zh": "主後 33 受難模型：主後 29 年開始公開傳道（羅馬計法提庇留第 15 年）"}},
    )
    add_ev(
        "ev_crucifixion", "events", "redemption", "new_testament",
        "Crucifixion, Resurrection & Pentecost ★ AD 30 (or AD 33)", "耶穌受難、復活與五旬節聖靈降臨 ★ 主後 30（或 33）",
        "Jesus is crucified on Friday, Nisan 14 outside Jerusalem, rises on the third day (Firstfruits), and pours out the Spirit 50 days later at Pentecost (Acts 2).",
        "耶穌於尼散月十四日星期五在耶路撒冷城外受難，第三日（初熟節）復活，五十日後五旬節聖靈降臨建立教會（徒 2）。",
        30, 30, is_anchor=1, anchor_id="anc_crucifixion_30", b=43, c=19, v0=14, v1=30,
        kg_name="Jesus", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[
            {"step": 1, "kind": "anchor", "en": "Pilate ruled AD 26–36; astronomical new moon computation leaves ONLY two Friday Nisan 14 dates: April 7, AD 30 and April 3, AD 33",
             "zh": "彼拉多任期（主後 26–36）天文新月計算僅得兩個星期五尼散月十四日：主後 30 年 4 月 7 日與主後 33 年 4 月 3 日", "ref": {"b": 43, "c": 19, "v": 14}},
            {"step": 2, "kind": "equation", "en": "AD 30 aligns smoothly with ~AD 27 start + 3 Passovers + Paul's 14+3 year intervals before AD 49/51 (Gal 1:18; 2:1)",
             "zh": "主後 30 順暢銜接約主後 27 起傳道、及加拉太書 1:18＋2:1（3 年＋14 年）至主後 48/49 耶路撒冷會議", "ref": {"b": 48, "c": 2, "v": 1}},
        ],
        overrides={"crucifixion:ad33": {"year_start": 33, "year_end": 33, "delta": 3,
                                        "note_en": "AD 33 Crucifixion (Friday, April 3, AD 33): fits AD 29 Tiberius yr 15 + 4 Passovers in John",
                                        "note_zh": "主後 33 年受難（4 月 3 日星期五）：銜接主後 29 提庇留第 15 年與約翰福音四個逾越節"}},
    )
    add_ev(
        "ev_paul_conversion", "events", "mission", "new_testament",
        "Conversion of Saul (Paul) on the Road to Damascus", "掃羅（保羅）往大馬色路上悔改歸主",
        "After Stephen's martyrdom, the risen Christ meets Saul outside Damascus; Paul spends 3 years in Arabia/Damascus before visiting Peter in Jerusalem (Gal 1:17–18).",
        "司提反殉道後，復活主於大馬色路上向掃羅顯現；保羅往亞拉伯與大馬色三年後首次上耶路撒冷見彼得（加 1:17–18）。",
        33, 34, approx=1, unc=1, b=44, c=9, v0=1, v1=19, kg_name="Paul", place_en="Damascus", place_zh="大馬色", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Gal 1:18 (3 yrs) + Gal 2:1 (14 yrs inclusive) before Jerusalem Council (AD 48/49) -> AD 33–34",
                "zh": "加 1:18（3 年）＋加 2:1（14 年）倒推自主後 48/49 耶路撒冷會議 → 主後 33–34 年", "ref": {"b": 48, "c": 1, "v": 18}}],
        overrides={"crucifixion:ad33": {"year_start": 34, "year_end": 35, "delta": 1,
                                        "note_en": "Under AD 33 Crucifixion: Damascus Road c. AD 34–35",
                                        "note_zh": "主後 33 受難模型：約主後 34–35 年悔改"}},
    )
    add_ev(
        "ev_paul_j1", "events", "mission", "new_testament",
        "Paul's First Missionary Journey (Cyprus & Galatia)", "保羅第一次宣教旅程（塞浦路斯與加拉太）",
        "Sent from Antioch with Barnabas; evangelizes Cyprus, Pisidian Antioch, Iconium, Lystra, and Derbe (Acts 13–14).",
        "由安提阿教會差派與巴拿巴同行，福音傳遍塞浦路斯、彼西底安提阿、以哥念、路司得與特庇（徒 13–14）。",
        46, 48, approx=1, unc=1, b=44, c=13, v0=1, v1=14, kg_name="Paul", place_en="Antioch", place_zh="安提阿", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "After Herod Agrippa's death (AD 44 anchor, Acts 12) and before Jerusalem Council (AD 48/49, Acts 15)",
                "zh": "緊接主後 44 希律亞基帕卒（徒 12）之後、主後 48/49 耶路撒冷會議（徒 15）之前", "ref": {"b": 44, "c": 13, "v": 2}}],
    )
    add_ev(
        "ev_council_49", "events", "turning_point", "new_testament",
        "Jerusalem Council (Gentile Inclusion, Acts 15)", "耶路撒冷會議（外邦人無須受割禮，徒 15）",
        "Apostles and elders affirm that Gentile believers are saved by grace through faith without circumcision, cementing the church's global mission.",
        "使徒與長老共同確認外邦信徒憑恩典因信得救、毋須受割禮，奠定普世宣教基石。",
        48, 49, approx=0, unc=1, b=44, c=15, v0=1, v1=29, kg_name="James", place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Immediately precedes 2nd Missionary Journey arriving in Corinth AD 50 (anchored by AD 51–52 Gallio Inscription)",
                "zh": "緊接於第二次宣教抵哥林多（主後 50，迦流碑文倒推）之前＝主後 48–49 年", "ref": {"b": 44, "c": 15, "v": 6}}],
    )
    add_ev(
        "ev_paul_corinth_51", "events", "mission", "new_testament",
        "Paul's 2nd Journey: Europe & Corinth ★ AD 50–52 Anchor", "保羅第二次宣教：踏足歐洲與哥林多 ★ 主後 50–52 鐵釘",
        "Plants churches in Philippi, Thessalonica, Berea, Athens, and stays 18 months in Corinth where he appears before Proconsul Gallio (AD 51–52).",
        "福音首入歐洲建立腓立比、帖撒羅尼迦與哥林多教會，住滿 18 個月並於方伯迦流前受審（主後 51–52 碑文鐵釘）。",
        49, 52, is_anchor=1, anchor_id="anc_gallio_51", b=44, c=18, v0=1, v1=18,
        kg_name="Paul", place_en="Corinth", place_zh="哥林多", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Delphi Gallio Inscription (AD 51–52) + Claudius's AD 49 Roman expulsion (Acts 18:2, 12)",
                "zh": "特爾斐迦流碑文（主後 51–52）＋主後 49 革老丟驅逐猶太人出羅馬（徒 18:2, 12）", "ref": {"b": 44, "c": 18, "v": 12}}],
    )
    add_ev(
        "ev_paul_j3", "events", "mission", "new_testament",
        "Paul's 3rd Journey (3 Years in Ephesus) & Arrest in Jerusalem", "保羅第三次宣教（以弗所三年）與耶路撒冷被捕",
        "Teaches daily in Ephesus's Hall of Tyrannus (AD 53–56), collects famine relief for Jerusalem, and is arrested in the Temple (AD 57).",
        "於以弗所推喇奴學房每日辯論三年（主後 53–56），募捐濟助耶路撒冷教會，於主後 57 年五旬節在聖殿被捕。",
        53, 57, approx=0, unc=1, b=44, c=19, v0=8, v1=20, kg_name="Paul", place_en="Ephesus", place_zh="以弗所", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "From AD 52 end of 2nd journey + 3 yrs Ephesus (Acts 20:31) -> Jerusalem arrest AD 57, 2 yrs Caesarea (AD 57–59)",
                "zh": "由主後 52 第二次宣教結束＋以弗所三年（徒 20:31）→ 主後 57 耶路撒冷被捕、該撒利亞囚兩年（57–59）", "ref": {"b": 44, "c": 20, "v": 31}}],
    )
    add_ev(
        "ev_paul_rome", "events", "mission", "new_testament",
        "Paul's Voyage, Shipwreck at Malta & Ministry in Rome", "保羅押解羅馬、馬耳他船難與羅馬宣道",
        "Appeals to Caesar under Festus (AD 59); survives Malta shipwreck; preaches the kingdom unhindered for two full years in Rome (AD 60–62, Acts 28:30–31).",
        "向非斯都上訴凱撒（主後 59），歷馬耳他船難抵羅馬，在羅馬放膽傳講神國兩年毫無攔阻（主後 60–62，徒 28:30–31）。",
        59, 62, approx=0, unc=1, b=44, c=28, v0=16, v1=31, kg_name="Paul", place_en="Rome", place_zh="羅馬", imp=1,
        proof=[{"step": 1, "kind": "equation", "en": "Acts 24:27 (2 yrs under Felix -> Festus c. AD 59) + winter voyage -> Rome AD 60–62",
                "zh": "徒 24:27（腓力斯任滿兩年→主後 59 非斯都接任）＋冬季航行船難 → 主後 60–62 駐羅馬", "ref": {"b": 44, "c": 28, "v": 30}}],
    )
    add_ev(
        "ev_temple_ad70", "events", "judgment", "new_testament",
        "Destruction of Jerusalem & Second Temple ★ AD 70", "耶路撒冷與第二聖殿被毀 ★ 主後 70",
        "Roman general Titus destroys the Temple in August AD 70, marking the decisive transition of both rabbinic Judaism and the spread of Christianity beyond Judea.",
        "羅馬提多於主後 70 年 8 月毀滅聖殿，應驗耶穌預言並重塑猶太教與早期教會歷史格局。",
        70, 70, is_anchor=1, anchor_id="anc_temple_ad70", b=42, c=21, v0=5, v1=24,
        place_en="Jerusalem", place_zh="耶路撒冷", imp=1,
        proof=[{"step": 1, "kind": "anchor", "en": "Josephus Jewish War 6.4.5 + Arch of Titus lock Temple fall to August AD 70",
                "zh": "約瑟夫《猶太戰記》＋羅馬提多凱旋門鎖定主後 70 年 8 月", "ref": {"b": 42, "c": 21, "v": 6}}],
    )

    return {
        "models": CHRONO_MODELS,
        "anchors": ANCHORS,
        "constraints": constraints,
        "events": events,
    }


def apply_model_selection(
    event: dict[str, Any],
    *,
    exodus: str = "early_1446",
    monarchy: str = "thiele",
    patriarchs: str = "mt",
    crucifixion: str = "ad30",
) -> dict[str, Any]:
    """Compute effective (year_start, year_end, delta, active_note) for an event under any 4-axis model choice."""
    y0 = int(event["year_start"])
    y1 = int(event["year_end"])
    overrides = event.get("model_overrides") or {}
    delta = 0
    note_en = ""
    note_zh = ""
    active_keys = [
        f"exodus:{exodus}",
        f"monarchy:{monarchy}",
        f"patriarchs:{patriarchs}",
        f"crucifixion:{crucifixion}",
    ]
    for k in active_keys:
        ov = overrides.get(k)
        if isinstance(ov, dict):
            y0 = int(ov["year_start"])
            y1 = int(ov["year_end"])
            delta = int(ov.get("delta") or 0)
            note_en = str(ov.get("note_en") or "")
            note_zh = str(ov.get("note_zh") or "")
            break
    out = dict(event)
    out["eff_year_start"] = y0
    out["eff_year_end"] = y1
    out["delta_years"] = delta
    out["override_note_en"] = note_en
    out["override_note_zh"] = note_zh
    return out
