"""Deterministic guardrails VP_G1–VP_G5 for Artifacts, Realia, Topography, and Visions."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from .schema import (
    EXTENDED_VISUAL_DOMAINS,
    ArtifactBlueprintSpec,
    ExtendedVisualSpec,
    RealiaTopographySpec,
    VisionApocalypticSpec,
    VisualDomain,
)

_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_FORBIDDEN_THEOPHANY_RE = re.compile(
    r"\b(old man with white beard|anthropomorphic god|human face of god|glowing face of god|"
    r"bearded god|halo glow|winged baby|cherub baby)\b",
    re.I,
)
_FORBIDDEN_FANTASY_RE = re.compile(
    r"\b(video game monster|3d fantasy|laser beam|neon glow|bloody gore|anime|sci-fi|"
    r"cgi explosion|cinematic lens flare)\b",
    re.I,
)
_FORBIDDEN_ANACHRONISM_POS_RE = re.compile(
    r"\b(hardcover book|aladdin lamp|nine-branch menorah|medieval knight|cartoon ark|"
    r"giraffe head|renaissance cathedral dome)\b",
    re.I,
)


@dataclass
class VisualValidationIssue:
    guard: str
    severity: str
    item_key: str
    message: str


@dataclass
class VisualValidationReport:
    passed: bool
    issues: list[VisualValidationIssue] = field(default_factory=list)


def _check_zero_cjk(item_key: str, d: dict[str, Any], issues: list[VisualValidationIssue]) -> None:
    for k, v in d.items():
        if k.endswith("_zh"):
            continue
        if _CJK_RE.search(json.dumps(v, ensure_ascii=False)):
            issues.append(
                VisualValidationIssue(
                    guard="VP_G5",
                    severity="ERROR",
                    item_key=item_key,
                    message=f"Non-*_zh machine parameter field '{k}' contains CJK characters.",
                )
            )


def validate_artifact(spec: ArtifactBlueprintSpec) -> VisualValidationReport:
    issues: list[VisualValidationIssue] = []
    _check_zero_cjk(spec.item_key, spec.to_dict(), issues)

    if not spec.scripture_refs and not spec.historical_realia_id:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, "Artifact requires scripture_refs or historical_realia_id."))
    if not spec.anti_anachronism_locks:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, "Artifact requires non-empty anti_anachronism_locks."))
    if spec.min_negative_space_pct < 70:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, f"min_negative_space_pct={spec.min_negative_space_pct} < 70."))
    if not spec.geometry_ratio.strip() or not spec.human_scale_reference.strip():
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, "Artifact requires geometry_ratio and human_scale_reference."))

    pos_blob = " ".join(
        [spec.geometry_ratio, spec.human_scale_reference] + [c.visual_instruction for c in spec.canonical_components]
    )
    m = _FORBIDDEN_ANACHRONISM_POS_RE.search(pos_blob)
    if m:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, f"Forbidden anachronism in positive instruction: '{m.group(0)}'"))

    return VisualValidationReport(passed=not any(i.severity == "ERROR" for i in issues), issues=issues)


def validate_realia_topography(spec: RealiaTopographySpec) -> VisualValidationReport:
    issues: list[VisualValidationIssue] = []
    _check_zero_cjk(spec.item_key, spec.to_dict(), issues)

    if spec.domain not in (VisualDomain.DAILY_REALIA, VisualDomain.TOPOGRAPHY_TEMPLATE):
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, f"Invalid domain '{spec.domain}' for RealiaTopographySpec."))
    if not spec.scripture_refs and not spec.historical_realia_id and spec.domain == VisualDomain.DAILY_REALIA:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, "Daily realia requires scripture_refs or historical_realia_id."))
    if not spec.anti_anachronism_locks:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, "Requires non-empty anti_anachronism_locks."))
    if spec.min_negative_space_pct < 70:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, f"min_negative_space_pct={spec.min_negative_space_pct} < 70."))

    pos_blob = f"{spec.silhouette_geometry} {spec.scale_reference}"
    m = _FORBIDDEN_ANACHRONISM_POS_RE.search(pos_blob)
    if m:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, f"Forbidden anachronism in positive instruction: '{m.group(0)}'"))

    return VisualValidationReport(passed=not any(i.severity == "ERROR" for i in issues), issues=issues)


def validate_vision(spec: VisionApocalypticSpec) -> VisualValidationReport:
    issues: list[VisualValidationIssue] = []
    _check_zero_cjk(spec.item_key, spec.to_dict(), issues)

    if not spec.scripture_refs:
        issues.append(VisualValidationIssue("VP_G1", "ERROR", spec.item_key, "Vision requires scripture_refs."))
    if not spec.theophany_void_lock:
        issues.append(VisualValidationIssue("VP_G1", "ERROR", spec.item_key, "theophany_void_lock must remain True for all biblical visions."))
    if spec.min_negative_space_pct < 82:
        issues.append(VisualValidationIssue("VP_G1", "ERROR", spec.item_key, f"Vision min_negative_space_pct={spec.min_negative_space_pct} < 82."))
    if not spec.symbolic_seal_geometry:
        issues.append(VisualValidationIssue("VP_G2", "ERROR", spec.item_key, "symbolic_seal_geometry must remain True (anti-fantasy-monster lock)."))
    if not spec.vision_frame_boundary.strip() or not spec.earthly_witness_posture.strip():
        issues.append(VisualValidationIssue("VP_G3", "ERROR", spec.item_key, "Vision requires vision_frame_boundary and earthly_witness_posture."))
    if not spec.anti_fantasy_locks:
        issues.append(VisualValidationIssue("VP_G2", "ERROR", spec.item_key, "Vision requires non-empty anti_fantasy_locks."))

    pos_blob = " ".join(
        [spec.vision_frame_boundary, spec.earthly_witness_posture] + [e.visual_instruction for e in spec.symbolic_elements]
    )
    mt = _FORBIDDEN_THEOPHANY_RE.search(pos_blob)
    if mt:
        issues.append(VisualValidationIssue("VP_G1", "ERROR", spec.item_key, f"Forbidden divine anthropomorphism: '{mt.group(0)}'"))
    mf = _FORBIDDEN_FANTASY_RE.search(pos_blob)
    if mf:
        issues.append(VisualValidationIssue("VP_G2", "ERROR", spec.item_key, f"Forbidden fantasy monster/VFX cue: '{mf.group(0)}'"))

    return VisualValidationReport(passed=not any(i.severity == "ERROR" for i in issues), issues=issues)


def validate_extended_spec(spec: ExtendedVisualSpec) -> VisualValidationReport:
    """Validate any of the 9 extended visual/directing/spatial/audio dimensions against VP_G1-VP_G5."""
    issues: list[VisualValidationIssue] = []
    _check_zero_cjk(spec.item_key, spec.to_dict(), issues)

    if spec.domain not in EXTENDED_VISUAL_DOMAINS:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, f"Invalid extended domain '{spec.domain}'."))
    if not spec.scripture_refs:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, "Extended spec requires non-empty scripture_refs."))
    if not spec.anti_anachronism_locks:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, "Extended spec requires non-empty anti_anachronism_locks."))
    if not spec.visual_directive.strip() or not spec.composition_scale_cue.strip():
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, "Extended spec requires visual_directive and composition_scale_cue."))
    if not spec.parameters:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, "Extended spec requires structured parameters dict."))
    if spec.min_negative_space_pct < 70:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, f"min_negative_space_pct={spec.min_negative_space_pct} < 70."))

    pos_blob = f"{spec.visual_directive} {spec.composition_scale_cue} {json.dumps(spec.parameters, ensure_ascii=False)}"
    mt = _FORBIDDEN_THEOPHANY_RE.search(pos_blob)
    if mt:
        issues.append(VisualValidationIssue("VP_G1", "ERROR", spec.item_key, f"Forbidden divine anthropomorphism: '{mt.group(0)}'"))
    mf = _FORBIDDEN_FANTASY_RE.search(pos_blob)
    if mf:
        issues.append(VisualValidationIssue("VP_G2", "ERROR", spec.item_key, f"Forbidden fantasy/VFX cue: '{mf.group(0)}'"))
    ma = _FORBIDDEN_ANACHRONISM_POS_RE.search(pos_blob)
    if ma:
        issues.append(VisualValidationIssue("VP_G4", "ERROR", spec.item_key, f"Forbidden anachronism in positive instruction: '{ma.group(0)}'"))

    return VisualValidationReport(passed=not any(i.severity == "ERROR" for i in issues), issues=issues)
