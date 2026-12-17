"""Project 172 MV1 (Task 3623): Deterministic 4-tier production router consuming Project 173 passage_visual_tags."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any


class RouteTier(str, Enum):
    STORY = "story"
    VISION = "vision"
    POETIC_VISUAL = "poetic_visual"
    SKIP_NON_NATIVE = "skip_non_narrative"


@dataclass
class RouteDecision:
    passage_id: int
    route_tier: RouteTier
    shot_budget: tuple[int, int]  # (min_shots, max_shots)
    reason: str
    genre_key: str


_SKIP_TITLE_RE = re.compile(
    r"(家譜|後代名單|官吏|官長名單|數點人數|支派名單|地界劃分|條例|律例|獻祭條例|潔淨條例|"
    r"genealogy|descendants of|officials|census|list of|allotment|boundaries|laws for|regulations)",
    re.I,
)
_LIST_BODY_RE = re.compile(r"(生了.+生了.+生了|的兒子是.+的兒子是|官長.+管理|begat.+begat|became the father of.+became the father of)", re.I)

# Known pure administrative / roster / boundary chapters in historical books
_ADMIN_ROSTER_CHAPTERS: set[tuple[int, int]] = {
    (1, 5), (1, 10), (1, 36),
    (4, 1), (4, 2), (4, 3), (4, 4), (4, 7), (4, 26), (4, 33), (4, 34),
    (6, 13), (6, 15), (6, 16), (6, 17), (6, 18), (6, 19), (6, 21),
    (11, 4),  # 1 Kings 4 Solomon's 12 district officers
    (13, 1), (13, 2), (13, 3), (13, 4), (13, 5), (13, 6), (13, 7), (13, 8), (13, 9),
    (13, 23), (13, 24), (13, 25), (13, 26), (13, 27),
    (15, 2), (15, 8), (15, 10),
    (16, 7), (16, 10), (16, 11), (16, 12),
}


def classify_passage_route(
    passage_id: int,
    *,
    book_no: int,
    chapter: int,
    v_start: int = 1,
    v_end: int = 1,
    title_zh: str = "",
    title_en: str = "",
    zh_text: str = "",
    en_text: str = "",
    tags_by_domain: dict[str, list[str]] | None = None,
) -> RouteDecision:
    """Classify a passage into 4 production tiers directly from Project 173 passage_visual_tags + hard roster guards."""
    tags = tags_by_domain or {}
    genres = tags.get("genre_cinematography", [])
    genre_key = genres[0] if genres else "genre_historical_3shot"
    visions = tags.get("vision_apocalyptic", [])

    # 1. Vision tier (44 apocalyptic / theophany passages locked to VP_G1-VP_G3)
    if visions or genre_key == "genre_apocalyptic_split_horizon":
        return RouteDecision(
            passage_id=passage_id,
            route_tier=RouteTier.VISION,
            shot_budget=(5, 7),
            reason=f"vision_apocalyptic={visions[:2] or [genre_key]}",
            genre_key=genre_key,
        )

    # 2. Hard non-narrative skip guard (genealogies, administrative rosters like 1Ki 4:11-13, census, Levitical law codes)
    if (
        genre_key == "genre_genealogy_law_infographic"
        or (book_no, chapter) in _ADMIN_ROSTER_CHAPTERS
        or _SKIP_TITLE_RE.search(title_zh)
        or _SKIP_TITLE_RE.search(title_en)
        or _LIST_BODY_RE.search(zh_text)
        or _LIST_BODY_RE.search(en_text)
    ):
        # Allow true narrative chapters inside Leviticus/Deuteronomy only if explicit dramatic event (e.g. Lev 10 Nadab & Abihu)
        if not (book_no == 3 and chapter == 10):
            return RouteDecision(
                passage_id=passage_id,
                route_tier=RouteTier.SKIP_NON_NATIVE,
                shot_budget=(0, 0),
                reason=f"non_narrative_roster_or_law ({genre_key})",
                genre_key=genre_key,
            )

    # 3. Poetic / Wisdom / Prophetic Oracle / Epistolary conceptual visual (3-4 minimalist symbolic shots)
    if genre_key in (
        "genre_psalm_lament_void",
        "genre_psalm_praise_ascent",
        "genre_proverbs_diptych",
        "genre_prophetic_oracle_court",
        "genre_epistle_scribe_city",
        "genre_epistle_conceptual_diagram",
    ):
        return RouteDecision(
            passage_id=passage_id,
            route_tier=RouteTier.POETIC_VISUAL,
            shot_budget=(3, 4),
            reason=f"poetic_or_epistolary ({genre_key})",
            genre_key=genre_key,
        )

    # 4. Story tier (Historical narrative, patriarchal journey, battle deliverance, Gospel miracle, parable, passion)
    return RouteDecision(
        passage_id=passage_id,
        route_tier=RouteTier.STORY,
        shot_budget=(6, 8),
        reason=f"narrative_story ({genre_key})",
        genre_key=genre_key,
    )
