"""Read-only report inventory. Never generate embeddings, rebuild or publish facts."""
from collections import Counter
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3

from src.catalogue_retrieval import EvidenceIndex
from src.document_manager import DATA, list_reports, report_path
from src.production_store import BHP, DB, signature


def snapshot(path, rows):
    path = Path(path)
    if not path.is_file():
        return "absent", []
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        digests = db.execute("SELECT digest FROM snapshot").fetchall()
        state = "current" if digests == [(signature(rows),)] else "stale"
        facts = db.execute("SELECT filename,company,page FROM facts").fetchall()
    return state, facts


def inspect_source(doc, root):
    import pymupdf
    flags = []
    try:
        if doc["filename"] == BHP:
            path = Path(root) / "raw" / BHP
        else:
            path = report_path(doc, root)
            if path.name != doc["filename"]:
                return None, ["filename mismatch"]
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != doc["document_id"]:
                    return None, ["PDF digest mismatch"]
        with pymupdf.open(path) as pdf:
            if not pdf.is_pdf or pdf.needs_pass or not len(pdf):
                return None, ["unreadable PDF"]
            if doc.get("page_count", len(pdf)) != len(pdf):
                flags.append("page count mismatch")
            return len(pdf), flags
    except (KeyError, OSError, ValueError, RuntimeError) as exc:
        return None, ["PDF unavailable (" + type(exc).__name__ + ")"]


def audit(rows, docs, facts, root=DATA):
    indexed = Counter(r.get("filename") for r in rows)
    searchable = Counter(hit["filename"] for hit, _, _ in EvidenceIndex(rows, docs).rows)
    tables = Counter(r.get("filename") for r in rows if r.get("content_type") == "table")
    counts = Counter(name for name, _, _ in facts)
    reports = []
    for name in sorted(set(docs) | set(indexed) | set(counts), key=str):
        doc = docs.get(name)
        if doc:
            pages, flags = inspect_source(doc, root)
        else:
            pages, flags = None, ["unregistered reference"]
        if not indexed[name]:
            flags.append("not indexed")
        if indexed[name] != searchable[name]:
            flags.append("excluded records")
        if not counts[name]:
            flags.append("no SQLite facts")
        if doc and any(c != doc["company"] for f,c,_ in facts if f == name):
            flags.append("fact company mismatch")
        if pages:
            def valid(p):
                return type(p) is int and 1 <= p <= pages
            if any(not valid(r.get("page_number")) for r in rows if r.get("filename")==name):
                flags.append("index page outside PDF")
            if any(not valid(p) for f,_,p in facts if f==name):
                flags.append("fact page outside PDF")
        title = ((doc or {}).get("original_filename") or str(name))
        reports.append(dict(title=title, company=(doc or {}).get("company","?"),
                            year=(doc or {}).get("financial_year","?"), pages=pages,
                            indexed=indexed[name], searchable=searchable[name],
                            tables=tables[name], facts=counts[name], flags=flags))
    return reports


def main():
    from src.index_manager import load_combined_index
    docs = {BHP: dict(filename=BHP, company="BHP", financial_year=2025)}
    for doc in list_reports():
        if doc["filename"] in docs:
            raise ValueError("Duplicate report identifier")
        docs[doc["filename"]] = doc
    try:
        _, rows = load_combined_index()
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        print("Combined index unavailable:", exc)
        for doc in docs.values():
            pages, flags = inspect_source(doc, DATA)
            print(doc["company"], pages, flags)
        return 1
    try:
        state, facts = snapshot(DB, rows)
    except sqlite3.Error as exc:
        print("SQLite unavailable:", exc)
        state, facts = "unreadable", []
    print("Phase 11.1 | SQLite index signature:", state)
    reports = audit(rows, docs, facts)
    for r in reports:
        print(f"{r['company']} {r['year']} | {r['title']} | pages {r['pages']} | "
              f"searchable {r['searchable']}/{r['indexed']} | indexed table records {r['tables']} | "
              f"SQLite facts {r['facts']} | {', '.join(r['flags']) or 'OK'}")
    print("Registered uploads:",len(docs)-1,"| Index records:",len(rows),"| SQLite facts:",len(facts))
    print("Indexed table records count metadata labels only. Direct PDF supplements excluded.")
    print("Upload digests checked. Original BHP PDF has no registered digest.")
    return int(state != "current" or any(r["flags"] for r in reports))


if __name__ == "__main__":
    raise SystemExit(main())
