"""Print coverage only. Never print report passages or load Ollama."""
from collections import Counter
from src.data_catalogue import DIMENSIONS, load_catalogue


def main():
    catalogue = load_catalogue()
    print("MineSight 10.2 | Read-only catalogue")
    print("Input rows:", catalogue.raw_count, "| Distinct observations:", len(catalogue.observations))
    origins = Counter(origin for row in catalogue.observations for origin in {s.origin for s in row.sources})
    print("Observations by source (can overlap):", dict(origins))
    scopes = Counter(tuple(getattr(row, k) for k in DIMENSIONS) for row in catalogue.observations)
    print("Conflicting scopes:", sum(n > 1 for n in scopes.values()))
    print("Scopes in multiple reports:", sum(n > 1 for n in Counter(key[:-1] for key in scopes).values()))
    for company in catalogue.values("company"):
        rows = catalogue.select(company=company)
        print(f"\n{company} | {len(rows)} observations")
        for key in ("product", "operation", "metric", "period", "basis", "unit"):
            print(" ", key, "=", ", ".join(catalogue.values(key, company=company)))
    print("\nRegistered uploads without structured facts:", len(catalogue.unrepresented))
    for company, filename in catalogue.unrepresented:
        print(" ", company, filename)
    for note in catalogue.warnings:
        print("Warning:", note)


if __name__ == "__main__":
    main()
