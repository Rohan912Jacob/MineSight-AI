"""Read-only architecture inventory. Does not import the app or load models."""
import argparse
import ast
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data/processed/minesight_production_v1.sqlite3"

# Scope the scan to decision points. A reference is a review lead, not a defect.
CHECKS = (
    ("Snapshot", "production_store", "build", "required reports and row counts"),
    ("PDF adapter", "analytics_data", "rio_details", "additional facts read outside SQLite"),
    ("Calendar", "analytics_data", "yr", "year and year-end assumptions"),
    ("Scope", "company_search", "scope", "company inferred from operation"),
    ("Planning", "query_planner", "create_query_plan", "accepted periods"),
    ("Validation", "intelligent_router", "validate_execution_plan", "accepted periods and companies"),
    ("Execution", "query_executor", "resolve_view", "annual and quarter mapping"),
    ("Comparison", "comparison_targets", "bind_comparison", "per-company target restrictions"),
    ("Arithmetic", "derived_metrics", "INTERVALS", "basis and site defaults"),
    ("Memory", "metric_followups", "metric_reply", "period and company switches"),
    ("Evidence", "report_evidence", "RULES", "exact passage patterns"),
)


def symbols(path):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    result = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            result[node.name] = node
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    result[target.id] = node
    return result


def inventory(root):
    for area, module, name, reason in CHECKS:
        path = root / "src" / (module + ".py")
        node = symbols(path).get(name) if path.is_file() else None
        position = f"L{node.lineno}" if node else "missing or moved"
        print(f"{area:12} {path.name} {position}  {name} — {reason}")


def periods(root):
    """Inspect literal year allowlists without executing any application code."""
    for module, function in [("query_planner", "create_query_plan"),
                             ("intelligent_router", "validate_execution_plan"),
                             ("query_executor", "resolve_view")]:
        path = root / "src" / (module + ".py")
        node = symbols(path).get(function) if path.is_file() else None
        values = set()
        if node:
            for item in ast.walk(node):
                if isinstance(item, (ast.Set, ast.Tuple, ast.List)):
                    for value in item.elts:
                        if isinstance(value, ast.Constant) and isinstance(value.value, str):
                            if re.fullmatch(r"(?:Q[1-4] )?(?:FY(?:20)?\d{2}|20\d{2})", value.value):
                                values.add(value.value)
        yield module, values


def coverage(path):
    """Read only scope and units. Never fetch quantities, PDF text or embeddings."""
    if not path.is_file():
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        return db.execute("""
            SELECT company, product, operation, basis, metric, period, unit,
                   COUNT(*) AS rows, COUNT(DISTINCT filename) AS reports
            FROM facts
            GROUP BY company, product, operation, basis, metric, period, unit
            ORDER BY company, product, operation, basis, metric, period, unit
        """).fetchall()


def summary(rows):
    groups = defaultdict(lambda: [set(), set(), 0])
    for company, product, operation, basis, metric, period, unit, count, reports in rows:
        item = groups[company, metric]
        item[0].add(period)
        item[1].add(unit)
        item[2] += count
    for (company, metric), (years, units, count) in sorted(groups.items()):
        print(f"{company} | {metric} | {', '.join(sorted(years))} | {', '.join(sorted(units))} | {count}")
    print("Ambiguous scopes across reports:", sum(row[-1] > 1 for row in rows))
    print("Repeated scopes within a report:", sum(row[-2] > row[-1] for row in rows))
    print("SQLite only. Direct PDF, narrative and derived values are outside this inventory.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB)
    args = parser.parse_args()
    print("Phase 10.1 | Source decision points")
    inventory(ROOT)
    print("\nPeriod literals in collections (not proof of live route coverage)")
    for name, values in periods(ROOT):
        print(name, ", ".join(sorted(values)) or "no fixed list detected")
    print("\nCompany | metric | period | unit | SQLite rows")
    if args.db.is_file():
        summary(coverage(args.db))
    else:
        print("Snapshot unavailable. Skipping SQLite inspection. No file created.")


if __name__ == "__main__":
    main()
