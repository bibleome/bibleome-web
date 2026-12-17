"""Unified 4-domain VisualParamsResolver for Project 172 (Characters + Artifacts + Realia + Topography + Visions)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional

from character_params.registry import CharacterRegistry
from .compiler import CompiledVisualPrompt, compile_combined_scene
from .schema import (
    EXTENDED_VISUAL_DOMAINS,
    ArtifactBlueprintSpec,
    ExtendedVisualSpec,
    RealiaTopographySpec,
    VisionApocalypticSpec,
    VisualDomain,
)

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class VisualParamsResolver:
    """Resolve passage metadata (kg_nodes, realia atom_ids, refs, keywords) into 4-domain visual specs."""

    def __init__(self, data_dir: Path | str = DEFAULT_DATA_DIR) -> None:
        self.data_dir = Path(data_dir)
        self.chars = CharacterRegistry.from_json(self.data_dir / "all_characters_3054.json")
        self.chars_by_nid = {s.kg_node_id: s for s in self.chars.all() if s.kg_node_id}

        bundle = json.loads((self.data_dir / "bible_visual_params_all.json").read_text(encoding="utf-8"))
        self.artifacts = {d["item_key"]: ArtifactBlueprintSpec.from_dict(d) for d in bundle["artifacts"]}
        self.daily_realia = {d["item_key"]: RealiaTopographySpec.from_dict(d) for d in bundle["daily_realia"]}
        self.realia_by_atom = {s.historical_realia_id: s for s in self.daily_realia.values() if s.historical_realia_id}
        self.topography = {d["item_key"]: RealiaTopographySpec.from_dict(d) for d in bundle["topography_templates"]}
        self.place_to_topo: dict[str, str] = bundle.get("place_to_topography_map", {})
        self.visions = {d["item_key"]: VisionApocalypticSpec.from_dict(d) for d in bundle["visions"]}
        self.extended: dict[str, dict[str, ExtendedVisualSpec]] = {}
        for dom in EXTENDED_VISUAL_DOMAINS:
            key = dom.value
            self.extended[key] = {d["item_key"]: ExtendedVisualSpec.from_dict(d) for d in bundle.get(key, [])}

        # O(1) pre-tagged 5,883-passage visual index (Project 173 VP10) for OIA Batch & Project 172
        pmap_path = self.data_dir / "passage_visual_map_5883.json"
        if pmap_path.exists():
            pmap_raw = json.loads(pmap_path.read_text(encoding="utf-8"))
            self.passage_visual_map: dict[str, dict[str, Any]] = pmap_raw.get("passages", {})
        else:
            self.passage_visual_map = {}

    @staticmethod
    def _ref_matches(ref_query: str, refs: list[str]) -> bool:
        q = ref_query.strip().lower()
        if not q:
            return False
        # Match book + chapter prefix, e.g. "Isa 6" matches "Isa 6:1-8"
        m = re.match(r"^([1-3]?\s*[a-z]{2,4})\s+(\d+)", q)
        if not m:
            return any(q in r.lower() for r in refs)
        q_bk = m.group(1).replace(" ", "")
        q_ch = m.group(2)
        for r in refs:
            rm = re.match(r"^([1-3]?\s*[a-z]{2,4})\s+(\d+)", r.strip().lower())
            if rm and rm.group(1).replace(" ", "") == q_bk and rm.group(2) == q_ch:
                return True
        return False

    def resolve_passage(
        self,
        *,
        scripture_ref: str = "",
        person_node_ids: Optional[list[str]] = None,
        place_node_ids: Optional[list[str]] = None,
        realia_atom_ids: Optional[list[str]] = None,
        keywords: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        matched_chars = [self.chars_by_nid[nid] for nid in (person_node_ids or []) if nid in self.chars_by_nid][:3]

        matched_artifacts = [
            sp for sp in self.artifacts.values() if self._ref_matches(scripture_ref, sp.scripture_refs)
        ]
        if keywords and not matched_artifacts:
            kw_low = " ".join(keywords).lower()
            for sp in self.artifacts.values():
                if sp.canonical_en.lower() in kw_low or sp.item_key.replace("_", " ") in kw_low:
                    matched_artifacts.append(sp)

        matched_realia = [self.realia_by_atom[aid] for aid in (realia_atom_ids or []) if aid in self.realia_by_atom]
        if not matched_realia and scripture_ref:
            matched_realia = [
                sp for sp in self.daily_realia.values() if self._ref_matches(scripture_ref, sp.scripture_refs)
            ]

        matched_topo = None
        for pnid in (place_node_ids or []):
            tkey = self.place_to_topo.get(pnid)
            if tkey and tkey in self.topography:
                matched_topo = self.topography[tkey]
                break

        matched_visions = [
            sp for sp in self.visions.values() if self._ref_matches(scripture_ref, sp.scripture_refs)
        ]

        kw_low = " ".join(keywords or []).lower()
        matched_extended: dict[str, list[ExtendedVisualSpec]] = {}
        for dom_key, pool in self.extended.items():
            hits: list[ExtendedVisualSpec] = []
            for sp in pool.values():
                if scripture_ref and self._ref_matches(scripture_ref, sp.scripture_refs):
                    hits.append(sp)
                elif kw_low and (sp.canonical_en.lower() in kw_low or sp.item_key.replace("_", " ") in kw_low or sp.sub_category.replace("_", " ") in kw_low):
                    hits.append(sp)
            if hits:
                matched_extended[dom_key] = hits[:2]

        return {
            "characters": matched_chars,
            "artifacts": matched_artifacts[:2],
            "daily_realia": matched_realia[:3],
            "topography": matched_topo,
            "vision": matched_visions[0] if matched_visions else None,
            "extended": matched_extended,
        }

    def resolve_by_passage_id(self, passage_id: int | str) -> dict[str, Any]:
        """O(1) 14-domain lookup (Project 171 characters + Project 173 all 13 visual/directing domains) for OIA Batch & Project 172."""
        entry = self.passage_visual_map.get(str(passage_id))
        if not entry:
            raise KeyError(f"passage_id={passage_id} not found in passage_visual_map_5883.json")

        tags: dict[str, list[str]] = entry.get("tags", {})
        matched_chars = [self.chars_by_nid[nid] for nid in entry.get("persons", []) if nid in self.chars_by_nid][:3]
        matched_artifacts = [self.artifacts[k] for k in tags.get("artifact_architecture", []) if k in self.artifacts][:2]
        matched_realia = [self.daily_realia[k] for k in tags.get("daily_realia", []) if k in self.daily_realia][:3]
        topo_keys = [k for k in tags.get("topography_template", []) if k in self.topography]
        matched_topo = self.topography[topo_keys[0]] if topo_keys else None
        vis_keys = [k for k in tags.get("vision_apocalyptic", []) if k in self.visions]
        matched_vision = self.visions[vis_keys[0]] if vis_keys else None

        matched_extended: dict[str, list[ExtendedVisualSpec]] = {}
        for dom in EXTENDED_VISUAL_DOMAINS:
            dk = dom.value
            pool = self.extended.get(dk, {})
            hits = [pool[k] for k in tags.get(dk, []) if k in pool]
            if hits:
                matched_extended[dk] = hits

        return {
            "passage_id": int(passage_id),
            "ref_en": entry.get("ref_en", ""),
            "ref_zh": entry.get("ref_zh", ""),
            "characters": matched_chars,
            "artifacts": matched_artifacts,
            "daily_realia": matched_realia,
            "topography": matched_topo,
            "vision": matched_vision,
            "extended": matched_extended,
        }

    def compile_for_passage_id(
        self,
        passage_id: int | str,
        *,
        setting_action: str = "quietly positioned within the ancient setting",
        style_id: str = "style1_fine_contour_line",
        model_target: str = "universal",
        blind_names: bool = True,
    ) -> CompiledVisualPrompt:
        """One-line 14-domain blind prompt compilation by passage_id for OIA Batch & Project 172."""
        resolved = self.resolve_by_passage_id(passage_id)
        cast = [(c, None, "quietly present") for c in resolved["characters"]]
        # Prioritize visual-impact extended domains for the image prompt (costume, lighting, gesture, miracle, fauna, crowd, genre)
        priority_doms = (
            "era_costumes",
            "lighting_atmosphere",
            "gestures_rituals",
            "miracles_fx",
            "fauna_flora",
            "crowds_formations",
            "genre_cinematography",
        )
        ext_flat: list[ExtendedVisualSpec] = []
        for dk in priority_doms:
            hits = resolved["extended"].get(dk, [])
            if hits:
                ext_flat.append(hits[0])
        return compile_combined_scene(
            cast=cast if cast else None,
            artifacts=resolved["artifacts"],
            realia=resolved["daily_realia"],
            topography=resolved["topography"],
            vision=resolved["vision"],
            extended_specs=ext_flat[:5] if ext_flat else None,
            setting_action=setting_action,
            style_id=style_id,
            model_target=model_target,
            blind_names=blind_names,
        )

    def compile_for_passage(
        self,
        *,
        scripture_ref: str = "",
        person_node_ids: Optional[list[str]] = None,
        place_node_ids: Optional[list[str]] = None,
        realia_atom_ids: Optional[list[str]] = None,
        keywords: Optional[list[str]] = None,
        setting_action: str = "quietly positioned within the ancient setting",
        style_id: str = "style1_fine_contour_line",
        model_target: str = "universal",
        blind_names: bool = True,
    ) -> CompiledVisualPrompt:
        resolved = self.resolve_passage(
            scripture_ref=scripture_ref,
            person_node_ids=person_node_ids,
            place_node_ids=place_node_ids,
            realia_atom_ids=realia_atom_ids,
            keywords=keywords,
        )
        cast = [(c, None, "quietly present") for c in resolved["characters"]]
        ext_flat: list[ExtendedVisualSpec] = []
        for dom_hits in resolved.get("extended", {}).values():
            ext_flat.extend(dom_hits[:1])
        return compile_combined_scene(
            cast=cast if cast else None,
            artifacts=resolved["artifacts"],
            realia=resolved["daily_realia"],
            topography=resolved["topography"],
            vision=resolved["vision"],
            extended_specs=ext_flat[:4] if ext_flat else None,
            setting_action=setting_action,
            style_id=style_id,
            model_target=model_target,
            blind_names=blind_names,
        )
