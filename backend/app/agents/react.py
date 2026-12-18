"""ReAct agent (Yao et al., ICLR 2023): Thought -> Action -> Observation loop for tool use.

Every action carries the model's `thought` (why this action, given what it has
observed so far), as in the paper's trajectories. The tool runs, its result is
appended as the observation, and the model chooses the next thought and action
until it replies "Finish: ..." or reaches the step limit.
Actions: search_documents (the FAISS corpus), gpa_calculator, date_calculator.
"""

from __future__ import annotations

import copy
from typing import Any

from .. import config, llm
from ..rag import retriever
from ..tools import TOOL_SCHEMAS, result_text, run_tool
from . import prompts

SEARCH_SCHEMA = {
    "name": "search_documents",
    "description": "Search FAST-NUCES handbooks, academic rules, fee schedules, academic calendars and programme pages. Returns the most relevant excerpts.",
    "input_schema": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Search query using the documents' vocabulary"}},
        "required": ["query"],
        "additionalProperties": False,
    },
}


def _with_thought(schema: dict[str, Any]) -> dict[str, Any]:
    """Add the required ReAct `thought` argument to a tool schema."""
    s = copy.deepcopy(schema)
    props = {"thought": {"type": "string", "description": "Thought: what you know so far, what is still missing, and why this action is next"}}
    props.update(s["input_schema"]["properties"])
    s["input_schema"]["properties"] = props
    s["input_schema"]["required"] = ["thought", *s["input_schema"]["required"]]
    return s


REACT_TOOLS = [_with_thought(SEARCH_SCHEMA), *(_with_thought(t) for t in TOOL_SCHEMAS)]


def _brief(result: Any, limit: int = 220) -> str:
    text = result_text(result)
    return text if len(text) <= limit else text[:limit] + "…"


def react_loop(
    question: str,
    feedback: str | None = None,
    prior_contexts: list[dict] | None = None,
    prior_tool_calls: list[dict] | None = None,
    max_steps: int = config.REACT_MAX_STEPS,
) -> dict[str, Any]:
    user = f"Question: {question}"
    if feedback:
        user += (
            f"\n\nA previous answer was rejected by the verifier: {feedback}\n"
            f"Already-gathered evidence: {len(prior_contexts or [])} excerpts, tool calls {[t['name'] for t in prior_tool_calls or []]}. "
            "Gather the missing evidence."
        )
    messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
    steps: list[dict] = []
    contexts: list[dict] = []
    tool_calls: list[dict] = []
    queries: list[str] = []

    for step in range(1, max_steps + 1):
        reply = llm.chat(agent="react", system=prompts.REACT, messages=messages, tools=REACT_TOOLS)
        messages.append(reply.message)
        if not reply.tool_calls:
            steps.append({"step": step, "thought": reply.text or "Finish.", "action": "finish", "args": {}, "observation_brief": ""})
            break
        for call in reply.tool_calls:
            args = dict(call.args)
            thought = str(args.pop("thought", ""))
            if call.name == "search_documents":
                q = str(args.get("query") or question)
                hits = retriever.search(q, config.TOP_K)
                contexts.extend(hits)
                queries.append(q)
                observation = "\n\n".join(f"({h['title']}{', p. ' + str(h['page']) if h.get('page') else ''})\n{h['text']}" for h in hits)
                brief = "; ".join(f"{h['title']} ({h['score']:.2f})" for h in hits[:3])
            else:
                result, is_error = run_tool(call.name, args)
                tool_calls.append({"name": call.name, "args": args, "result": result, "is_error": is_error})
                observation, brief = result_text(result), _brief(result)
            steps.append({"step": step, "thought": thought, "action": call.name, "args": args, "observation_brief": brief})
            messages.append(llm.tool_message(call.id, observation))
    else:
        # Step budget exhausted: ask for a closing summary without further actions.
        messages.append({"role": "user", "content": "Step limit reached. Reply with your Finish: line now, without calling tools."})
        reply = llm.chat(agent="react", system=prompts.REACT, messages=messages)
        steps.append({"step": max_steps + 1, "thought": reply.text or "Finish (step limit).", "action": "finish", "args": {}, "observation_brief": ""})

    return {"steps": steps, "contexts": contexts, "tool_calls": tool_calls, "queries": queries}
