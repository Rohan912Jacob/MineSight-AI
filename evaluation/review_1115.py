"""Generate an offline, PDF-backed review. No changes to the application or facts."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import webbrowser
import pymupdf


def build(raw, content):
    data = json.loads(raw)
    if data["pdf_digest"] != hashlib.sha256(content).hexdigest():
        raise ValueError("PDF differs from the saved run")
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
    payload = json.dumps(dict(run=hashlib.sha256(raw).hexdigest(),rows=rows,pages=pages))
    template = Path(__file__).with_name("review_1115.html").read_text(encoding="utf-8")
    return template.replace("__PAYLOAD__",payload.replace("<",r"\u003c"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run",type=Path)
    parser.add_argument("--pdf",type=Path,required=True)
    parser.add_argument("--open",action="store_true")
    args = parser.parse_args()
    raw = args.run.read_bytes()
    html = build(raw,args.pdf.read_bytes())
    folder = Path("data/processed/evaluations/review_1115")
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
