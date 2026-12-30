"""Replay familiar V3 prompts as development data. Only --full imports MineSight."""
import argparse
import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from evaluation import evaluate_holdout_v3 as v3
from evaluation.evaluate_holdout_v3 import require

BASE = v3.ROOT / "data/processed/evaluations"
OUT = BASE / "regression_970"
KIND = "development regression 9.7"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def checked_run(folder, cases):
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    require(m.get("status") == "complete" and m.get("bank_sha256") == v3.DIGEST,
            "Incomplete run or different prompt bank")
    for name in ("review.csv", "evidence.jsonl"):
        require(v3.digest(folder / name) == m[name], f"Changed original file: {name}")
    rows = read(folder / "review.csv")
    require(len(rows) == m["attempted"] == len(cases), "Unexpected row count")
    for row, case in zip(rows, cases):
        require(row["id"] == str(case["id"]) and row["question"] == case["question"]
                and row["setup"] == " ".join(case["setup"]), "Prompt or order changed")
    return m, rows


def baseline(cases):
    candidates = []
    for path in (BASE / "holdout_v3").glob("*/manifest.json"):
        m = json.loads(path.read_text(encoding="utf-8"))
        if m.get("status") == "complete" and m.get("bank_sha256") == v3.DIGEST:
            candidates.append(path.parent)
    require(len(candidates) == 1, "Expected one completed original V3 run in holdout_v3")
    folder, = candidates
    m, rows = checked_run(folder, cases)
    require(str(m["router"]) == "8.18", "Expected the original 8.18 baseline")
    print("Verified baseline", folder.name, "with", len(rows), "cases")
    return folder, m, rows


def comparison(folder, before, after):
    require([r["id"] for r in before] == [r["id"] for r in after], "Unpaired runs")
    fields = ("route", "resolved", "answer", "error")
    counts = {k: 0 for k in fields}
    with (folder / "comparison.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "category", "question", "changed_fields"] +
                        [f"{k}_{tag}" for k in fields for tag in ("before", "after")])
        for a, b in zip(before, after):
            changes = [k for k in fields if a[k] != b[k]]
            for k in changes:
                counts[k] += 1
            writer.writerow([a["id"], a["category"], v3.cell(a["question"]), ", ".join(changes)] +
                            [v3.cell(r[k]) for k in fields for r in (a, b)])
    print("Changed fields (manual review required)", counts)
    return counts


def run(cases, original, before, execute, resources, info):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    folder = OUT / stamp
    folder.mkdir(parents=True, exist_ok=False)
    print(folder, flush=True)
    m = dict(info, kind=KIND, bank_sha256=v3.DIGEST, started=stamp, attempted=0,
             baseline=original.name, errors=[], status="interrupted")
    path = folder / "manifest.json"
    v3.save(path, m)
    try:
        v3.collect(cases, folder, execute, resources, m)
        m["changes"] = comparison(folder, before, read(folder / "review.csv"))
        shutil.copyfile(folder / "review.csv", folder / "graded.csv")
        m["status"] = "complete"
    finally:
        m["ended"] = datetime.now(timezone.utc).isoformat()
        for name in ("review.csv", "evidence.jsonl", "comparison.csv"):
            if (folder / name).exists():
                m[name] = v3.digest(folder / name)
        v3.save(path, m)
    print("Execution errors", len(m["errors"]), "of", len(cases))
    print("Review graded.csv against evidence.jsonl. Keep the original files unchanged.")
    return int(bool(m["errors"]))


def full(cases, original, old, before):
    from evaluation.evaluate_minesight_v2 import execute_case
    from src.company_search import catalogue, ROUTER_VERSION
    from src.index_manager import load_combined_index
    from src.embeddings import load_model
    from src.llm import MODEL_NAME
    from src.ollama_manager import ensure_ollama_running

    require(str(ROUTER_VERSION) == "9.7", "Check the router version")
    require(MODEL_NAME == old["model"], "Model differs from baseline")
    vectors, metadata = load_combined_index()
    docs = catalogue(metadata)
    require(list(vectors.shape) == old["shape"] and len(metadata) == old["shape"][0],
            "Index shape differs from baseline")
    require({k: d["company"] for k, d in docs.items()} ==
            {k: d["company"] for k, d in old["reports"].items()}, "Report identifiers changed")
    info = dict(router=ROUTER_VERSION, model=MODEL_NAME, reports=docs, shape=list(vectors.shape),
                git_commit=v3.git("rev-parse", "HEAD"), git_status=v3.git("status", "--porcelain"),
                baseline_evidence=old["evidence.jsonl"])
    ensure_ollama_running(MODEL_NAME)
    return run(cases, original, before, execute_case, (load_model(), vectors, metadata, docs), info)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--full", action="store_true")
    mode.add_argument("--review", type=Path)
    args = parser.parse_args()
    cases = v3.read_bank()
    original, old, before = baseline(cases)
    if args.full:
        return full(cases, original, old, before)
    if args.review:
        m, _ = checked_run(args.review.parent, cases)
        require(m.get("kind") == KIND and m.get("baseline_evidence") == old["evidence.jsonl"],
                "Expected a Phase 9.7 regression paired to this baseline")
        totals = v3.review(cases, args.review)
        print("Development regression. Provisional baseline 11/50. Change in correct answers:",
              f"{totals['correct'] - 11:+d}")
    else:
        print("Phase 9.7 ready. No model loaded. Original holdout remains unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
