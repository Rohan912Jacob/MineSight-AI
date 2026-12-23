"""Check the live SQL integration without running a model or rebuilding data."""

from contextlib import closing
import sqlite3
from unittest.mock import patch
from src.company_search import ask, catalogue
from src.index_manager import load_combined_index
from src.production_store import DB, signature


def main():
    if not DB.exists():
        raise SystemExit("Build first with python -m src.production_store")
    vectors, rows = load_combined_index()
    docs = catalogue(rows)
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if signature(rows) != db.execute("SELECT digest FROM snapshot").fetchone()[0]:
            raise SystemExit("Index changed. Run python -m src.production_store again.")
        print("SQLite facts by company and metric")
        for record in db.execute(
            "SELECT company,metric,count(*) FROM facts GROUP BY company,metric"
        ):
            print(*record)
    checks = [
        ("BHP WAIO iron ore output in Q4 FY25 in kt", ("68,300 kt",)),
        ("Rio Tinto recycled aluminium output in 2025 in Mt", ("0.269 Mt",)),
        (
            "Compare Rio Tinto bauxite production and third party shipments in 2025 in kt",
            ("62,400 kt", "43,087 kt"),
        ),
        ("BHP Samarco iron ore production on a 100% basis FY25", ("12.8 Mt",)),
        ("Rio Tinto lithium carbonate equivalent guidance in 2026", ("61–64 kt",)),
        (
            "BHP steelmaking coal production both reported and 100% basis FY25",
            ("18.0 Mt", "36.0 Mt"),
        ),
    ]
    with patch(
        "src.company_search.retrieve",
        side_effect=AssertionError("Unexpected RAG fallback"),
    ):
        for q, expected in checks:
            result = ask(q, None, vectors, rows, docs)
            if result.get("engine") != "sqlite" or not all(
                v in result["answer"] for v in expected
            ):
                raise AssertionError((q, result["answer"]))
            print("PASS", q)


if __name__ == "__main__":
    main()
