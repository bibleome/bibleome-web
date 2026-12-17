"""Model-agnostic prompt compiler translating Visual DNA into deterministic art directives."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Optional

from .schema import (
    CharacterClass,
    CharacterSpec,
    ContourWeight,
    EraStratum,
    GarmentTextureCode,
    HeadOrientation,
    HeightTier,
    HemlineLength,
    SpineAngle,
    StrokeGeometry,
    VisualDNA,
)
from .validator import validate_character, validate_frame_cast

STYLE_PRESETS: dict[str, dict[str, str]] = {
    "style1_fine_contour_line": {
        "name": "Style 1 · Fine Contour Ink Line",
        "medium": "Ultra-minimalist continuous fine black ink contour line drawing on warm pale cream cotton paper (#f3efe4)",
        "rendering_rules": "Pure thin single-weight crisp ink lines ONLY. Zero gray shading, zero cross-hatching, zero watercolor wash, zero solid black fills.",
    },
    "style2_woodcut_bw": {
        "name": "Style 2 · Stark 2-Tone Woodcut",
        "medium": "Ultra-minimalist 2-tone linocut / woodblock print in solid pitch-black ink and stark warm ivory paper (#f2ede0)",
        "rendering_rules": "Strictly 2 tones ONLY (solid black and ivory). Zero gray midtones, zero soft gradients, bold geometric carved silhouettes.",
    },
    "style3_soft_graphite": {
        "name": "Style 3 · Soft Graphite Whisper",
        "medium": "Ultra-minimalist delicate silver-gray graphite pencil study on textured cold-press pale paper (#f4f1ea)",
        "rendering_rules": "Airy light pencil strokes with feathery edges dissolving into 75%+ untouched pale paper. No heavy pitch-black fills.",
    },
    "style4_zen_sumie": {
        "name": "Style 4 · Minimalist Zen Sumi-e",
        "medium": "Ultra-minimalist Zen sumi-e dry-brush ink wash on warm pale rice paper (#f0ece1)",
        "rendering_rules": "3 to 5 bold dry-brush flying-white ink sweeps and vast misty emptiness. No Western religious illustration clichés, no red seal stamps.",
    },
}

MODEL_ADAPTERS: dict[str, dict[str, Any]] = {
    "universal": {
        "aspect_flag": "16:9 widescreen",
        "supports_negative_section": True,
        "notes": "Clean structured positive + negative constraints compatible with any T2I/multimodal model.",
    },
    "nano_banana": {
        "aspect_flag": "16:9 widescreen aspect ratio",
        "supports_negative_section": True,
        "notes": "Explicit narrative + strict negative constraints tuned for Gemini / Nano Banana.",
    },
    "flux": {
        "aspect_flag": "16:9 widescreen, aspect_ratio=16:9",
        "supports_negative_section": False,
        "notes": "Flux works best with declarative affirmative phrasing rather than negative-prompt blocks.",
    },
    "imagen": {
        "aspect_flag": "16:9 widescreen",
        "supports_negative_section": True,
        "notes": "High adherence to spatial/proportion cues and material paper descriptions.",
    },
    "sdxl": {
        "aspect_flag": "1344x756 (16:9)",
        "supports_negative_section": True,
        "notes": "Separated positive prompt and negative prompt token list.",
    },
}

HEIGHT_PHRASES = {
    HeightTier.DIMINUTIVE: "markedly short stature, lower eye-line than surrounding adults",
    HeightTier.SHORT: "compact short stature",
    HeightTier.AVERAGE: "natural average adult height",
    HeightTier.TALL: "notably tall frame rising a full head and shoulders above companions",
    HeightTier.TOWERING_GIANT: "massive towering giant scale dominating the vertical frame",
}

STROKE_PHRASES = {
    StrokeGeometry.CONTINUOUS_ARC: "smooth unbroken flowing contour arcs conveying inner stillness",
    StrokeGeometry.ANGULAR_DECISIVE: "decisive angular strokes and crisp directional creases conveying urgency",
    StrokeGeometry.TREMULOUS_BROKEN: "delicate slightly broken contour lines conveying inward sorrow or strain",
    StrokeGeometry.BRISTLED_UNRULY: "slightly bristled broken outer contour ticks suggesting coarse hair/untamed texture without solid dark fills",
    StrokeGeometry.GEOMETRIC_WEAVE: "clean repeating geometric hatch marks strictly confined to textile weave or armor scales",
}

WEIGHT_PHRASES = {
    ContourWeight.HAIRLINE_DELICATE: "hairline delicate ink weight",
    ContourWeight.MEDIUM_EVEN: "consistent medium fine-pen ink weight",
    ContourWeight.ROUGH_BRISTLE: "raw unpolished dry-pen edge",
    ContourWeight.BOLD_GEOMETRIC: "bold high-contrast carved contour weight",
}

SPINE_PHRASES = {
    SpineAngle.UPRIGHT_STILL: "calm upright vertical spine",
    SpineAngle.FORWARD_KINETIC: "kinetic forward-leaning stride",
    SpineAngle.BOWED_PENITENT: "deeply bowed penitent posture",
    SpineAngle.HUNCHED_TRAVELER: "slightly stooped tireless traveler spine",
    SpineAngle.SEATED_TRIANGLE: "grounded seated triangular silhouette on the floor",
    SpineAngle.KNEELING_LOW: "low kneeling posture close to the ground line",
    SpineAngle.CROUCHING_WATCHFUL: "tense half-crouching watchful stance",
    SpineAngle.TURNED_AWAY_STUBBORN: "stubbornly turned-away curved back",
}

HEAD_PHRASES = {
    HeadOrientation.PROFILE_LEFT: "strict side-profile facing left, facial contour only with zero detailed eyes",
    HeadOrientation.PROFILE_RIGHT: "strict side-profile facing right, facial contour only with zero detailed eyes",
    HeadOrientation.THREE_QUARTER_AWAY: "three-quarter view angled away from camera, minimal jaw/nose contour only",
    HeadOrientation.BOWED_DOWN: "head bowed low so facial features remain naturally hidden",
    HeadOrientation.BACK_TURNED: "seen from behind, no face visible",
    HeadOrientation.OBSCURED_VEIL_OR_ARM: "face veiled or obscured by raised forearm, zero facial symmetry",
}

ERA_PHRASES = {
    EraStratum.PATRIARCHAL_NOMAD: "Bronze Age nomadic patriarch wrap and simple head-cord",
    EraStratum.EGYPT_WILDERNESS: "Exodus-era unadorned desert traveler cloak",
    EraStratum.JUDGES_WARRIOR: "Iron Age I highland warrior/judge tunic with leather strap",
    EraStratum.MONARCHY_COURT: "Iron Age II Israelite royal or fugitive tunic",
    EraStratum.PROPHET_ASCETIC: "austere prophet mantle with rough unadorned drape",
    EraStratum.EXILE_SCRIBE: "exilic / Persian-era layered court or scribal garment",
    EraStratum.NT_GALILEAN_WORKER: "1st-century Galilean fisherman/artisan working tunic",
    EraStratum.NT_PHARISEE_SCRIBE: "1st-century Judean scribal/Pharisaic layered long robe",
    EraStratum.NT_ROMAN_OFFICIAL: "1st-century Roman-era official tunic and mantle",
}

HEMLINE_PHRASES = {
    HemlineLength.KNEE_TIED: "tunic tied up at knee height showing bare calves and feet",
    HemlineLength.MID_CALF: "practical mid-calf hemline",
    HemlineLength.ANKLE_DRAPED: "full ankle-length draped hemline",
}

TEXTURE_PHRASES = {
    GarmentTextureCode.PLAIN_UNADORNED: "plain unadorned cloth contour",
    GarmentTextureCode.WOVEN_GEOMETRIC_HEM: "distinct geometric diamond/stripe weave pattern along shoulder and hem",
    GarmentTextureCode.ROUGH_CAMEL_HAIR: "coarse uneven camel-hair outer contour",
    GarmentTextureCode.SCALED_BRONZE_ARMOR: "clean geometric overlapping scale-armor lines on torso",
    GarmentTextureCode.LAYERED_SCRIBE_FOLDS: "structured vertical scribal fold lines",
    GarmentTextureCode.COARSE_SACKCLOTH: "stark angular sackcloth drape",
}

GLOBAL_ANTI_TEXTBOOK_NEGATIVE = [
    "symmetrical front-facing portrait",
    "detailed eyes or eye highlights",
    "generic identical Sunday-school beard and white robe",
    "glossy Hollywood movie still",
    "halo glow or fantasy magic rays",
    "cartoon or anime big-head proportions",
    "text, letters, captions, borders, frames, watermarks",
]

_BOOK_ABBRS = (
    "Gen|Exo|Lev|Num|Deu|Jos|Jdg|Rut|1Sa|2Sa|1Ki|2Ki|1Ch|2Ch|Ezr|Neh|Est|Job|"
    "Psa|Pro|Ecc|Isa|Jer|Lam|Eze|Dan|Hos|Joe|Amo|Oba|Jon|Mic|Nah|Hab|Zep|Hag|"
    "Zec|Mal|Mat|Mar|Luk|Jhn|Act|Rom|1Co|2Co|Gal|Eph|Phi|Col|1Th|2Th|1Ti|2Ti|"
    "Tit|Phm|Heb|Jas|1Pe|2Pe|1Jn|2Jn|3Jn|Jud|Rev"
)

# Tokens stripped in blind_names mode so no image model or intermediate LLM can rely on memorized Bible imagery
_BLIND_PROPER_NOUN_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(rf"\(\s*(?:{_BOOK_ABBRS})\s+\d+[^)]*\)"), ""),
    (re.compile(rf"(?:,\s*|\b)(?:{_BOOK_ABBRS})\s+\d+(?::\d+(?:[-–]\d+)?)?(?:\s*;\s*\d+(?::\d+(?:[-–]\d+)?)?)*"), ""),
    (re.compile(r"\b(?:David|Saul|Goliath|Esau|Jacob|Samson|Moses|Joseph|Zacchaeus|John the Baptist|John|Elijah|Elisha|Peter|Paul|Martha|Mary of Bethany|Mary|Ruth|Jeremiah|Nicodemus|Abraham|Abram|Isaac|Aaron|Solomon|Samuel|Joshua|Caleb|Daniel|Esther|Mordecai|Jonah|Job|Pharaoh|Pilate|Herod|Absalom|Bathsheba|Jezebel|Ahab|Gideon|Noah|Adam|Eve|Jesus|Christ|Lazarus|Jonathan|Joab|Naomi|Boaz|Leah|Rachel|Sarah|Rebekah|Miriam|Hannah|Deborah|Nehemiah|Ezra|Judas|Cain|Abel|Eli|Laban)\b", re.I), "the figure"),
    (re.compile(r"\b(?:Israelite|Judean|Galilean|Pharisaic|Pharisee|Philistine|Moabite|Nazirite|Egyptian|Babylonian|Assyrian|Aramean|Persian|Canaanite|Edomite|Midianite)\b", re.I), "ancient eastern Mediterranean"),
    (re.compile(r"\b(?:En-gedi|Horeb|Valley of Elah|Elah|Peniel|Sinai|Jordan|Dothan|Bethlehem|Jerusalem|Gilboa|Galilee|Roman|Egypt|Israel|Babylon|Nazareth|Rome|Midian|Canaan|Nineveh|Hebron|Carmel|Gaza|Dagon|Endor|Paddan|Damascus|Samaria|Shiloh|Shushan|Susa)\b", re.I), "ancient Mediterranean"),
]

FORBIDDEN_BLIND_TOKENS = [
    "David", "Saul", "Goliath", "Esau", "Jacob", "Samson", "Moses", "Joseph",
    "Zacchaeus", "John the Baptist", "Elijah", "Peter", "Paul", "Martha",
    "Mary", "Ruth", "Jeremiah", "Nicodemus", "Nazirite", "Pharisee", "Pharisaic",
    "Israelite", "Philistine", "Sinai", "En-gedi", "Galilee", "Jordan",
    "Bethlehem", "Jerusalem",
]

# CP_G7: Biblical idioms, famous metaphors, and plot-giveaway nouns stripped in deidiomatize mode
_DEIDIOMATIZE_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"height of six cubits and a span", re.I), "colossal figure filling 88% of vertical frame height"),
    (re.compile(r"spear shaft like a weaver's beam|weaver beam spear|thick vertical weaver-beam spear", re.I), "straight cylindrical wooden pole with shaft thickness 3x wrist width"),
    (re.compile(r"minimal bronze helmet silhouette without face detail", re.I), "smooth dome-shaped ancient Near Eastern bronze skullcap helmet with zero crest, zero plume, and zero Greco-Roman cheek-plates"),
    (re.compile(r"from his shoulders upward[^|;.]*", re.I), "notably tall adult standing a head higher than typical figures"),
    (re.compile(r"garment of camel's hair and a leather belt around his waist|camel-hair outer contour|leather belt and camel mantle|ragged-edge mantle", re.I), "sleeveless rough coarse-wool tunic with frayed uneven outer edges and a wide dark horizontal waist strap"),
    (re.compile(r"seven locks of unshorn[^|;.]*|seven [^|;.]*locks[^|;.]*", re.I), "seven distinct parallel braided hair plaits hanging down the upper back"),
    (re.compile(r"palms braced outward against stone pillar edge", re.I), "standing calmly with arms relaxed naturally at sides"),
    (re.compile(r"put a veil over his face after descending[^|;.]*", re.I), "plain rectangular cloth draped smoothly across the front of the head leaving an uncluttered blank outline"),
    (re.compile(r"ornate long-sleeved / patterned robe of distinction|ornate woven robe", re.I), "long-sleeved full-length tunic with repeating geometric diamond-and-stripe band lines on cuffs and hem"),
    (re.compile(r"all his body like a hairy cloak\s*;?\s*skillful hunter,\s*a man of the open field", re.I), "outer contour of arms, calves, and hair drawn with short bristled broken ink ticks"),
    (re.compile(r"smooth-skinned man dwelling in tents\s*;?\s*limped upon his hip after[^|;.]*", re.I), "smooth unbroken contour lines with weight shifted slightly onto a thin wooden walking stick"),
    (re.compile(r"small in stature,\s*climbed up into a sycamore tree to see", re.I), "markedly short adult crouching calmly on a thick bare horizontal tree branch"),
    (re.compile(r"sycamore bough|sycamore branch", re.I), "forked bare broad-leaf tree branch"),
    (re.compile(r"youthful,\s*ruddy/light-framed and agile", re.I), "agile slender young adult"),
    (re.compile(r"wore a garment of hair,\s*with a belt of leather about his waist|prophet mantle", re.I), "coarse-edged sleeveless outer wrap tied with a leather waist strap"),
    (re.compile(r"shepherd staff|desert staff", re.I), "plain straight wooden walking stick"),
    (re.compile(r"cut robe corner|royal robe hem", re.I), "outer cloak with small square notch missing at lower hem"),
    (re.compile(r"royal crown|iron-age royal crown", re.I), "simple thin three-point metal headband outline with zero jewels"),
    (re.compile(r"royal sash", re.I), "wide woven waist sash"),
    (re.compile(r"rolled epistle scroll", re.I), "small rolled parchment cylinder"),
    (re.compile(r"prison wrist chain", re.I), "delicate three-link metal cuff cord draping from one wrist"),
    (re.compile(r"fisherman/artisan|fisherman", re.I), "dock/boat laborer"),
    (re.compile(r"fishing net edge", re.I), "small corner of square-mesh woven rope net"),
    (re.compile(r"barley gleaning sheaf|barley stalks", re.I), "four thin wild dried grain stalks"),
    (re.compile(r"wooden yoke", re.I), "plain straight horizontal wooden shoulder bar"),
    (re.compile(r"prophet", re.I), "austere elder"),
    (re.compile(r"sackcloth drape", re.I), "coarse angular rough-woven drape"),
    (re.compile(r"sackcloth", re.I), "coarse dark woven hemp cloth"),
    (re.compile(r"camel['’]?s?[\s-]hair|camel\s+mantle", re.I), "coarse rough-woven wool"),
    (re.compile(r"shepherd", re.I), "pastoral field-herder"),
    (re.compile(r"prison(?:er)?", re.I), "captive"),
    (re.compile(r"stone\s+pillar", re.I), "tall carved limestone column"),
    (re.compile(r"unshorn", re.I), "long uncut"),
    (re.compile(r"barley", re.I), "dried wild grain"),
    (re.compile(r"sycamore", re.I), "broad-leaf tree"),
    (re.compile(r"epistle", re.I), "rolled parchment letter"),
    (re.compile(r"ruddy", re.I), "sun-weathered"),
]

FORBIDDEN_IDIOM_TOKENS = [
    "six cubits", "weaver's beam", "weaver beam", "camel's hair", "camel mantle",
    "unshorn", "sycamore", "epistle", "prison", "prophet", "barley",
    "shepherd", "sackcloth", "stone pillar", "ruddy",
]


def sanitize_blind_text(text: str) -> str:
    """Remove character names, demonyms, geography, and scripture refs for true double-blind testing."""
    out = text
    for pat, repl in _BLIND_PROPER_NOUN_MAP:
        out = pat.sub(repl, out)
    # Clean residual phrases like "smaller ... than the figure or the figure"
    out = re.sub(r"than the figure(?:\s+or\s+the figure)*", "compared to larger adult figures", out, flags=re.I)
    out = re.sub(r"above seated the figure", "above a seated companion", out, flags=re.I)
    out = re.sub(r"beside older brothers", "with youthful slender build", out, flags=re.I)
    out = re.sub(r"\s{2,}", " ", out).strip(" ,;|")
    return out


def sanitize_deidiomatized_text(text: str) -> str:
    """CP_G7: Strip biblical idioms, famous metaphors, and plot giveaways into pure geometry."""
    out = sanitize_blind_text(text)
    for pat, repl in _DEIDIOMATIZE_RULES:
        out = pat.sub(repl, out)
    out = re.sub(r"\s{2,}", " ", out).strip(" ,;|")
    return out


def assert_prompt_is_name_blind(prompt: str) -> None:
    """CP_G6: Deterministically fail if any biblical name or book ref leaks into a blind prompt."""
    low = prompt.lower()
    leaks = [tok for tok in FORBIDDEN_BLIND_TOKENS if re.search(r"\b" + re.escape(tok.lower()) + r"\b", low)]
    if re.search(rf"\b(?:{_BOOK_ABBRS})\s+\d+", prompt):
        leaks.append("scripture_citation")
    if leaks:
        raise AssertionError(f"CP_G6 blind-name leak detected: {leaks}")


def assert_prompt_is_deidiomatized(prompt: str) -> None:
    """CP_G7: Deterministically fail if any biblical idiom or plot cue leaks into prompt."""
    assert_prompt_is_name_blind(prompt)
    low = prompt.lower()
    leaks = [tok for tok in FORBIDDEN_IDIOM_TOKENS if tok.lower() in low]
    if leaks:
        raise AssertionError(f"CP_G7 biblical idiom/plot leak detected: {leaks}")


def _render_character_clause(
    spec: CharacterSpec,
    stage_id: Optional[str] = None,
    position_hint: str = "",
    blind_names: bool = True,
    deidiomatize: bool = False,
    subject_label: str = "Figure A",
) -> str:
    dna: VisualDNA = spec.resolve_dna(stage_id)
    bp = dna.body_proportion
    lt = dna.line_temperament
    ps = dna.posture_silhouette
    gc = dna.era_garment_cut

    clean_fn = sanitize_deidiomatized_text if deidiomatize else (sanitize_blind_text if blind_names else (lambda s: s))

    parts: list[str] = []
    pos = f"{position_hint}: " if position_hint else ""
    display_name = subject_label if (blind_names or deidiomatize) else spec.canonical_en
    if spec.character_class == CharacterClass.CLASS_3_BACKGROUND_ANONYMOUS:
        parts.append(
            f"{pos}Anonymous background figure ({display_name}) rendered strictly as minimal secondary contour without facial features or props"
        )
    else:
        parts.append(
            f"{pos}{display_name} ({bp.age_stage.value.replace('_', ' ')}, {bp.build.value.replace('_', ' ')}, {HEIGHT_PHRASES[bp.height_tier]})"
        )

    if bp.horizontal_scale_cue:
        parts.append(f"scale cue: {clean_fn(bp.horizontal_scale_cue)}")

    parts.append(
        f"posture: {SPINE_PHRASES[ps.spine_angle]}, {HEAD_PHRASES[ps.head_orientation]}"
        + (f", hand gesture: {clean_fn(ps.hand_signature)}" if ps.hand_signature else "")
    )
    garment_str = (
        f"garment: {ERA_PHRASES[gc.era_stratum]}, {HEMLINE_PHRASES[gc.hemline_length]}, {TEXTURE_PHRASES[gc.texture_code]}"
        + (f", headwear/hair: {gc.headwear_or_hair}" if gc.headwear_or_hair != "unadorned_minimal" else "")
        + (f", belt: {gc.belt_or_strap}" if gc.belt_or_strap != "none" else "")
    )
    parts.append(clean_fn(garment_str))
    parts.append(
        f"line quality: {WEIGHT_PHRASES[lt.contour_weight]}, {STROKE_PHRASES[lt.stroke_geometry]}"
    )

    if spec.character_class == CharacterClass.CLASS_1_EXPLICIT_APPEARANCE and spec.explicit_physical_basis:
        facts = clean_fn("; ".join(spec.explicit_physical_basis))
        if blind_names or deidiomatize:
            parts.append(f"explicit geometric physical traits ONLY: {facts}")
        else:
            parts.append(f"scriptural physical facts ONLY: {facts}")

    if dna.canonical_anchors:
        anc_str = "; ".join(
            f"{clean_fn(a.name.replace('_', ' '))} ({clean_fn(a.visual_instruction)})"
            for a in dna.canonical_anchors
        )
        parts.append(f"key visual object(s): {anc_str}" if (blind_names or deidiomatize) else f"canonical anchor(s): {anc_str}")

    clause = " | ".join(parts)
    return clean_fn(clause)


@dataclass
class CompiledPrompt:
    model_target: str
    style_id: str
    positive_prompt: str
    negative_prompt: str
    distinctness_passed: bool
    warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_target": self.model_target,
            "style_id": self.style_id,
            "positive_prompt": self.positive_prompt,
            "negative_prompt": self.negative_prompt,
            "distinctness_passed": self.distinctness_passed,
            "warnings": self.warnings,
        }


def compile_scene(
    cast: list[tuple[CharacterSpec, Optional[str], str]],
    setting_description: str,
    style_id: str = "style1_fine_contour_line",
    model_target: str = "universal",
    strict_distinctness: bool = True,
    blind_names: bool = True,
    deidiomatize: bool = True,
) -> CompiledPrompt:
    """Compile a validated multi-character (or solo) scene for any image model."""
    if style_id not in STYLE_PRESETS:
        raise KeyError(f"Unknown style_id '{style_id}'. Valid: {list(STYLE_PRESETS.keys())}")
    if model_target not in MODEL_ADAPTERS:
        raise KeyError(f"Unknown model_target '{model_target}'. Valid: {list(MODEL_ADAPTERS.keys())}")

    warnings: list[str] = []
    for spec, _, _ in cast:
        rep = validate_character(spec)
        if not rep.passed:
            msgs = "; ".join(i.message for i in rep.issues if i.severity == "ERROR")
            raise ValueError(f"Character '{spec.char_key}' failed guardrails: {msgs}")

    pair_reports = validate_frame_cast([(s, st) for s, st, _ in cast])
    failed_pairs = [r for r in pair_reports if not r.passed]
    if failed_pairs:
        detail = "; ".join(
            f"{r.char_a} vs {r.char_b} only differs in {r.diff_dimensions}" for r in failed_pairs
        )
        if strict_distinctness:
            raise ValueError(f"CP_G3 same-frame distinctness check failed: {detail}")
        warnings.append(detail)

    style = STYLE_PRESETS[style_id]
    adapter = MODEL_ADAPTERS[model_target]
    min_neg = max((s.resolve_dna(st).line_temperament.min_negative_space_pct for s, st, _ in cast), default=80)

    char_blocks = [
        f"- [{idx}] {_render_character_clause(spec, stage_id=st, position_hint=pos, blind_names=blind_names, deidiomatize=deidiomatize, subject_label=f'Figure {chr(64 + idx)}')}"
        for idx, (spec, st, pos) in enumerate(cast, 1)
    ]

    clean_setting = (
        sanitize_deidiomatized_text(setting_description)
        if deidiomatize
        else (sanitize_blind_text(setting_description) if blind_names else setting_description)
    )

    separation_rule = ""
    if len(cast) >= 2:
        separation_rule = (
            "\nPairwise Separation Lock: Keep each character visually unmistakable from the others "
            "by strictly preserving their distinct height ratio, hemline/garment cut, spine angle, and line stroke temperament."
        )

    affirmative_anti_textbook = (
        "All faces must remain de-featured minimal contours in profile, bowed, or three-quarter-away orientation "
        "without detailed eyes or symmetrical front portraits."
    )

    lines = [
        f"Format: {adapter['aspect_flag']}",
        f"Style Medium: {style['medium']}",
        f"Rendering Discipline: {style['rendering_rules']} Reserve at least {min_neg}% untouched clean negative space.",
        f"Scene Setting: {clean_setting}",
        "Characters (governed by Visual DNA):",
        *char_blocks,
    ]
    if separation_rule:
        lines.append(separation_rule.strip())
    if not adapter["supports_negative_section"]:
        lines.append(f"Visual Restraint: {affirmative_anti_textbook} Strictly no text, labels, borders, or modern clothing.")

    positive_prompt = "\n".join(lines)
    if deidiomatize:
        assert_prompt_is_deidiomatized(positive_prompt)
    elif blind_names:
        assert_prompt_is_name_blind(positive_prompt)
    negative_prompt = ", ".join(GLOBAL_ANTI_TEXTBOOK_NEGATIVE) if adapter["supports_negative_section"] else ""

    return CompiledPrompt(
        model_target=model_target,
        style_id=style_id,
        positive_prompt=positive_prompt,
        negative_prompt=negative_prompt,
        distinctness_passed=not failed_pairs,
        warnings=warnings,
    )
