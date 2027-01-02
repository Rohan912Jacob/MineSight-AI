"""Local review output only. No model, embeddings, index or SQLite writes."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import pymupdf
from src.document_manager import DATA, list_reports, report_path
from src.production_store import BHP
from src.table_discovery import discover


def scan(path, expected=None):
    content = path.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError("Registered PDF digest mismatch")
    candidates, errors, no_words = [], [], []
    with pymupdf.open(stream=content,filetype="pdf") as pdf:
        if pdf.needs_pass or not pdf.page_count:
            raise ValueError("Locked or empty PDF")
        for page in pdf:
            try:
                if not page.get_text("words"):
                    no_words.append(page.number+1)
                    continue
                candidates.extend(list(discover(page)))
            except Exception as exc:
                errors.append(dict(page=page.number+1,error=str(exc)))
        return dict(digest=digest,pages=len(pdf),candidates=candidates,errors=errors,no_words=no_words)


def main(root=DATA):
    root = Path(root)
    docs = [dict(filename=BHP,original_filename=BHP),*list_reports(root)]
    folder = root/"processed"/"evaluations"/"table_discovery_112"
    folder.mkdir(parents=True,exist_ok=True)
    path = folder / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.jsonl")
    failures = 0
    with path.open("x",encoding="utf-8") as out:
        for i,doc in enumerate(docs):
            name = doc.get("original_filename") or doc.get("filename")
            item = dict(filename=doc.get("filename"),title=name)
            try:
                source = report_path(doc,root) if i else root/"raw"/BHP
                if source.name != doc["filename"]:
                    raise ValueError("Report filename mismatch")
                item.update(scan(source,doc["document_id"] if i else None))
                counts = Counter(t["method"] for t in item["candidates"])
                failures += len(item["errors"])
                pages = sorted({t["page"] for t in item["candidates"]})
                print(f"{name} | candidate pages {len(pages)}/{item['pages']} | "
                      f"ruled {counts['ruled']} | aligned {counts['aligned_words']} | "
                      f"no text {len(item['no_words'])} | errors {len(item['errors'])}")
            except Exception as exc:
                failures += 1
                item["error"] = str(exc)
                print(name,"ERROR",exc)
            print(json.dumps(item,ensure_ascii=False),file=out,flush=True)
    print("Unverified candidates only. Keep local because the file contains report text.")
    print(path)
    return int(failures>0)


if __name__=="__main__":
    raise SystemExit(main())
