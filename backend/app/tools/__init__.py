"""Tool registry shared by the Tool Agent (V2) and the ReAct agent (V3)."""

from __future__ import annotations

import json
from typing import Any, Callable

from . import dates, gpa

TOOL_FUNCS: dict[str, Callable[..., dict[str, Any]]] = {
    "gpa_calculator": gpa.gpa_calculator,
    "date_calculator": dates.date_calculator,
}
TOOL_SCHEMAS: list[dict[str, Any]] = [gpa.SCHEMA, dates.SCHEMA]


def run_tool(name: str, args: dict[str, Any]) -> tuple[dict[str, Any] | str, bool]:
    """Execute a tool. Returns (result, is_error); errors come back as text the model can read."""
    func = TOOL_FUNCS.get(name)
    if func is None:
        return f"Unknown tool '{name}'", True
    clean = {k: v for k, v in args.items() if v is not None}
    if name == "date_calculator" and "business_days" in clean:
        clean["business_days"] = bool(clean["business_days"])
    try:
        return func(**clean), False
    except (ValueError, TypeError) as exc:
        return f"Error: {exc}", True


def result_text(result: dict[str, Any] | str) -> str:
    return result if isinstance(result, str) else json.dumps(result)
