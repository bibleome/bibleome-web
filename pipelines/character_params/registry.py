"""Registry loader/saver and schema exporter for Bibleome character parameters."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from .schema import CharacterClass, CharacterSpec, export_json_schema
from .validator import ValidationReport, validate_character

DEFAULT_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "seed_characters.json"


class CharacterRegistry:
    def __init__(self, specs: Optional[dict[str, CharacterSpec]] = None) -> None:
        self._specs: dict[str, CharacterSpec] = specs or {}

    @classmethod
    def from_json(cls, path: Path | str = DEFAULT_DATA_PATH) -> "CharacterRegistry":
        p = Path(path)
        raw = json.loads(p.read_text(encoding="utf-8"))
        chars = raw.get("characters", raw) if isinstance(raw, dict) else raw
        specs: dict[str, CharacterSpec] = {}
        for item in chars:
            spec = CharacterSpec.from_dict(item)
            if spec.char_key in specs:
                raise ValueError(f"Duplicate char_key '{spec.char_key}' in {p}")
            specs[spec.char_key] = spec
        return cls(specs)

    def to_json(self, path: Path | str) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "1.0.0",
            "character_count": len(self._specs),
            "characters": [self._specs[k].to_dict() for k in sorted(self._specs)],
        }
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def get(self, char_key: str) -> CharacterSpec:
        if char_key not in self._specs:
            raise KeyError(f"Character '{char_key}' not found in registry.")
        return self._specs[char_key]

    def all(self) -> list[CharacterSpec]:
        return [self._specs[k] for k in sorted(self._specs)]

    def by_class(self, char_class: CharacterClass) -> list[CharacterSpec]:
        return [s for s in self.all() if s.character_class == char_class]

    def validate_all(self) -> dict[str, ValidationReport]:
        return {k: validate_character(s) for k, s in sorted(self._specs.items())}

    @staticmethod
    def write_schema(path: Path | str) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(export_json_schema(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return p
