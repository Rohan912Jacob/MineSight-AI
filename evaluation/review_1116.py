"""Generate an offline, PDF-backed review. No changes to the application or facts."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import webbrowser
import pymupdf


import re
from src.table_captions import above
from src.metric_semantics import metrics


def locate(page, table, value):
    """Only mark a unique, exact PDF word within the source table."""
    x0,y0,x1,y1 = table["bbox"]
    hits = [w for w in page.get_text("words")
            if w[4]==value.strip() and x0<=(w[0]+w[2])/2<=x1
            and y0<=(w[1]+w[3])/2<=y1]
    if len(hits)!=1:
        return None
    rect = pymupdf.Rect(hits[0][:4]) * page.rotation_matrix
    return [100*rect.x0/page.rect.width,100*rect.y0/page.rect.height,
            100*rect.width/page.rect.width,100*rect.height/page.rect.height]


def hint(title, metric):
    if not title or metric!="unknown":
        return None
    if not re.fullmatch(r"(?:group |quarterly |annual )?(?:production|sales|shipments)(?: summary| overview| results)?",title,re.I):
        return None
    kinds = metrics(title)
    return next(iter(kinds)) if len(kinds)==1 else None


def build(raw, content, probe):
    original = json.loads(probe)
    data = json.loads(raw)
    if data["pdf_digest"] != hashlib.sha256(content).hexdigest():
        raise ValueError("PDF differs from the saved run")
    if (hashlib.sha256(probe).hexdigest()!=data["probe_digest"]
            or original["digest"]!=data["pdf_digest"]):
        raise ValueError("Probe does not match the saved caption run")
    tables = original["tables"]
    lookup = {(t["page"],t["table"]):t for t in tables}
    titles = {}
    rows = data["rows"]
    if not rows:
        raise ValueError("No proposals")
    pages = {}
    seen = set()
    with pymupdf.open(stream=content,filetype="pdf") as pdf:
        for r in rows:
            key = tuple(r[k] for k in ("page","table","row","column"))
            if any(type(x)!=int or x<1 for x in key) or key in seen:
                raise ValueError("Invalid or repeated cell")
            seen.add(key)
            if r["section_context"] and r["operation_link"]:
                raise ValueError("Conflicting link types")
            refs = (r["operation_link"] or {}).get("references",[])
            for n in [r["page"],*[ref["page"] for ref in refs]]:
                if type(n)!=int or not 1<=n<=len(pdf):
                    raise ValueError("Invalid page")
                if n not in pages:
                    pix = pdf[n-1].get_pixmap(matrix=pymupdf.Matrix(2,2),alpha=False)
                    pages[n] = base64.b64encode(pix.tobytes("png")).decode("ascii")
            t = lookup[key[:2]]
            if t["raw_rows"][r["row"]-1][r["column"]-1]!=r["raw_value"]:
                raise ValueError("Source value mismatch")
            page = pdf[r["page"]-1]
            if key[:2] not in titles:
                titles[key[:2]] = above(page,t,tables)
            r["caption"] = titles[key[:2]]
            r["hint"] = hint(r["caption"],r["metric"])
            r["box"] = locate(page,t,r["raw_value"])
    print("Unique highlights",sum(bool(r["box"]) for r in rows),"/",len(rows),
          "| metric suggestions",sum(bool(r["hint"]) for r in rows))
    payload = json.dumps(dict(run=hashlib.sha256(raw).hexdigest(),rows=rows,pages=pages))
    template = Path(__file__).with_name("review_1116.html").read_text(encoding="utf-8")
    return template.replace("__PAYLOAD__",payload.replace("<",r"\u003c"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run",type=Path)
    parser.add_argument("--pdf",type=Path,required=True)
    parser.add_argument("--probe",type=Path,required=True)
    parser.add_argument("--open",action="store_true")
    args = parser.parse_args()
    raw = args.run.read_bytes()
    html = build(raw,args.pdf.read_bytes(),args.probe.read_bytes())
    folder = Path("data/processed/evaluations/review_1116")
    folder.mkdir(parents=True,exist_ok=True)
    dest = folder/(hashlib.sha256(raw).hexdigest()[:16]+".html")
    if not dest.exists():
        dest.write_bytes(html.encode("utf-8"))
    elif dest.read_bytes()!=html.encode("utf-8"):
        raise ValueError("Existing review differs. Move it before regenerating.")
    print("Local review with embedded report pages",dest)
    if args.open:
        webbrowser.open(dest.resolve().as_uri())


if __name__=="__main__":
    main()
