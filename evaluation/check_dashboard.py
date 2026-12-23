"""Local integration check for the multi-company dashboard. No Ollama required."""

from src.analytics_data import load_facts, observations
from src.production_dashboard import chart, export_frame
from src.index_manager import load_combined_index


def main():
    _, rows = load_combined_index()
    facts, warnings = load_facts(metadata=rows)
    if warnings:
        raise ValueError(" ".join(warnings))

    def check(view, product, unit, expected, basis=None):
        selected = [
            r
            for r in observations(facts, view, unit)
            if r["product"] == product
            and (r["operation"] == "Group" if basis is None else r["basis"] == basis)
        ]
        actual = {
            r["company"] + " " + r["operation"]: (float(r["value"]), r["status"])
            for r in selected
        }
        if actual != expected or len(selected) != len(expected):
            raise AssertionError((view, product, actual, expected))
        chart(selected, view).to_json()
        export_frame(selected).to_csv(index=False)
        print("PASS", view, product)

    check(
        "Annual production",
        "Copper",
        "kt",
        {"BHP Group": (2016.7, ""), "Rio Tinto Group": (883, "")},
    )
    check(
        "Q4 production",
        "Copper",
        "kt",
        {"BHP Group": (516.2, ""), "Rio Tinto Group": (240, "")},
    )
    check(
        "Annual production",
        "Iron ore",
        "Mt",
        {
            "BHP WAIO": (290, ""),
            "BHP Samarco": (12.8, ""),
            "Rio Tinto Pilbara": (327.3, ""),
        },
        "100%",
    )
    check(
        "Annual growth",
        "Copper",
        "%",
        {"BHP Group": (8, ""), "Rio Tinto Group": (11, "")},
    )
    check(
        "2025 vs guidance",
        "Copper",
        "kt",
        {"BHP Group": (1845, "Within"), "Rio Tinto Group": (860, "Above")},
    )
    check(
        "2026 guidance",
        "Copper",
        "kt",
        {"BHP Group": (1800, ""), "Rio Tinto Group": (800, "")},
    )
    check("Annual shipments", "Bauxite", "kt", {"Rio Tinto Group": (43087, "")})
    expected = {"Rio Tinto Pilbara": (91.3, "")}
    if any(r["company"] == "Fortescue" for r in facts):
        expected["Fortescue Group"] = (55.2, "")
        check(
            "Annual shipments",
            "Iron ore",
            "Mt",
            {"Rio Tinto Pilbara": (326.2, ""), "Fortescue Group": (198.4, "")},
            "100%",
        )
        check(
            "Annual shipments",
            "Iron ore",
            "Mt",
            {"Fortescue Group": (196.2, "")},
            "Fortescue share",
        )
        check("Annual ore mined", "Iron ore", "Mt", {"Fortescue Group": (238.9, "")})
        check(
            "Annual ore processed", "Iron ore", "Mt", {"Fortescue Group": (201.1, "")}
        )
    check("Q4 shipments", "Iron ore", "Mt", expected, "100%")
    print("SQLite rows", sum(r["origin"] == "SQLite" for r in facts))
    print(
        "Additional page 1 observations",
        sum(r["origin"] == "PDF summary" for r in facts),
    )


if __name__ == "__main__":
    main()
