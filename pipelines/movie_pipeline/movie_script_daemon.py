#!/usr/bin/env python3
"""Project 172 MV2/MV3: Smart Idle-Window Local-LLM Script Daemon (WorkerHost).

Polls PrimaryHost bibleome for completed OIA v10 passages missing from passage_story_scripts
(or queued by run_batch_en2zh.py Post-OIA hook), waits cleanly whenever WorkerHost :18080
is serving OIA STAGE2 (/slots is_processing=True), and generates EN -> zh-HK Cantonese
colloquial voice-only (no music) scripts using local qwen4-35b-a3b ONLY (NO Grok).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
sys.path.insert(0, str(ROOT))

from movie_pipeline.story_script_gen import (
    get_dynamic_backfill_pids,
    is_local_llm_idle,
    process_passage,
)
from visual_params.resolver import VisualParamsResolver


GOLDEN_REFS = [
    (1, 1, 1), (1, 6, 14), (2, 14, 21), (9, 17, 40), (9, 24, 1),
    (11, 4, 11), (19, 23, 1), (23, 6, 1), (27, 7, 9), (40, 26, 26),
]


def main() -> int:
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Starting Bibleome Movie Local-LLM Idle-Window Script Daemon (NO Grok, Voice-Only)...", flush=True)
    resolver = VisualParamsResolver(DATA_DIR)
    exp = json.loads((DATA_DIR / "passages_5883_export.json").read_text(encoding="utf-8"))
    by_id = {int(p["passage_id"]): p for p in exp["passages"]}
    golden_pids: list[int] = []
    for bno, ch, v in GOLDEN_REFS:
        hit = next((p for p in exp["passages"] if p["book_no"] == bno and p["chapter"] == ch and p["v_start"] <= v <= p["v_end"]), None)
        if hit:
            golden_pids.append(int(hit["passage_id"]))

    while True:
        try:
            if not is_local_llm_idle():
                time.sleep(8)
                continue
            pending = get_dynamic_backfill_pids(by_id)
            if not pending:
                print(f"[{time.strftime('%H:%M:%S')}] All completed OIA passages processed; sleeping 60s...", flush=True)
                time.sleep(60)
                continue
            # Prioritize any un-processed golden passages first
            pending_set = set(pending)
            pid = next((g for g in golden_pids if g in pending_set), pending[0])
            r = process_passage(resolver, by_id[pid], write_db=True)
            print(f"[{time.strftime('%H:%M:%S')}] [DAEMON rem={len(pending)-1}] {r}", flush=True)
            time.sleep(3)
        except KeyboardInterrupt:
            print("Daemon stopped cleanly.", flush=True)
            return 0
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] [DAEMON WARN] {e}", file=sys.stderr, flush=True)
            time.sleep(15)


if __name__ == "__main__":
    raise SystemExit(main())
