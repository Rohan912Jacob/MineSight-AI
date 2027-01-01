"""Opt-in retrieval over combined-index metadata and a trusted report registry.

Returns candidate excerpts, never a factual answer. No dependency on the numerical
catalogue or report templates. Report year is not the period of an observation.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import isfinite, log1p
import re
import unicodedata


def tokens(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    return tuple(re.findall(r"[^\W_]+", "".join(c for c in folded if not unicodedata.combining(c))))


STOP = set("a an and are as at by can did do does for from give had has have how i in is it its me of on or please s show the this to was were what when where which who why with".split())


@dataclass(frozen=True)
class Scope:
    company: str
    filename: str | None = None
    report_year: int | None = None
    phrases: tuple[str, ...] = ()
    content_type: str | None = None


def contains(words, phrase):
    n = len(phrase)
    return any(words[i:i+n] == phrase for i in range(len(words)-n+1))


class EvidenceIndex:
    def __init__(self, metadata, docs):
        self.size = len(metadata)
        self.rows = []
        self.excluded = []
        for i, row in enumerate(metadata):
            name = row.get("filename")
            doc = docs.get(name)
            text = row.get("text")
            page = row.get("page_number")
            if (not name or not doc or not doc.get("company") or doc.get("filename", name) != name
                    or not isinstance(text, str) or not text.strip()
                    or type(page) is not int or page < 1 or not row.get("content_type")
                    or (row.get("company") and row["company"] != doc["company"])
                    or (doc.get("document_id") and row.get("document_id")
                        and doc["document_id"] != row["document_id"])):
                self.excluded.append(i)
                continue
            words = tokens(text)
            if not words:
                self.excluded.append(i)
                continue
            hit = dict(index=i, company=doc["company"], filename=name, page_number=page,
                       content_type=row["content_type"], text=text, chunk_id=row.get("chunk_id"),
                       title=doc.get("title"), report_year=doc.get("financial_year"))
            self.rows.append((hit, words, Counter(words)))

    def _rank(self, query, scope, dense, limit):
        if not isinstance(scope.company, str) or not scope.company.strip():
            raise ValueError("Specify a company.")
        if isinstance(scope.phrases, str):
            raise ValueError("Supply a sequence of complete phrases.")
        phrases = [tokens(p) for p in scope.phrases]
        if not all(phrases):
            raise ValueError("Empty required phrase.")
        terms = set(tokens(query)) - STOP - set(tokens(scope.company))
        if scope.report_year is not None:
            terms.discard(str(scope.report_year))
        candidates = []
        df = Counter()
        for hit, words, counts in self.rows:
            if hit["company"].casefold() != scope.company.casefold():
                continue
            if scope.filename is not None and hit["filename"] != scope.filename:
                continue
            if scope.report_year is not None and str(hit["report_year"]) != str(scope.report_year):
                continue
            if scope.content_type is not None and hit["content_type"] != scope.content_type:
                continue
            if not all(contains(words, p) for p in phrases):
                continue
            candidates.append((hit, words, counts))
            df.update(counts.keys())
        if not candidates or (not terms and not phrases):
            return []
        n = len(candidates)
        avg = sum(len(w) for _, w, _ in candidates) / n
        lexical = {}
        for hit, words, counts in candidates:
            score = sum(log1p((n-df[t]+0.5)/(df[t]+0.5)) * counts[t]*2.5 /
                        (counts[t]+1.5*(0.25+0.75*len(words)/avg))
                        for t in sorted(terms) if counts[t])
            if score > 0 or (phrases and not terms):
                lexical[hit["index"]] = score
        # Semantic scores rerank lexical candidates only. A high similarity
        # cannot reintroduce excluded companies or unmatched passages.
        ranks = defaultdict(float)
        channels = [lexical]
        if dense is not None:
            channels.append({i: dense[i] for i in lexical})
        for channel in channels:
            ordered = sorted(channel, key=lambda i: (-channel[i], i))
            for rank, i in enumerate(ordered, 1):
                ranks[i] += 1/(60+rank)
        unique = set()
        result = []
        for hit, _, _ in sorted(candidates, key=lambda item: (
                -ranks.get(item[0]["index"], 0), -lexical.get(item[0]["index"], 0), item[0]["index"])):
            i = hit["index"]
            key = (hit["filename"], hit["page_number"], hit["content_type"], " ".join(hit["text"].split()))
            if i not in ranks or key in unique:
                continue
            unique.add(key)
            result.append(dict(hit, score=ranks[i], lexical_score=lexical[i],
                               semantic_score=None if dense is None else dense[i]))
            if len(result) == limit:
                break
        return result

    def search(self, query, scopes, *, per_scope=3, semantic_scores=None):
        """Search each requested scope separately. Scores follow original metadata order."""
        if not isinstance(query, str) or not query.strip() or not scopes or type(per_scope) is not int or per_scope < 1:
            raise ValueError("Supply a question, scope list and positive result count.")
        scores = None
        if semantic_scores is not None:
            scores = tuple(float(s) for s in semantic_scores)
            if len(scores) != self.size or not all(isfinite(s) for s in scores):
                raise ValueError("Expected one finite semantic score per original record.")
        groups = [self._rank(query, s, scores, per_scope) for s in scopes]
        missing = [i for i, group in enumerate(groups) if not group]
        hits = []
        ids = {}
        by_scope = [[] for _ in groups]
        for j in range(max(map(len, groups), default=0)):
            for i, group in enumerate(groups):
                if j >= len(group):
                    continue
                hit = group[j]
                if hit["index"] not in ids:
                    ids[hit["index"]] = len(hits)+1
                    hits.append(dict(hit, rank=len(hits)+1))
                by_scope[i].append(ids[hit["index"]])
        return dict(status="missing" if not hits else "partial" if missing else "candidates",
                    sources=hits, citation_ids=by_scope, missing_scopes=missing,
                    excluded_count=len(self.excluded))
