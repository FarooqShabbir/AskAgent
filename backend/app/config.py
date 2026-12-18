"""Central configuration. Values come from the project-root .env file."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
load_dotenv(PROJECT_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")

DATA_DIR = BACKEND_DIR / "data"
CORPUS_DIR = DATA_DIR / "corpus"
INDEX_DIR = DATA_DIR / "index"
EVAL_DIR = BACKEND_DIR / "eval"
RESULTS_DIR = EVAL_DIR / "results"
REPORT_FIG_DIR = PROJECT_DIR / "report" / "figures"

# LLM: any OpenAI-compatible endpoint. The assignment allows only free resources, so
# the default is a local Ollama server (no account, no API key). Start it with a 16K
# context window: OLLAMA_CONTEXT_LENGTH=16384 ollama serve
# The judge is a different model family from the agents, so no model grades its own answers.
# To use a free hosted API instead (Groq, Gemini, Together.ai) set LLM_BASE_URL, LLM_API_KEY
# and the two model names in backend/.env.
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("GROQ_API_KEY") or ("ollama" if "localhost" in LLM_BASE_URL else "")
MODEL = os.getenv("ASKAGENT_MODEL", "qwen2.5:7b")
JUDGE_MODEL = os.getenv("ASKAGENT_JUDGE_MODEL", "llama3.1:8b")
LLM_TIMEOUT_S = float(os.getenv("ASKAGENT_LLM_TIMEOUT", "600"))

# Retrieval. all-MiniLM-L6-v2 truncates input at 256 word pieces, so chunks are
# sized to fit inside that window instead of the nominal 300 tokens.
EMBED_MODEL = os.getenv("ASKAGENT_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
CHUNK_TOKENS = int(os.getenv("ASKAGENT_CHUNK_TOKENS", "240"))
CHUNK_OVERLAP = int(os.getenv("ASKAGENT_CHUNK_OVERLAP", "48"))
TOP_K = int(os.getenv("ASKAGENT_TOP_K", "5"))

# Verifier sends an answer back for another search at most this many times.
MAX_RETRIES = 2
# ReAct (Part C) step budget: Thought -> Action -> Observation cycles.
REACT_MAX_STEPS = 6

CORS_ORIGINS = [o.strip() for o in os.getenv("ASKAGENT_CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]

UNIVERSITY = "FAST National University of Computer and Emerging Sciences (FAST-NUCES)"
