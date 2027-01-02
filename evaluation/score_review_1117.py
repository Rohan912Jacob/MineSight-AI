"""Score a local 11.15/11.16 export against the unchanged 11.14 captions."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

FIELDS = ("op", "cell")
VALUES = ("correct", "incorrect", "pending")
COORD = ("page", "table", "row", "column")


def counts(items):
    result = {}
    for field in FIELDS:
        n = {v: sum(x[field] == v for x in items) for v in VALUES}
        n["reviewed"] = n["correct"] + n["incorrect"]
        result[field] = n
    return result


def score(raw, exported):
    source, doc = json.loads(raw), json.loads(exported)
    digest = sha256(raw).hexdigest()
    if not isinstance(doc, dict) or doc.get("run") != digest:
        raise ValueError("Grades do not match the original caption file")
    if not isinstance(source, dict) or source.get("status") != "unverified":
        raise ValueError("Expected the original captions_1114 JSON")
    rows, grades = source.get("rows"), doc.get("grades")
    if not isinstance(rows, list) or not rows or not isinstance(grades, list) or len(rows) != len(grades):
        raise ValueError("Expected one grade per original proposal, including pending grades")
    seen, items = set(), []
    for i, (row, grade) in enumerate(zip(rows, grades), 1):
        if not isinstance(row, dict):
            raise ValueError(f"Invalid source row {i}")
        key = tuple(row.get(k) for k in COORD)
        if any(type(n) is not int or n < 1 for n in key) or key in seen:
            raise ValueError(f"Invalid or duplicate coordinates at cell {i}")
        seen.add(key)
        if (not isinstance(grade, dict) or not isinstance(grade.get("notes"), str)
                or any(grade.get(k) not in VALUES for k in FIELDS)
                or (grade["cell"] == "correct" and grade["op"] != "correct")):
            raise ValueError(f"Invalid or inconsistent grade at cell {i}")
        section, link = row.get("section_context"), row.get("operation_link")
        if (section and link) or any(x is not None and not isinstance(x, dict)
                                     for x in (section, link)):
            raise ValueError(f"Invalid link at cell {i}")
        method = "explicit" if section else link.get("method") if link else "unresolved"
        metric = row.get("metric")
        if not all(isinstance(s, str) and s.strip() for s in (method, metric)):
            raise ValueError(f"Missing method or metric at cell {i}")
        items.append(dict(id=i, **dict(zip(COORD, key)), method=method, metric=metric,
                          op=grade["op"], cell=grade["cell"], notes=grade["notes"]))
    groups = {}
    for field in ("page", "method", "metric"):
        groups[field] = {str(v): counts([x for x in items if x[field] == v])
                         for v in sorted({x[field] for x in items})}
    return dict(run=digest, export_digest=sha256(exported).hexdigest(), total=len(items),
                counts=counts(items), groups=groups,
                pending_ids=[x["id"] for x in items if any(x[f] == "pending" for f in FIELDS)],
                operation_errors=[x["id"] for x in items if x["op"] == "incorrect"],
                cell_errors=[x["id"] for x in items if x["cell"] == "incorrect"],
                items=items)


def ratio(n):
    return f"{n['correct']}/{n['reviewed']}" if n["reviewed"] else "ungraded"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captions", type=Path)
    parser.add_argument("grades", type=Path)
    args = parser.parse_args()
    try:
        report = score(args.captions.read_bytes(), args.grades.read_bytes())
    except (ValueError, OSError) as err:
        parser.error(str(err))
    folder = Path("data/processed/evaluations/score_review_1117")
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.json")
    with dest.open("x", encoding="utf-8") as out:
        json.dump(report, out, indent=2, ensure_ascii=False)
    print("Manual review | proposals", report["total"], "| correct / reviewed")
    for label, field in zip(("Operation", "Full cell"), FIELDS):
        n = report["counts"][field]
        print(label, ratio(n), "| incorrect", n["incorrect"], "| pending", n["pending"])
    for field, groups in report["groups"].items():
        for name, group in groups.items():
            print(field, name, "| operation", ratio(group["op"]), "| full", ratio(group["cell"]))
    print("Incorrect operation IDs", report["operation_errors"])
    print("Incorrect full cell IDs", report["cell_errors"])
    if report["pending_ids"]:
        print("Partial review. First pending ID", report["pending_ids"][0])
    print("Scores cover reviewed proposals only. Undetected cells are outside this review.")
    print("Local report with notes", dest)


if __name__ == "__main__":
    main()
