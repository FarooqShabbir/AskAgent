"""AskAgent FastAPI backend.

Run:  uvicorn app.main:app --reload --port 8000     (from backend/)
"""

from __future__ import annotations

import json
from typing import Literal

import openai
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import config, llm
from .agents import graph as agent_graph
from .agents.baseline import run_llm_only
from .rag import retriever

app = FastAPI(title="AskAgent", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

Mode = Literal["v1", "v2", "v3"]


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    mode: Mode = "v2"


def _api_error(exc: Exception) -> HTTPException:
    if isinstance(exc, openai.AuthenticationError):
        return HTTPException(502, "The LLM API key was rejected. Check LLM_API_KEY in backend/.env.")
    if isinstance(exc, openai.RateLimitError):
        return HTTPException(429, "The free-tier rate limit was reached. Wait a minute and try again.")
    if isinstance(exc, llm.LLMError):
        return HTTPException(502, str(exc))
    if isinstance(exc, openai.APIConnectionError):
        return HTTPException(503, "Could not reach the LLM. Start Ollama with `OLLAMA_CONTEXT_LENGTH=16384 ollama serve`, or check the network for a hosted API.")
    if isinstance(exc, openai.APIStatusError):
        return HTTPException(502, f"LLM API error ({exc.status_code}).")
    return HTTPException(500, str(exc))


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "model": config.MODEL,
        "judge_model": config.JUDGE_MODEL,
        "llm_base_url": config.LLM_BASE_URL,
        "embed_model": config.EMBED_MODEL,
        "key_configured": bool(config.LLM_API_KEY),
        "index": retriever.index_stats(),
    }


@app.post("/api/ask")
def ask(req: AskRequest) -> dict:
    try:
        if req.mode == "v1":
            return run_llm_only(req.question)
        return agent_graph.run(req.question, req.mode)
    except (openai.APIError, RuntimeError) as exc:
        raise _api_error(exc) from exc


@app.post("/api/ask/stream")
def ask_stream(req: AskRequest) -> StreamingResponse:
    def events():
        try:
            if req.mode == "v1":
                yield f"data: {json.dumps({'type': 'result', 'result': run_llm_only(req.question)})}\n\n"
                return
            for ev in agent_graph.stream(req.question, req.mode):
                yield f"data: {json.dumps(ev, default=str)}\n\n"
        except (openai.APIError, RuntimeError) as exc:
            err = _api_error(exc)
            yield f"data: {json.dumps({'type': 'error', 'status': err.status_code, 'message': err.detail})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/search")
def search(q: str, k: int = 5) -> list[dict]:
    if not 1 <= k <= 20:
        raise HTTPException(400, "k must be between 1 and 20")
    return retriever.search(q, k)


@app.get("/api/corpus")
def corpus() -> dict:
    return {"documents": retriever.corpus_manifest(), "index": retriever.index_stats()}


@app.get("/api/eval")
def eval_results() -> dict:
    path = config.RESULTS_DIR / "summary.json"
    if not path.exists():
        raise HTTPException(404, "No evaluation results yet. Run `python -m eval.run_eval` from backend/.")
    out = json.loads(path.read_text())
    details = config.RESULTS_DIR / "details.json"
    if details.exists():
        out["details"] = json.loads(details.read_text())
    return out


class HumanScore(BaseModel):
    id: str
    version: Literal["v1", "v2", "v3"]
    correctness: int = Field(ge=1, le=5)
    faithfulness: int | None = Field(default=None, ge=1, le=5)


class AuditSubmission(BaseModel):
    scores: list[HumanScore]


@app.get("/api/eval/judge-audit")
def judge_audit() -> dict:
    path = config.RESULTS_DIR / "judge_audit.json"
    if not path.exists():
        raise HTTPException(404, "Run the evaluation first; it selects the 10 audit questions.")
    return json.loads(path.read_text())


@app.post("/api/eval/judge-audit")
def save_judge_audit(sub: AuditSubmission) -> dict:
    from eval.judge_agreement import save_human_scores

    return save_human_scores([s.model_dump() for s in sub.scores])


@app.get("/api/graph/{name}")
def graph_image(name: Literal["v2", "v3"]) -> FileResponse:
    path = config.REPORT_FIG_DIR / f"graph_{name}.png"
    if not path.exists():
        raise HTTPException(404, "Graph image not generated yet. Run `python -m scripts.draw_graphs`.")
    return FileResponse(path, media_type="image/png")


@app.get("/api/figure/{name}")
def figure(name: Literal["results", "recall", "tools_refusals"]) -> FileResponse:
    path = config.REPORT_FIG_DIR / f"{name}.png"
    if not path.exists():
        raise HTTPException(404, "Figure not generated yet.")
    return FileResponse(path, media_type="image/png")
