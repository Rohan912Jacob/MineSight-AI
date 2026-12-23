"""Frozen question holdout for MineSight V3. No application imports during --check."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
import re
import subprocess
import unicodedata

from evaluation import evaluate_minesight as base

HERE = Path(__file__).resolve().parent
BANK = HERE / "holdout_v1.json"
VERSION = "3b53fb9937a397e0583af8c3fb40ebdbe02897ff2b802b6c081d2756b4afbeb3"


def key(text):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))


def validate(cases, dev):
    if [c["id"] for c in cases] != list(range(101,133)):
        raise ValueError("Expected unique ordered IDs 101 through 132")
    counts = Counter(c["category"] for c in cases)
    if len(counts) != 8 or set(counts.values()) != {4}:
        raise ValueError("Expected four cases in each of eight categories")
    seen = {key(c["question"]) for c in dev}
    pairs = set()
    for c in cases:
        q = key(c["question"])
        pair = (key(c["setup"]), q)
        if not q or pair in pairs or q in seen or not c["expected"].strip():
            raise ValueError(f"Duplicate prompt or missing reference at {c['id']}")
        seen.add(q)
        pairs.add(pair)
        if bool(c["setup"]) != (c["category"] == "followup"):
            raise ValueError("Inconsistent follow-up setup")
        if bool(c["pages"]) == (c["category"] == "unsupported"):
            raise ValueError("Incorrect source scope")
        for name, pages in c["pages"].items():
            if not pages or any(not 1 <= n <= {"BHP":14, "Rio Tinto":34}[name] for n in pages):
                raise ValueError("Invalid page reference")
        for v in c["values"]:
            base.matches(v, "")
    return counts


def load():
    raw = BANK.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != VERSION:
        raise ValueError("The frozen holdout has changed. Restore the original JSON.")
    cases = json.loads(raw)
    dev = json.loads((HERE / "minesight_cases.json").read_text(encoding="utf-8-sig"))
    if len(dev) != 50:
        raise ValueError("Expected the original 50 development questions.")
    counts = validate(cases, dev)
    print("32 questions verified. No exact normalised question overlap with the 50 development cases.")
    print(dict(counts))
    return cases


def grade(path, cases):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != len(cases) or {r["id"]: (r["setup"], r["question"]) for r in rows} != {
            str(c["id"]): (c["setup"], c["question"]) for c in cases}:
        raise ValueError("This CSV does not match the frozen questions and setups.")
    if any(r["correct"].strip().lower() not in ("yes","no") for r in rows):
        raise ValueError("Grade all 32 answers yes or no before reporting accuracy.")
    base.review(path)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--full", action="store_true")
    mode.add_argument("--review", type=Path)
    args = parser.parse_args()
    cases = load()
    if args.review:
        return grade(args.review, cases)
    if not args.full:
        return
    from src.company_search import ask, catalogue
    from src.conversation_memory import resolve_query
    from src.embeddings import load_model
    from src.index_manager import load_combined_index
    from src.ollama_manager import ensure_ollama_running
    from src.llm import MODEL_NAME
    vectors, rows = load_combined_index()
    docs = catalogue(rows)
    if (len(docs) != 2 or {d["company"] for d in docs.values()} != {"BHP","Rio Tinto"}
            or any(str(d["financial_year"]) != "2025" for d in docs.values())
            or tuple(vectors.shape) != (244,384)):
        raise ValueError("Expected the two 2025 reports and the original 244 x 384 index.")
    ensure_ollama_running(MODEL_NAME)
    model = load_model()
    folder = base.OUT / "holdout_v1" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    try:
        revision = subprocess.check_output(["git","rev-parse","HEAD"], cwd=HERE,
                                           stderr=subprocess.DEVNULL, text=True).strip()
        dirty = bool(subprocess.check_output(["git","status","--porcelain","--","src"],
                                              cwd=HERE.parent, text=True))
    except (OSError, subprocess.CalledProcessError):
        revision, dirty = None, None
    # The shared runner calls ask with just the setup or resolved question and runtime resources.
    results = base.run(cases, ask, resolve_query, model, vectors, rows, docs, folder)
    manifest = dict(bank_sha256=VERSION, model=MODEL_NAME, git_commit=revision, src_dirty=dirty,
                    shape=list(vectors.shape), reports=sorted(docs), split="holdout")
    (folder/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    # The original summary only displays known/variant metrics.
    print("HOLDOUT screening only. All 32 require review.")
    for name in sorted({k for r in results for k in r["checks"]}):
        checks = [r["checks"][name] for r in results if name in r["checks"]]
        print(f"{name} {sum(checks)}/{len(checks)}")
    if any("error" in r for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
