"""Project 173 (bibleome visual_params): Artifacts, Realia, Topography, and Visions parameter engine."""

from .schema import (
    EXTENDED_VISUAL_DOMAINS,
    ArtifactBlueprintSpec,
    ExtendedVisualSpec,
    MaterialLineCode,
    RealiaTopographySpec,
    SpatialPerspective,
    VisionApocalypticSpec,
    VisualDomain,
    export_visual_json_schema,
)
from .validator import (
    VisualValidationIssue,
    VisualValidationReport,
    validate_artifact,
    validate_extended_spec,
    validate_realia_topography,
    validate_vision,
)
from .compiler import (
    CompiledVisualPrompt,
    compile_artifact_prompt,
    compile_combined_scene,
    compile_extended_prompt,
    compile_realia_prompt,
    compile_vision_prompt,
)

__all__ = [
    "VisualDomain",
    "EXTENDED_VISUAL_DOMAINS",
    "MaterialLineCode",
    "SpatialPerspective",
    "ArtifactBlueprintSpec",
    "RealiaTopographySpec",
    "VisionApocalypticSpec",
    "ExtendedVisualSpec",
    "export_visual_json_schema",
    "VisualValidationIssue",
    "VisualValidationReport",
    "validate_artifact",
    "validate_realia_topography",
    "validate_vision",
    "validate_extended_spec",
    "CompiledVisualPrompt",
    "compile_artifact_prompt",
    "compile_realia_prompt",
    "compile_vision_prompt",
    "compile_extended_prompt",
    "compile_combined_scene",
]
