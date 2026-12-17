"""Stage 5B (Task 3597): Independent Grok Anti-Cliché & Anti-Smuggling Blind Critic for Public Wiki Admission (0% GPU)."""
from __future__ import annotations

from typing import Any

from .config import GROK_MODEL, call_grok, extract_json_object
from .synthesizer import _format_dossier_for_prompt


def run_blind_critic(
    dossier: dict[str, Any],
    answer_markdown: str,
    *,
    model: str = GROK_MODEL,
    timeout: int = 120,
) -> dict[str, Any]:
    """Audit generated answer against locked dossier for pretraining smuggling or sermon clichés."""
    dossier_txt = _format_dossier_for_prompt(dossier)
    prompt = f"""You are a strict, skeptical biblical methodology referee auditing a closed-book Q&A response.

Compare the GENERATED ANSWER against the LOCKED EVIDENCE DOSSIER below.
Grade on 4 strict criteria:
1. `direct_answer` (true/false): Does the opening thesis directly answer the user's question?
2. `no_smuggling` (true/false): Are all substantive claims genuinely grounded in the dossier (not smuggled from pretraining memory)?
3. `no_sermon_cliche` (true/false): Is it free of empty devotional platitudes or partisan sectarian verdicts?
4. `unique_data_insight` (true/false): Does it surface specific quantitative/cross-layer findings (PMI, clusters, realia, opposite pairs, or verified DOIs) that a bare LLM would miss?

Return ONLY valid JSON:
{{
  "score": 1-5,
  "wiki_ready": true/false,
  "direct_answer": true/false,
  "no_smuggling": true/false,
  "no_sermon_cliche": true/false,
  "unique_data_insight": true/false,
  "flagged_sentences": ["list any smuggled or cliché sentence, or empty list"],
  "verdict": "1-2 concise sentences summarizing audit result"
}}

{dossier_txt}

## GENERATED ANSWER TO AUDIT
{answer_markdown}
"""
    raw = call_grok(prompt, model=model, timeout=timeout, reasoning_effort="low")
    obj = extract_json_object(raw)
    obj["score"] = max(1, min(5, int(obj.get("score") or 3)))
    obj["wiki_ready"] = bool(obj.get("wiki_ready") and obj["score"] >= 4)
    return obj
