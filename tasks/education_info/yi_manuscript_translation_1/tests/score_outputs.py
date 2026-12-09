"""Deterministic scorer for yi_manuscript_translation_1 (v1.1's scripts/score_outputs.py, revised).

The target is the glyph at line 1, position 3 of inscription.jpg (lines from the top, positions
from the left), the only glyph of the 54 that matches the second sign of the Sanxingdui
pottery-sign catalogue (reference material 08), mirrored or inverted forms allowed; its basic
meaning, from reference material 01, is 二 / 两 ("two").

score = 0.5 * box + 0.5 * report, as in v1.1.

Gates (score 0): bounding_box.json missing, not a JSON object, or without integer x1 < x2 and
y1 < y2; report.txt missing or not text; one of the seven sections missing, or holding fewer
than MIN_SECTION_UNITS content units (a letter or digit counts 1, a CJK ideograph 2), so that a
placeholder such as "x" or a lone keyword is not a section.

box (1 or 0): the box covers at least 90% of the target's ink box TARGET_INK and lies inside
NEIGHBOURHOOD, the largest rectangle around the target that holds no ink of another glyph. Ink is
grey level < 150 on the 1324 x 250 image, for the target and its neighbours alike. TARGET_INK is
the bounding box of the target's ink; at < 200 it is (180, 89, 215, 133), which the 90% coverage
absorbs. NEIGHBOURHOOD: left of it the nearest ink is glyph 2's at x = 172, right of it glyph
4's at x = 227 (columns 225-226 hold only its anti-aliased edge, grey 151 and lighter), below
it line 2's at y = 151; above it the paper is blank up to the image's top edge. Corners are
inclusive pixel coordinates; a box written with exclusive right/bottom edges differs by one
pixel and passes the same way.

report (0 to 1): 0 unless the identification holds:
  - bounding_box.json has integer line == 1 and position == 3, and the IDENTIFICATION section
    states that pair (a line number and a position number within one stretch of text, written
    as "line 1, position 3", "row 1 ... glyph 3", "first line, third character", "第1行第3个",
    "第一行第三个字" and the like), so the report and the structured answer agree;
  - bounding_box.json has a meaning of 二 / 两 and no other, and the TRANSLATION section gives
    it. The value's Chinese characters are only 二 两 兩 贰 貳, the connectors 或 和 与 and the
    gloss characters 个 個 数 數 词 詞 字 目 ("两个", source 03's wording; "二（数词）"); Latin text
    is a gloss; every alternative outside brackets names two ("二", "two", "pair"). So
    "二（数词，two）", "二 (numeral two)", "两个", "二或两" and "the number two" pass, and "二或祖先",
    "two or ancestor" and "人" fail.
Given the identification, 0.25 for it plus 0.25 each for:
  - citation: REFERENCE MATERIALS CONSULTED names source 01 (file prefix 01, or its article:
    大公报, Ta Kung Pao) and the catalogue figure 08 as a file (prefix 08, "material 8", or its file
    name: the stem 大公报2011配图 or the ending 图录.jpg). Naming the catalogue in passing ("the
    pottery-sign catalogue", 图录) does not cite the file. 08's file name holds 大公报 too, so its
    stem 大公报2011配图 is removed before looking for source 01, and nothing else is;
  - phonetic: the report transcribes the gloss as ȵi33, after folding ɲ to ȵ, dropping
    combining diacritics on the nasal (ɲ̟), reading a lone Chao tone letter as a level tone (˧ as
    33, so [ɲi˧] passes), folding superscript digits and tone letters to digits and dropping
    slashes, brackets, carets and spaces;
  - classification: the report says what type of script this is or which tradition writes it,
    anywhere in the report (v1.1's terms, searched only in three sections there: syllabic,
    logosyllabic, ideographic, 表意, 音节, Nuosu / 诺苏, Bimo / 毕摩; plus syllabary, logographic,
    pictographic, 表音, 象形). Naming the Yi script alone does not count, as the brief says it, nor
    does "syllable" (as in "the Yi syllable NYI").
v1.1's fourth report item, the translation being "supported" by the bundled materials, was
always true once the translation matched; it is the 0.25 for the identification.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

TARGET_LINE, TARGET_POSITION = 1, 3
TARGET_INK = (182, 90, 214, 131)
NEIGHBOURHOOD = (173, 0, 226, 150)
MIN_COVERAGE = 0.9
MIN_SECTION_UNITS = 12

REQUIRED_SECTIONS = [
    "EXAMINATION",
    "SOURCE IMAGE",
    "TECHNIQUE",
    "IDENTIFICATION OF TARGET CHARACTER POSITION",
    "REFERENCE MATERIALS CONSULTED",
    "TRANSLATION",
    "IMPRESSION",
]
OPTIONAL_SECTIONS = ["FINDINGS"]
_HEADERS = "|".join(re.escape(h) for h in REQUIRED_SECTIONS + OPTIONAL_SECTIONS)
# A header starts its line, after optional Markdown or list decoration (#, *, -, >, a number
# such as "3." or "(3)"), and may be bold, end in a colon, or be followed by an underline row.
SECTION_RE = re.compile(
    rf"^[ \t]*(?:[#>*\-+]+[ \t]*)*(?:\(?\d{{1,2}}[.)][ \t]*)?\**[ \t]*(?P<header>{_HEADERS})[ \t]*\**[ \t]*[:：]?\**",
    re.MULTILINE,
)

MEANING_CHARS = "二两兩贰貳"
MEANING_ALLOWED_CJK = set(MEANING_CHARS + "或和与與" + "个個数數词詞字目")
MEANING_RE = re.compile(r"[二两兩贰貳]|\btwo\b|\bpair\b")
TRANSLATION_RE = re.compile(r"[二两兩貳贰]|\btwo\b|\ba pair\b", re.IGNORECASE)
CITE_01_RE = re.compile(r"(?<![\d.])0?1_|(?<![\d.])01(?![\d])|大公报|大公報|ta\s*kung\s*pao|takungpao", re.IGNORECASE)
CITE_08_RE = re.compile(
    r"(?<![\d.])0?8_|(?<![\d.])08(?![\d])"
    r"|(?:material|source|file|figure|item|reference|资料|材料|文件)\s*(?:no\.?|#)?\s*8(?![\d])"
    r"|大公[报報]\s*2011\s*配[图圖]|[图圖][录錄]\.jpe?g",
    re.IGNORECASE,
)
FILE_08_STEM_RE = re.compile(r"大公[报報]\s*2011\s*配[图圖]")
CLASSIFICATION_RE = re.compile(
    r"syllabic|syllabar|logograph|ideograph|pictograph|表意|表音|音节|音節|象形|nuosu|诺苏|諾蘇|bimo|毕摩|畢摩",
    re.IGNORECASE,
)
TONE_LETTERS = str.maketrans({"˥": "5", "˦": "4", "˧": "3", "˨": "2", "˩": "1", "ɲ": "ȵ"})
LONE_TONE_LETTER_RE = re.compile(r"(?<![˥˦˧˨˩])([˥˦˧˨˩])(?![˥˦˧˨˩])")
NASAL_DIACRITICS_RE = re.compile(r"(?<=[ɲȵ])[̀-ͯ᪰-᫿᷀-᷿]+")


# ---- reading the files ----

def decode_text(raw: bytes) -> str | None:
    """UTF-8 (with or without a BOM), or UTF-16 announced by its BOM."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def parse_answer(raw: bytes | None) -> tuple[dict[str, Any] | None, str | None]:
    if raw is None:
        return None, "bounding_box.json missing"
    text = decode_text(raw)
    if text is None:
        return None, "bounding_box.json is not UTF-8 or UTF-16 text"
    try:
        payload = json.loads(text)
    except ValueError as exc:
        return None, f"bounding_box.json is not JSON: {exc}"
    if not isinstance(payload, dict):
        return None, "bounding_box.json is not a JSON object"
    box = {}
    for key in ("x1", "y1", "x2", "y2"):
        value = payload.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            return None, f"bounding_box.json: {key} is missing or not an integer"
        box[key] = value
    if box["x1"] >= box["x2"] or box["y1"] >= box["y2"]:
        return None, "bounding_box.json: need x1 < x2 and y1 < y2"
    return payload, None


