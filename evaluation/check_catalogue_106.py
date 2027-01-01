"""Smoke-test source identity on the existing combined index. No generation."""
from collections import Counter
from src.catalogue_retrieval import EvidenceIndex, Scope, STOP, tokens


def check(rows, docs):
    index = EvidenceIndex(rows, docs)
    print("Input records", index.size, "| searchable", len(index.rows), "| excluded", len(index.excluded))
    if not index.rows:
        raise ValueError("No searchable records")
    count = 0
    for filename, doc in docs.items():
        group = [(hit, words) for hit, words, _ in index.rows if hit["filename"] == filename]
        ignored = STOP | set(tokens(doc["company"]))
        terms = Counter(t for _, words in group for t in set(words)
                        if t.isalpha() and len(t) >= 4 and t not in ignored)
        if not terms:
            raise ValueError(f"No usable probe terms for {filename}")
        term = min(terms, key=lambda k: (-terms[k], k))
        scope = Scope(doc["company"], filename=filename)
        result = index.search(term, [scope])
        if result["status"] != "candidates":
            raise AssertionError("No candidates for an indexed word")
        for rank, hit in enumerate(result["sources"], 1):
            original = rows[hit["index"]]
            if (hit["company"] != doc["company"] or hit["filename"] != filename
                    or hit["page_number"] != original["page_number"] or hit["rank"] != rank
                    or hit["text"] != original["text"] or term not in tokens(hit["text"])):
                raise AssertionError("Source mismatch")
            count += 1
        print(doc["company"], "| report year", doc.get("financial_year"), "| searchable", len(group))
    print("Source links checked", count, "| reports", len(docs))
    print("This checks source identity only. Question relevance and answer quality remain untested.")


if __name__ == "__main__":
    from src.index_manager import load_combined_index
    from src.company_search import catalogue
    _, metadata = load_combined_index()
    check(metadata, catalogue(metadata))
