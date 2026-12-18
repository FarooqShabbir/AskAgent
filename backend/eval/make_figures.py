"""Bar charts of the evaluation for the report (report/figures/results.png).

Two panels because the measures live on different scales (never a dual axis):
judge scores on 1-5, and rates on 0-100 %. Categorical hues are the first three
slots of the validated reference palette, in fixed order V1, V2, V3; every bar
carries a direct value label (relief rule for the two sub-3:1 hues).
"""

from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from app import config  # noqa: E402

SERIES = [("v1", "V1 LLM alone", "#257de0"), ("v2", "V2 AskAgent", "#f47230"), ("v3", "V3 AskAgent + ReAct", "#00b894")]
TEXT, TEXT_2, GRID = "#191919", "#666666", "#ececec"


def _panel(ax, metrics, table, ymax, fmt, title):
    n = len(SERIES)
    width = 0.8 / n
    for i, (v, label, color) in enumerate(SERIES):
        row = table.get(v, {})
        for j, (key, _name) in enumerate(metrics):
            val = row.get(key)
            x = j + (i - (n - 1) / 2) * width
            if val is None:
                ax.text(x, ymax * 0.02, "n/a", ha="center", va="bottom", fontsize=8, color=TEXT_2)
                continue
            ax.bar(x, val, width, color=color, edgecolor="white", linewidth=2, label=label if j == 0 else None, zorder=3)
            ax.text(x, val + ymax * 0.015, fmt(val), ha="center", va="bottom", fontsize=8, color=TEXT)
    ax.set_xticks(range(len(metrics)), [m[1] for m in metrics], fontsize=9, color=TEXT)
    ax.set_ylim(0, ymax * 1.08)
    ax.set_title(title, loc="left", fontsize=11, color=TEXT, pad=10)
    ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.tick_params(axis="y", colors=TEXT_2, labelsize=8, length=0)
    ax.tick_params(axis="x", length=0)


def main() -> None:
    summary = json.loads((config.RESULTS_DIR / "summary.json").read_text())
    table = summary["versions"]
    pct_table = {
        v: {k: (None if row.get(k) is None else row[k] * 100) for k in ("recall_at_k", "tool_value_ok", "refusal_ok")}
        for v, row in table.items()
    }

    plt.rcParams["font.family"] = ["Helvetica Neue", "DejaVu Sans"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.6), gridspec_kw={"width_ratios": [2, 3]})
    graded = ", ".join(f"{v.upper()} {table[v].get('n_graded', table[v]['n'])}" for v, _l, _c in SERIES if v in table)
    _panel(a1, [("correctness", "Correctness"), ("faithfulness", "Faithfulness")], table, 5, lambda v: f"{v:.2f}", f"LLM-judge score (1-5)\nquestions graded: {graded}")
    _panel(
        a2,
        [("recall_at_k", f"Recall@{summary['top_k']}"), ("tool_value_ok", "Tool result correct"), ("refusal_ok", "Correct refusal")],
        pct_table,
        100,
        lambda v: f"{v:.0f}%",
        "Rates (%)",
    )
    handles, labels = a1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, 1.02), labelcolor=TEXT)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    config.REPORT_FIG_DIR.mkdir(parents=True, exist_ok=True)
    out = config.REPORT_FIG_DIR / "results.png"
    fig.savefig(out, dpi=200, facecolor="white")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
