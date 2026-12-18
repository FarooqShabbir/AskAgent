"""Download the FAST-NUCES public corpus and extract clean text.

Every document keeps its title, source URL and date (the server's Last-Modified
header when present, otherwise the retrieval date) so citations can point back
to the original page.

Usage:  python -m scripts.collect_corpus            (from backend/)
Output: data/raw/<doc_id>.<html|pdf>, data/corpus/<doc_id>.json, data/corpus/manifest.json
"""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CORPUS = ROOT / "data" / "corpus"
BASE = "https://www.nu.edu.pk"
PROSPECTUS = BASE + "/Admissions/ProspectusUpload/"
DOWNLOADS = "https://nu.edu.pk/public/downloads/"

# (doc_id, title, url, kind, category)
SOURCES: list[tuple[str, str, str, str, str]] = [
    # Admissions
    ("adm-eligibility", "Admission Eligibility Criteria", BASE + "/Admissions/EligibilityCriteria", "html", "admissions"),
    ("adm-faq", "Admissions FAQ", BASE + "/Admissions/FAQ", "html", "admissions"),
    ("adm-fee-structure", "Fee Structure", BASE + "/Admissions/FeeStructure", "html", "fees"),
    ("adm-how-to-apply", "How to Apply", BASE + "/Admissions/HowToApply", "html", "admissions"),
    ("adm-schedule", "Admission Schedule", BASE + "/Admissions/Schedule", "html", "calendar"),
    ("adm-scholarship", "Scholarships and Financial Assistance", BASE + "/Admissions/Scholarship", "html", "fees"),
    # Student rules
    ("stu-calendar", "Academic Calendar", BASE + "/Student/Calender", "html", "calendar"),
    ("stu-conduct", "Student Code of Conduct", BASE + "/Student/Conduct", "html", "policy"),
    ("stu-financial-rules", "Financial Rules for Students", BASE + "/Student/FinancialRules", "html", "fees"),
    ("stu-grading", "Grading Policy", BASE + "/Student/Grading", "html", "policy"),
    ("stu-dvp", "Degree Verification Program", BASE + "/Student/dvp", "html", "policy"),
    ("uni-policies", "University Policies", BASE + "/University/Policies", "html", "policy"),
    ("degree-programs", "Degree Programs Offered", BASE + "/Degree-Programs", "html", "courses"),
    # Undergraduate programme pages (course catalogue / road maps)
    *[
        (f"prog-{slug.lower()}", f"Program: {name}", f"{BASE}/Program/{code}", "html", "courses")
        for slug, name, code in [
            ("bscs", "BS Computer Science", "BS(CS)"),
            ("bsai", "BS Artificial Intelligence", "BS(AI)"),
            ("bsds", "BS Data Science", "BS(DS)"),
            ("bsse", "BS Software Engineering", "BS(SE)"),
            ("bscy", "BS Cyber Security", "BS(CY)"),
            ("bsee", "BS Electrical Engineering", "BS(EE)"),
            ("bsce", "BS Computer Engineering", "BS(CE)"),
            ("bscv", "BS Civil Engineering", "BS(CV)"),
            ("bba", "Bachelor of Business Administration", "BBA"),
            ("bsaf", "BS Accounting and Finance", "BS(AF)"),
            ("bsba", "BS Business Analytics", "BS(BA)"),
            ("bsfintech", "BS Financial Technology", "BS(FinTech)"),
        ]
    ],
    # Handbooks
    ("hb-academic-rules-2026", "Academic Rules Handbook 2026", DOWNLOADS + "Academic_Rules_Handbook_2026.pdf", "pdf", "policy"),
    ("hb-student-2026", "Student Handbook 2026", DOWNLOADS + "Student_Handbook_2026.pdf", "pdf", "policy"),
    ("hb-fyp-2023", "Final Year Project Handbook 2023", DOWNLOADS + "FYP-Handbook-2023.pdf", "pdf", "policy"),
    ("hb-ms-2026", "MS Handbook 2026", DOWNLOADS + "MS_HandBook_2026.pdf", "pdf", "policy"),
    # Prospectus 2026 sections
    *[
        (f"pros-{slug}", f"Prospectus 2026: {name}", PROSPECTUS + quote(name + ".pdf"), "pdf", cat)
        for slug, name, cat in [
            ("academic-rules", "Academic Rules and Regulations", "policy"),
            ("admission-info", "Admission Information", "admissions"),
            ("schedules", "Admission and Academic Schedules", "calendar"),
            ("code-of-conduct", "Code of Conduct", "policy"),
            ("fee-info", "Fee Information", "fees"),
            ("financial-assistance", "Financial Assistance and Scholarships", "fees"),
            ("computing-programs", "Computing Programs", "courses"),
            ("engineering-programs", "Engineering Programs", "courses"),
            ("fsm-programs", "FSM Programs", "courses"),
            ("programs-campuses", "Programs Offered and Campuses", "courses"),
            ("transport-hostel", "Transport and Hostel Facilities", "facilities"),
        ]
    ],
]

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AskAgent-coursework/1.0)"}


