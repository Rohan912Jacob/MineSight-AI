"""Read-only catalogue of available observations. No routing or inference."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Mapping

DIMENSIONS = ("company", "product", "operation", "metric", "period", "basis", "unit", "filename")


def norm(value):
    return " ".join(value.split()).casefold()


def number(value):
    try:
        result = Decimal(str(value).replace(",", "").replace("−", "-"))
    except InvalidOperation as exc:
        raise ValueError("Invalid observation amount") from exc
    if not result.is_finite():
        raise ValueError("Non-finite observation amount")
    return result


@dataclass(frozen=True)
class Source:
    page: int
    origin: str
    evidence: str


@dataclass(frozen=True)
class Observation:
    company: str
    product: str
    operation: str
    metric: str
    period: str
    basis: str
    unit: str
    filename: str
    amount: Decimal
    upper_bound: Decimal | None
    sources: tuple[Source, ...]


@dataclass(frozen=True)
class Resolution:
    status: str
    candidates: tuple[Observation, ...]
    differences: tuple[str, ...] = ()

    @property
    def observation(self):
        return self.candidates[0] if self.status == "unique" else None


@dataclass(frozen=True)
class Catalogue:
    observations: tuple[Observation, ...]
    unrepresented: tuple[tuple[str, str], ...]
    warnings: tuple[str, ...]
    raw_count: int

    def select(self, **filters):
        """Exact labels, case-insensitive except for document IDs and units."""
        for key, value in filters.items():
            if key not in DIMENSIONS or not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid catalogue filter: {key}")
        def match(row, key, value):
            actual = getattr(row, key)
            if key in {"filename", "unit"}:
                return actual == value
            return norm(actual) == norm(value)
        return tuple(row for row in self.observations
                     if all(match(row, k, v) for k, v in filters.items()))

    def values(self, dimension, **filters):
        """Return only choices that coexist with the supplied constraints."""
        if dimension not in DIMENSIONS:
            raise ValueError(f"Unknown dimension: {dimension}")
        return tuple(sorted({getattr(row, dimension) for row in self.select(**filters)}))

    def resolve(self, **filters):
        """A unique record is a candidate, not permission to infer user intent."""
        rows = self.select(**filters)
        if not rows:
            return Resolution("missing", ())
        if len(rows) == 1:
            return Resolution("unique", rows)
        differences = tuple(k for k in DIMENSIONS if len({getattr(r, k) for r in rows}) > 1)
        return Resolution("ambiguous" if differences else "conflict", rows, differences)


def build_catalogue(facts, reports=(), warnings=()):
    """Keep report identity, periods, ownership and original units intact."""
    if isinstance(reports, Mapping):
        reports = reports.values()
    registered = {d["filename"]: d["company"] for d in reports}
    grouped = {}
    seen = set()
    count = 0
    for fact in facts:
        count += 1
        labels = tuple(fact[k] for k in DIMENSIONS)
        if not all(isinstance(v, str) and v.strip() for v in labels):
            raise ValueError("Missing fact dimensions")
        amount = number(fact["amount"])
        high = fact.get("upper_bound")
        if high is not None:
            high = number(high)
            if high < amount:
                raise ValueError("Inverted interval")
        source = Source(fact["page"], fact["origin"], fact["evidence"])
        if (type(source.page) is not int or source.page < 1 or
                not isinstance(source.evidence, str) or not source.evidence.strip() or
                not isinstance(source.origin, str) or not source.origin.strip()):
            raise ValueError("Missing page, origin or evidence")
        seen.add(fact["filename"])
        grouped.setdefault((*labels, amount, high), set()).add(source)
    rows = tuple(Observation(*key, tuple(sorted(sources, key=lambda s: (s.page, s.origin, s.evidence))))
                 for key, sources in grouped.items())
    absent = tuple(sorted((company, filename) for filename, company in registered.items()
                          if filename not in seen))
    return Catalogue(rows, absent, tuple(warnings), count)


def load_catalogue(path=None, metadata=None, reports=None):
    """Use the existing read-only snapshot and its verified PDF supplements."""
    from src.analytics_data import load_facts
    from src.document_manager import list_reports
    from src.production_store import DB

    facts, warnings = load_facts(DB if path is None else path, metadata=metadata)
    if reports is None:
        reports = list_reports() if path is None else ()
    if metadata is None:
        warnings = [*warnings, "Index signature not checked. No index metadata supplied."]
    return build_catalogue(facts, reports, warnings)
