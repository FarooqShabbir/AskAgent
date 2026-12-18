"""V1: the LLM alone, no retrieval, no tools, no verifier."""

from __future__ import annotations

import time

from .. import llm
from . import prompts


def run_llm_only(question: str) -> dict:
    usage = llm.start_usage()
    started = time.time()
    reply = llm.chat(agent="baseline", system=prompts.BASELINE, messages=[{"role": "user", "content": question}], max_tokens=1500)
    return {
        "mode": "v1",
        "question": question,
        "answer": reply.text,
        "route": None,
        "abstained": None,
        "verified": None,
        "retries": 0,
        "queries": [],
        "sources": [],
        "tool_calls": [],
        "react_steps": [],
        "trace": [{"agent": "llm", "title": "Answered from model knowledge only", "t": round(time.time(), 3)}],
        "usage": usage.as_dict(),
        "latency_s": round(time.time() - started, 2),
    }
