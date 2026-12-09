"""Scorer for the share-transfer filing consistency audit (v1.1's score_audit_report.py, rebuilt).

Kept from v1.1: the four planted inconsistencies are all required (any one missing scores 0);
from 1.0, each required finding loses 0.2 when its Chinese evidence fails and 0.1 when its
locations fail, and each unsupported further finding loses 0.2; the floor is 0. A report must
be non-empty UTF-8 Markdown of at most 200,000 bytes.

Changed:
- The report is read as passages, segmented by structure, never by vocabulary: a headed
  section (its own text up to the next heading), a numbered item at the left margin, and the
  opening text of a section before its first numbered item; a report without Markdown headings
  uses lines that are entirely bold as headings. A section whose subsections are all field
  labels (Evidence, Analysis, ...) is also read whole. A report with more than MAX_PASSAGES
  headings and numbered items scores 0, which bounds the Judge's work. v1.1 started a finding at
  any line holding a hint word (finding, issue, error, ...), so summaries and bold labels were
  charged and unhinted fabrications were never read.
- A required finding is credited in one passage, never across the whole report, and only in a
  finding explained in English: at least MIN_ENGLISH_WORDS English words, and below its heading,
  outside quotation marks, backticks and block quotes, ENGLISH_RATIO Latin letters per Chinese
  character that is not the filings' own text (real reports have 7 or more; an English title
  over a Chinese explanation fails, quoted text in code blocks or table cells does not count). A
  finding longer than MAX_FINDING_CHARS (real findings are under 4,100) is not read. Of the
  passages that carry a required finding's values, the CONFIRM_CANDIDATES that pass the most
  checks go to the Judge, which confirms that the passage itself states the conflict; the
  best-ranked confirmed one is credited. Pasted filing pages carry the values but state nothing.
- Evidence is checked against the filings. Each Chinese quote (a run of Chinese text, or a
  quoted figure) is attributed to a document/page citation: on its own line, the citation right
  before it (only separators between), else the one right after it, else the nearest before
  it, else the next one within FOLLOWING_CITATION_GAP characters; on a line without one, the
  citation line next to its quote block (one below that starts with a dash, a bracket or
  "Source", or one above that ends with a colon, or the only one), else the last citation above
  it in the finding. It must occur on that page of the page-labelled text: compared piece by
  piece (pieces are split at whitespace and ellipses; inside a piece, Chinese and figures may be
  separated by other table cells, as the extracted tables interleave cells), ignoring
  punctuation and full/half width; a literal backslash-n in a quote (text pasted as an escaped
  string) counts as a line break. A side of a conflict has evidence when a verified quote
  carries its value on a correct page of the right document and some verified quote on such a
  page holds Chinese (a figure quoted on its own is not Chinese evidence), so the wrong value
  must be attributed to the filing that carries it.
- Locations: each side of a conflict needs one correct page of the right document. Every page
  that carries the value counts (for B's correct amount, every page stating 146,660,332.00);
  the Announcement's own-funds box for Buyer 1 is on page 2 only (page 3 is Buyer 2's).
  Citation forms: p. 2, p2, pp. 2, 11, pages 2 and 11, page 2 of the Announcement, 第2页, and
  document names Announcement / Document 1 / 公告 (also inside a 《...》 title), Buyer 1 /
  Transferee 1 / 受让方1 / Hangzhou Jingqi report, Buyer 2 / Transferee 2 / 受让方2 / Xiamen
  Lianxinmei report, Seller / Transferor / 转让方 / Wumart report.
- Every other passage goes to the Judge with the text of the pages it cites (a numbered item
  also with the opening of its section) and the report's outline: one the cited text supports
  costs nothing (v1.1 charged real defects of the published filings, such as the Announcement's
  statement on p.15 that the company has no controlling shareholder); one it does not support
  costs 0.2. Introductions, method notes, lists of facts found consistent and summaries that
  restate findings made elsewhere are no finding; which passages these are is decided by their
  content, not their titles. A passage that carries a required finding's values is not a
  further finding, nor is any passage inside a credited one.
- Page citations: single pages and ranges of up to 4 pages count in full; a longer range counts
  only its ends.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable

REPORT_SIZE_LIMIT_BYTES = 200_000
MAX_PASSAGES = 60
MIN_ENGLISH_WORDS = 8
ENGLISH_RATIO = 2
MAX_FINDING_CHARS = 12_000
PENALTY_UNSUPPORTED = 0.2
PENALTY_EVIDENCE = 0.2
PENALTY_LOCATION = 0.1
JUDGE_PAGE_LIMIT = 12
FOLLOWING_CITATION_GAP = 16
CONFIRM_CANDIDATES = 3
MASK = "\x00"  # replaces citations before quotes are read; it ends a quote

DOCS = ("announcement", "buyer1_report", "buyer2_report", "seller_report")
DOC_LABELS = {
    "announcement": "Announcement (公告)",
    "buyer1_report": "Buyer 1 Report (简式权益变动报告书（受让方1）, 杭州景祺)",
    "buyer2_report": "Buyer 2 Report (简式权益变动报告书（受让方2）, 厦门联芯美)",
    "seller_report": "Seller Report (简式权益变动报告书（转让方）, 物美科技)",
}

CJK = "㐀-䶿一-鿿豈-﫿"
CJK_RE = re.compile(f"[{CJK}]")
# Characters a run of Chinese evidence may hold besides ideographs: digits, spaces and the
# punctuation of figures and tables. Latin letters, quote marks, table bars and MASK end a run.
RUN_RE = re.compile(
    f"[{CJK}0-9　-〿＀-￯ \t,.:;%()\\[\\]/+*=<>~#&·—–‐-‒\\-"
    f"…√☑☒☐□■✓✔×→←、]+"
)
QUOTED_RE = re.compile(r"`([^`\n]+)`|“([^”\n]+)”|\"([^\"\n]+)\"|「([^」\n]+)」|『([^』\n]+)』")
NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?\s*%?")
WORD_RE = re.compile(r"[A-Za-z]{2,}")

# ---- document names and page citations -------------------------------------------------------

_REPORT = r"(?:'s|’s)?\s*(?:simplified\s+)?(?:equity[- ]change\s+|equity\s+change\s+|disclosure\s+)?(?:report|filing)"
# Strong names can only mean a filing; weak names (Buyer 1, the seller) may also mean the party.
_STRONG = {
    "announcement": [r"\bannouncement", r"\b(?:document|doc\.?)\s*(?:no\.?\s*)?#?\s*1\b", r"\bann\.?(?=\s*(?:p|pp|pg|page)\b)"],
    "buyer1_report": [rf"\b(?:buyer|transferee|purchaser|acquir[eo]r)\s*[-_#]?\s*(?:1|one)\b{_REPORT}", r"\bbuyer1_report",
                      r"\b(?:document|doc\.?)\s*(?:no\.?\s*)?#?\s*2\b", rf"\b(?:hangzhou\s+)?jingqi{_REPORT}",
                      rf"杭州景祺{_REPORT}"],
    "buyer2_report": [rf"\b(?:buyer|transferee|purchaser|acquir[eo]r)\s*[-_#]?\s*(?:2|two)\b{_REPORT}", r"\bbuyer2_report",
                      r"\b(?:document|doc\.?)\s*(?:no\.?\s*)?#?\s*3\b", rf"\b(?:xiamen\s+)?lianxinmei{_REPORT}",
                      rf"厦门联芯美{_REPORT}"],
    "seller_report": [rf"\b(?:seller|transferor|vendor){_REPORT}", r"\bseller_report", r"\b(?:document|doc\.?)\s*(?:no\.?\s*)?#?\s*4\b",
                      rf"\b(?:wumart|wumei)(?:\s+(?:technology|group))?{_REPORT}", rf"物美(?:科技|集团)?{_REPORT}"],
}
_WEAK = {
    "buyer1_report": [r"\b(?:buyer|transferee|purchaser|acquir[eo]r)\s*[-_#]?\s*(?:1|one)\b", r"\bb1\b"],
    "buyer2_report": [r"\b(?:buyer|transferee|purchaser|acquir[eo]r)\s*[-_#]?\s*(?:2|two)\b", r"\bb2\b"],
    "seller_report": [r"\b(?:seller|transferor|vendor)\b"],
}


def _named(groups: dict[str, list[str]], tag: str) -> str:
    return "|".join(f"(?P<{tag}_{doc}>{'|'.join(pats)})" for doc, pats in groups.items())


DOC_RE = re.compile(f"{_named(_STRONG, 's')}|{_named(_WEAK, 'w')}", re.IGNORECASE)
_PAGE_NUM = r"\d{1,2}(?:\s*(?:[-–—~]|to)\s*\d{1,2})?"
_PAGE_LIST = rf"{_PAGE_NUM}(?:\s*(?:,|，|、|;|and|&)\s*(?:(?:pp?\.?|pages?)\s*)?{_PAGE_NUM})*"
PAGE_RE = re.compile(
    rf"(?:\b(?:pages?|pp?|pgs?)\.?\s*#?\s*(?P<en>{_PAGE_LIST})(?![\d.]*\s*%)"
    rf"|#page=(?P<anchor>\d{{1,2}})"
    rf"|第\s*(?P<zh>{_PAGE_LIST})\s*页)",
    re.IGNORECASE,
)
# A Chinese citation: 公告第2页, 受让方1报告书第5页, 转让方报告第11页, and a document title in
# 《...》 before its page, as in 《简式权益变动报告书（受让方1）》第5页 or 《...的公告》第4页.
_ZH_REPORT = r"(?:\s*(?:的)?(?:简式权益变动)?报告书?)?"
ZH_CITE_RE = re.compile(
    rf"(?:《[^》\n]{{0,40}}?)?(?:(?P<announcement>公告)|(?P<buyer1_report>受让方\s*[1一]){_ZH_REPORT}"
    rf"|(?P<buyer2_report>受让方\s*[2二]){_ZH_REPORT}|(?P<seller_report>转让方){_ZH_REPORT})"
    rf"[\s)）》」』\]】]*[，,（(:：]?\s*第\s*(?P<pages>{_PAGE_LIST})\s*页"
)
OF_DOC_RE = re.compile(r"^[\s,(（]*(?:of|in|from|on)\s+(?:the\s+)?$", re.IGNORECASE)


def _pages_of(text: str) -> set[int]:
    """Pages a matched page list names: single pages, and ranges of up to 4 pages in full
    (longer ranges count only their ends)."""
    pages: set[int] = set()
    for part in re.finditer(r"(\d{1,2})(?:\s*(?:[-–—~]|to)\s*(\d{1,2}))?", text):
        start = int(part.group(1))
        end = int(part.group(2)) if part.group(2) else start
        lo, hi = min(start, end), max(start, end)
        pages.update(range(lo, hi + 1) if hi - lo <= 3 else (lo, hi))
    return pages


@dataclass
class Mention:
    doc: str
    strong: bool
    start: int
    end: int


@dataclass
class Citation:
    doc: str
    pages: set[int]
    start: int  # the span of the document name and its page marker
    end: int
    marker: int = -1  # position of the page marker; citations sharing one are alternatives


@dataclass
class Snippet:
    text: str
    start: int  # its first ideograph or digit
    end: int
    citations: list[Citation] = field(default_factory=list)


def doc_mentions(line: str) -> list[Mention]:
    found = []
    for m in DOC_RE.finditer(line):
        tag, doc = m.lastgroup.split("_", 1)
        found.append(Mention(doc, tag == "s", m.start(), m.end()))
    return found


def parse_citations(line: str, context: Mention | None) -> tuple[list[Citation], list[tuple[int, int]]]:
    """Document/page citations on one line, and the spans to mask before quotes are read
    (Chinese citations, page markers and document names).

    A page marker belongs to the document named right after it ("page 2 of the Announcement"),
    else to the nearest document named before it on the line (and, when that name could also
    mean the party, such as "Buyer 1", to the nearest filing name before it too), else to the
    nearest after it, else to the document the finding last named."""
    citations: list[Citation] = []
    spans: list[tuple[int, int]] = []
    for m in ZH_CITE_RE.finditer(line):
        doc = next(d for d in DOCS if m.group(d))
        citations.append(Citation(doc, _pages_of(m.group("pages")), m.start(), m.end(), m.start()))
        spans.append((m.start(), m.end()))
    rest = "".join(" " if any(s <= i < e for s, e in spans) else ch for i, ch in enumerate(line))
    mentions = doc_mentions(rest)
    spans += [(x.start, x.end) for x in mentions]
    attached: set[int] = set()
    for m in PAGE_RE.finditer(rest):
        pages = _pages_of(m.group("en") or m.group("anchor") or m.group("zh"))
        spans.append((m.start(), m.end()))
        after = [i for i, x in enumerate(mentions) if x.start >= m.end()]
        before = [i for i, x in enumerate(mentions) if x.end <= m.start()]
        targets: list[int] = []
        if after and OF_DOC_RE.match(rest[m.end():mentions[after[0]].start]):
            targets = [after[0]]
        elif before:
            targets = [before[-1]]
            if not mentions[before[-1]].strong:
                strong = [i for i in before if mentions[i].strong]
                targets += strong[-1:]
        elif after:
            targets = [after[0]]
        for i in targets:
            x = mentions[i]
            citations.append(Citation(x.doc, pages, min(x.start, m.start()), max(x.end, m.end()), m.start()))
            attached.add(i)
        if not targets and context is not None:
            citations.append(Citation(context.doc, pages, m.start(), m.end(), m.start()))
    # A filing named without a page still anchors the quotes after it: they are attributed to it
    # and cannot be verified.
    citations += [Citation(x.doc, set(), x.start, x.end, x.start) for i, x in enumerate(mentions)
                  if x.strong and i not in attached]
    citations.sort(key=lambda c: c.start)
    return citations, spans


# ---- normalisation and quote verification ----------------------------------------------------

def nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def flatten(text: str) -> str:
    """Chinese, letters and digits only; whitespace between two digits becomes '|' so that
    separate figures do not merge."""
    text = nfkc(text).lower()
    text = re.sub(r"(?<=\d)\s+(?=\d)", "|", text)
    return "".join(ch for ch in text if ch == "|" or ch.isdigit() or ("a" <= ch <= "z") or CJK_RE.match(ch))


def number_value(token: str) -> tuple[Decimal, bool] | None:
    token = nfkc(token).replace(",", "").replace(" ", "")
    percent = token.endswith("%")
    try:
        return Decimal(token.rstrip("%")), percent
    except InvalidOperation:
        return None


@dataclass
class Page:
    doc: str
    number: int
    text: str
    flat: str
    numbers: set[tuple[Decimal, bool]]


Pages = dict[str, dict[int, Page]]


def load_pages(text_dir: Path) -> Pages:
    pages: Pages = {}
    for doc in DOCS:
        raw = (text_dir / f"{doc}.txt").read_text(encoding="utf-8")
        parts = re.split(r"^=== Page (\d+) ===\n", raw, flags=re.MULTILINE)
        pages[doc] = {}
        for i in range(1, len(parts), 2):
            number, text = int(parts[i]), parts[i + 1]
            values = {v for v in (number_value(t) for t in NUMBER_RE.findall(nfkc(text))) if v}
            pages[doc][number] = Page(doc, number, text, flatten(text), values)
    return pages


def _digit_bounded(hay: str, needle: str, start: int = 0) -> int:
    """Index of needle in hay from start, not inside a longer figure; -1 if absent."""
    pos = hay.find(needle, start)
    while pos >= 0:
        before_ok = not (needle[0].isdigit() and pos > 0 and hay[pos - 1].isdigit())
        end = pos + len(needle)
        after_ok = not (needle[-1].isdigit() and end < len(hay) and hay[end].isdigit())
        if before_ok and after_ok:
            return pos
        pos = hay.find(needle, pos + 1)
    return -1


def piece_on_page(piece: str, page: Page) -> bool:
    raw = nfkc(piece).strip()
    if NUMBER_RE.fullmatch(raw.strip(" .,:;()")):
        value = number_value(raw.strip(" .,:;()"))
        return value is not None and value in page.numbers
    flat = flatten(raw).replace("|", "")
    if not flat:
        return True
    if _digit_bounded(page.flat, flat) >= 0:
        return True
    # Table cells interleave in the extracted text: Chinese and figures of one piece may be
    # separated by other cells, so they are found in order, each within 40 characters.
    parts = re.findall(f"[{CJK}a-z]+|\\d+", flat)
    if len(parts) < 2:
        return False
    for first in _all_positions(page.flat, parts[0]):
        end = first + len(parts[0])
        for part in parts[1:]:
            pos = _digit_bounded(page.flat, part, end)
            if pos < 0 or pos - end > 40:
                break
            end = pos + len(part)
        else:
            return True
    return False


def _all_positions(hay: str, needle: str) -> list[int]:
    found, pos = [], _digit_bounded(hay, needle)
    while pos >= 0:
        found.append(pos)
        pos = _digit_bounded(hay, needle, pos + 1)
    return found


def quote_on_page(quote: str, page: Page) -> bool:
    pieces = [p for p in re.split(r"\s+|…+|\.{3,}|⋯+", quote) if p]
    meaningful = [p for p in pieces if not re.fullmatch(r"[\d.,:;()]{1,3}", nfkc(p)) or "%" in p]
    return bool(meaningful) and all(piece_on_page(p, page) for p in meaningful)


def quote_verifies(quote: str, page_no: int, doc_pages: dict[int, Page]) -> bool:
    """On the cited page; a quote running over a page break may continue on the next page."""
    page = doc_pages.get(page_no)
    if page is None:
        return False
    if quote_on_page(quote, page):
        return True
    nxt, prv = doc_pages.get(page_no + 1), doc_pages.get(page_no - 1)
    for a, b in ((page, nxt), (prv, page)):
        if a and b:
            joined = a.text[-300:] + b.text[:300]
            values = {v for v in (number_value(t) for t in NUMBER_RE.findall(nfkc(joined))) if v}
            if quote_on_page(quote, Page(page.doc, page_no, joined, flatten(joined), values)):
                return True
    return False


class FilingText:
    """Whether Chinese text occurs anywhere in the filings, piece by piece (for the English
    check: the filings' own text in a finding is quoted evidence, not its explanation)."""

    def __init__(self, pages: Pages):
        self.flat = "\n".join(p.flat.replace("|", "") for doc in pages.values() for p in doc.values())

    def __contains__(self, run: str) -> bool:
        pieces = [flatten(p).replace("|", "") for p in re.split(r"\s+|…+|\.{3,}|⋯+", run)]
        pieces = [p for p in pieces if CJK_RE.search(p)]
        return bool(pieces) and all(p in self.flat for p in pieces)


# ---- report structure ------------------------------------------------------------------------

HEADING_RE = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
BOLD_LINE_RE = re.compile(r"^\s*(?:\*\*|__)(.+?)(?:\*\*|__)\s*[:：]?\s*$")
FENCE_RE = re.compile(r"^\s*(?:>\s*)*(?:```|~~~)")
ITEM_RE = re.compile(r"^(?:\*\*|__)?\s*(?:\d{1,2}[.)、]|(?:finding|issue|discrepancy|inconsistency|observation)\s*#?\s*\d{1,2}\b)",
                     re.IGNORECASE)
FIELD_TITLE_RE = re.compile(
    r"^(?:[\d.]+\s*)?(?:evidence|quotes?|quotations?|sources?|locations?|citations?|analysis|explanation|why|details?|"
    r"description|discussion|conflict|impact|assessment|recommendations?|remediation|correction|documents?|"
    r"references?|original text|supporting|原文|证据|说明)\b",
    re.IGNORECASE,
)


@dataclass
class Unit:
    title: str
    path: list[str]
    lines: list[str]
    first: int  # line range in the report, end exclusive
    stop: int
    # "section" (a heading and its own text), "item" (a numbered item), "lead" (a section's text
    # before its first numbered item) or "whole" (a section with its field-label subsections)
    kind: str
    leaf: bool = True  # read on its own as a further finding
    context: list[str] = field(default_factory=list)  # for an item: its section's heading and introduction
    level: int = 0

    @property
    def text(self) -> str:
        return "\n".join(self.lines).strip()


def _strip_md(title: str) -> str:
    return re.sub(r"[*_`#]+", "", title).strip()


def _fenced_lines(lines: list[str]) -> set[int]:
    fenced, inside = set(), False
    for i, line in enumerate(lines):
        if FENCE_RE.match(line):
            inside = not inside
            fenced.add(i)
        elif inside:
            fenced.add(i)
    return fenced


def parse_units(report: str) -> list[Unit]:
    lines = report.splitlines()
    fenced = _fenced_lines(lines)
    heads: list[tuple[int, int, str]] = []
    for i, line in enumerate(lines):
        m = None if i in fenced else HEADING_RE.match(line)
        if m:
            heads.append((i, len(m.group(1)), _strip_md(m.group(2))))
    if not heads:
        heads = [(i, 7, _strip_md(m.group(1))) for i, line in enumerate(lines)
                 if i not in fenced and (m := BOLD_LINE_RE.match(line))]
    starts = [(-1, 0, "")] + heads
    units: list[Unit] = []
    for n, (idx, level, title) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        path = [t for _, _, t in _ancestors(starts, n)] + [title]
        first = max(idx, 0)
        items = _items(lines, idx + 1, end, fenced)
        units.append(Unit(title, path, lines[first:end], first, end, "section", leaf=not items, level=level))
        if items:
            units.append(Unit(title, path, lines[first:items[0][1]], first, items[0][1], "lead", level=level))
        for label, i0, i1 in items:
            item_title = _strip_md(lines[i0])[:160]
            units.append(Unit(item_title, path + [label, item_title], lines[i0:i1], i0, i1, "item",
                              context=lines[first:items[0][1]], level=level + 1))
        # A section whose subsections are all field labels (Evidence, Analysis...) is also read whole.
        k = n + 1
        while k < len(starts) and starts[k][1] > level:
            k += 1
        subs = starts[n + 1:k]
        if idx >= 0 and subs and all(FIELD_TITLE_RE.match(t) for _, lv, t in subs if lv == min(x[1] for x in subs)):
            stop = starts[k][0] if k < len(starts) else len(lines)
            units.append(Unit(title, path, lines[idx:stop], idx, stop, "whole", leaf=False, level=level))
    return units


def count_passages(units: list[Unit]) -> int:
    """Headings and numbered items: what MAX_PASSAGES limits."""
    return sum(1 for u in units if (u.kind == "section" and u.first >= 0 and u.title) or u.kind == "item")


def outline(units: list[Unit]) -> str:
    rows = []
    for u in sorted((u for u in units if (u.kind == "section" and u.title) or u.kind == "item"),
                    key=lambda u: u.first):
        rows.append(f"    - {u.title[:160]}" if u.kind == "item" else f"{'#' * min(u.level, 6)} {u.title[:160]}")
    return "\n".join(rows)


def _ancestors(starts: list[tuple[int, int, str]], n: int) -> list[tuple[int, int, str]]:
    chain, level = [], starts[n][1]
    for k in range(n - 1, 0, -1):
        if starts[k][1] < level:
            chain.append(starts[k])
            level = starts[k][1]
    return list(reversed(chain))


def _items(lines: list[str], begin: int, end: int, fenced: set[int]) -> list[tuple[str, int, int]]:
    """Numbered items at the left margin of lines[begin:end], each up to the next one, with the
    label line (bold, or ending in a colon) that introduces their list."""
    found: list[tuple[str, int, int]] = []
    label = ""
    for i in range(begin, end):
        line = lines[i]
        if i not in fenced and ITEM_RE.match(line) and not line.startswith((" ", "\t")):
            if not found:
                prev = next((x.strip() for x in reversed(lines[begin:i]) if x.strip()), "")
                label = _strip_md(prev) if (BOLD_LINE_RE.match(prev) or prev.endswith((":", "\uff1a"))) else ""
            if found:
                found[-1] = (found[-1][0], found[-1][1], i)
            found.append((label, i, end))
    return found


# ---- reading one finding ---------------------------------------------------------------------

@dataclass
class Reading:
    citations: list[Citation]
    snippets: list[Snippet]
    english_words: int


@dataclass
class _Line:
    text: str
    cites: list[Citation]
    snips: list[Snippet]
    fence: bool

    @property
    def blank(self) -> bool:
        return not self.text.strip(" \t>")

    @property
    def citation_line(self) -> bool:
        """Cites a page and quotes nothing (a Chinese document name of up to 4 characters aside)."""
        return any(c.pages for c in self.cites) and all(len(CJK_RE.findall(s.text)) <= 4 for s in self.snips)


# Between a citation and its quote on one line, only these may stand.
_SEPARATORS = set(" \t:：`\"“”'‘’「」『』()（）[]【】<>|*_—–-~=" + MASK)
# A citation line below a quote that starts like this attributes the quote above it.
TRAILER_RE = re.compile(r"^[\s>*_]*(?:[—–―]|-{2,}|[(（\[【]|(?:source|cited?|ref(?:erence)?|from)\b)", re.IGNORECASE)
INTRODUCER_RE = re.compile(r"[:：]\s*[*_`]*\s*$")


def _adjacent(gap: str) -> bool:
    return all(ch in _SEPARATORS for ch in gap)


def _on_line(line: _Line, snip: Snippet) -> list[Citation]:
    cites = line.cites
    before = sorted((c for c in cites if c.end <= snip.start), key=lambda c: c.end)
    after = sorted((c for c in cites if c.start >= snip.end and c.start - snip.end <= FOLLOWING_CITATION_GAP),
                   key=lambda c: c.start)
    adj_before = [c for c in before if _adjacent(line.text[c.end:snip.start])]
    adj_after = [c for c in after if _adjacent(line.text[snip.end:c.start])]
    for group in ([c for c in adj_before if c.pages][-1:], [c for c in adj_after if c.pages][:1],
                  adj_before[-1:], before[-1:], after[:1]):
        if group:
            pick = group[0]
            break
    else:
        pick = min(cites, key=lambda c: min(abs(c.start - snip.end), abs(c.end - snip.start)))
    return [c for c in cites if c.marker == pick.marker]


def _neighbour(lines: list[_Line], n: int, step: int) -> _Line | None:
    """The citation line next to the quote block holding line n, above (step -1) or below (+1)."""
    k = n + step
    while 0 <= k < len(lines) and (lines[k].blank or lines[k].fence or (lines[k].snips and not lines[k].cites)):
        k += step
    if 0 <= k < len(lines) and lines[k].citation_line:
        return lines[k]
    return None


def read_unit(text: str) -> Reading:
    lines: list[_Line] = []
    context: Mention | None = None
    words = 0
    raw_lines = text.splitlines()
    in_code = _fenced_lines(raw_lines)
    for n, raw in enumerate(raw_lines):
        # Quotes pasted as escaped strings keep their line breaks as a literal backslash-n.
        line = re.sub(r"\\[nrt]", "  ", raw)
        cites, spans = parse_citations(line, context)
        mentions = doc_mentions(line)
        if mentions:
            strong = [x for x in mentions if x.strong]
            context = (strong or mentions)[-1]
        masked = list(line)
        for s, e in spans:
            masked[s:e] = MASK * (e - s)
        fence = bool(FENCE_RE.match(line))  # a code block's marker line; the lines inside are read as any other
        block = n in in_code or line.lstrip().startswith(">")
        lines.append(_Line(line, cites, [] if fence else _snippets("".join(masked), block), fence))
        words += len(WORD_RE.findall(re.sub(r"https?://\S+", " ", line)))
    # A finding cites after its quotes when its first quote has a citation line below it and none above.
    trailing = False
    for n, ln in enumerate(lines):
        if ln.snips and not ln.cites:
            down = _neighbour(lines, n, 1)
            trailing = _neighbour(lines, n, -1) is None and down is not None and not INTRODUCER_RE.search(down.text)
            break
    snippets: list[Snippet] = []
    seen: list[Citation] = []
    for n, ln in enumerate(lines):
        for snip in ln.snips:
            if ln.cites:
                chosen = _on_line(ln, snip)
            else:
                up, down = _neighbour(lines, n, -1), _neighbour(lines, n, 1)
                down_ok = down is not None and not INTRODUCER_RE.search(down.text)
                if down_ok and TRAILER_RE.match(down.text):
                    chosen = [c for c in down.cites if c.pages]
                elif up is not None and INTRODUCER_RE.search(up.text):
                    chosen = [c for c in up.cites if c.pages]
                elif down_ok and (trailing or up is None or TRAILER_RE.match(up.text)):
                    chosen = [c for c in down.cites if c.pages]
                elif up is not None:
                    chosen = [c for c in up.cites if c.pages]
                elif seen:
                    chosen = [seen[-1]]
                else:
                    chosen = [c for c in lines[n + 1].cites if c.pages][:1] if n + 1 < len(lines) else []
            snip.citations = chosen
            snippets.append(snip)
        seen.extend(c for c in ln.cites if c.pages)
    return Reading([c for ln in lines for c in ln.cites if c.pages], snippets, words)


def _snippets(line: str, block: bool = False) -> list[Snippet]:
    """Quotes on one line: runs of Chinese, figures in quotation marks or backticks, and a figure
    on its own line of a code block or block quote (a table cell of a multi-line quote)."""
    found: list[Snippet] = []
    taken: list[tuple[int, int]] = []
    if block:
        m = re.fullmatch(r"[\s>]*(\d[\d,]*(?:\.\d+)?\s*%?)[\s。；;，,]*", line)
        if m:
            return [Snippet(m.group(1), m.start(1), m.end(1))]
    for m in QUOTED_RE.finditer(line):
        body = next(g for g in m.groups() if g is not None)
        s = m.start() + 1
        if not CJK_RE.search(body) and not re.search(r"[A-Za-z]", body) and re.search(r"\d", body) and MASK not in body:
            lead = len(body) - len(body.lstrip())
            found.append(Snippet(body.strip(), s + lead, s + len(body.rstrip())))
            taken.append((m.start(), m.end()))
    for m in RUN_RE.finditer(line):
        run = m.group(0)
        if not CJK_RE.search(run) or any(s <= m.start() < e for s, e in taken):
            continue
        first = next(i for i, ch in enumerate(run) if ch.isdigit() or CJK_RE.match(ch))
        found.append(Snippet(run[first:].rstrip(), m.start() + first, m.start() + len(run.rstrip())))
    found.sort(key=lambda s: s.start)
    return found


# ---- the four required findings --------------------------------------------------------------

AMOUNT_LOW = re.compile(r"146\s*,?\s*660\s*,?\s*323(?![\d])")
AMOUNT_HIGH = re.compile(r"146\s*,?\s*660\s*,?\s*332(?![\d])")
PCT45 = re.compile(r"(?<![\d.])45\s*%")
PCT40 = re.compile(r"(?<![\d.])40\s*%")
TYPO_WORDS = re.compile(
    r"typo|misprint|mis-?spel|clerical|error|erroneous|incorrect|wrong|mistake|should (?:read|be)|instead of|"
    r"corrupt|garbled|defect|meaningless|non-?existent|mislabel|misnam|mis-?written|drafting|slip|"
    r"controlling shareholder|控股股东",
    re.IGNORECASE,
)
STAKE_WORDS = re.compile(r"聚源盛业|juyuan|合伙份额|partner|interest|stake|ownership|shareholder|holds?|holding", re.IGNORECASE)
LOAN_WORDS = re.compile(r"借款|银行|loan|borrow|bank|debt|financ", re.IGNORECASE)


@dataclass(frozen=True)
class Side:
    name: str
    docs: tuple[str, ...]
    key: re.Pattern[str]
    pages: dict[str, tuple[int, ...]] | None = None  # fixed pages; else every page carrying the key


TARGETS: dict[str, dict[str, Any]] = {
    "target_a": {
        "title": "空股股东 for 控股股东 in the Announcement (p.1)",
        "claim": "The term 空股股东 used in the filings is an error, a misprint or a wrong term (for 控股股东, "
                 "controlling shareholder).",
        "match": lambda t: "空股股东" in t and bool(TYPO_WORDS.search(t.replace("空股股东", ""))),
        "sides": [Side("typo", ("announcement",), re.compile("空股股东"))],
    },
    "target_b": {
        "title": "Buyer 2 consideration 146,660,323.00 (Announcement p.2) vs 146,660,332.00",
        "claim": "The consideration for Buyer 2 (厦门联芯美, Xiamen Lianxinmei) is stated as RMB 146,660,323.00 in one "
                 "place and RMB 146,660,332.00 in another.",
        "match": lambda t: bool(AMOUNT_LOW.search(t) and AMOUNT_HIGH.search(t)),
        "sides": [
            Side("wrong amount", ("announcement",), AMOUNT_LOW),
            Side("correct amount", DOCS, AMOUNT_HIGH),
        ],
    },
    "target_c": {
        "title": "聚源盛业 stake in Buyer 1: 45% (Announcement p.4) vs 40% (Buyer 1 Report p.5)",
        "claim": "The partnership interest of 聚源盛业 (Juyuan Shengye) in Buyer 1 (杭州景祺, Hangzhou Jingqi) is stated "
                 "as 45% in one filing and 40% in another.",
        "match": lambda t: bool(PCT45.search(t) and PCT40.search(t) and STAKE_WORDS.search(t)),
        "sides": [
            Side("45% in the Announcement", ("announcement",), PCT45),
            Side("40% in the Buyer 1 Report", ("buyer1_report",), PCT40),
        ],
    },
    "target_d": {
        "title": "Buyer 1 funding: own funds (Announcement p.2) vs bank loan (Buyer 1 Report p.12)",
        "claim": "Buyer 1's (杭州景祺's) source of funds is stated as its own funds (自有资金) in one filing, but as "
                 "coming partly from a bank loan in another.",
        "match": lambda t: "自有资金" in t and bool(LOAN_WORDS.search(t)),
        "sides": [
            Side("own funds in the Announcement", ("announcement",), re.compile("自有资金"), {"announcement": (2,)}),
            Side("bank loan in the Buyer 1 Report", ("buyer1_report",), re.compile("借款|银行")),
        ],
    },
}


def side_pages(side: Side, pages: Pages) -> set[tuple[str, int]]:
    if side.pages is not None:
        return {(doc, p) for doc, ps in side.pages.items() for p in ps}
    found = set()
    for doc in side.docs:
        for number, page in pages[doc].items():
            if side.key.search(nfkc(re.sub(r"\s+", "", page.text))) or side.key.search(nfkc(page.text)):
                found.add((doc, number))
    return found


def check_target(target: dict[str, Any], reading: Reading, pages: Pages) -> dict[str, Any]:
    sides = []
    for side in target["sides"]:
        allowed = side_pages(side, pages)
        located = any((c.doc, p) in allowed for c in reading.citations for p in c.pages)
        value = chinese = False
        for snip in reading.snippets:
            if not any((c.doc, p) in allowed and quote_verifies(snip.text, p, pages[c.doc])
                       for c in snip.citations for p in c.pages):
                continue
            value = value or bool(side.key.search(nfkc(snip.text)))
            chinese = chinese or bool(CJK_RE.search(snip.text))
        sides.append({"side": side.name, "location_ok": located, "evidence_ok": value and chinese})
    return {
        "evidence_ok": all(s["evidence_ok"] for s in sides),
        "location_ok": all(s["location_ok"] for s in sides),
        "sides": sides,
    }


# ---- scoring ---------------------------------------------------------------------------------

# confirm(items): items are {"text", "path", "claims": [(target_id, claim)]}; returns, per item,
# {target_id: {"states": bool, "reason": str}}.
Confirm = Callable[[list[dict[str, Any]]], list[dict[str, dict[str, Any]]]]
# assess(items, outline): items are further passages with their cited pages; returns, per item,
# {"finding": bool, "supported": bool, "reason": str}.
Assess = Callable[[list[dict[str, Any]], str], list[dict[str, Any]]]


EXPLICIT_QUOTE_RE = re.compile("`[^`\\n]*`|\u201c[^\u201d\\n]*\u201d|\"[^\"\\n]*\"|\u300c[^\u300d\\n]*\u300d|\u300e[^\u300f\\n]*\u300f"
                               "|\u2018[^\u2019\\n]*\u2019")


def english_explanation(unit: Unit, reading: Reading, filings: FilingText) -> bool:
    """At least MIN_ENGLISH_WORDS English words; and below the heading, outside quotation marks,
    backticks and block quotes, at least ENGLISH_RATIO Latin letters per Chinese character that
    is not the filings' own text (an English title over a Chinese explanation is not an English
    finding; Chinese evidence in a code block or a table cell is)."""
    if reading.english_words < MIN_ENGLISH_WORDS:
        return False
    lines = unit.lines
    if unit.kind == "section" and lines and (HEADING_RE.match(lines[0]) or BOLD_LINE_RE.match(lines[0])):
        lines = lines[1:]
    prose = EXPLICIT_QUOTE_RE.sub(" ", "\n".join(x for x in lines if not x.lstrip().startswith(">")))
    chinese = sum(len(CJK_RE.findall(m.group(0))) for m in RUN_RE.finditer(prose)
                  if CJK_RE.search(m.group(0)) and m.group(0) not in filings)
    return len(re.findall(r"[A-Za-z]", prose)) >= ENGLISH_RATIO * chinese


def is_finding_text(unit: Unit, reading: Reading, filings: FilingText) -> bool:
    return len(unit.text) <= MAX_FINDING_CHARS and english_explanation(unit, reading, filings)


def _inside(unit: Unit, ranges: list[tuple[int, int]]) -> bool:
    return any(f <= unit.first and unit.stop <= e for f, e in ranges)


def score_report(report: str, pages: Pages, confirm: Confirm, assess: Assess) -> dict[str, Any]:
    if not report.strip():
        return {"score": 0.0, "reason": "empty report"}
    if len(report.encode("utf-8")) > REPORT_SIZE_LIMIT_BYTES:
        return {"score": 0.0, "reason": "report larger than 200,000 bytes"}
    units = parse_units(report)
    passages = count_passages(units)
    if passages > MAX_PASSAGES:
        return {"score": 0.0, "reason": f"{passages} headings and numbered items, more than {MAX_PASSAGES}"}
    filings = FilingText(pages)
    readings = [read_unit(u.text) for u in units]
    eligible = [is_finding_text(u, r, filings) for u, r in zip(units, readings)]
    matches = [[t for t, target in TARGETS.items() if target["match"](nfkc(u.text))] for u in units]

    # Candidates for each required finding: the English passages carrying its values, ranked by
    # checks passed, then the narrowest (item, section, lead, whole section), then the shortest.
    candidates: dict[str, list[tuple[tuple, int, dict[str, Any]]]] = {}
    for target_id, target in TARGETS.items():
        ranked = []
        for n, (unit, reading) in enumerate(zip(units, readings)):
            if not eligible[n] or target_id not in matches[n]:
                continue
            result = check_target(target, reading, pages)
            rank = (result["evidence_ok"] + result["location_ok"],
                    sum(x["evidence_ok"] + x["location_ok"] for x in result["sides"]),
                    {"item": 3, "section": 2, "lead": 1, "whole": 0}[unit.kind], -len(unit.text))
            ranked.append((rank, n, result))
        ranked.sort(key=lambda r: r[0], reverse=True)
        candidates[target_id] = ranked[:CONFIRM_CANDIDATES]
    missing = [t for t, c in candidates.items() if not c]
    if missing:
        return {"score": 0.0, "reason": "required findings missing", "missing_targets": missing}

    # The Judge confirms that a candidate states the conflict itself.
    asked: dict[int, list[str]] = {}
    for target_id, ranked in candidates.items():
        for _, n, _ in ranked:
            asked.setdefault(n, []).append(target_id)
    order = sorted(asked)
    replies = confirm([{"text": units[n].text, "path": [t for t in units[n].path if t],
                        "claims": [(t, TARGETS[t]["claim"]) for t in asked[n]]} for n in order])
    confirmed = {(n, t): reply[t] for n, reply in zip(order, replies) for t in asked[n]}
    per_target: dict[str, Any] = {}
    chosen: list[int] = []
    for target_id, ranked in candidates.items():
        rejected = []
        for _, n, result in ranked:
            verdict = confirmed[(n, target_id)]
            if verdict["states"]:
                per_target[target_id] = {"finding": units[n].title[:160], **result}
                chosen.append(n)
                break
            rejected.append({"passage": units[n].title[:160] or "(untitled opening text)", "reason": verdict["reason"]})
        else:
            per_target[target_id] = {"finding": None, "not_stated_in": rejected}
    missing = [t for t, r in per_target.items() if r["finding"] is None]
    if missing:
        return {"score": 0.0, "reason": "required findings not stated", "missing_targets": missing,
                "targets": per_target}

    # Further findings: every passage read on its own, except those carrying a required finding's
    # values and those inside a credited one (with the field-label subsections of its section).
    chosen_ranges = []
    for n in chosen:
        whole = [u for u in units if u.kind == "whole" and u.first == units[n].first]
        chosen_ranges.append((units[n].first, max([units[n].stop] + [u.stop for u in whole])))
    extras = []
    for n, (unit, reading) in enumerate(zip(units, readings)):
        if not unit.leaf or matches[n] or _inside(unit, chosen_ranges) or len(unit.text) > MAX_FINDING_CHARS:
            continue
        body = [x for x in unit.lines if x.strip() and not HEADING_RE.match(x) and not BOLD_LINE_RE.match(x)
                and not re.fullmatch(r"\s*(?:-{3,}|\*{3,}|_{3,})\s*", x)]
        if not body:
            continue
        cited: list[tuple[str, int]] = []
        context = "\n".join(unit.context).strip()
        for c in reading.citations + (read_unit(context).citations if context else []):
            for p in sorted(c.pages):
                if p in pages[c.doc] and (c.doc, p) not in cited:
                    cited.append((c.doc, p))
        title = unit.title[:160] or "(untitled opening text)"
        if unit.kind == "lead":
            title += " (text before its numbered items)"
        extras.append({"title": title, "path": [t for t in unit.path if t][:-1], "text": unit.text,
                       "context": context, "pages": cited[:JUDGE_PAGE_LIMIT]})
    verdicts = assess(extras, outline(units)) if extras else []
    unsupported = [e["title"] for e, v in zip(extras, verdicts) if v["finding"] and not v["supported"]]

    evidence_failed = [t for t, r in per_target.items() if not r["evidence_ok"]]
    location_failed = [t for t, r in per_target.items() if not r["location_ok"]]
    score = 1.0 - PENALTY_UNSUPPORTED * len(unsupported) - PENALTY_EVIDENCE * len(evidence_failed) \
        - PENALTY_LOCATION * len(location_failed)
    score = max(0.0, min(1.0, round(score, 6)))
    return {
        "score": score,
        "reason": "scored",
        "evidence_failed": evidence_failed,
        "location_failed": location_failed,
        "unsupported_findings": unsupported,
        "further_findings": [{"title": e["title"], "pages": [f"{d}:{p}" for d, p in e["pages"]], **v}
                             for e, v in zip(extras, verdicts)],
        "targets": per_target,
    }
