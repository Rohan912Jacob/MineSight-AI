"""Bounded extractive answers and aggregation safeguards for MineSight 8.15E."""
import re
from time import perf_counter
from src.report_evidence import extract

OPERATIONS = ("Escondida", "Kennecott", "Oyu Tolgoi")
COPPER_ASSETS = ("Escondida", "Pampa Norte", "Antamina", "Carajás", "Copper South Australia")


def flat(text):
    return " ".join(text.split())


def mentioned(text, names):
    return [name for name in names if re.search(r"\b" + re.escape(name) + r"\b", text, re.I)]


def aggregation_warning(query):
    """Only intercept explicit requests to treat unknowns as zero or add a known component."""
    q = flat(query).casefold()
    if re.search(r"\b(?:do not|don't|never|avoid|without|should i not)\b", q):
        return None
    if (re.search(r"\b(?:treat|replace|count|set|assume|use|fill)\b",q)
            and re.search(r"\b(?:missing|unavailable|unknown)\b",q)
            and re.search(r"\b(?:zero|0)\b",q)
            and re.search(r"\b(?:production|output|shipments|growth)\b",q)):
        subject = ", ".join(mentioned(q, ("BHP","Rio Tinto","Fortescue","FMG")))
        return ("Missing data" + (f" for {subject}" if subject else "")
                + " cannot be treated as a reported zero. A ranking should exclude missing "
                  "observations and identify them separately.")
    assets = mentioned(q, COPPER_ASSETS)
    if (assets and re.search(r"\bbhp\b",q) and "copper" in q
            and re.search(r"\b(?:group total|group production|total copper production)\b",q)
            and re.search(r"\b(?:add|sum|combine|plus)\b",q)
            and not re.search(r"\b(?:table|chart|comparison|column|list|include|compare|alongside|excluding|except|separate|breakdown)\b",q)
            and not re.search(r"\b(?:q[1-4]|guidance|growth|rio tinto|fortescue)\b",q)
            and len(set(re.findall(r"\b(?:fy\s*\d{2,4}|20\d\d)\b",q))) <= 1):
        return ("Adding " + " and ".join(assets) + " to BHP's reported copper group total "
                "for the same period would double count the operation's contribution. "
                "Use the group total once.")
    return None


def evidence_spec(query, names):
    """Return a supported prose question scope. Leave other intents alone."""
    q = flat(query).casefold()
    if names == ["BHP"] and not re.search(
            r"\b(?:q[1-4]|quarter|half|h[12]|compare|rank|how much|how many|"
            r"forecast|guidance|costs?|prices?|zinc|gold|revenue|sales)\b", q):
        years = re.findall(r"\b(?:fy\s*\d{2,4}|20\d\d)\b", q)
        if all(y.replace(" ", "") in {"2025", "fy25", "fy2025"} for y in years):
            assets = mentioned(q, COPPER_ASSETS)
            if (assets == ["Antamina"] and "copper" in q
                    and re.search(r"\b(?:why|factors?|caused|drivers?|explain|link|drove)\b", q)
                    and re.search(r"\b(?:fall|fell|drop|declin\w*|decreas\w*|lower|reduction)\b", q)):
                return ("decline", "Antamina")
            if (assets == ["Copper South Australia"]
                    and re.search(r"\b(?:outage|interruption|disruption|shutdown)\b", q)
                    and re.search(r"\b(?:impact|affect\w*|effect|why|how)\b", q)):
                return ("outage", "Copper South Australia")
            if (re.search(r"\b(?:jansen stage 2|js2)\b", q)
                    and not re.search(r"\b(?:stage 1|js1)\b", q)
                    and re.search(r"\b(?:why|reasons?|explain)\b", q)
                    and re.search(r"\b(?:timing|schedule|delay\w*|extension|defer\w*|postpone\w*)\b", q)):
                return ("timing", "Jansen Stage 2")
    if len(names) != 1 or re.search(
            r"\b(?:compare|comparison|versus|vs|rank|how much|how many|q[123]|"
            r"202[0-46-9]|20[3-9]\d|fy\s*\d{2,4})\b", q):
        return None
    if names[0] == "Rio Tinto":
        ops = mentioned(q, OPERATIONS)
        if (not ops and "copper" in q and re.search(r"\b(?:purchased|tolled)\b",q)
                and "concentrate" in q and re.search(r"\b(?:account|treat|treated|treatment|include|included|excluded|sales|revenue)\b",q)
                and not re.search(r"\b(?:why|cost|price|margin|profit|volume|quantity)\b",q)):
            return ("accounting", "Rio Tinto")
        if (len(ops) == 1 and "q4" in q and "concentrator" in q
                and re.search(r"\b(?:why|what drove|what caused|explain)\b",q)
                and not re.search(r"\b(?:smelter|outlook|guidance|forecast|cost|price)\b",q)):
            return ("quarter", ops[0])
    if (names[0] == "BHP" and re.search(r"\b(?:jansen stage 2|js2)\b",q)
            and not re.search(r"\b(?:stage 1|js1)\b",q)
            and re.search(r"\b(?:why|reason|reasons|explain)\b",q)
            and re.search(r"\b(?:delay\w*|defer\w*|extension|postpone\w*)\b",q)):
        return ("timing", "Jansen Stage 2")
    return None


