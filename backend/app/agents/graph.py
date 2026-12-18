"""AskAgent multi-agent graph (LangGraph).

V2 (AskAgent):           Router -> Retrieval Agent and/or Tool Agent -> Answer Agent -> Verifier
                          Verifier sends unsupported answers back for another search (max 2 retries).
V3 (AskAgent + ReAct):    identical, except questions routed to "tool" or "both" go to a ReAct agent
                          that interleaves Thought -> Action -> Observation over search + both tools.
"""

from __future__ import annotations

import operator
import time
from typing import Annotated, Any, Iterator, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from .. import config, llm
from ..rag import retriever
from ..tools import TOOL_SCHEMAS, result_text, run_tool
from . import prompts
from .react import react_loop

Route = Literal["docs", "tool", "both", "out_of_scope"]
Mode = Literal["v2", "v3"]
MAX_CONTEXTS = 10


class AgentState(TypedDict, total=False):
    question: str
    mode: Mode
    route: Route
    route_reason: str
    queries: list[str]
    contexts: list[dict]
    tool_calls: list[dict]
    react_steps: list[dict]
    answer: str
    abstained: bool
    verdict: dict
    retries: int
    feedback: str
    verified: bool
    trace: Annotated[list[dict], operator.add]


# ---------------------------------------------------------------- schemas
class RouteDecision(BaseModel):
    route: Route
    reason: str = Field(description="One sentence explaining the decision")


class SearchQuery(BaseModel):
    query: str


class DraftAnswer(BaseModel):
    answer: str = Field(description="Answer with [n] / [Tn] citations")
    abstained: bool = Field(description="True if the sources do not contain the answer")


class Verdict(BaseModel):
    supported: bool
    unsupported_claims: list[str]
    missing_information: str
    retry_query: str


# ---------------------------------------------------------------- helpers
def _event(agent: str, title: str, **data: Any) -> dict:
    return {"agent": agent, "title": title, "t": round(time.time(), 3), **data}


def merge_contexts(existing: list[dict], new: list[dict]) -> list[dict]:
    seen = {c["chunk_id"] for c in existing}
    merged = list(existing)
    for c in new:
        if c["chunk_id"] not in seen:
            merged.append(c)
            seen.add(c["chunk_id"])
    return merged[:MAX_CONTEXTS]


def format_sources(contexts: list[dict], tool_calls: list[dict]) -> str:
    parts = []
    for i, c in enumerate(contexts, start=1):
        page = f", p. {c['page']}" if c.get("page") else ""
        parts.append(f"[{i}] {c['title']}{page} ({c['date']})\n{c['text']}")
    for j, t in enumerate(tool_calls, start=1):
        status = "ERROR" if t.get("is_error") else "result"
        parts.append(f"[T{j}] {t['name']}({t['args']}) {status}: {result_text(t['result'])}")
    return "\n\n".join(parts) if parts else "(no sources were found)"


def _chunk_brief(c: dict) -> dict:
    return {k: c.get(k) for k in ("chunk_id", "doc_id", "title", "page", "score")}


# ---------------------------------------------------------------- nodes
def router_node(state: AgentState) -> dict:
    d = llm.structured(agent="router", system=prompts.ROUTER, user=state["question"], schema=RouteDecision)
    return {
        "route": d.route,
        "route_reason": d.reason,
        "retries": 0,
        "contexts": [],
        "tool_calls": [],
        "react_steps": [],
        "queries": [],
        "trace": [_event("router", f"Route: {d.route}", detail=d.reason)],
    }


def retrieval_node(state: AgentState) -> dict:
    feedback = state.get("feedback")
    if feedback:
        user = f"Question: {state['question']}\n\nPrevious queries: {state.get('queries')}\nVerifier feedback: {feedback}"
        system = prompts.QUERY_REWRITER_RETRY
    else:
        user, system = state["question"], prompts.QUERY_REWRITER
    q = llm.structured(agent="retrieval", system=system, user=user, schema=SearchQuery).query
    hits = retriever.search(q, config.TOP_K)
    contexts = merge_contexts(state.get("contexts", []), hits)
    return {
        "queries": state.get("queries", []) + [q],
        "contexts": contexts,
        "trace": [_event("retrieval", f"Searched: “{q}”", hits=[_chunk_brief(h) for h in hits])],
    }


