"""MineSight holdout v3. Only --full imports the application."""
import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BANK = HERE / "holdout_v3.json"
DIGEST = "d374b1362b1900c724c456aab7c51149a3f32e86df88605a7dfeca1574845da1"
COUNTS = dict(numerical=8, comparison=7, calculation=6, conversation=6,
              explanation=8, unsupported=5, basis_units=5, adversarial=5)
GRADES = ("correct", "citations_supported", "unsupported_claim", "numerical_correct", "notes")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def normalized(text):
    return "".join(x for x in text.casefold() if x.isalnum())


def read_bank(folder=HERE):
    bank = folder / BANK.name
    require(digest(bank) == DIGEST, "Holdout changed. Restore the frozen file.")
    cases = json.loads(bank.read_text(encoding="utf-8"))
    require(Counter(c["category"] for c in cases) == COUNTS, "Wrong category counts")
    require([c["id"] for c in cases] == list(range(3001, 3051)), "Wrong IDs")
    seen = set()
    for name, size in [("minesight_cases.json", 50), ("holdout_v1.json", 32),
                       ("minesight_cases_v2.json", 100), ("holdout_v2.json", 30)]:
        data = json.loads((folder / name).read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            data = data["cases"]
        require(len(data) == size, f"Expected {size} cases in {name}")
        for row in data:
            seen.add(normalized(row["question"]))
            setup = row.get("setup") or []
            for turn in ([setup] if isinstance(setup, str) else setup):
                if isinstance(turn, dict):
                    turn = turn.get("question") or turn.get("content") or ""
                seen.add(normalized(turn))
    require(sum(c["quantitative"] for c in cases) == 31, "Unexpected quantitative count")
    for c in cases:
        require(len(c["setup"]) == int(c["category"] == "conversation"), "Bad setup")
        for text in [*c["setup"], c["question"]]:
            q = normalized(text)
            require(q and q not in seen, f"Duplicate or blank prompt ID {c['id']}")
            seen.add(q)
    return cases


def public_case(c):
    return dict(id=c["id"], category="general", question=c["question"],
                setup=list(c["setup"]), expected="")


def git(*args):
    try:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def cell(value):
    text = str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def collect(cases, folder, execute, resources, manifest):
    with (folder / "evidence.jsonl").open("x", encoding="utf-8") as out, (
        folder / "review.csv"
    ).open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "category", "setup", "question", "resolved", "answer",
                         "route", "error", "quantitative", "review_note", *GRADES])
        for c in cases:
            try:
                row = execute(public_case(c), resources)
                if not isinstance(row, dict):
                    raise TypeError("Expected a result dictionary")
                err = row.get("error") or (row.get("result") or {}).get("error")
                if err or row.get("route") == "error" or not str(row.get("answer") or "").strip():
                    raise RuntimeError(err or "Error route or empty answer")
            except Exception as exc:
                row = {**public_case(c), "error": f"{type(exc).__name__}: {exc}"}
                manifest["errors"].append(c["id"])
            out.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            out.flush()
            error = row.get("error") or ""
            grades = ["no", "na", "no", "no" if c["quantitative"] else "na", "Execution error"] if error else [
                "", "", "", "" if c["quantitative"] else "na", ""]
            writer.writerow([c["id"], c["category"], " ".join(c["setup"]), c["question"],
                             *[cell(row.get(k, "")) for k in ("resolved", "answer", "route")],
                             cell(error), c["quantitative"], c["review_note"], *grades])
            f.flush()
            manifest["attempted"] += 1
            print(c["id"], "ERROR" if error else "recorded", flush=True)


