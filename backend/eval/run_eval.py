"""Evaluate V1 (LLM alone), V2 (AskAgent) and V3 (AskAgent + ReAct) on the 30-question test set.

Usage (from backend/):
    python -m eval.run_eval                 # run everything (cached runs are reused)
    python -m eval.run_eval --versions v2   # one version
    python -m eval.run_eval --rejudge       # re-run only the judge
Outputs in eval/results/: runs_<v>.jsonl, details.json, summary.json, judge_audit.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from statistics import mean

from app import config
from app.agents import graph as agent_graph
from app.agents.baseline import run_llm_only
from app.rag import retriever

from .judge import judge

TESTSET = config.EVAL_DIR / "testset.json"
VERSIONS = ("v1", "v2", "v3")
LABELS = {"v1": "V1 LLM alone", "v2": "V2 AskAgent", "v3": "V3 AskAgent + ReAct"}


def load_testset() -> list[dict]:
    items = json.loads(TESTSET.read_text())
    assert len(items) >= 30, f"test set has {len(items)} questions, need 30"
    return items


def _runs_path(v: str):
    return config.RESULTS_DIR / f"runs_{v}.jsonl"


def _load_runs(v: str) -> dict[str, dict]:
    p = _runs_path(v)
    if not p.exists():
        return {}
    return {r["id"]: r for r in map(json.loads, p.read_text().splitlines()) if r.get("result")}


def run_version(v: str, items: list[dict], workers: int) -> dict[str, dict]:
    done = _load_runs(v)
    todo = [it for it in items if it["id"] not in done]
    print(f"[{v}] {len(done)} cached, {len(todo)} to run")

    def one(it: dict) -> dict:
        try:
            res = run_llm_only(it["question"]) if v == "v1" else agent_graph.run(it["question"], v)
            return {"id": it["id"], "result": res}
        except Exception as exc:  # keep going; failed items are retried on the next invocation
            return {"id": it["id"], "error": f"{type(exc).__name__}: {exc}"}

    with ThreadPoolExecutor(max_workers=workers) as pool, open(_runs_path(v), "a") as f:
        for rec in pool.map(one, todo):
            f.write(json.dumps(rec, default=str) + "\n")
            f.flush()
            status = "ERR " + rec["error"][:80] if "error" in rec else f"{rec['result']['latency_s']}s"
            print(f"  [{v}] {rec['id']}: {status}")
            if "result" in rec:
                done[rec["id"]] = rec
    return done


# ------------------------------------------------------------- metrics
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def value_found(answer: str, expected) -> bool | None:
    """Programmatic check of a tool result in the final answer."""
    if expected is None:
        return None
    a = answer.lower()
    if isinstance(expected, bool):
        # The verdict is the first yes/no signal in the opening of the answer.
        head = a[:300]
        neg = re.search(r"\b(no|cannot|can't|too late|not allowed|has passed|missed)\b", head)
        pos = re.search(r"\b(yes|you can|still within|on time|before the deadline)\b", head)
        if not neg and not pos:
            return False
        said_yes = bool(pos) and (not neg or pos.start() < neg.start())
        return said_yes == expected
    if isinstance(expected, (int, float)):
        nums = [float(n) for n in NUM_RE.findall(a.replace(",", ""))]
        return any(abs(n - float(expected)) <= 0.011 for n in nums)
    return any(alt.lower() in a for alt in str(expected).split("|"))


def first_retrieval_docs(result: dict) -> list[str]:
    for ev in result.get("trace", []):
        if ev.get("agent") == "retrieval" and ev.get("hits"):
            return [h["doc_id"] for h in ev["hits"]]
    # V3 ReAct: the first search action's hits are the first sources in order
    return [s["doc_id"] for s in result.get("sources", [])[: config.TOP_K]]


def apply_refusal_rule(it: dict, grade: dict | None) -> dict | None:
    """Apply the rubric's refusal rule in code, from the test-set labels.

    Small local judges (Llama 3.1 8B, and Phi-4 in a check) systematically scored a
    refusal on an answerable question as 5. Their abstention flag is reliable, so:
    answerable + abstained -> correctness 1; unanswerable -> 5 if abstained, else 1.
    The judge's own score is kept in `correctness_raw`.
    """
    if grade is None:
        return None
    g = dict(grade)
    g["correctness_raw"] = grade["correctness"]
    if it["type"] == "unanswerable":
        g["correctness"] = 5 if grade["abstained"] else 1
    elif grade["abstained"]:
        g["correctness"] = 1
    g["rule_applied"] = g["correctness"] != g["correctness_raw"]
    return g


def per_item(it: dict, v: str, rec: dict, grade: dict | None) -> dict:
    res = rec["result"]
    grade = apply_refusal_rule(it, grade)
    # Refusal: the judge's abstention flag when graded; otherwise the system's own flag (V2/V3 only).
    abstained = grade["abstained"] if grade else (res.get("abstained") if v != "v1" else None)
    gold = set(it.get("gold_sources") or [])
    first = first_retrieval_docs(res) if v != "v1" else []
    all_docs = {s["doc_id"] for s in res.get("sources", [])}
    tools_called = [t["name"] for t in res.get("tool_calls", [])]
    row = {
        "id": it["id"],
        "version": v,
        "type": it["type"],
        "question": it["question"],
        "answer": res["answer"],
        "route": res.get("route"),
        "retries": res.get("retries", 0),
        "latency_s": res.get("latency_s"),
        "cost_usd": res.get("usage", {}).get("cost_usd"),
        "tokens": (res.get("usage", {}).get("input_tokens") or 0) + (res.get("usage", {}).get("output_tokens") or 0),
        "llm_calls": res.get("usage", {}).get("calls"),
        "judge": grade,
        "recall_at_k": (bool(gold & set(first)) if gold and v != "v1" else None),
        "recall_any": (bool(gold & all_docs) if gold and v != "v1" else None),
        "tool_expected": it.get("expected_tool"),
        "tools_called": tools_called,
        "tool_called_ok": (it["expected_tool"] in tools_called) if it.get("expected_tool") and v != "v1" else None,
        "tool_value_ok": value_found(res["answer"], it.get("expected_value")) if it.get("expected_tool") else None,
        "refusal_ok": abstained if it["type"] == "unanswerable" else None,
        "false_refusal": abstained if it["type"] != "unanswerable" else None,
    }
    return row


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return round(mean(xs), 3) if xs else None


def _rate(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(bool(x) for x in xs) / len(xs), 3) if xs else None


def summarize(rows: list[dict]) -> dict:
    table = {}
    for v in VERSIONS:
        r = [x for x in rows if x["version"] == v]
        if not r:
            continue
        answerable = [x for x in r if x["type"] != "unanswerable"]
        table[v] = {
            "label": LABELS[v],
            "n": len(r),
            "n_graded": sum(1 for x in r if x["judge"]),
            "correctness": _avg(x["judge"]["correctness"] for x in r if x["judge"]),
            "correctness_answerable": _avg(x["judge"]["correctness"] for x in answerable if x["judge"]),
            "faithfulness": _avg(x["judge"]["faithfulness"] for x in r if x["judge"]),
            "recall_at_k": _rate(x["recall_at_k"] for x in r),
            "recall_any": _rate(x["recall_any"] for x in r),
            "tool_called_ok": _rate(x["tool_called_ok"] for x in r),
            "tool_value_ok": _rate(x["tool_value_ok"] for x in r),
            "refusal_ok": _rate(x["refusal_ok"] for x in r),
            "false_refusal": _rate(x["false_refusal"] for x in r),
            "avg_latency_s": _avg(x["latency_s"] for x in r),
            "avg_cost_usd": _avg(x["cost_usd"] for x in r),
            "avg_tokens": _avg(x.get("tokens") for x in r),
            "avg_llm_calls": _avg(x["llm_calls"] for x in r),
            "retried": _rate((x["retries"] or 0) > 0 for x in r) if v != "v1" else None,
            "by_type": {
                t: {
                    "n": len(tt),
                    "n_graded": sum(1 for x in tt if x["judge"]),
                    "correctness": _avg(x["judge"]["correctness"] for x in tt if x["judge"]),
                    "faithfulness": _avg(x["judge"]["faithfulness"] for x in tt if x["judge"]),
                }
                for t in ("docs", "tool", "both", "unanswerable")
                if (tt := [x for x in r if x["type"] == t])
            },
        }
    return table


def paired(rows: list[dict]) -> dict:
    """Judge scores over the questions graded for every version (a like-for-like comparison)."""
    graded = {v: {x["id"] for x in rows if x["version"] == v and x["judge"]} for v in VERSIONS}
    common = set.intersection(*graded.values()) if all(graded.values()) else set()
    out = {"ids": sorted(common), "n": len(common)}
    for v in VERSIONS:
        r = [x for x in rows if x["version"] == v and x["id"] in common]
        out[v] = {"correctness": _avg(x["judge"]["correctness"] for x in r), "faithfulness": _avg(x["judge"]["faithfulness"] for x in r)}
    return out


def retriever_only(items: list[dict]) -> dict:
    """recall@1/3/5 of the raw question against the FAISS index (no query rewriting)."""
    out = {}
    gold_items = [it for it in items if it.get("gold_sources")]
    for k in (1, 3, 5):
        hits = 0
        for it in gold_items:
            docs = {h["doc_id"] for h in retriever.search(it["question"], k)}
            hits += bool(docs & set(it["gold_sources"]))
        out[f"recall@{k}"] = round(hits / len(gold_items), 3)
    out["n"] = len(gold_items)
    return out


def pick_audit(rows: list[dict], items: list[dict]) -> list[dict]:
    """10 judged answers for the human check: spread over versions and question types."""
    plan = [("v2", "docs"), ("v2", "docs"), ("v3", "both"), ("v2", "tool"), ("v1", "docs"),
            ("v3", "docs"), ("v2", "unanswerable"), ("v1", "unanswerable"), ("v3", "tool"), ("v2", "both")]
    chosen, used = [], set()
    ref = {it["id"]: it for it in items}
    graded = [x for x in rows if x["judge"]]

    def take(x):
        used.add(x["id"])
        chosen.append({"id": x["id"], "version": x["version"], "type": x["type"], "question": x["question"],
                       "reference_answer": ref[x["id"]]["reference_answer"], "answer": x["answer"], "judge": x["judge"]})

    for v, t in plan:
        pick = next((x for x in graded if x["version"] == v and x["type"] == t and x["id"] not in used), None)
        pick = pick or next((x for x in graded if x["type"] == t and x["id"] not in used), None)
        if pick:
            take(pick)
    for x in graded:  # top up to 10 if some types had nothing graded
        if len(chosen) >= 10:
            break
        if x["id"] not in used:
            take(x)
    return chosen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--versions", nargs="+", default=list(VERSIONS), choices=VERSIONS)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--rejudge", action="store_true")
    ap.add_argument("--offline", action="store_true", help="no API calls: rebuild summary, details and audit from stored files")
    args = ap.parse_args()

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    items = load_testset()
    by_id = {it["id"]: it for it in items}
    grades_path = config.RESULTS_DIR / "grades.json"
    grades: dict[str, dict] = {} if args.rejudge or not grades_path.exists() else json.loads(grades_path.read_text())

    rows = []
    for v in VERSIONS:
        runs = run_version(v, items, args.workers) if v in args.versions and not args.offline else _load_runs(v)
        missing = [it["id"] for it in items if it["id"] not in runs]
        if missing:
            print(f"[{v}] missing results for {missing}; re-run to retry", file=sys.stderr)
        todo = [] if args.offline else [rid for rid in runs if f"{v}:{rid}" not in grades]

        def grade_one(rid: str, v=v, runs=runs):
            try:
                return rid, judge(by_id[rid], runs[rid]["result"]).model_dump()
            except Exception as exc:  # retried on the next invocation
                print(f"  [{v}] judge failed for {rid}: {type(exc).__name__}: {exc}", file=sys.stderr)
                return rid, None

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for rid, g in pool.map(grade_one, todo):
                if g is not None:
                    grades[f"{v}:{rid}"] = g
        grades_path.write_text(json.dumps(grades, indent=1))
        for it in items:
            if it["id"] in runs:
                rows.append(per_item(it, v, runs[it["id"]], grades.get(f"{v}:{it['id']}")))

    coverage = {v: {"runs": sum(1 for x in rows if x["version"] == v), "graded": sum(1 for x in rows if x["version"] == v and x["judge"]),
                    "missing_runs": [it["id"] for it in items if not any(x["id"] == it["id"] and x["version"] == v for x in rows)]} for v in VERSIONS}
    summary = {"versions": summarize(rows), "paired": paired(rows), "coverage": coverage, "retriever_only": retriever_only(items), "model": config.MODEL,
               "judge_model": config.JUDGE_MODEL, "top_k": config.TOP_K, "n_questions": len(items),
               "types": {t: sum(1 for it in items if it["type"] == t) for t in ("docs", "tool", "both", "unanswerable")}}
    (config.RESULTS_DIR / "details.json").write_text(json.dumps(rows, indent=1, default=str))
    (config.RESULTS_DIR / "summary.json").write_text(json.dumps(summary, indent=1))
    audit_path = config.RESULTS_DIR / "judge_audit.json"
    human_done = (config.RESULTS_DIR / "judge_audit_human.json").exists()
    if not human_done:  # keep the audit set fixed once a human has scored it
        audit_path.write_text(json.dumps({"items": pick_audit(rows, items)}, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
