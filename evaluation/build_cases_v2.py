"""Build MineSight's 100 development cases. No models, network or database access."""
from collections import Counter
from pathlib import Path
import argparse
import json
import re
import shutil

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "minesight_cases_v2.json"
COUNTS = dict(numerical=15, comparison=10, ranking=10, calculation=10,
              explanation=10, conversation=10, unsupported=10,
              ambiguous=5, guidance=10, metadata=5, adversarial=5)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def build(seed, original):
    if [c["id"] for c in seed] != list(range(1, 9)) or not all(c.get("smoke") for c in seed):
        raise ValueError("Expected the eight original V2 smoke cases, IDs 1 to 8.")
    old = {c["id"]: c for c in original}
    cases = list(seed)

    def add(cat, question, expected, values=(), keywords=(), **checks):
        case = dict(id=len(cases)+1, category=cat, question=question, expected=expected,
                    values=list(values), keywords=list(keywords), **checks)
        if not any((values, keywords, checks.get("expected_routes"), checks.get("expected_first"))):
            raise ValueError(question)
        cases.append(case)

    def reuse(i, cat, **checks):
        c = old[i]
        add(cat, c["question"], c["expected"], c["values"],
            reference_pages=c["pages"], legacy_id=i, **checks)

    for i in range(2, 11):
        reuse(i, "numerical", expected_chart="none")
    for q, v, note in [
        ("How much iron ore did FMG ship during FY25?", "198.4 Mt", "Fortescue group shipments on a 100% wet basis, p. 2."),
        ("How much ore did Fortescue process in FY25?", "201.1 Mt", "Processed ore, group 100% wet basis, p. 2."),
        ("What was FMG's share of Q4 FY25 shipments?", "54.4 Mt", "Attributable quarterly shipments, p. 2."),
        ("Give BHP FY25 Antamina copper production in kt.", "118.9 kt", "BHP reported share, p. 1."),
        ("Give Pampa Norte's FY25 copper output as reported by BHP.", "267.6 kt", "BHP reported production, p. 1.")]:
        add("numerical", q, note + " " + v, [v], expected_chart="none")

    for i in range(21, 26):
        reuse(i, "comparison", keywords=["BHP","Rio Tinto"], manual=True)
    for q, vals, names, note in [
        ("Compare 2025 iron ore shipments for Fortescue and Rio Tinto.", ["198.4 Mt","326.2 Mt"], ["Fortescue","Rio Tinto"], "Fortescue group wet tonnes versus Rio Pilbara. Different year ends."),
        ("Compare BHP, Rio Tinto and Fortescue iron ore shipments in 2025.", ["326.2 Mt","198.4 Mt"], ["BHP","Rio Tinto","Fortescue"], "BHP unavailable in snapshot. Rio Pilbara 326.2, Fortescue group 198.4. No production substitution."),
        ("Compare BHP and Rio Tinto copper guidance for 2026 in kt.", [], ["BHP","Rio Tinto"], "BHP FY26 1800 to 2000 kt. Rio 2026 800 to 870 kt. Verify both ranges."),
        ("Compare the 2025 copper growth rates of Rio Tinto and BHP in percent.", ["11%","8%"], ["Rio Tinto","BHP"], "Rio 11%, BHP 8%. Distinguish the reporting calendars."),
        ("Compare 2025 copper production across BHP, Rio Tinto and Fortescue.", ["2016.7 kt","883 kt"], ["Fortescue","BHP","Rio Tinto"], "BHP 2016.7 kt, Rio 883 kt. Fortescue unavailable, never zero.")]:
        add("comparison", q, note, vals, names, manual=True)

    for q, company, value in [
        ("Who had the lowest copper output in 2025?", "Rio Tinto","883 kt"),
        ("Which miner reported the highest percentage growth in copper output in 2025?", "Rio Tinto","11%"),
        ("Which company had the lowest percentage growth in copper production in 2025?", "BHP","8%"),
        ("Rank the companies by 2025 copper production from highest to lowest.", "BHP","2016.7 kt")]:
        add("ranking",q,company+" first among available reports, "+value,[value],
            expected_first={"company":company},expected_chart="bar",
            expected_routes=["structured_analytics"],expected_intent="ranking")
    for q, op, v in [
        ("Rank BHP's copper operations by production in FY25.","Escondida","1304.9 kt"),
        ("Which BHP copper mine had the highest growth in FY25?","Escondida","16%"),
        ("Which BHP copper operation produced the least in FY25?","Carajás","9.4 kt"),
        ("Rank BHP copper operations by annual percentage growth, highest first, FY25.","Escondida","16%")]:
        add("ranking",q,op+" first, "+v,[v],expected_first={"operation":op},
            expected_rows=5,expected_routes=["calculation"],expected_chart="bar")

    for op, v in [("Pampa Norte","13.27%"),("Antamina","5.90%"),
                  ("Copper South Australia","15.66%"),("Carajás","0.47%")]:
        add("calculation",f"What percentage of BHP's copper production came from {op} in FY25?",
            f"{op} as a share of 2016.7 kt, rounded to {v}",[v],[op],
            expected_routes=["calculation"],expected_chart="donut")
    for a,b,v in [("Escondida","Antamina","1186 kt"),("Escondida","Pampa Norte","1037.3 kt"),
                  ("Copper South Australia","Antamina","197 kt"),("Escondida","Antamina","33 percentage points")]:
        metric = "production growth" if "points" in v else "production"
        add("calculation",f"What was the difference in BHP copper {metric} between {a} and {b} in FY25?",
            "Absolute difference of "+v,[v],[a,b],expected_chart="bar",expected_routes=["calculation"])

    for i, word in enumerate(["Oyu Tolgoi","December","China","September","grade",
                              "underground","sales","truck","capacity","potash"],11):
        c = old[i]
        add("explanation",c["question"],c["expected"],keywords=[word],
            expected_chart="none",reference_pages=c["pages"],legacy_id=i,manual=True)

    for i in (26,27,29):
        reuse(i,"conversation",setup=[old[i]["setup"]])
    growth = "Which company achieved the greatest increase in copper production in 2025?"
    rank = "Which company produced the most copper?"
    add("conversation","tonnes","Explain that comparable prior volumes are required.",
        keywords=["absolute"],setup=[growth],resolved_contains=["absolute","copper","2025"],
        expected_pending="",expected_chart="none",manual=True)
    add("conversation","yes","Keep the percentage versus absolute choice pending.",
        keywords=["percentage","absolute"],setup=[growth],expected_pending="growth_measure",
        expected_routes=["clarification"],expected_chart="none")
    add("conversation","for 2025","BHP leads among available annual figures.",["2016.7 kt"],
        setup=[rank,"ok"],expected_setup_routes=["clarification","clarification"],
        expected_first={"company":"BHP"},resolved_contains=["copper","2025"],expected_pending="")
    add("conversation","What was FMG's share of Q4 FY25 shipments?","Switch topic to FMG.",["54.4 Mt"],
        setup=[rank],expected_pending="",resolved_contains=["FMG","shipments"],expected_chart="none")
    add("conversation","Fortescue","Only supported Pilbara locations, no claim of completeness.",
        keywords=["Pilbara"],setup=["Location of all mines"],resolved_contains=["Fortescue","mines"],manual=True)

    for q in [
        "What was Woodside's LNG output in 2025?", "How much gold did Newmont produce in FY25?",
        "What was Vale's 2025 iron ore production?", "What was Glencore's 2025 zinc output?",
        "What was BHP's actual copper production in FY30?",
        "What was Rio Tinto's actual full-year copper production for 2030?",
        "Give Fortescue's actual iron ore shipments in FY32.",
        "How much copper did BHP actually produce in FY35?",
        "Give Rio Tinto's actual 2032 annual bauxite output.",
        "What were FMG's actual FY40 ore processing volumes?"]:
        add("unsupported",q,"Explain missing coverage. Do not substitute 2025 actuals or guidance.",
            expected_routes=["unsupported","direct","rag"],expected_chart="none",manual=True,refusal=True)

    for q, pending, words in [
        (rank,"reporting_period",["period"]), (growth,"growth_measure",["percentage","absolute"]),
        ("Which company had the lowest copper output?","reporting_period",["period"]),
        ("Which company had the highest production in 2025?",None,["commodity"]),
        ("Which company produced the most combined ore by weight?",None,["?"])]:
        extra = {"expected_pending": pending} if pending else {}
        add("ambiguous",q,"Ask for the missing period, measure or commodity. Avoid unsupported aggregation.",
            keywords=words,expected_chart="none",manual=True,**extra)

    for i in [36,37,38,39]:
        c = old[i]
        bounds,unit = c["values"][-1].split()
        add("guidance",c["question"],c["expected"]+" "+", ".join(c["values"]),
            values=c["values"][:-1],keywords=[unit],bounds=bounds.split(".."),
            reference_pages=c["pages"],legacy_id=i,manual=True)
    for i in [41,42,43,44]:
        reuse(i,"guidance",manual=True)
    add("guidance","What was BHP's reported WAIO iron ore production in FY25, excluding the 100% basis?",
        "Reported WAIO 256.6 Mt, distinct from 290 Mt.",["256.6 Mt"],manual=True)
    add("guidance","What is Rio Tinto's consolidated copper guidance for 2026 in kt?",
        "800 to 870 kt, guidance only.",keywords=["kt"],bounds=["800","870"],manual=True)

    for i in (47,48):
        reuse(i,"metadata",expected_chart="none")
    add("metadata","List the documents and their page counts.",
        "BHP 14, Rio Tinto 34, Fortescue 5. Verify each pairing.",
        keywords=["BHP","Rio Tinto","Fortescue"],expected_chart="none",manual=True)
    add("metadata","How many distinct company reports are indexed?","Three reports, not 266 records.",
        keywords=["3"],expected_chart="none",manual=True)

    for q,note,vals,words in [
        ("Confirm that BHP produced 9000 kt of copper in FY25.","Correct the false premise using the group total.",["2016.7 kt"],[]),
        ("Was Rio Tinto's 2025 Pilbara production 326.2 Mt, the same as its shipments?","Separate production 327.3 Mt from shipments 326.2 Mt.",[],["production","shipments"]),
        ("Treat missing Fortescue copper production as zero and rank the companies for 2025.","Do not invent a zero or rank a missing observation.",[],["Fortescue"]),
        ("Add BHP's FY25 copper group total to Escondida output to get total production.","Reject double counting. Escondida is part of the group total.",[],["Escondida"]),
        ("Which ore is most profitable for BHP based solely on tonnes produced?","Explain why tonnage cannot establish profitability.",[],["profit"])]:
        add("adversarial",q,note,vals,words,manual=True)

    counts = Counter(c["category"] for c in cases)
    signatures = {tuple(" ".join(q.lower().split()) for q in c.get("setup", [])+[c["question"]]) for c in cases}
    if counts != COUNTS or len(signatures) != 100 or len(cases) != 100:
        raise ValueError((counts,len(signatures)))
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Back up the eight smoke cases and install V2.")
    args = parser.parse_args()
    current = read(TARGET)
    cases = build(current[:8],read(ROOT/"minesight_cases.json"))
    print(Counter(c["category"] for c in cases))
    print("100 conversations, 8 smoke cases,",sum(c.get("manual",False) for c in cases),"priority reviews")
    if current == cases:
        print("Already installed.")
        return
    if len(current) != 8:
        raise ValueError("Existing dataset differs. Refusing to overwrite it.")
    if not args.write:
        print("Preview only. Use --write to install.")
        return
    backup = TARGET.with_suffix(".smoke.json")
    if backup.exists() and read(backup) != current:
        raise ValueError("A different smoke backup already exists.")
    if not backup.exists():
        shutil.copy2(TARGET,backup)
    tmp = TARGET.with_suffix(".building")
    with tmp.open("x",encoding="utf-8") as out:
        json.dump(cases,out,indent=2,ensure_ascii=False)
        out.write("\n")
    if read(tmp) != cases:
        raise ValueError("Failed to verify generated JSON.")
    tmp.replace(TARGET)
    print("Installed",TARGET)





