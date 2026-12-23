"""Rerank company-scoped candidates. Keep cosine similarity separate from rank."""
from collections import Counter, defaultdict
from math import log
import re

from src.bm25_search import build_bm25_index, bm25_search, tokenize
from src.hybrid_search import reciprocal_rank_fusion
from src.query_decomposer import decompose_query, identify_entities
from src.semantic_search import semantic_search

STOP = set(("a an and as at about are before after by did do does for from how in is it its "
            "of on or the these their that this to was were what which who why with say said "
            "give reported report bhp rio tinto riotinto").split())


def terms(text):
    return [w for w in tokenize(text) if w not in STOP and len(w) > 1]


def neighbours(rows):
    pages = defaultdict(list)
    for i, row in enumerate(rows):
        if row["content_type"] == "text" and isinstance(row.get("chunk_number"), int):
            pages[(row["filename"], row["page_number"])].append((row["chunk_number"], i))
    adjacent = defaultdict(list)
    for page in pages.values():
        page.sort()
        for (a, i), (b, j) in zip(page, page[1:]):
            if b == a + 1:
                adjacent[i].append((-1, j))
                adjacent[j].append((1, i))
    return adjacent


def extension(left, right, direction):
    """Strip exact overlap. Show a boundary when token decoding changed the text."""
    for n in range(min(len(left), len(right), 600), 11, -1):
        if left[-n:] == right[:n]:
            return left[:-n] if direction < 0 else right[n:]
    return left if direction < 0 else right


def expanded(hit, rows, adjacent, query, limit=540):
    i = hit["index"]
    text = hit["text"]
    options = []
    for direction, j in adjacent[i]:
        other = rows[j]["text"]
        left, right = (other, text) if direction < 0 else (text, other)
        extra = extension(left, right, direction)
        extra = extra[-limit:] if direction < 0 else extra[:limit]
        if not extra.strip():
            continue
        weight = len(set(terms(query)) & set(terms(extra)))
        options.append((weight, direction, j, extra))
    if not options:
        return hit
    _, direction, j, extra = max(options)
    parts = (extra, text) if direction < 0 else (text, extra)
    return dict(hit, text="\n[…]\n".join(parts),
                adjacent_chunk=rows[j]["chunk_number"])


def search(query, model, embeddings, rows, top_k=5, results_per_query=2):
    if not rows or top_k <= 0 or results_per_query <= 0:
        return []
    bm = build_bm25_index(rows)
    adjacent = neighbours(rows)
    docs = [set(terms(row["text"])) for row in rows]
    df = Counter(w for doc in docs for w in doc)
    queries = decompose_query(query)
    groups = []
    for sub in queries:
        words = terms(sub)
        k = min(len(rows), max(24, top_k * 4))
        semantic = semantic_search(sub, model, embeddings, rows, len(rows))
        lexical = bm25_search(" ".join(words), bm, rows, k) if words else []
        fused = reciprocal_rank_fusion(semantic[:k], lexical, rows, k=20, top_k=2*k)
        weights = {word: log((len(rows)+1)/(df[word]+1))+0.5 for word in words if df[word]}
        total = sum(weights.values()) or 1
        entities = [e.lower() for e in identify_entities(sub)]
        # Contiguous pairs recover previously unseen names and technical phrases.
        pairs = set(zip(words, words[1:]))
        explanatory = re.search(r"\b(why|how did|how does|factors?|what happened|explain|"
                                r"what helped|what did|treated|basis|milestone)\b", sub, re.I)
        similarity = {h["index"]: h["score"] for h in semantic}
        for h in fused:
            i = h["index"]
            text = h["text"].lower()
            tokens = terms(text)
            coverage = sum(weights[w] for w in docs[i] & weights.keys()) / total
            phrase = min(2, len(pairs.intersection(zip(tokens, tokens[1:]))))
            entity = sum(e in text for e in entities) / max(1, len(entities))
            prose = len(re.findall(r"\b[a-z]{4,}\b", text)) / max(1, len(text.split()))
            style = min(prose, 0.5) if explanatory else float(h["content_type"] == "table")
            h["rank_score"] = 10*h["score"] + 1.8*coverage + .23*phrase + .42*entity + .38*style
            h["score"] = float(similarity[i])
            if len(queries) > 1:
                h["subquery"] = sub
        fused.sort(key=lambda h: h["rank_score"], reverse=True)
        groups.append(fused)
    seen, output = set(), []
    for _ in range(top_k if len(groups) == 1 else results_per_query):
        for group in groups:
            hit = next((h for h in group if h["index"] not in seen), None)
            if hit is None:
                continue
            seen.add(hit["index"])
            if len(output) < 2:
                hit = expanded(hit, rows, adjacent, hit.get("subquery", query))
            output.append(dict(hit, rank=len(output)+1))
            if len(output) == top_k:
                return output
    return output