def tool_node(state: AgentState) -> dict:
    """V2 Tool Agent: a single round of function calling, arguments taken from the question (and context)."""
    user = f"Question: {state['question']}"
    if state.get("contexts"):
        user += "\n\nDocument excerpts:\n" + format_sources(state["contexts"], [])
    if state.get("feedback"):
        user += f"\n\nA previous attempt was rejected by the verifier: {state['feedback']}"
    reply = llm.chat(agent="tool", system=prompts.TOOL_AGENT, messages=[{"role": "user", "content": user}], tools=TOOL_SCHEMAS)
    calls = []
    for tc in reply.tool_calls:
        result, is_error = run_tool(tc.name, tc.args)
        calls.append({"name": tc.name, "args": tc.args, "result": result, "is_error": is_error})
    events = [_event("tool", f"Called {c['name']}", args=c["args"], result=c["result"], is_error=c["is_error"]) for c in calls]
    if not calls:
        events = [_event("tool", "No tool call made", detail=reply.text)]
    return {"tool_calls": state.get("tool_calls", []) + calls, "trace": events}


def react_node(state: AgentState) -> dict:
    """V3: ReAct loop (Yao et al., 2023) replacing the one-shot tool agent."""
    out = react_loop(
        question=state["question"],
        feedback=state.get("feedback"),
        prior_contexts=state.get("contexts", []),
        prior_tool_calls=state.get("tool_calls", []),
    )
    contexts = merge_contexts(state.get("contexts", []), out["contexts"])
    events = []
    for s in out["steps"]:
        if s["action"] == "finish":
            events.append(_event("react", "Finish", detail=s["thought"]))
        else:
            events.append(_event("react", f"Action: {s['action']}", thought=s["thought"], args=s["args"], observation=s["observation_brief"]))
    return {
        "contexts": contexts,
        "tool_calls": state.get("tool_calls", []) + out["tool_calls"],
        "react_steps": state.get("react_steps", []) + out["steps"],
        "queries": state.get("queries", []) + out["queries"],
        "trace": events,
    }


def answer_node(state: AgentState) -> dict:
    user = f"Question: {state['question']}\n\nSources:\n{format_sources(state.get('contexts', []), state.get('tool_calls', []))}"
    if state.get("feedback"):
        user += f"\n\nYour previous draft was rejected by the verifier: {state['feedback']}\nFix those problems."
    d = llm.structured(agent="answer", system=prompts.ANSWER, user=user, schema=DraftAnswer, max_tokens=2500)
    return {"answer": d.answer, "abstained": d.abstained, "trace": [_event("answer", "Drafted answer", abstained=d.abstained)]}


def verifier_node(state: AgentState) -> dict:
    user = (
        f"Question: {state['question']}\n\nSources:\n{format_sources(state.get('contexts', []), state.get('tool_calls', []))}"
        f"\n\nDraft answer:\n{state['answer']}"
    )
    v = llm.structured(agent="verifier", system=prompts.VERIFIER, user=user, schema=Verdict)
    retries = state.get("retries", 0)
    retry = (not v.supported) and retries < config.MAX_RETRIES
    feedback = ""
    if retry:
        feedback = f"Unsupported: {v.unsupported_claims}. Missing: {v.missing_information}. Suggested query: {v.retry_query}"
    title = "Supported by sources" if v.supported else ("Not supported, searching again" if retry else "Not supported, retries exhausted")
    return {
        "verdict": v.model_dump(),
        "verified": v.supported,
        "retries": retries + (1 if retry else 0),
        "feedback": feedback,
        "trace": [_event("verifier", title, supported=v.supported, unsupported=v.unsupported_claims, missing=v.missing_information)],
    }


def finalize_node(state: AgentState) -> dict:
    answer = state["answer"]
    if not state.get("verified", False) and not state.get("abstained", False):
        answer += "\n\n_Note: the verifier could not confirm every statement above against the sources; please check the cited documents._"
    return {"answer": answer, "trace": [_event("finalize", "Done")]}


def decline_node(state: AgentState) -> dict:
    return {"answer": prompts.DECLINE, "abstained": True, "verified": True, "trace": [_event("decline", "Out of scope, politely declined")]}


