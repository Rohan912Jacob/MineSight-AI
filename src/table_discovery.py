"""Read-only discovery of numerical table candidates. No inferred facts."""
import re

NUMBER = re.compile(r"^\(?[+−–-]?\d[\d,.]*(?:\s*%|\s*(?:-|–|—|to)\s*[+−-]?\d[\d,.]*\s*%?)?\)?$")


def numeric(cell):
    return bool(NUMBER.fullmatch(cell.strip()))


def overlap(a,b):
    def area(r):
        return max(0,r[2]-r[0])*max(0,r[3]-r[1])
    shared = area((max(a[0],b[0]), max(a[1],b[1]), min(a[2],b[2]), min(a[3],b[3])))
    return shared / max(1,min(area(a),area(b)))


def candidate(page, method, box, cells):
    return dict(page=page.number+1, method=method, bbox=[round(x,2) for x in box],
                rows=cells, status="unverified")


def aligned(page, excluded):
    # Group words by baseline, then require repeated numeric positions on adjacent lines.
    lines = []
    for w in sorted(page.get_text("words"), key=lambda w:(w[3],w[0])):
        if any(overlap(w[:4],box) > .5 for box in excluded):
            continue
        if not lines or abs(w[3]-lines[-1][0][3])>3:
            lines.append([])
        lines[-1].append(w)
    block = []
    for words in lines + [[]]:
        words.sort(key=lambda w:w[0])
        nums = [w for w in words if numeric(w[4])]
        valid = len(nums)>=2 and any(w[0]<nums[0][0] and any(c.isalpha() for c in w[4]) for w in words)
        if block:
            prev = block[-1][1]
            matches = sum(any(abs(a[2]-b[2])<=6 or abs(a[0]-b[0])<=6 for a in prev) for b in nums)
            if not valid or nums[0][3]-prev[0][3]>32 or matches<2:
                if len(block)>=3:
                    flat = [w for line,_ in block for w in line]
                    box = [fn(w[i] for w in flat) for i,fn in enumerate((min,min,max,max))]
                    # Preserve word boxes for review. Alignment alone cannot establish a column header.
                    result = candidate(page,"aligned_words",box,[[w[4] for w in line] for line,_ in block])
                    result["word_boxes"] = [[list(w[:4]) for w in line] for line,_ in block]
                    yield result
                block = []
        if valid:
            block.append((words,nums))


def drawn_rules(page):
    """Collect vector strokes and thin filled strips before table inference."""
    for path in page.get_drawings():
        stroke = path.get("color") is not None
        for item in path["items"]:
            if item[0] == "l" and stroke:
                a, b = item[1:3]
                if abs(a.y-b.y) <= 1:
                    yield 0, a.y, min(a.x,b.x), max(a.x,b.x)
                if abs(a.x-b.x) <= 1:
                    yield 1, a.x, min(a.y,b.y), max(a.y,b.y)
            elif item[0] == "re":
                r = item[1]
                if stroke or r.height <= 3:
                    yield 0, r.y0, r.x0, r.x1
                    yield 0, r.y1, r.x0, r.x1
                if stroke or r.width <= 3:
                    yield 1, r.x0, r.y0, r.y1
                    yield 1, r.x1, r.y0, r.y1


def join_rules(rules):
    """Join collinear fragments from individually drawn cell borders."""
    groups = {}
    for axis, pos, start, end in rules:
        groups.setdefault((axis, round(pos, 1)), []).append((start, end))
    for (axis, pos), parts in groups.items():
        parts.sort()
        left, right = parts[0]
        for start, end in parts[1:]:
            if start > right + 2:
                yield axis, pos, left, right
                left = start
            right = max(right, end)
        yield axis, pos, left, right


def supported(box, rules):
    """Require two separated parallel rules spanning a substantial part of this box."""
    positions = ([], [])
    for axis, pos, start, end in rules:
        if not box[1-axis]-2 <= pos <= box[3-axis]+2:
            continue
        span = min(end,box[axis+2]) - max(start,box[axis])
        if span < max(10, .4*(box[axis+2]-box[axis])):
            continue
        if any(abs(pos-other) >= 5 for other in positions[axis]):
            return True
        positions[axis].append(pos)
    return False


def discover(page):
    rules = list(join_rules(drawn_rules(page)))
    if not rules:
        yield from aligned(page, [])
        return
    ruled = []
    for table in page.find_tables(strategy="lines").tables:
        if not supported(table.bbox, rules):
            continue
        rows = [[(c or "").strip() for c in row] for row in table.extract()]
        if sum(any(numeric(c) for c in row) and sum(bool(c) for c in row)>=2 for row in rows)<2:
            continue
        if not any(any(ch.isalpha() for ch in c) for row in rows for c in row):
            continue
        if any(overlap(table.bbox,box)>.85 for box in ruled):
            continue
        ruled.append(table.bbox)
        yield candidate(page,"ruled",table.bbox,rows)
    yield from aligned(page,ruled)
