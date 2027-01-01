"""Synthetic transfer screen. Command family supplied. No production data or chat history."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from src.catalogue_executor import run_question
from src.catalogue_math import calculate_question
from src.data_catalogue import build_catalogue


def row(page, amount, **changes):
    r = dict(company="Marble Finch", operation="Cedar", product="Cobalt", period="FY31",
             basis="reported", metric="production", unit="kt", amount=amount, page=page,
             origin="synthetic", evidence="Fictional test data")
    r.update(changes)
    return dict(r, filename=r["company"] + ".pdf")


R = {r["page"]: r for r in [
    row(1,"15"), row(2,"12",period="FY30"), row(3,"22",basis="100%"),
    row(4,"4.5",period="Q3 FY31"), row(5,"9000",operation="Birch",unit="t"),
    row(6,"13",metric="shipments"), row(7,"16",upper_bound="21",metric="guidance",period="FY32"),
    row(8,"8",metric="growth",unit="%"), row(9,"-3",metric="growth",unit="%",operation="Birch"),
    row(10,"10",operation="Birch",period="FY30"),
    row(11,"0.75",company="Orchid Basin",operation="Group",product="Potash",unit="Mt",period="2031"),
    row(12,"155",company="Orchid Basin",operation="Group",product="Potash",period="Q2 2031"),
    row(13,"700",company="Orchid Basin",operation="Group",product="Potash",period="2031",metric="shipments"),
    row(14,"0.8",company="Orchid Basin",operation="Group",product="Potash",period="2032",
        unit="Mt",metric="guidance",upper_bound="0.95"),
    row(15,"17",company="Quartz Haven",operation="Hollow",product="Cobalt",period="2031"),
    row(16,"11",company="Quartz Haven",operation="Hollow",product="Cobalt",period="2030"),
]}
# Question, expected classification, source pages, unit, expected calculation.
BANK = [
 ("Marble Finch, Cedar, FY31. Give reported cobalt output in tonnes.","lookup",[1],"t",None),
 ("At full ownership (100%), how many kt of cobalt did Marble Finch produce at Cedar in FY31?","lookup",[3],"kt",None),
 ("I need Cedar's reported cobalt shipments for Marble Finch in FY31, in kt.","lookup",[6],"kt",None),
 ("Pull Marble Finch's reported third-quarter FY31 cobalt production at Cedar in kt.","lookup",[4],"kt",None),
 ("For 2031, convert Orchid Basin group reported potash production into kilotonnes.","lookup",[11],"kt",None),
 ("How much potash did Orchid Basin produce as reported for the group in Q2 2031, in Mt?","lookup",[12],"Mt",None),
 ("What range in kt did Orchid Basin report as group potash guidance for 2032?","lookup",[14],"kt",None),
 ("Quartz Haven's Hollow operation produced how many tonnes of cobalt as reported in 2030?","lookup",[16],"t",None),
 ("Compare Marble Finch's reported FY31 cobalt output in kt at Birch and Cedar.","comparison",[5,1],"kt",None),
 ("For Orchid Basin group in 2031, compare reported potash shipments versus production in Mt.","comparison",[13,11],"Mt",None),
 ("Show Marble Finch Cedar FY31 cobalt production on reported and 100% bases side by side in kt.","comparison",[1,3],"kt",None),
 ("Compare reported cobalt production in kt at Quartz Haven Hollow in 2031 with Marble Finch Cedar in FY31.","comparison",[15,1],"kt",None),
 ("How wide in tonnes is Marble Finch's reported FY32 cobalt guidance band for Cedar?","width",[7],"t","5000"),
 ("Find the centre of Orchid Basin's 2032 reported group potash guidance interval in kt.","midpoint",[14],"kt","875"),
 ("Marble Finch FY31 reported cobalt output in kt, Birch minus Cedar. Keep the sign.","difference",[5,1],"kt","-6"),
 ("What is the absolute gap in tonnes between Cedar and Birch for Marble Finch reported FY31 cobalt production?","absolute_difference",[1,5],"t","6000"),
 ("For Marble Finch reported FY31 cobalt growth, calculate Cedar minus Birch in percentage points.","percentage_points",[8,9],"percentage points","11"),
 ("By what percent did Marble Finch reported cobalt production at Cedar change between FY30 and FY31?","percent_change",[2,1],"%","25"),
 ("Calculate the percentage change from FY30 to FY31 in reported cobalt output at Marble Finch's Birch operation.","percent_change",[10,5],"%","-10"),
 ("In Mt, calculate the width of Orchid Basin's reported group potash guidance for 2032.","width",[14],"Mt","0.15"),
 ("Marble Finch reported cobalt output at Birch in kt please.","clarification",[],None,None),
 ("How much cobalt did Marble Finch produce at Cedar in FY31, in kt?","clarification",[],None,None),
 ("Look up Quartz Haven's reported cobalt production at Hollow for 2044.","missing",[],None,None),
 ("Give Orchid Basin group reported potash production for Q1 2031.","missing",[],None,None),
]
CAT = build_catalogue(list(R.values()))
SCALE = {"t":1,"kt":1000,"Mt":1000000,"%":1}


def score(case, reply, result):
    _, label, pages, unit, value = case
    status = result["status"]
    kind = "guard" if not pages else "math" if value else label
    expected = label if pages else "lookup"
    raw = reply.get("operator", reply.get("action"))
    effective = result.get("operator", result.get("action"))
    rows = result["records"]
    if not pages:
        ok = status == label and not rows and result.get("value") is None
    else:
        ok = status == "success" and len(rows) == len(pages)
        order_free = label in ("comparison", "absolute_difference")
        got = []
        for r in rows:
            refs = r["sources"]
            p = refs[0]["page"] if len(refs)==1 else None
            got.append(p)
            if p not in pages:
                ok = False
                continue
            source = R[p]
            ok &= all(r[k] == source[k] for k in
                      ("company","operation","metric","product","period","basis","filename","unit"))
            u = r["display_unit"]
            ok &= u in SCALE and (u=="%") == (source["unit"]=="%")
            if not value:
                ok &= u == unit
            for key, original in (("value","amount"),("high","upper_bound")):
                x, y = r[key], source.get(original)
                if x is None or y is None:
                    ok &= x is y
                else:
                    ok &= Decimal(x)*SCALE.get(u,0) == Decimal(y)*SCALE[source["unit"]]
        ok &= (set(got)==set(pages) if order_free else got==pages)
        if value and ok:
            ok &= result["unit"]==unit and Decimal(result["value"])==Decimal(value)
    return dict(category=kind, outcome=ok, raw_label=raw==expected, effective_label=effective==expected)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--full", action="store_true")
    args = parser.parse_args()
    digest = hashlib.sha256(json.dumps([BANK,R],sort_keys=True).encode()).hexdigest()
    if digest != "dd8c9886064ceb97cbe6daa6ad4c282d4648853e14e82810f146ffe7ca1248c7":
        raise ValueError("Synthetic bank changed. Preserve the original benchmark.")
    print("Synthetic cases",len(BANK),"| digest",digest)
    if args.check:
        import unittest
        tests = unittest.defaultTestLoader.loadTestsFromName("evaluation.test_transfer_1011")
        return int(not unittest.TextTestRunner().run(tests).wasSuccessful())
    from src.llm import MODEL_NAME, generate_response
    folder = Path("data/processed/evaluations/transfer_1011")
    folder.mkdir(parents=True,exist_ok=True)
    path = folder / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.jsonl")
    print(path)
    results = []
    with path.open("x",encoding="utf-8") as out:
        for i, case in enumerate(BANK,1):
            item = dict(id=i,question=case[0],bank=digest,model=MODEL_NAME)
            def capture(**kwargs):
                response = generate_response(**kwargs)
                item["interpretation"] = response["answer"]
                return response
            try:
                run = calculate_question if case[4] is not None else run_question
                item["result"] = run(case[0],CAT,generate=capture)
                item.update(score(case,json.loads(item["interpretation"]),item["result"]))
            except Exception as exc:
                item["error"] = f"{type(exc).__name__}: {exc}"
            results.append(item)
            print(json.dumps(item,ensure_ascii=False),file=out,flush=True)
            print(i,"ERROR" if "error" in item else "PASS" if item["outcome"] else "REVIEW",flush=True)
    for key in ("outcome","raw_label","effective_label"):
        print(key, sum(bool(r.get(key)) for r in results),"/",len(results))
    errors = sum("error" in r for r in results)
    print("Errors", errors,"| Review IDs", [r["id"] for r in results if not r.get("outcome")])
    print("Synthetic screen only. Inspect abstentions and explanations manually.")
    return int(errors>0)


if __name__=="__main__":
    raise SystemExit(main())
