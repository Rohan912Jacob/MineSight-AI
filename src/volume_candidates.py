"""Screen previously unlabelled volumes without modifying the product dictionary."""
import re
from src.metric_semantics import metrics
from src.semantic_screen import spans, norm
from src.table_semantics import clean, header, VALUE, units, PERIOD

SECTION = re.compile(r"(?:group |total )?(production|sales|shipments)"
                     r"(?: volumes?| summary)?(?:\d{1,2})?", re.I)
EXCLUDE = re.compile(r"[$%/]|\b(?:total|subtotal|combined|margins?|costs?|revenue|prices?|per|"
                     r"grade|recovery|ratio|inventory|stockpiles?|capacity|changes?|"
                     r"ownership|interest|share|basis|growth|guidance|forecast|"
                     r"emissions|waste|overburden|reserves?|resources?|and|or)\b", re.I)
LABEL = re.compile(r"(.+?)\s*\(?(M wmt|wmt|Mt|kt|tonnes|t|kg|oz)\)?(?:\d{1,2})?$", re.I)


def sections(grid):
    active = None
    mapping = {}
    for i, line in enumerate(grid, 1):
        cells = [clean(x) for x in line]
        if not cells or not cells[0] or not any(cells[1:]):
            match = SECTION.fullmatch(cells[0]) if cells and not any(cells[1:]) else None
            active = (i, cells[0], match[1].lower()) if match else None
        elif any(PERIOD.search(c) and not VALUE.fullmatch(c) for c in cells[1:]):
            active = None
        elif active:
            mapping[i] = active
    return mapping


def product(label, unit):
    match = LABEL.fullmatch(label)
    if not match or EXCLUDE.search(label) or label[match.end(1)] not in " (":
        return None
    name, measure = match.groups()
    if measure.lower().replace("tonnes","t") != unit.lower() or len(units(label)) != 1:
        return None
    name = re.sub(r"\s+(?:production|produced|sales|sold|shipped|shipments)$","",name,flags=re.I)
    if metrics(name) or not re.fullmatch(r"[^\W\d_][\w -]{1,75}",name):
        return None
    return name


ACTION = re.compile(r"(.+?)\s+(produced|processed|sold|shipped)$", re.I)
QUALIFIED = re.compile(r"(.+?)\s+[-–—]\s+((?:saleable|salable|upgradeable|upgradable|"
                       r"marketable|exportable)(?: and (?:saleable|salable|upgradeable|"
                       r"upgradable|marketable|exportable))?)$", re.I)


def detail(cell):
    """Keep the source term and any qualifiers together. Never split a quantity."""
    label, unit = cell["label"], cell["unit"]
    term = product(label, unit)
    match = LABEL.fullmatch(label)
    if not match or label[match.end(1)] not in " (":
        return term, None, None
    stem, suffix = match.groups()
    if suffix.lower().replace("tonnes","t") != unit.lower() or len(units(label)) != 1:
        return None, None, None
    qual = QUALIFIED.fullmatch(stem)
    if qual:
        return product(qual[1]+" "+suffix, unit), qual[2], None
    verb = ACTION.fullmatch(stem)
    if not verb:
        return term, None, None
    metric = {"produced":"production","processed":"processing",
              "sold":"sales","shipped":"shipments"}[verb[2].lower()]
    base = product(verb[1]+" "+suffix,unit)
    if not base or re.search(r"\b(?:produced|processed|sold|shipped|not|excluding)\b",verb[1],re.I):
        return None, None, None
    return base, None, metric


def align(words, grid, cell, section):
    """Match complete leftmost labels, including repeated labels under different sections."""
    def positions(text):
        return sorted((y,x,end) for x,y,end in spans(words,text)
                      if not any(a < x-1 and abs(b-y)<3 for a,b,_,_ in words))

    def anchor(text, index):
        ids = [n for n,line in enumerate(grid,1) if line and norm(line[0] or "") == norm(text)]
        found = positions(text)
        if len(found) == len(ids) and index in ids:
            return found[ids.index(index)]
        return None

    label = anchor(cell["label"],cell["row"])
    heading = anchor(section[1],section[0]) if section else None
    if not label or (section and (not heading or heading[0] >= label[0])):
        return None
    hits = []
    for x,y,end in spans(words,cell["raw_value"]):
        if abs(label[0]-y)>3 or label[2]>=x:
            continue
        for a,b,c in spans(words,cell["period"]):
            if b<y-3 and max(a,x)<=min(c,end):
                hits.append(dict(value=[x,y,end],period=[a,b,c],label=label,section=heading))
    return hits[0] if len(hits)==1 else None


def inspect_table(table, page, extended=False):
    grid = table["raw_rows"]
    mapping = sections(grid)
    x0,y0,x1,y1 = table["bbox"]
    words = sorted((a,(b+d)/2,c,norm(text)) for a,b,c,d,text,*_ in page.get_text("words")
                   if x0 <= (a+c)/2 <= x1 and y0 <= (b+d)/2 <= y1 and norm(text))
    seen = set()
    for cell in table["partial"]:
        i,j = cell["row"],cell["column"]
        if ((i,j) in seen or not 1<=i<=len(grid) or not 2<=j<=len(grid[i-1])
                or grid[i-1][j-1]!=cell["raw_value"] or clean(grid[i-1][0])!=cell["label"]):
            raise ValueError("Repeated or inconsistent source cell")
        seen.add((i,j))
        section = mapping.get(i)
        issues = []
        qualifier = action = None
        total = extended and bool(re.match(r"^(?:total|subtotal)\b",cell["label"],re.I))
        if extended:
            term, qualifier, action = detail(cell)
        else:
            term = product(cell["label"],cell["unit"])
        if total:
            issues.append("aggregate excluded")
            term = None
        elif not term:
            issues.append("uncertain label or unit")
        if not section and not action:
            issues.append("no explicit volume section")
        elif section and (metrics(cell["label"]) - {section[2]} or (action and action!=section[2])):
            issues.append("conflicting row metric")
        if action and not section:
            # A standalone financial or forecast heading must not supply actuals.
            for prior in reversed(grid[:i-1]):
                if prior and clean(prior[0]) and not any(clean(v) for v in prior[1:]):
                    if re.search(r"[$%]|\b(?:costs?|revenue|prices?|guidance|forecast|"
                                 r"targets?|capacity|budget|estimate|variance|growth)\b",
                                 clean(prior[0]),re.I):
                        issues.append("non-actual or financial section")
                    break
        if (cell["guidance"] or header(cell["header"]) != cell["period"]
                or not VALUE.fullmatch(clean(cell["raw_value"])) or "%" in cell["raw_value"]
                or not any(len(h)>=j and clean(h[j-1])==clean(cell["header"])
                           for h in grid[:i-1])):
            issues.append("check period or value")
        evidence = align(words,grid,cell,section) if section or action else None
        if (section or action) and not evidence:
            issues.append("PDF alignment uncertain")
        result = dict(page=table["page"],table=table["table"],original=cell,
                   candidate_label=term,section=section,alignment=evidence,
                   issues=issues,status="unverified")
        if extended:
            result.update(metric=action or (section[2] if section else None),
                          qualifier=qualifier, aggregate=total,
                          metric_source="row" if action else "section" if section else None)
        yield result
