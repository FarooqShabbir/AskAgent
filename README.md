# AskAgent: Agentic RAG Campus Assistant (FAST-NUCES)

A question-answering assistant for FAST-NUCES students. It combines retrieval-augmented generation over 40 public university documents with a small team of LangGraph agents, and adds the ReAct loop (Yao et al., ICLR 2023) as the paper extension.

| Part | Where |
|---|---|
| A. RAG pipeline (corpus, chunking, FAISS, cited answers, 30-question test set) | `backend/scripts/collect_corpus.py`, `backend/app/rag/`, `backend/eval/testset.json` |
| B. Agents in LangGraph (router, retrieval, tool, answer + verifier) | `backend/app/agents/graph.py`, `backend/app/agents/prompts.py`, `backend/app/tools/` |
| C. Paper extension: ReAct | `backend/app/agents/react.py` (V3 graph in `graph.py`) |
| D. Evaluation (V1 vs V2 vs V3) | `backend/eval/` → results in `backend/eval/results/` |
| E. Report | `report/report.md` → `report/report.pdf` |

## Architecture

```
Next.js (frontend/, port 3000)  ──HTTP/SSE──▶  FastAPI (backend/, port 8000)
                                                  │
                         LangGraph graph: router → retrieval / tool / ReAct → answer → verifier ─┐
                                                  ▲                                             │ retry (≤2)
                                                  └─────────────────────────────────────────────┘
                         FAISS index (all-MiniLM-L6-v2, 812 chunks)   Qwen2.5 7B via local Ollama
```

- **V1**: the LLM alone, no retrieval, no tools.
- **V2 (AskAgent)**: the router decides docs / tool / both / out of scope. The retrieval agent rewrites the query and fetches the top 5 chunks. The tool agent calls the GPA/CGPA and date calculators. The answer agent cites `[n]` / `[Tn]` and says when the documents don't contain the answer. The verifier sends unsupported answers back for another search (at most 2 retries).
- **V3 (AskAgent + ReAct)**: tool and both questions go to a ReAct agent. It acts (search, GPA calculator, date calculator), observes the result, and chooses the next action, for up to 6 steps.

## Setup

Requirements: Python 3.11+ with SSL support (tested on Homebrew Python 3.13), Node 20+, Ollama.

```bash
# 1. Local LLMs (free, no API key)
brew install ollama
ollama pull qwen2.5:7b && ollama pull llama3.1:8b
OLLAMA_CONTEXT_LENGTH=16384 ollama serve        # keep this running

# 2. Backend
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m scripts.collect_corpus     # download + extract the 40 documents
.venv/bin/python -m app.rag.ingest             # chunk, embed, build FAISS
.venv/bin/python -m scripts.draw_graphs        # LangGraph diagrams → report/figures/
.venv/bin/uvicorn app.main:app --port 8000

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev                                    # http://localhost:3000
```

## Evaluation

```bash
cd backend
.venv/bin/python -m eval.run_eval              # runs V1, V2, V3 on 30 questions + LLM judge (cached, resumable)
.venv/bin/python -m eval.make_figures          # report/figures/results.png
cd .. && backend/.venv/bin/python report/build_report.py   # report.md → report.pdf (fills in the judge check)
```

Runs are cached in `eval/results/runs_<version>.jsonl` and grades in `grades.json`, so re-running only fills in what is missing; `--offline` rebuilds the summary from saved files without calling any model. A full run takes about 1 hour on an M1 Pro (16 GB). The rubric's refusal rule (a refusal on an answerable question scores 1) is applied in code from the test-set labels, because the small local judge kept rewarding refusals; raw judge scores are kept as `correctness_raw` in `details.json`. The **judge check** (10 answers scored by a human) is on the Evaluation page of the web app. Scores are saved to `eval/results/judge_audit_human.json` together with the agreement statistics.

## Notes

- **Free resources only.** The agents run on **Qwen2.5 7B** and the judge on **Llama 3.1 8B** (a different model family, so no model grades its own answers), both locally through Ollama's OpenAI-compatible API (`backend/app/llm.py`). Embeddings (all-MiniLM-L6-v2) and the vector store (FAISS) are local too, so nothing needs an API key. A free hosted API (Groq, Gemini, Together.ai) can be used instead by setting `LLM_BASE_URL`, `LLM_API_KEY` and the model names in `backend/.env` (see `.env.example`); keys are never stored in the code.
- `backend/app/__init__.py` sets `OMP_NUM_THREADS=1`. faiss and torch each ship an OpenMP runtime, and on macOS running both multi-threaded in one process segfaults.
- The ReAct agent follows the paper's trajectory format: every action carries a `thought` argument with the model's reasoning, and the trace in the web app shows Thought → Action → Observation.
- The scanned 2023 undergraduate-rules PDF was excluded (image-only, no extractable text); the 2026 Academic Rules Handbook supersedes it.
