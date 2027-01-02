"""Read-only comparison to existing observations. Never select by amount."""
from decimal import Decimal
import re
from src.data_catalogue import norm
from src.table_semantics import NUM

MASS = {"t":1, "kt":1000, "Mt":1000000}
RANGE = re.compile(rf"({NUM})(?:\s*(?:-|–|—|to)\s*({NUM}))?")


def amounts(text):
    match = RANGE.fullmatch(text.strip())
    if not match:
        return None
    pair = tuple(Decimal(v.replace(",","").replace("−","-")) if v else None
                 for v in match.groups())
    if pair[1] is not None and pair[0]>pair[1]:
        return None
    return pair


def dimensions(p):
    # Do not collapse distinct products or trading metrics into a production fact.
    if p.get("metric") in {"unknown","sales","grade","rate","cost","price_or_currency"}:
        return None
    if set(p.get("qualifiers",[])) & {"hydrate","equivalent"}:
        return None
    label = norm(p["label"])
    if re.search(r"\b(?:sales|costs?|price|revenue|capacity|resources?|reserves?|recovery|grade)\b",label):
        return None
    if p["guidance"]:
        metric = "guidance"
    elif "shipment" in label:
        metric = "third-party shipments" if re.search("third[ -]party",label) else "shipments"
    elif "ore mined" in label or "ore processed" in label:
        metric = "ore mined" if "ore mined" in label else "ore processed"
    elif re.search(r"\bproduction\d*\b",label+" "+norm(p["header"])):
        metric = "production"
    else:
        return None
    basis = None
    if re.search(r"\b100\s*%",label):
        basis = "100%"
    elif "consolidated" in label:
        basis = "consolidated"
    elif "reported" in label:
        basis = "reported"
    # Require the residual site name to match exactly, including multi-word names.
    label = re.sub(r"\b(?:100\s*%|consolidated|reported)(?:\s+basis)?", "", label)
    label = re.sub(r"\b(?:production|total|shipments?|third[ -]party|guidance|forecast|kt|mt|t|tonnes)\d*\b"," ",label)
    label = re.sub(r"\b"+re.escape(norm(p["commodity"]))+r"\d*\b"," ",label,count=1)
    site = norm(re.sub(r"\(\s*\)\d*"," ",label).strip(" –-"))
    return metric,site or "group",basis


def compare(p, page, filename, company, catalogue):
    dims = dimensions(p)
    if not dims:
        return dict(status="unclear_metric")
    metric,site,basis = dims
    info = dict(metric=metric,operation=site,explicit_basis=basis)
    refs = catalogue.select(filename=filename,company=company,period=p["period"],
                            product=p["commodity"],metric=metric,operation=site)
    if basis:
        refs = [r for r in refs if norm(r.basis)==basis]
    if not refs:
        return dict(info,status="no_reference")
    if len(refs)!=1:
        return dict(info,status="ambiguous")
    r = refs[0]
    info.update(reference_basis=r.basis,reference_unit=r.unit,
                reference=[str(v) if v is not None else None for v in (r.amount,r.upper_bound)],
                origins=sorted({s.origin for s in r.sources if s.page==page}))
    if not info["origins"]:
        return dict(info,status="other_page")
    unit = p["unit"]
    if unit not in MASS or r.unit not in MASS:
        return dict(info,status="unit_review")
    pair = amounts(p["raw_value"])
    if pair is None:
        return dict(info,status="invalid_value")
    def scaled(values,unit):
        return tuple(None if x is None else x*MASS[unit] for x in values)
    same = scaled(pair,unit)==scaled((r.amount,r.upper_bound),r.unit)
    return dict(info,status="agree" if same else "different")
