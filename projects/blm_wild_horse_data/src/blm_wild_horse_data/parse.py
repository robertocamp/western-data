"""Parse the BLM "Herd Area and Herd Management Area Statistics" PDF from word boxes.

Everything here is a pure function over *words*: dicts with at least ``text``, ``x0``,
``x1`` and ``top`` (what ``pdfplumber.Page.extract_words()`` returns). File I/O lives in
``extract.py``, so the parser can be tested against small JSON fixtures.

How the state tables are read
-----------------------------
The PDF is an Excel export with no ruling lines, column widths differ per state, and many
cells are blank. So columns are derived from the table header, not from fixed positions:

1. Words are grouped into lines by ``top``.
2. Every column has a label on the bottom header line ("... AREA NAME  Herd Code ..."),
   so the phrases on that line are the columns: exactly 16 for an HMA table and 7 for an
   HA table (checked; a mismatch raises). Each column's x-span is widened by header
   phrases above it that overlap only that column.
3. A data row is a line with a herd code (``AZ0005``) in the code column. Each value word
   goes to the column whose x-span it overlaps (or is nearest to). Blank cells stay blank.
4. Lines without a herd code (a wrapped name, ``Never`` / ``designated``, ``Below Low AML``
   printed a pixel above its row) are attached to the next data row, else the previous one.
5. ``TOTAL`` rows close a table and are kept for reconciliation. Tables that run onto the
   next page (no header there) reuse the previous page's columns.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

Word = dict[str, Any]

STATES = {
    "ARIZONA": "AZ",
    "CALIFORNIA": "CA",
    "COLORADO": "CO",
    "IDAHO": "ID",
    "MONTANA": "MT",
    "NEVADA": "NV",
    "NEW MEXICO": "NM",
    "OREGON": "OR",
    "UTAH": "UT",
    "WYOMING": "WY",
}

HMA_COLUMNS = [
    "ha_blm_acres",
    "ha_total_acres",
    "acres_transferred",
    "hma_blm_acres",
    "hma_total_acres",
    "horse_aml_low",
    "horse_aml_high",
    "est_horses",
    "pct_aml_horse",
    "burro_aml_low",
    "burro_aml_high",
    "est_burros",
    "pct_aml_burro",
    "last_inventory",
    "last_gather",
    "year_at_aml",
]
HA_COLUMNS = [
    "ha_blm_acres",
    "ha_total_acres",
    "acres_transferred",
    "est_horses",
    "est_burros",
    "last_inventory",
    "last_gather",
]
INT_COLUMNS = {
    "ha_blm_acres",
    "ha_total_acres",
    "acres_transferred",
    "hma_blm_acres",
    "hma_total_acres",
    "horse_aml_low",
    "horse_aml_high",
    "est_horses",
    "burro_aml_low",
    "burro_aml_high",
    "est_burros",
    "year_at_aml",
}

HERD_CODE = re.compile(r"^[A-Z]{2}\d{3}[\dZ]$")
LINE_TOL = 3.0  # words whose tops differ by less than this are on the same line
# Max gap between words of one header phrase. A space is 2-4 pt. On the bottom header line
# columns are >= 7 pt apart; on the lines above, two labels can be only 4 pt apart.
NAME_LINE_GAP = 5.0
UPPER_LINE_GAP = 3.0
LEFT_SLACK = 10.0  # how far a right-aligned value may stick out past its column label
ATTACH_DIST = 16.0  # max vertical distance for attaching a stray line to a data row


class ParseError(ValueError):
    """The PDF layout is not what the parser expects."""


# ---------------------------------------------------------------------------
# Cell value parsing
# ---------------------------------------------------------------------------


def parse_int(text: str | None) -> int | None:
    """``"1,093,128"`` -> 1093128; blank -> None."""
    if text is None or not text.strip():
        return None
    s = text.replace(",", "").strip()
    if not re.fullmatch(r"-?\d+", s):
        raise ParseError(f"not an integer: {text!r}")
    return int(s)


MONTHS = {
    m: i
    for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)  # noqa: SIM905
}


def parse_month(text: str | None) -> date | None:
    """``"Nov-2021"`` -> date(2021, 11, 1); blank -> None."""
    if text is None or not text.strip():
        return None
    m = re.fullmatch(r"([A-Z][a-z]{2})-(\d{4})", text.strip())
    if not m or m.group(1) not in MONTHS:
        raise ParseError(f"not a Mon-YYYY date: {text!r}")
    return date(int(m.group(2)), MONTHS[m.group(1)], 1)


def parse_month_cell(text: str | None) -> tuple[date | None, str | None]:
    """A date cell that may hold more than one date -> (latest full date, raw text or None).

    The PDF has at least one cell like ``"Nov-2023 / Mar-20"`` (two surveys, the second
    cut off by the cell width), and some hold text such as ``"n/a"``. The latest complete
    date (or None) is used and the raw text is returned so it can be kept as a note.
    """
    if text is None or not text.strip() or re.fullmatch(r"[A-Z][a-z]{2}-\d{4}", text.strip()):
        return parse_month(text), None
    found = [parse_month(m) for m in re.findall(r"[A-Z][a-z]{2}-\d{4}(?!\d)", text)]
    return (max(found) if found else None), " ".join(text.split())


def parse_pct(text: str | None) -> tuple[float | None, str | None]:
    """The "% of AML" cell -> (percent of high AML, reported label).

    ``"846%"`` -> (846.0, "above"); ``"Below Low AML"`` -> (None, "below");
    ``"Within AML"`` -> (None, "within"); blank -> (None, None).
    """
    if text is None or not text.strip():
        return None, None
    s = " ".join(text.split())
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)%", s):
        return float(m.group(1)), "above"
    low = s.lower()
    if low == "below low aml":
        return None, "below"
    if low == "within aml":
        return None, "within"
    raise ParseError(f"unexpected % of AML value: {text!r}")


def aml_status(est: int | None, low: int | None, high: int | None) -> str | None:
    """Where an estimate sits against its AML range: no_aml / below / within / above.

    ``no_aml``: AML is 0 and no animals are counted (not managed for this species).
    Animals counted where AML is 0 are ``above`` (the PDF prints e.g. 2100% for 21 animals).
    """
    if est is None or high is None:
        return None
    if high == 0:
        return "no_aml" if est == 0 else "above"
    if low is not None and est < low:
        return "below"
    if est <= high:
        return "within"
    return "above"


LOOSE_CODE = re.compile(r"\b([A-Z]{2})(\d{3,4}|\d{3}Z)\b")


def _parentheticals(s: str) -> tuple[str, list[str]]:
    """Split ``s`` into the text outside parentheses and each top-level ``(...)`` group."""
    outside, groups, depth, cur = [], [], 0, []
    for ch in s:
        if ch == "(":
            if depth:
                cur.append(ch)
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
            if depth:
                cur.append(ch)
            else:
                groups.append("".join(cur).strip())
                cur = []
                outside.append(" ")
        elif depth:
            cur.append(ch)
        else:
            outside.append(ch)
    if cur:  # unbalanced: keep the text
        outside.append("(" + "".join(cur))
    return "".join(outside), groups


def _codes(text: str) -> list[str]:
    """Herd codes in ``text``; a 3-digit typo such as ``NV314`` becomes ``NV0314``."""
    out = []
    for st, num in LOOSE_CODE.findall(text):
        out.append(st + (num.zfill(4) if num.isdigit() else num))
    return out


def clean_name(raw: str) -> dict[str, Any]:
    """Split an area name from its footnotes, acreage flag, history and related herd codes.

    ``"NUT MOUNTAIN (from CA0264 & CA0268) (7)"`` -> name "NUT MOUNTAIN",
    formed_from ["CA0264", "CA0268"], footnotes [7].
    ``"BUTTE (from NV0406; into NV0417)"`` -> formed_from ["NV0406"], now_part_of ["NV0417"].
    ``"SEVEN MILE (original name Antelope (HA))**"`` -> original_name "Antelope (HA)",
    acres_flag "**" (the asterisk key is in each state's summary block).
    """
    s = " ".join(raw.split())
    flag = None
    if m := re.search(r"(\*{1,3})", s):
        flag = m.group(1)
        s = s.replace(flag, " ")
    outside, groups = _parentheticals(s)
    name_parts = [outside]
    footnotes: list[int] = []
    formed_from: list[str] = []
    part_of: list[str] = []
    original = None
    notes: list[str] = []
    for g in groups:
        if re.fullmatch(r"\d+", g):
            footnotes.append(int(g))
        elif g.lower().startswith("original name"):
            original = g[len("original name") :].strip()
        elif _codes(g) and re.match(r"(from|in|into|within)\b", g):
            # "from A & B", "in A", "into A, B, & C", "from A; into B", "from into A" (sic)
            for seg in g.split(";"):
                words = re.findall(r"\b(from|into|in|within)\b", seg)
                (formed_from if words and words[-1] == "from" else part_of).extend(_codes(seg))
        elif g.startswith(("All claimed", "originally")):
            notes.append(g)
        else:
            name_parts.append(f"({g})")  # part of the name, e.g. "(Devils Garden Plateau)"
    return {
        "name": " ".join(" ".join(name_parts).split()),
        "name_raw": " ".join(raw.split()),
        "original_name": original,
        "footnotes": footnotes,
        "acres_flag": flag,
        "formed_from": formed_from,
        "now_part_of": part_of,
        "name_note": "; ".join(notes) or None,
    }


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------


def group_lines(words: list[Word], tol: float = LINE_TOL) -> list[list[Word]]:
    """Group words into lines by ``top``, each line sorted left to right."""
    lines: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and w["top"] - lines[-1][0]["top"] < tol:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def line_text(line: list[Word]) -> str:
    return " ".join(w["text"] for w in line)


def line_top(line: list[Word]) -> float:
    return min(w["top"] for w in line)


def _phrases(line: list[Word], gap: float) -> list[tuple[float, float]]:
    spans: list[list[float]] = []
    for w in line:
        if spans and w["x0"] - spans[-1][1] <= gap:
            spans[-1][1] = max(spans[-1][1], w["x1"])
        else:
            spans.append([w["x0"], w["x1"]])
    return [(a, b) for a, b in spans]


def header_columns(
    name_line: list[Word], upper_lines: list[list[Word]], min_x: float
) -> list[tuple[float, float]]:
    """Column x-spans of a table.

    Every column has a label on the bottom header line (the "... AREA NAME  Herd Code"
    line), so its phrases give the columns. Each span is then widened by phrases on the
    header lines above that overlap exactly one column, repeated until nothing changes.
    """
    cols = [list(s) for s in _phrases([w for w in name_line if w["x0"] > min_x], NAME_LINE_GAP)]
    upper = [
        s
        for line in upper_lines
        for s in _phrases([w for w in line if w["x0"] > min_x], UPPER_LINE_GAP)
    ]
    changed = True
    while changed:
        changed = False
        for a, b in upper:
            hits = [c for c in cols if a < c[1] and b > c[0]]
            if len(hits) == 1 and (a < hits[0][0] or b > hits[0][1]):
                hits[0][0], hits[0][1] = min(a, hits[0][0]), max(b, hits[0][1])
                changed = True
    return [(a, b) for a, b in cols]


def assign_column(word: Word, cols: list[tuple[float, float]]) -> int:
    """Index of the column a value word belongs to.

    The column it overlaps most; if none, the column just to its left when that is close
    (values are right-aligned, so they stick out to the right of their label), else the
    nearest column.
    """
    x0, x1 = word["x0"], word["x1"]
    overlaps = [min(b, x1) - max(a, x0) for a, b in cols]
    best = max(range(len(cols)), key=lambda i: overlaps[i])
    if overlaps[best] > 0:
        return best
    left = [i for i, (_, b) in enumerate(cols) if b <= x0]
    if left and x0 - cols[left[-1]][1] <= LEFT_SLACK:
        return left[-1]
    return min(range(len(cols)), key=lambda i: min(abs(cols[i][0] - x1), abs(x0 - cols[i][1])))


# ---------------------------------------------------------------------------
# State tables
# ---------------------------------------------------------------------------


@dataclass
class Layout:
    kind: str  # "hma" or "ha"
    code_x0: float  # left edge of the "Herd Code" column
    value_x0: float  # values start right of this
    cols: list[tuple[float, float]]

    @property
    def names(self) -> list[str]:
        return HMA_COLUMNS if self.kind == "hma" else HA_COLUMNS


@dataclass
class Row:
    kind: str
    state: str
    page: int
    top: float
    code: str | None
    name_words: list[Word] = field(default_factory=list)
    cells: dict[str, list[Word]] = field(default_factory=dict)

    def text(self, col: str) -> str | None:
        ws = sorted(self.cells.get(col, []), key=lambda w: (w["top"], w["x0"]))
        return " ".join(w["text"] for w in ws) or None

    @property
    def name_raw(self) -> str:
        ws = sorted(self.name_words, key=lambda w: (round(w["top"]), w["x0"]))
        return " ".join(w["text"] for w in ws)


@dataclass
class StateTables:
    hma: list[Row] = field(default_factory=list)
    ha: list[Row] = field(default_factory=list)
    totals: list[Row] = field(default_factory=list)  # TOTAL rows, code None


def _is_header_name_line(line: list[Word]) -> bool:
    t = line_text(line)
    return "AREA NAME" in t and "Herd Code" in t


def _header_block(lines: list[list[Word]], name_idx: int) -> list[list[Word]]:
    """The column-header lines: walk up from the NAME line to the section title."""
    block = [lines[name_idx]]
    for line in reversed(lines[:name_idx]):
        t = line_text(line)
        if re.search(r"AREAS \((HMAs|HAs)\)", t) or "as of" in t or "ADMINIST" in t:
            break
        if set(t.split()) <= {"HERD", "AREA", "MANAGEMENT"}:
            continue  # "HERD AREA ... HERD MANAGEMENT AREA" super-header spans many columns
        block.append(line)
    return block


def _make_layout(lines: list[list[Word]], name_idx: int) -> Layout:
    name_line = lines[name_idx]
    herd = next(w for w in name_line if w["text"] == "Herd")
    code = next(w for w in name_line if w["text"] == "Code" and w["x0"] > herd["x0"])
    block = _header_block(lines, name_idx)
    kind = "hma" if any("AML" in line_text(line) for line in block) else "ha"
    cols = header_columns(name_line, block[1:], min_x=code["x1"] + 1)
    expected = len(HMA_COLUMNS if kind == "hma" else HA_COLUMNS)
    if len(cols) != expected:
        raise ParseError(
            f"{kind} header at top={line_top(name_line):.0f}: found {len(cols)} columns, "
            f"expected {expected}: {cols}"
        )
    return Layout(kind=kind, code_x0=herd["x0"] - 6, value_x0=code["x1"] + 1, cols=cols)


def _row_from_line(line: list[Word], layout: Layout, state: str, page: int) -> Row | None:
    codes = [
        w
        for w in line
        if HERD_CODE.match(w["text"]) and layout.code_x0 <= w["x0"] < layout.value_x0
    ]
    is_total = any(w["text"] == "TOTAL" and w["x0"] < layout.code_x0 for w in line)
    if not codes and not is_total:
        return None
    row = Row(
        kind="total" if is_total else layout.kind,
        state=state,
        page=page,
        top=line_top(line),
        code=None if is_total else codes[0]["text"],
    )
    _add_words(row, [w for w in line if not (codes and w is codes[0])], layout)
    if is_total:
        row.name_words = []
    return row


def _add_words(row: Row, words: list[Word], layout: Layout) -> None:
    for w in words:
        if w["x0"] < layout.code_x0:
            row.name_words.append(w)
        elif w["x0"] >= layout.value_x0:
            col = layout.names[assign_column(w, layout.cols)]
            row.cells.setdefault(col, []).append(w)


def parse_state_pages(
    pages: list[tuple[int, list[Word]]], state: str | None = None
) -> dict[str, StateTables]:
    """Parse the per-state pages (``[(page_number, words), ...]``, in order).

    ``state`` is only needed when the first page is a continuation page (tests).
    """
    out: dict[str, StateTables] = {}
    layout: Layout | None = None  # open table (None after a TOTAL row)
    for page_no, words in pages:
        lines = group_lines(words)
        if lines and (m := re.match(r"^(.*?) WILD HORSE AND BURRO", line_text(lines[0]))):
            if m.group(1) not in STATES:
                raise ParseError(f"page {page_no}: unknown state title {line_text(lines[0])!r}")
            state = STATES[m.group(1)]
            layout = None
        if state is None:
            raise ParseError(f"page {page_no}: table page before any state title")
        tables = out.setdefault(state, StateTables())
        rows: list[Row] = []
        strays: list[tuple[list[Word], Layout]] = []
        for i, line in enumerate(lines):
            if _is_header_name_line(line):
                try:
                    layout = _make_layout(lines, i)
                except ParseError as e:
                    raise ParseError(f"page {page_no}: {e}") from None
                continue
            if layout is None:
                continue
            row = _row_from_line(line, layout, state, page_no)
            if row is None:
                if not re.search(r"AREAS \((HMAs|HAs)\)", line_text(line)):
                    strays.append((line, layout))
                continue
            rows.append(row)
            if row.kind == "total":
                layout = None
        _attach_strays(strays, rows, page_no)
        for row in rows:
            if row.kind == "total":
                tables.totals.append(row)
            else:
                getattr(tables, row.kind).append(row)
    return out


def _attach_strays(strays: list[tuple[list[Word], Layout]], rows: list[Row], page_no: int) -> None:
    """Attach lines without a herd code to the next data row, else the previous one."""
    data = [r for r in rows if r.kind != "total"]
    for line, layout in strays:
        top = line_top(line)
        nxt = [r for r in data if 0 < r.top - top <= ATTACH_DIST]
        prev = [r for r in data if 0 <= top - r.top <= ATTACH_DIST]
        target = (
            min(nxt, key=lambda r: r.top)
            if nxt
            else (max(prev, key=lambda r: r.top) if prev else None)
        )
        if target is None:
            # Header block lines and blank space between tables land here; anything
            # carrying numbers would be lost data, so fail loudly.
            if any(re.fullmatch(r"[\d,]+%?", w["text"]) for w in line if w["x0"] > layout.value_x0):
                raise ParseError(f"page {page_no}: unattached values {line_text(line)!r}")
            continue
        _add_words(target, line, layout)


def row_record(row: Row) -> dict[str, Any]:
    """A parsed data row -> a flat dict of typed values."""
    rec: dict[str, Any] = {"state": row.state, "herd_code": row.code, "page": row.page}
    rec.update(clean_name(row.name_raw) if row.code else {})
    cols = HMA_COLUMNS if row.kind == "hma" else HA_COLUMNS
    if row.kind == "total":
        cols = list(row.cells)
    words_note: list[str] = []
    for col in cols:
        text = row.text(col)
        if col in ("last_inventory", "last_gather"):
            rec[col], note = parse_month_cell(text)
            if note:
                rec.setdefault("notes", []).append(f"{col}: {note}")
        elif col in ("pct_aml_horse", "pct_aml_burro"):
            rec[col], rec[col.replace("pct_aml", "aml_label")] = parse_pct(text)
        else:
            # Integer cells. A few rows put text across them instead ("Never designated",
            # "Never any horses present."): keep the numbers, move the words to notes.
            parts = (text or "").split()
            nums = [t for t in parts if re.fullmatch(r"[\d,]+", t)]
            words_note += [t for t in parts if not re.fullmatch(r"[\d,]+", t)]
            if len(nums) > 1:
                raise ParseError(f"{row.state} {row.code}: two numbers in {col}: {text!r}")
            rec[col] = parse_int(nums[0]) if nums else None
    if words_note:
        rec.setdefault("notes", []).insert(0, " ".join(words_note))
        if " ".join(words_note).lower().startswith("never designated"):
            rec["ha_never_designated"] = True
    if row.kind != "total":
        rec.setdefault("ha_never_designated", False)
        rec["notes"] = "; ".join(rec.get("notes", [])) or None
    if row.kind == "hma":
        for sp in ("horse", "burro"):
            rec[f"aml_status_{sp}"] = aml_status(
                rec[f"est_{sp}s"], rec[f"{sp}_aml_low"], rec[f"{sp}_aml_high"]
            )
    return rec


# ---------------------------------------------------------------------------
# Page 1 (state summary) and the national summary page
# ---------------------------------------------------------------------------

SUMMARY_COLUMNS = [
    "ha_blm_acres",
    "ha_total_acres",
    "acres_transferred",
    "hma_blm_acres",
    "hma_total_acres",
    "est_horses",
    "est_burros",
    "est_total",
    "high_aml",
]


def parse_state_summary(words: list[Word]) -> list[dict[str, Any]]:
    """Page 1: one row per state, plus ``state="TOTAL"``."""
    out = []
    codes = set(STATES.values()) | {"TOTAL"}
    for line in group_lines(words):
        if line[0]["text"] in codes:
            nums = [w["text"] for w in line[1:]]
            if len(nums) != len(SUMMARY_COLUMNS):
                raise ParseError(f"page 1: unexpected summary line {line_text(line)!r}")
            rec = {"state": line[0]["text"]}
            rec.update({c: parse_int(n) for c, n in zip(SUMMARY_COLUMNS, nums, strict=True)})
            out.append(rec)
    if len(out) != len(STATES) + 1:
        raise ParseError(f"page 1: found {len(out)} summary rows, expected {len(STATES) + 1}")
    return out


def parse_national(words: list[Word]) -> dict[str, Any]:
    """The national page: HMA / HA counts per state and the headline totals."""
    status: list[dict[str, Any]] = []
    headline: dict[str, int] = {}
    for line in group_lines(words):
        text = line_text(line)
        label = " ".join(w["text"] for w in line if not re.fullmatch(r"[\d,]+", w["text"]))
        nums = [parse_int(w["text"]) for w in line if re.fullmatch(r"[\d,]+", w["text"])]
        if label in STATES and len(nums) == 3:
            status.append(
                {
                    "state": STATES[label],
                    "n_hmas": nums[0],
                    "n_has": nums[1],
                    "n_hmas_at_aml": nums[2],
                }
            )
        elif label == "TOTAL" and len(nums) == 3:
            headline.update(n_hmas=nums[0], n_has=nums[1], n_hmas_at_aml=nums[2])
        elif text.startswith("BLM WH&B TOTAL") and len(nums) == 4:
            headline.update(
                horse_high_aml=nums[0],
                est_horses=nums[1],
                burro_high_aml=nums[2],
                est_burros=nums[3],
            )
        elif re.match(r"FY \d{4} BLM WH&B POPULATION", text):
            headline["est_total"] = nums[-1]
        elif re.match(r"FY \d{4} BLM EXCESS WH&B", text):
            headline["excess"] = nums[-1]
        elif text.startswith("MANAGEMENT LEVEL") and nums:
            headline["high_aml"] = nums[-1]
    if len(status) != len(STATES):
        raise ParseError(f"national page: found {len(status)} state status rows")
    return {"status": status, "headline": headline}