def full(cases):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    base = ROOT / "data/processed/evaluations/holdout_v3"
    for prior in base.glob("*/manifest.json"):
        record = json.loads(prior.read_text(encoding="utf-8"))
        if record.get("status") == "complete" and record.get("bank_sha256") == DIGEST:
            raise SystemExit(f"First completed run already exists in {prior.parent}")
    folder = base / stamp
    manifest = dict(started=stamp, bank_sha256=DIGEST, git_commit=git("rev-parse", "HEAD"),
                    git_status=git("status", "--porcelain"), attempted=0, errors=[], status="interrupted")
    folder.mkdir(parents=True, exist_ok=False)
    print(folder, flush=True)
    path = folder / "manifest.json"
    save(path, manifest)
    try:
        from evaluation.evaluate_minesight_v2 import execute_case
        from src.company_search import catalogue, ROUTER_VERSION
        from src.index_manager import load_combined_index
        from src.embeddings import load_model
        from src.llm import MODEL_NAME
        from src.ollama_manager import ensure_ollama_running
        vectors, metadata = load_combined_index()
        docs = catalogue(metadata)
        require(str(ROUTER_VERSION) == "8.18", "Expected the frozen 8.18 router")
        require(MODEL_NAME == "qwen3:4b-instruct-2507-q4_K_M", "Model differs from baseline")
        manifest.update(router=ROUTER_VERSION, model=MODEL_NAME, shape=list(vectors.shape),
                        reports=docs)
        require(tuple(vectors.shape) == (266, 384) and len(metadata) == 266, "Unexpected index")
        require(len(docs) == 3 and {d["company"] for d in docs.values()} ==
                {"BHP", "Fortescue", "Rio Tinto"}, "Unexpected report collection")
        require(all("2025" in str(d.get("financial_year")) or "2025" in str(d.get("title"))
                    for d in docs.values()), "Check report years")
        save(path, manifest)
        ensure_ollama_running(MODEL_NAME)
        collect(cases, folder, execute_case, (load_model(), vectors, metadata, docs), manifest)
        manifest["status"] = "complete"
    finally:
        manifest["ended"] = datetime.now(timezone.utc).isoformat()
        for name in ("review.csv", "evidence.jsonl"):
            if (folder / name).exists():
                manifest[name] = digest(folder / name)
        save(path, manifest)
    print("Errors", len(manifest["errors"]), "Manual review required.")
    return int(bool(manifest["errors"]))


def review(cases, path):
    folder = path.parent
    require(path.resolve() != (folder / "review.csv").resolve(), "Grade a separate CSV copy")
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    require(m["status"] == "complete" and m["bank_sha256"] == DIGEST, "Wrong run")
    for name in ("review.csv", "evidence.jsonl"):
        require(digest(folder / name) == m[name], "Original run changed")
    def read(file):
        with file.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    original = read(folder / "review.csv")
    rows = read(path)
    require(len(rows) == len(original) == len(cases), "Missing or extra rows")
    totals = Counter()
    for c, raw, r in zip(cases, original, rows):
        require(r["id"] == str(c["id"]) and all(raw[k] == r[k] for k in raw if k not in GRADES),
                f"Changed row or order at {c['id']}")
        if raw["error"]:
            totals["errors"] += 1
            continue
        ok, cite, unsupported, num, notes = [(r[k] or "").strip().lower() for k in GRADES]
        require(ok in ("yes", "no") and cite in ("yes", "no", "na") and
                unsupported in ("yes", "no") and notes and
                num in (("yes", "no") if c["quantitative"] else ("na",)), f"Incomplete grades {c['id']}")
        require(ok != "yes" or (unsupported == "no" and num != "no"), f"Conflicting grades {c['id']}")
        totals["correct"] += ok == "yes"
        totals["numerical"] += num == "yes"
        totals["cited"] += cite == "yes"
        totals["applicable"] += cite != "na"
        totals["unsupported"] += unsupported == "yes"
    for label, n, d in [
        ("Correct", totals["correct"], len(cases)),
        ("Numerical", totals["numerical"], sum(c["quantitative"] for c in cases)),
        ("Citations supported", totals["cited"], totals["applicable"]),
        ("Unsupported claims", totals["unsupported"], len(cases)-totals["errors"])]:
        print(label, f"{n}/{d}", f"{100*n/d:.1f}%" if d else "N/A")
    print("Errors", totals["errors"])
    for category, count in COUNTS.items():
        wins = sum(not raw["error"] and grade["correct"].strip().lower() == "yes"
                   for raw, grade in zip(original, rows) if raw["category"] == category)
        print(category, f"{wins}/{count}")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--full", action="store_true")
    group.add_argument("--review", type=Path)
    args = parser.parse_args()
    cases = read_bank()
    print("Verified 50 cases and 6 setup turns against 212 prior cases.", DIGEST)
    if args.full:
        raise SystemExit(full(cases))
    if args.review:
        review(cases, args.review)