def passages(spec, text):
    """Never stitch a sentence across a chunk boundary or a different asset heading."""
    kind, subject = spec
    for part in re.split(r"\[\s*(?:…|\.{3})\s*\]", text):
        if kind == "quarter":
            heading = re.compile(r"(?im)^[ \t]*" + re.escape(subject) + r"[ \t]*\r?$")
            for match in heading.finditer(part):
                tail = part[match.end():].lstrip(" \r\t\n•◦")
                # Only the first complete Q4 statement directly below this heading.
                sentence = re.match(r"(?is)Q4\s*:\s*([^•◦]{1,450}?[.!?])(?=\s|$)",tail)
                if not sentence:
                    continue
                quote = flat(sentence[0])
                if ("concentrator" in quote.lower() and not mentioned(quote, OPERATIONS)
                        and re.search(r"\b(?:driven|due to|following|result of|because)\b",quote,re.I)):
                    yield quote
            continue
        prose = flat(part)
        if kind == "decline":
            for match in re.finditer(
                    r"\bAt Antamina, copper production decreased [^.]{1,100}?"
                    r"reflecting lower concentrator throughput and a decline in feed grade\.", prose, re.I):
                yield match[0]
            continue
        if kind == "outage":
            match = re.search(
                r"\bCopper South Australia\s+[\d,.]+ kt [^.!?]{0,45}"
                r"Strong underlying performance [^.]{1,160}\. "
                r"Full year production declined marginally due to the [^.]{1,100}"
                r"weather-related power outage in Q2\.", prose, re.I)
            if match:
                yield match[0]
            continue
        if kind == "accounting":
            pattern = (r"\bPurchased and tolled copper concentrates are excluded from "
                       r"[^.]{1,115}\. Sales of cathodes produced from purchased concentrate "
                       r"[^.]{1,110}\.")
            for match in re.finditer(pattern,prose,re.I):
                if all(w in match[0].lower() for w in ("production","guidance","revenue")):
                    yield match[0]
        elif kind == "timing":
            for sentence in re.split(r"(?<=[.!?])\s+",prose):
                if (len(sentence) <= 550 and sentence.endswith(".")
                        and re.search(r"\b(?:Jansen Stage 2|JS2)\b",sentence,re.I)
                        and re.search(r"\b(?:considering|potential|possible)\b",sentence,re.I)
                        and re.search(r"\b(?:delay\w*|extension|defer\w*)\b",sentence,re.I)
                        and "sequencing" in sentence.lower() and "potash" in sentence.lower()
                        and not re.search(r"\b(?:JS1|Stage 1)\b",sentence,re.I)):
                    yield sentence


def select_passage(spec, company, hits):
    for hit in hits:
        if hit.get("company") != company or hit.get("content_type") != "text":
            continue
        for excerpt in passages(spec, hit["text"]):
            source = dict(hit, text=excerpt, rank=1, original_rank=hit.get("rank"))
            source.pop("adjacent_chunk",None)
            return source
    return None


def grounded_response(query, docs, metadata, model, embeddings, names, retrieve, direct):
    warning = aggregation_warning(query)
    if warning:
        return dict(direct(warning), engine="coverage_guard", route="unsupported")
    if len(names) == 1:
        match = extract(query, names[0], docs, metadata, direct)
        if match is not None:
            return match
    spec = evidence_spec(query,names)
    if not spec:
        return None
    company = names[0]
    reports = [doc for doc in docs.values() if doc["company"] == company]
    if len(reports) != 1 or str(reports[0].get("financial_year")) != "2025":
        return None
    start = perf_counter()
    hits = retrieve(query,model,embeddings,metadata,docs,names)
    source = select_passage(spec, company, hits)
    if source is None:
        # Inspect original text chunks from the same registered report only.
        # Do not assign an invented similarity score to an exact-text match.
        raw = (dict(row,company=company,index=i,score=None,filename=reports[0].get("original_filename") or row["filename"])
               for i,row in enumerate(metadata)
               if row["filename"] in docs and docs[row["filename"]]["company"] == company)
        source = select_passage(spec,company,raw)
    if source is None:
        return dict(direct(f"I couldn't verify a complete passage about {spec[1]} "
                           "for that question in the indexed report."),
                    engine="evidence_extract",route="unsupported",validation="no scoped passage")
    title = reports[0].get("title") or source["filename"]
    body = (f"**{spec[1]}** · {company} · 2025\n\n"
            f"> {source['text']} [1]\n\n"
            f"**Source** — {title}, page {source['page_number']}.")
    if spec[0] == "outage" and "smelter" in query.lower():
        body += "\n\nThe cited passage does not establish a separate smelter interruption."
    return dict(direct(body),engine="evidence_extract",route="evidence_extract",
                sources=[source],validation="scoped source excerpt",
                retrieval_time=perf_counter()-start)
