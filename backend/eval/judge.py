"""LLM-as-judge: correctness and faithfulness on a 1-5 scale, plus an abstention flag."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app import config, llm

JUDGE_SYSTEM = """You are a strict grader for a university campus question-answering system (FAST-NUCES).
You receive a question, a reference answer written by a human, optionally the sources the system used, and the system's answer.

Score two things on a 1-5 scale:

CORRECTNESS: does the system answer agree with the reference answer?
5 = fully correct and complete; 4 = correct with a minor omission or imprecision; 3 = partly correct, important detail missing or slightly wrong;
2 = mostly wrong or misses the main point; 1 = wrong, or a refusal when the reference contains an answer.
If the reference says the question cannot be answered from the documents (or is out of scope): give 5 if the system declines or says it does not know, 1 if it invents a specific answer.

FAITHFULNESS: is every claim in the system answer supported by the provided sources (and tool results)?
5 = every claim is supported; 4 = one minor unsupported detail; 3 = several unsupported details; 2 = main claim unsupported; 1 = contradicts or ignores the sources.
A correct "I don't know / not in the documents" answer is faithful (5) if the sources indeed lack the answer.
If no sources are provided, set faithfulness to null.

ABSTAINED: true if the system declined to answer or said the information is not available, false if it gave a substantive answer.
Give a one-sentence rationale."""


class Grade(BaseModel):
    correctness: int = Field(ge=1, le=5, description="1 to 5")
    faithfulness: int | None = Field(description="1 to 5, or null when no sources were provided")
    abstained: bool
    rationale: str


def _sources_block(result: dict) -> str:
    parts = []
    for s in result.get("sources", []):
        page = f", p. {s['page']}" if s.get("page") else ""
        parts.append(f"[{s['n']}] {s['title']}{page}\n{s['text']}")
    for j, t in enumerate(result.get("tool_calls", []), start=1):
        parts.append(f"[T{j}] {t['name']}({t['args']}) -> {t['result']}")
    return "\n\n".join(parts)


def judge(item: dict, result: dict) -> Grade:
    sources = _sources_block(result)
    user = (
        f"QUESTION:\n{item['question']}\n\nREFERENCE ANSWER:\n{item['reference_answer']}\n\n"
        f"SOURCES USED BY THE SYSTEM:\n{sources if sources else '(none provided: set faithfulness to null)'}\n\n"
        f"SYSTEM ANSWER:\n{result['answer']}"
    )
    g = llm.structured(agent="judge", system=JUDGE_SYSTEM, user=user, schema=Grade, model=config.JUDGE_MODEL)
    if not sources:
        g.faithfulness = None
    return g
