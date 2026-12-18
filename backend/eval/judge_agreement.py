"""Human check of the LLM judge on 10 questions: store human scores and measure agreement."""

from __future__ import annotations

import json
from statistics import mean

from app import config

AUDIT = config.RESULTS_DIR / "judge_audit.json"
HUMAN = config.RESULTS_DIR / "judge_audit_human.json"


def _agreement(pairs: list[tuple[int, int]]) -> dict:
    if not pairs:
        return {"n": 0}
    diffs = [abs(a - b) for a, b in pairs]
    return {
        "n": len(pairs),
        "exact": round(sum(d == 0 for d in diffs) / len(pairs), 3),
        "within_1": round(sum(d <= 1 for d in diffs) / len(pairs), 3),
        "mae": round(mean(diffs), 3),
    }


def save_human_scores(scores: list[dict]) -> dict:
    audit = json.loads(AUDIT.read_text())
    by_key = {(s["id"], s["version"]): s for s in scores}
    corr, faith, rows = [], [], []
    for item in audit["items"]:
        h = by_key.get((item["id"], item["version"]))
        if not h:
            continue
        corr.append((item["judge"]["correctness"], h["correctness"]))
        if item["judge"].get("faithfulness") is not None and h.get("faithfulness") is not None:
            faith.append((item["judge"]["faithfulness"], h["faithfulness"]))
        rows.append({"id": item["id"], "version": item["version"], "judge": item["judge"], "human": h})
    out = {"rows": rows, "correctness": _agreement(corr), "faithfulness": _agreement(faith)}
    HUMAN.write_text(json.dumps(out, indent=1))
    return out
