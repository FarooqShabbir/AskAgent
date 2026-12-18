"""Save the LangGraph-generated pictures of the V2 and V3 graphs (for the report)."""

from __future__ import annotations

from app import config
from app.agents.graph import build_graph


def main() -> None:
    config.REPORT_FIG_DIR.mkdir(parents=True, exist_ok=True)
    for mode in ("v2", "v3"):
        g = build_graph(mode).get_graph()
        (config.REPORT_FIG_DIR / f"graph_{mode}.mmd").write_text(g.draw_mermaid())
        try:
            png = g.draw_mermaid_png()  # rendered by LangGraph via mermaid.ink
        except Exception as exc:  # offline: keep the mermaid source, render elsewhere
            print(f"{mode}: PNG rendering failed ({exc}); mermaid source saved")
            continue
        (config.REPORT_FIG_DIR / f"graph_{mode}.png").write_bytes(png)
        print(f"{mode}: saved graph_{mode}.png")


if __name__ == "__main__":
    main()
