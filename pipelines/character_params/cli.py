"""CLI entrypoint for Bibleome Character Parameters engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .compiler import MODEL_ADAPTERS, STYLE_PRESETS, compile_scene
from .registry import DEFAULT_DATA_PATH, CharacterRegistry
from .schema import CharacterClass
from .validator import validate_frame_cast


def _parse_cast_item(token: str) -> tuple[str, str | None, str]:
    # Format: char_key[:stage_id][@position_hint]
    pos = ""
    if "@" in token:
        token, pos = token.split("@", 1)
    if ":" in token:
        ck, st = token.split(":", 1)
        return ck, st, pos
    return token, None, pos


def cmd_stats(reg: CharacterRegistry) -> int:
    all_specs = reg.all()
    counts = {c.value: len(reg.by_class(c)) for c in CharacterClass}
    stages = sum(len(s.life_stage_variants) for s in all_specs)
    print(json.dumps({"total": len(all_specs), "by_class": counts, "life_stages": stages}, ensure_ascii=False, indent=2))
    return 0


def cmd_validate(reg: CharacterRegistry) -> int:
    reports = reg.validate_all()
    failed = 0
    for k, rep in reports.items():
        if not rep.passed:
            failed += 1
            for iss in rep.issues:
                print(f"[FAIL] {iss.guard} {k}: {iss.message}", file=sys.stderr)
    print(f"Validated {len(reports)} characters: {len(reports) - failed} PASS, {failed} FAIL")
    return 1 if failed else 0


def cmd_check_frame(reg: CharacterRegistry, cast_tokens: list[str], min_diff: int) -> int:
    cast = []
    for tok in cast_tokens:
        ck, st, _ = _parse_cast_item(tok)
        cast.append((reg.get(ck), st))
    pairs = validate_frame_cast(cast, min_diff_dims=min_diff)
    failed = [p for p in pairs if not p.passed]
    out = [
        {
            "pair": f"{p.char_a} vs {p.char_b}",
            "passed": p.passed,
            "diff_count": len(p.diff_dimensions),
            "diff_dimensions": p.diff_dimensions,
            "same_dimensions": p.same_dimensions,
        }
        for p in pairs
    ]
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 1 if failed else 0


def cmd_compile(
    reg: CharacterRegistry,
    cast_tokens: list[str],
    setting: str,
    style_id: str,
    model_target: str,
    blind_names: bool = True,
) -> int:
    cast = []
    for tok in cast_tokens:
        ck, st, pos = _parse_cast_item(tok)
        cast.append((reg.get(ck), st, pos))
    compiled = compile_scene(
        cast,
        setting_description=setting,
        style_id=style_id,
        model_target=model_target,
        blind_names=blind_names,
    )
    print(json.dumps(compiled.to_dict(), ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Bibleome Character Parameters CLI")
    ap.add_argument("--registry", default=str(DEFAULT_DATA_PATH), help="Path to character registry JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stats", help="Show registry coverage by Class 1/2/3")
    sub.add_parser("validate", help="Run CP_G1/CP_G2/CP_G4 guardrails on all characters")

    p_cf = sub.add_parser("check-frame", help="Check CP_G3 pairwise distinctness for a same-frame cast")
    p_cf.add_argument("--cast", nargs="+", required=True, help="e.g. esau jacob OR david:fugitive_cave saul")
    p_cf.add_argument("--min-diff", type=int, default=2)

    p_co = sub.add_parser("compile", help="Compile model-agnostic prompt from Visual DNA")
    p_co.add_argument("--cast", nargs="+", required=True, help="e.g. peter@left paul@right")
    p_co.add_argument("--setting", required=True, help="Scene setting description")
    p_co.add_argument("--style", default="style1_fine_contour_line", choices=list(STYLE_PRESETS.keys()))
    p_co.add_argument("--model", default="universal", choices=list(MODEL_ADAPTERS.keys()))
    p_co.add_argument("--show-names", action="store_true", help="Include canonical names (default is strict blind_names=True)")

    p_ex = sub.add_parser("export-schema", help="Export JSON Schema file")
    p_ex.add_argument("--out", required=True)

    args = ap.parse_args()
    if args.cmd == "export-schema":
        out = CharacterRegistry.write_schema(args.out)
        print(f"Schema written to {out}")
        return 0

    reg = CharacterRegistry.from_json(Path(args.registry))
    if args.cmd == "stats":
        return cmd_stats(reg)
    if args.cmd == "validate":
        return cmd_validate(reg)
    if args.cmd == "check-frame":
        return cmd_check_frame(reg, args.cast, args.min_diff)
    if args.cmd == "compile":
        return cmd_compile(reg, args.cast, args.setting, args.style, args.model, blind_names=not args.show_names)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