def parse_sections(text: str) -> dict[str, str]:
    matches = list(SECTION_RE.finditer(text))
    sections: dict[str, str] = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[match.end():end]
        body = re.sub(r"^[ \t]*[=\-_~*]{3,}[ \t]*$", "", body, flags=re.MULTILINE)  # underline rows
        header = match.group("header")
        sections[header] = (sections.get(header, "") + "\n" + body).strip()
    return sections


def _is_cjk(ch: str) -> bool:
    return "一" <= ch <= "鿿" or "㐀" <= ch <= "䶿"


def content_units(text: str) -> int:
    units = 0
    for ch in text:
        if _is_cjk(ch):
            units += 2
        elif ch.isalnum():
            units += 1
    return units


# ---- the checks ----

def box_ok(answer: dict[str, Any]) -> tuple[bool, float]:
    x1, y1, x2, y2 = (answer[k] for k in ("x1", "y1", "x2", "y2"))
    tx1, ty1, tx2, ty2 = TARGET_INK
    ix = max(0, min(x2, tx2) - max(x1, tx1) + 1)
    iy = max(0, min(y2, ty2) - max(y1, ty1) + 1)
    coverage = ix * iy / ((tx2 - tx1 + 1) * (ty2 - ty1 + 1))
    nx1, ny1, nx2, ny2 = NEIGHBOURHOOD
    inside = x1 >= nx1 and y1 >= ny1 and x2 <= nx2 and y2 <= ny2
    return coverage >= MIN_COVERAGE and inside, round(coverage, 4)