def _date_from_headers(resp: requests.Response) -> str | None:
    lm = resp.headers.get("Last-Modified")
    if not lm:
        return None
    try:
        return parsedate_to_datetime(lm).date().isoformat()
    except (TypeError, ValueError):
        return None


def _clean(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def html_to_text(raw: bytes) -> str:
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "form"]):
        tag.decompose()
    main = soup.select_one(".main-content") or soup.select_one(".content") or soup.body or soup
    # Flatten tables to pipe-separated rows so grade/fee tables stay readable.
    for table in main.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            if any(cells):
                rows.append(" | ".join(cells))
        table.replace_with("\n" + "\n".join(rows) + "\n")
    for br in main.find_all("br"):
        br.replace_with("\n")
    for block in main.find_all(["p", "li", "h1", "h2", "h3", "h4", "h5", "div", "tr"]):
        block.insert_after("\n")
    return _clean(main.get_text())


def pdf_to_text(path: Path) -> tuple[str, int]:
    reader = PdfReader(str(path))
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            t = page.extract_text() or ""
        except Exception as exc:  # malformed page: keep going, note it
            t = f"[page {i} could not be extracted: {exc}]"
        pages.append(f"[Page {i}]\n{t}")
    return _clean("\n\n".join(pages)), len(reader.pages)


def collect(force: bool = False) -> list[dict]:
    RAW.mkdir(parents=True, exist_ok=True)
    CORPUS.mkdir(parents=True, exist_ok=True)
    retrieved = datetime.now(timezone.utc).date().isoformat()
    manifest = []
    session = requests.Session()
    session.headers.update(HEADERS)

    for doc_id, title, url, kind, category in SOURCES:
        raw_path = RAW / f"{doc_id}.{kind}"
        out_path = CORPUS / f"{doc_id}.json"
        if out_path.exists() and not force:
            manifest.append({k: v for k, v in json.loads(out_path.read_text()).items() if k != "text"})
            continue
        try:
            resp = session.get(url, timeout=60)
            resp.raise_for_status()
        except requests.RequestException as exc:
            print(f"  SKIP {doc_id}: {exc}", file=sys.stderr)
            continue
        raw_path.write_bytes(resp.content)
        pages = None
        if kind == "pdf":
            text, pages = pdf_to_text(raw_path)
        else:
            text = html_to_text(resp.content)
        if len(text) < 300:
            print(f"  SKIP {doc_id}: only {len(text)} chars extracted", file=sys.stderr)
            continue
        doc = {
            "doc_id": doc_id,
            "title": title,
            "source": url,
            "date": _date_from_headers(resp) or retrieved,
            "retrieved": retrieved,
            "category": category,
            "kind": kind,
            "pages": pages,
            "chars": len(text),
            "text": text,
        }
        out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
        manifest.append({k: v for k, v in doc.items() if k != "text"})
        print(f"  ok   {doc_id:28s} {kind:4s} {len(text):>8,d} chars")
        time.sleep(0.5)  # be polite to the university server

    (CORPUS / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"\n{len(manifest)} documents in corpus")
    return manifest


if __name__ == "__main__":
    collect(force="--force" in sys.argv)