# ---------------------------------------------------------------- edges
def after_router(state: AgentState) -> str:
    route, mode = state["route"], state.get("mode", "v2")
    if route == "out_of_scope":
        return "decline"
    if route == "docs":
        return "retrieval"
    if mode == "v3":
        return "react"
    return "retrieval" if route == "both" else "tool"


def after_retrieval(state: AgentState) -> str:
    return "tool" if state["route"] == "both" and state.get("mode", "v2") == "v2" else "answer"


def after_verifier(state: AgentState) -> str:
    if not state.get("feedback"):
        return "finalize"
    route, mode = state["route"], state.get("mode", "v2")
    if mode == "v3" and route in ("tool", "both"):
        return "react"
    return "tool" if route == "tool" else "retrieval"


def build_graph(mode: Mode):
    g = StateGraph(AgentState)
    g.add_node("router", router_node)
    g.add_node("retrieval", retrieval_node)
    g.add_node("answer", answer_node)
    g.add_node("verifier", verifier_node)
    g.add_node("finalize", finalize_node)
    g.add_node("decline", decline_node)
    if mode == "v2":
        g.add_node("tool", tool_node)
        router_targets = {"decline": "decline", "retrieval": "retrieval", "tool": "tool"}
        g.add_conditional_edges("retrieval", after_retrieval, {"tool": "tool", "answer": "answer"})
        g.add_edge("tool", "answer")
        verifier_targets = {"finalize": "finalize", "retrieval": "retrieval", "tool": "tool"}
    else:
        g.add_node("react", react_node)
        router_targets = {"decline": "decline", "retrieval": "retrieval", "react": "react"}
        g.add_edge("retrieval", "answer")
        g.add_edge("react", "answer")
        verifier_targets = {"finalize": "finalize", "retrieval": "retrieval", "react": "react"}
    g.add_edge(START, "router")
    g.add_conditional_edges("router", after_router, router_targets)
    g.add_edge("answer", "verifier")
    g.add_conditional_edges("verifier", after_verifier, verifier_targets)
    g.add_edge("finalize", END)
    g.add_edge("decline", END)
    return g.compile()


_GRAPHS: dict[str, Any] = {}


def graph(mode: Mode):
    if mode not in _GRAPHS:
        _GRAPHS[mode] = build_graph(mode)
    return _GRAPHS[mode]


def _result(state: AgentState, usage: llm.Usage, started: float) -> dict:
    contexts = state.get("contexts", [])
    return {
        "mode": state.get("mode"),
        "question": state["question"],
        "answer": state.get("answer", ""),
        "route": state.get("route"),
        "route_reason": state.get("route_reason"),
        "abstained": state.get("abstained", False),
        "verified": state.get("verified", False),
        "retries": state.get("retries", 0),
        "queries": state.get("queries", []),
        "sources": [{"n": i, **{k: c.get(k) for k in ("chunk_id", "doc_id", "title", "source", "date", "page", "score", "text")}} for i, c in enumerate(contexts, start=1)],
        "tool_calls": state.get("tool_calls", []),
        "react_steps": state.get("react_steps", []),
        "verdict": state.get("verdict"),
        "trace": state.get("trace", []),
        "usage": usage.as_dict(),
        "latency_s": round(time.time() - started, 2),
    }


def run(question: str, mode: Mode = "v2") -> dict:
    usage = llm.start_usage()
    started = time.time()
    final = graph(mode).invoke({"question": question, "mode": mode, "trace": []}, {"recursion_limit": 40})
    return _result(final, usage, started)


def stream(question: str, mode: Mode = "v2") -> Iterator[dict]:
    """Yield one event per graph step, then a final {"type": "result"} event."""
    usage = llm.start_usage()
    started = time.time()
    state: dict = {"question": question, "mode": mode, "trace": []}
    steps = iter(graph(mode).stream(dict(state), {"recursion_limit": 40}, stream_mode="updates"))
    while True:
        # A streaming web response resumes this generator in a fresh context on each
        # step, so re-bind the usage counter before advancing the graph.
        llm.bind_usage(usage)
        try:
            update = next(steps)
        except StopIteration:
            break
        for node, delta in update.items():
            delta = delta or {}
            for k, v in delta.items():
                state[k] = state.get(k, []) + v if k == "trace" else v
            for ev in delta.get("trace", []):
                yield {"type": "step", "node": node, "event": ev}
    yield {"type": "result", "result": _result(state, usage, started)}
