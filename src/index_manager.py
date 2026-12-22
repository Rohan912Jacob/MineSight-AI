"""Per-report text indexes for MineSight. The original enriched pair stays read-only."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from src.document_manager import DATA, list_reports, register_pdf, report_path
from src.embeddings import MODEL_NAME, generate_embeddings

BASE_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DIM = 384


def _validate(vectors, rows):
    if not rows or vectors.shape != (len(rows), DIM):
        raise ValueError(f"Unexpected index shape {vectors.shape} for {len(rows)} records.")
    if vectors.dtype != np.float32 or not np.isfinite(vectors).all():
        raise ValueError("Expected finite float32 embeddings.")
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-4):
        raise ValueError("Embeddings must be normalised.")


def _inputs(report, data_dir):
    if MODEL_NAME != BASE_MODEL:
        raise ValueError("The original BHP index requires all-MiniLM-L6-v2.")
    pdf = report_path(report, data_dir)
    raw = pdf.with_name("chunks.json").read_bytes()
    rows = json.loads(raw)
    if not rows or len({r["chunk_id"] for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate chunks.")
    for row in rows:
        if (row["document_id"] != report["document_id"] or row["filename"] != pdf.name
                or row["content_type"] != "text" or not row["text"].strip()
                or not 0 < row["token_count"] <= 256):
            raise ValueError("Invalid chunk or document identity.")
    return rows, hashlib.sha256(raw).hexdigest(), pdf.with_name("index.npz")


def _read(path, digest, rows):
    with np.load(path, allow_pickle=False) as saved:
        if saved["model"].item() != MODEL_NAME or saved["digest"].item() != digest:
            return None
        vectors = saved["vectors"]
    _validate(vectors, rows)
    return vectors


def index_report(report, model, *, data_dir=DATA):
    """Run after process_report. Reuse the index if the chunk file is unchanged."""
    rows, digest, path = _inputs(report, data_dir)
    if path.exists() and _read(path, digest, rows) is not None:
        return {"status": "reused", "records": len(rows)}
    vectors = generate_embeddings(rows, model)
    _validate(vectors, rows)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "index.npz"
        np.savez(staged, model=MODEL_NAME, digest=digest, vectors=vectors)
        if _read(staged, digest, rows) is None:
            raise ValueError("Index verification failed.")
        staged.replace(path)
    return {"status": "indexed", "records": len(rows)}


def load_combined_index(*, data_dir=DATA):
    """Read the enriched baseline and append completed report indexes in memory."""
    if MODEL_NAME != BASE_MODEL:
        raise ValueError("Embedding model is incompatible with the BHP baseline.")
    processed = Path(data_dir) / "processed"
    base = np.load(processed / "enriched_embeddings.npy", allow_pickle=False)
    rows = json.loads((processed / "enriched_metadata.json").read_text(encoding="utf-8"))
    _validate(base, rows)
    blocks = [base]
    seen = {r["chunk_id"] for r in rows if r.get("chunk_id")}
    for report in list_reports(data_dir):
        if not report_path(report, data_dir).with_name("index.npz").exists():
            continue
        extra, digest, path = _inputs(report, data_dir)
        vectors = _read(path, digest, extra)
        if vectors is None:
            raise ValueError(f"Re-index changed report: {report['original_filename']}")
        ids = {r["chunk_id"] for r in extra}
        if ids & seen:
            raise ValueError("Duplicate chunk IDs across reports.")
        seen.update(ids)
        blocks.append(vectors)
        rows.extend(extra)
    return np.concatenate(blocks, axis=0), rows


def dry_run(model):
    """Test a two-page sample in a temporary folder with copies of the real baseline."""
    import shutil
    import pymupdf
    from src.ingestion_pipeline import process_report
    from src.semantic_search import semantic_search

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        processed = root / "processed"
        processed.mkdir()
        for name in ("enriched_embeddings.npy", "enriched_metadata.json"):
            shutil.copyfile(DATA / "processed" / name, processed / name)
        before, old_rows = load_combined_index(data_dir=root)
        sample = "The fictional Quartz Finch mine produced 741 tonnes of cobalt."
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((72, 72), sample)
            pdf.new_page().insert_text((72, 72), "The sample site opened a water recycling plant.")
            content = pdf.tobytes()
        report = register_pdf(content, "example.pdf", "Example", "Demo", 2025, data_dir=root)
        chunks = process_report(report, model, data_dir=root)
        first = index_report(report, model, data_dir=root)
        second = index_report(report, model, data_dir=root)
        combined, rows = load_combined_index(data_dir=root)
        n = len(old_rows)
        if (first["status"] != "indexed" or second["status"] != "reused"
                or len(chunks) != 2 or rows[:n] != old_rows or rows[n:] != chunks
                or not np.array_equal(before, combined[:n])):
            raise AssertionError("Unexpected cache, metadata or vector result.")
        hit = semantic_search(sample, model, combined, rows, top_k=1)[0]
        if hit["filename"] != report["filename"] or hit["page_number"] != 1:
            raise AssertionError("Expected the sample sentence on page 1 at rank 1.")
        for name in ("enriched_embeddings.npy", "enriched_metadata.json"):
            if (processed / name).read_bytes() != (DATA / "processed" / name).read_bytes():
                raise AssertionError("Baseline files changed.")
        print("\n--- Incremental index dry run ---")
        print("Baseline records:", n)
        print("First pass:", first)
        print("Second pass:", second)
        print("Combined shape:", combined.shape)
        print("Original rows and embeddings unchanged: yes")
        print("Exact sample sentence retrieved at rank 1: yes")
    print("Temporary test index removed. Live index unchanged.")


if __name__ == "__main__":
    from src.embeddings import load_model
    dry_run(load_model())