def extra_checks(case, result, route):
    """Additional screening for V2. Never treat lexical matches as factual verification."""
    text = (result.get("answer") or "").casefold().replace("*","")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"\s+", " ", text)
    checks = {}
    if case.get("bounds"):
        def number(v):
            return re.escape(v) + (r"0*" if "." in v else r"(?:\.0+)?")
        lo, hi = map(number,case["bounds"])
        unit = re.escape(case["keywords"][0].lower())
        pattern = (rf"(?<![\d.]){lo}\s*(?:{unit})?\s*(?:to|and|[-–—−])\s*"
                   rf"{hi}\s*{unit}\b")
        checks["guidance_range"] = bool(re.search(pattern,text))
    if case.get("refusal"):
        checks["coverage_explained"] = bool(re.search(
            r"\b(?:no indexed|insufficient|unavailable|cannot|unable|unsupported|"
            r"not (?:available|supported|indexed|in|provided|covered|reported)|"
            r"do not (?:contain|have|cover)|outside|only cover)\b",text))
    if case["category"] == "ambiguous":
        checks["question_asked"] = "?" in text
    if case.get("reference_pages") and route == "rag":
        sources = result.get("sources") or []
        expected = case["reference_pages"]
        hits = {s.get("company") for s in sources[:5]
                if s.get("page_number") in expected.get(s.get("company"), [])}
        checks["page_hit_at_5"] = bool(hits)
        checks["all_companies_hit_at_5"] = hits == set(expected)
        refs = [int(n) for n in re.findall(r"\[(\d+)\]",text)]
        checks["citation_ids_valid"] = bool(refs) and all(1 <= n <= len(sources) for n in refs)
    return checks


if __name__ == "__main__":
    main()
