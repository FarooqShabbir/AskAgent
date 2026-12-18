"""Package the submission: one zip with the code and the report, no secrets, no build folders.

Usage (from the project root):  python3 make_submission.py
Creates AskAgent_25L-7826_25L-7836.zip next to this file and verifies that no
file in it contains an API key.
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "AskAgent_25L-7826_25L-7836.zip"

EXCLUDE_DIRS = {
    ".venv", "node_modules", ".next", "__pycache__", ".git",
    "raw",                   # backend/data/raw: 124 MB of downloads, re-created by scripts/collect_corpus.py
    "results_claude_haiku",  # development runs on a paid API, not part of the submitted evaluation
    "results_opus_partial",
}
EXCLUDE_FILES = {".env", ".DS_Store", "AGENTS.md", "CLAUDE.md", "tsconfig.tsbuildinfo", "next-env.d.ts", OUT.name}
KEY_PATTERN = re.compile(rb"(sk-ant-[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|sk-[A-Za-z0-9]{40,})")


def included(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in EXCLUDE_DIRS for part in rel.parts):
        return False
    if path.name in EXCLUDE_FILES or (path.name.startswith(".env") and path.name != ".env.example"):
        return False
    return path.is_file()


def main() -> None:
    files = sorted(p for p in ROOT.rglob("*") if included(p))
    leaks = [p for p in files if KEY_PATTERN.search(p.read_bytes())]
    if leaks:
        sys.exit("Refusing to package: possible API key in " + ", ".join(str(p.relative_to(ROOT)) for p in leaks))
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, Path("AskAgent") / p.relative_to(ROOT))
    size = OUT.stat().st_size / 1_000_000
    print(f"{OUT.name}: {len(files)} files, {size:.1f} MB, no API keys found")


if __name__ == "__main__":
    main()