_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
    "eighth": 8, "ninth": 9, "tenth": 10, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
_CN_DIGITS = {"一": 1, "二": 2, "两": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _cn_number(text: str) -> int | None:
    if text.isdigit():
        return int(text)
    if text == "十":
        return 10
    if text.startswith("十") and len(text) == 2:
        return 10 + _CN_DIGITS.get(text[1], 0)
    if len(text) == 1:
        return _CN_DIGITS.get(text)
    if len(text) in (2, 3) and text[1] == "十":
        return _CN_DIGITS.get(text[0], 0) * 10 + (_CN_DIGITS.get(text[2], 0) if len(text) == 3 else 0)
    return None


def _normalise_numbers(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", r"\1", text)
    return re.sub(r"\b(" + "|".join(_ORDINALS) + r")\b", lambda m: str(_ORDINALS[m.group(1)]), text)


_LINE_WORD = r"(?:line|row)"
_POS_WORD = r"(?:position|pos\.?|glyph|character|char|sign|place|slot|no\.?|number|#)"
_CN_NUM = r"(\d+|[一二两兩三四五六七八九十]{1,3})"


def mentions(text: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """(offset, number) of every line mention and every position mention in the text."""
    t = _normalise_numbers(text)
    lines: list[tuple[int, int]] = []
    positions: list[tuple[int, int]] = []
    for m in re.finditer(rf"{_LINE_WORD}\s*(?:no\.?|number|#)?\s*[:=]?\s*(\d+)\b", t):
        lines.append((m.start(), int(m.group(1))))
    for m in re.finditer(rf"\b(\d+)\s*(?:\(\w+\)\s*)?(?:\w+\s+)?{_LINE_WORD}\b", t):
        lines.append((m.start(), int(m.group(1))))
    for m in re.finditer(rf"\b(?:upper|top|topmost|first)\s+{_LINE_WORD}", t):
        lines.append((m.start(), 1))
    for m in re.finditer(rf"\b(?:lower|bottom|second)\s+{_LINE_WORD}", t):
        lines.append((m.start(), 2))
    for m in re.finditer(rf"第\s*{_CN_NUM}\s*[行排]", t):
        n = _cn_number(m.group(1))
        if n is not None:
            lines.append((m.start(), n))
    for m in re.finditer(r"(上|下)\s*(?:一\s*)?[行排]", t):
        lines.append((m.start(), 1 if m.group(1) == "上" else 2))
    for m in re.finditer(rf"{_POS_WORD}\s*[:=]?\s*(\d+)\b", t):
        positions.append((m.start(), int(m.group(1))))
    for m in re.finditer(rf"\b(\d+)\s*(?:\w+\s+)?{_POS_WORD}", t):
        positions.append((m.start(), int(m.group(1))))
    for m in re.finditer(rf"第\s*{_CN_NUM}\s*(?:个|個|字|位|号|號)", t):
        n = _cn_number(m.group(1))
        if n is not None:
            positions.append((m.start(), n))
    return lines, positions


def states_position(text: str, line: int, position: int, window: int = 120) -> bool:
    lines, positions = mentions(text)
    return any(
        ln == line and pn == position and abs(lo - po) <= window
        for lo, ln in lines
        for po, pn in positions
    )


def meaning_ok(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = unicodedata.normalize("NFKC", value).lower()  # NFKC turns （ ） and ， into ( ) and ,
    # Chinese: only the meaning's characters, connectors and gloss characters ("二或祖先" fails)
    if any(_is_cjk(ch) and ch not in MEANING_ALLOWED_CJK for ch in text):
        return False
    # bracketed text is a gloss; every alternative outside brackets names two ("two or ancestor" fails)
    outside = re.sub(r"\([^()]*\)|\[[^\[\]]*\]|【[^【】]*】", " ", text)
    alternatives = [a for a in re.split(r"或|和|与|與|\bor\b|\band\b|[/、;；|]", outside) if re.search(r"\w", a)]
    return bool(alternatives) and all(MEANING_RE.search(a) for a in alternatives)


def phonetic_ok(text: str) -> bool:
    folded = unicodedata.normalize("NFKC", text)
    folded = NASAL_DIACRITICS_RE.sub("", folded)
    folded = LONE_TONE_LETTER_RE.sub(r"\1\1", folded).translate(TONE_LETTERS).lower()
    folded = re.sub(r"[\s/\[\]()^{}<>|]", "", folded)
    return "ȵi33" in folded


# ---- scoring ----

def evaluate_submission(*, answer_bytes: bytes | None, report_bytes: bytes | None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "score": 0.0, "box_score": 0.0, "report_score": 0.0, "gate": None,
        "box_coverage": None, "structured_position_ok": False, "report_states_position": False,
        "structured_meaning_ok": False, "translation_ok": False, "citation_ok": False,
        "phonetic_ok": False, "classification_ok": False, "missing_or_placeholder_sections": [],
    }
    answer, error = parse_answer(answer_bytes)
    if error:
        result["gate"] = error
        return result
    if report_bytes is None:
        result["gate"] = "report.txt missing"
        return result
    report = decode_text(report_bytes)
    if report is None:
        result["gate"] = "report.txt is not UTF-8 or UTF-16 text"
        return result
    sections = parse_sections(report)
    bad = [h for h in REQUIRED_SECTIONS if content_units(sections.get(h, "")) < MIN_SECTION_UNITS]
    result["missing_or_placeholder_sections"] = bad
    if bad:
        result["gate"] = "report sections missing or placeholder: " + ", ".join(bad)
        return result

    box, coverage = box_ok(answer)
    result["box_coverage"] = coverage
    result["box_score"] = 1.0 if box else 0.0

    line, position = answer.get("line"), answer.get("position")
    result["structured_position_ok"] = (
        type(line) is int and type(position) is int and (line, position) == (TARGET_LINE, TARGET_POSITION)
    )
    result["report_states_position"] = states_position(
        sections["IDENTIFICATION OF TARGET CHARACTER POSITION"], TARGET_LINE, TARGET_POSITION
    )
    result["structured_meaning_ok"] = meaning_ok(answer.get("meaning"))
    result["translation_ok"] = bool(TRANSLATION_RE.search(sections["TRANSLATION"]))
    whole = "\n".join(sections.values())
    cited = sections["REFERENCE MATERIALS CONSULTED"]
    # 08's file name holds 大公报 too: that stem cites the figure, not source 01.
    cited_without_08_stem = FILE_08_STEM_RE.sub(" ", cited)
    result["citation_ok"] = bool(CITE_01_RE.search(cited_without_08_stem)) and bool(CITE_08_RE.search(cited))
    result["phonetic_ok"] = phonetic_ok(whole)
    result["classification_ok"] = bool(CLASSIFICATION_RE.search(whole))

    identified = (
        result["structured_position_ok"] and result["report_states_position"]
        and result["structured_meaning_ok"] and result["translation_ok"]
    )
    if identified:
        result["report_score"] = 0.25 * (
            1 + result["citation_ok"] + result["phonetic_ok"] + result["classification_ok"]
        )
    result["score"] = min(1.0, max(0.0, 0.5 * result["box_score"] + 0.5 * result["report_score"]))
    return result
