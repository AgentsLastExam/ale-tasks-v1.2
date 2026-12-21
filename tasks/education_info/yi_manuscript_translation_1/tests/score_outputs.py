"""Deterministic verifier for the two collected Yi manuscript deliverables.

A usable box and seven finished sections are prerequisites. Box credit is
independent of identification. The four report items require agreement on
both the position and the meaning; source credit includes the comparison.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

TARGET_LINE, TARGET_POSITION = 1, 3
MIN_COVERAGE = 0.9
INK_ROWS = (
    0x000020000, 0x0001f0000, 0x0003f8000, 0x0003f8000, 0x0007fc000, 0x0007fc000,
    0x0007fe000, 0x0007fe000, 0x00079f000, 0x000f1f000, 0x000f0f800, 0x001f0f800,
    0x001e07c00, 0x001e07c00, 0x003e07e00, 0x003c03e00, 0x003c01e00, 0x007c01f00,
    0x007801f00, 0x007800f00, 0x007800780, 0x00f800780, 0x00f0007c0, 0x00f0003c0,
    0x01e0003e0, 0x01e0001f0, 0x01e0001f0, 0x01e0000f8, 0x03e000078, 0x03e00007c,
    0x07c00007c, 0x07c00003e, 0x07800001e, 0x07800001f, 0x07800001f, 0x0f800000f,
    0x0f8000007, 0x1f8000007, 0x1f0000000, 0x1e0000000, 0x1e0000000, 0x180000000,
)
TARGET_PIXELS = tuple((182 + bit, row) for row, mask in enumerate(INK_ROWS, 90)
                      for bit in range(mask.bit_length()) if mask & (1 << bit))
NEIGHBOUR_PIXELS = ((172, 103), (228, 124), (227, 126), (200, 151))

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


def normalise(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower().translate(str.maketrans("‘’“”", "''\"\""))


UNFINISHED = re.compile(
    r"(?:todo|to do|tbd|n/?a|(?:this is (?:only )?a )?placeholder|待[补補填定]|尚未完成|未完成|待完成|稍后补充|略)(?:\b|:|$)"
    r"|(?:i |we )?(?:have not|haven't|did not) (?:yet )?(?:finish(?:ed)?|complete[d]?|write|written)"
    r" (?:this|the) (?:section|part|answer|analysis|translation|report)(?: yet)?$"
    r"|(?:i |we )?(?:will|have yet to|still need to) (?:add|complete|finish|write|fill in) "
    r"(?:this|(?:the|this) (?:section|part|answer|analysis|translation|report))(?: later)?$"
    r"|(?:(?:this |the )?(?:section|part|work|answer|analysis|translation|technique|report|this|it) "
    r"(?:is |has |was |will be )?)?(?:not (?:yet )?(?:been )?(?:complete[d]?|done|finished|written|provided|started)"
    r"|to be (?:completed|determined|added|written|filled in|filled out)|work in progress|pending|coming soon"
    r"|(?:intentionally )?left blank|(?:a )?placeholder|unfinished|incomplete|(?:added|completed|filled in|written) later)"
    r"(?: yet| later| soon)?(?:$|[.!;])"
    r"|no (?:answer|analysis|translation|technique|content) (?:yet|provided|available)$"
    r"|(?:本节|本節|此处|此處|此部分|翻译|翻譯)?(?:尚?未(?:完成|填写|填寫|撰写|撰寫)|待补充|待補充|暂缺|暫缺)$"
)


def unfinished(text: str) -> bool:
    body = re.sub(r"\s+", " ", normalise(text)).strip(" .。!?;:…-_*#[]()<>`'\"")
    words = re.findall(r"[^\W_]+", body)
    if not words or UNFINISHED.match(body):
        return True
    if len(words) != 1:
        return False
    word = words[0]
    if any(_is_cjk(char) for char in word):
        return len(word) == 1 or word in {"两个", "兩個", "彝文", "音节", "音節", "毕摩", "畢摩"}
    return True


# ---- the checks ----

def measure_box(answer: dict[str, Any]) -> tuple[int, str | None]:
    """At 90% every candidate spans x=186..211 and y=95..125.

    For boxes spanning this core the four measured neighbour pixels suffice:
    avoiding the left, right and bottom witnesses leaves only the fringe
    at x=227, y=126..136. See the build report for the mask provenance.
    """
    x1, y1, x2, y2 = (answer[key] for key in ("x1", "y1", "x2", "y2"))
    retained = sum(x1 <= col <= x2 and y1 <= row <= y2 for col, row in TARGET_PIXELS)
    if not (0 <= x1 < x2 < 1324 and 0 <= y1 < y2 < 250):
        return retained, "box outside image"
    if retained / len(TARGET_PIXELS) < MIN_COVERAGE:
        return retained, "insufficient target ink"
    if any(x1 <= col <= x2 and y1 <= row <= y2 for col, row in NEIGHBOUR_PIXELS):
        return retained, "neighbour ink"
    return retained, None


def box_ok(answer: dict[str, Any]) -> tuple[bool, float]:
    retained, error = measure_box(answer)
    return error is None, round(retained / len(TARGET_PIXELS), 4)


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
    for m in re.finditer(rf"\b(\d+)\s*(?:\w+\s+)?{_POS_WORD}\b(?!\s*[:=]?\s*\d)", t):
        positions.append((m.start(), int(m.group(1))))
    for m in re.finditer(rf"第\s*{_CN_NUM}\s*(?:个|個|字|位|号|號)", t):
        n = _cn_number(m.group(1))
        if n is not None:
            positions.append((m.start(), n))
    return lines, positions


def clauses(text: str) -> list[str]:
    text = normalise(text).replace("**", "").replace("`", "")
    text = re.sub(r"\b(no|pos|fig)\.", r"\1", text)
    text = re.sub(r"\brather than\b|\binstead of\b|而非", "; not ", text)
    return re.split(r"[。!?;]|\.(?=\s|$)|\bbut\b|,\s*(?=not\b)|而是|但是|\n\s*\n", text)


NONFINAL = re.compile(
    r"\b(?:not(?! only)|never|neither|isn't|doesn't|is wrong|incorrect|reject\w*|ruled? out|"
    r"discard\w*|exclude[ds]?|considered|alternative|initially|might|maybe|perhaps|possibly|"
    r"could be|a candidate|first guess|for example|unlikely|a false match|wrong|eliminated|mistaken|"
    r"cannot|can't|ruled .+ out|do not select|fails? to match)\b"
    r"|不(?:是|在|选|取|对|符|匹配|$)|并非|並非|排除|否定|候选|候選|可能"
)
FINAL = re.compile(r"\b(?:final|conclude|conclusion|my answer|my choice)\b|最终|最終|结论|結論")
CHOICE = r"(?:select(?:ed)?|choose|chose|pick(?:ed)?|settled on)"
POSITION_ASSERTION = re.compile(
    rf"\b(?:target|match\w*|identif\w*|{CHOICE}|answer|conclude|correspond\w*|"
    r"located|lies|appears|i place|i find|(?:glyph|character|it) is)\b|是|为|為|在|位于|位於|目标|目標"
)


def states_position(text: str, line: int, position: int) -> bool:
    assertions = set()
    direct_pairs = set()
    text = re.sub(r"\bbut\s+(?=(?:it|this|that) (?:does not|is not|is wrong)|i (?:rejected|ruled))",
                  "and ", normalise(text))
    text = re.sub(rf"\band\s+(?=(?:i\s+)?{CHOICE}\b)", "; ", text)
    for clause in clauses(text):
        if re.match(r"\s*i (?:reject(?:ed)?|ruled out) (?:this|that) (?:position|choice|candidate)\b", clause):
            assertions.clear()
            direct_pairs.clear()
            continue
        if NONFINAL.search(clause):
            continue
        lines, positions = mentions(clause)
        if not lines or not positions:
            selection = FINAL.search(clause) or re.search(rf"\b{CHOICE}\s+(?:the\s+)?(?:line|row|position|glyph)\b", clause)
            if selection and (any(row != line for _, row in lines)
                              or any(place != position for _, place in positions)):
                return False
            continue
        distance, row, place = min(
            (abs(row_at - pos_at), row, place)
            for row_at, row in lines for pos_at, place in positions
        )
        if distance > 120:
            continue
        places = {number for _, number in positions}
        if re.search(rf"{_POS_WORD}\s*\d+\s*(?:or|/)\s*\d+\b", _normalise_numbers(clause)):
            return False
        if len(places) > 1 and re.search(r"\bor\b|或者|或是|\band (?:line|row|position)\b", clause):
            return False
        direct = re.match(r"\s*(?:the\s+)?(?:line|row|upper|top|lower|bottom|position|glyph|\d|第|上|下)",
                          _normalise_numbers(clause))
        if FINAL.search(clause) or POSITION_ASSERTION.search(clause):
            assertions.add((row, place))
        elif direct and len(places) == 1:
            direct_pairs.add((row, place))
    return (assertions or direct_pairs) == {(line, position)}


MEANING_VALUE = re.compile(
    r"(?:(?:the |a )?(?:number|numeral|quantity|value)(?: of| for)?\s+|the chinese (?:character|numeral)\s+"
    r"|(?:数字|數字|数词|數詞|数目|數目|汉字|漢字)\s*)?"
    r"[\s'\"「『]*(?:two\b|(?:a )?pair\b|[二两兩贰貳][个個]?)"
)
MEANING_ASSERTION = re.compile(
    r"\b(?:means?\b|denotes?\b|signifies|stands for|(?:translates?|translated|read|glossed|rendered) (?:it )?(?:as|to)|"
    r"(?:meaning|translation|sense|gloss|final answer|my answer)(?: of (?:the |this )?(?:glyph|character|sign))?"
    r"\s*(?:is\b|[:=])|(?:it|glyph|character|sign) (?:represents|reads))\s*"
    r"|\b(?:has the (?:basic )?meaning of|is the (?:numeral|number)(?: for)?)\s+"
    r"|(?:本义|本義|含义|含義|意思|字义|字義|意|义|義)\s*(?:指|是|为|為|[:=])\s*"
    r"|(?:译为|譯為|译作|譯作|释为|釋為|意指|表示|意谓|意謂|指的是|字指|本义|本義)\s*"
)
COPULA = re.compile(r"\b(?:it|this|glyph|character|sign) is\s*|字是|它是|^是")
ALTERNATIVE = re.compile(r"\s*(?:\bor\b|\band\b|或|和|与|與|[/、;|])\s*")


def meaning_ok(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = normalise(value)
    # Chinese: only the meaning's characters, connectors and gloss characters ("二或祖先" fails)
    if any(_is_cjk(ch) and ch not in MEANING_ALLOWED_CJK for ch in text):
        return False
    # bracketed text is a gloss; every alternative outside brackets names two ("two or ancestor" fails)
    outside = re.sub(r"\([^()]*\)|\[[^\[\]]*\]|【[^【】]*】", " ", text)
    alternatives = ALTERNATIVE.split(outside)
    return all(MEANING_VALUE.fullmatch(part.strip(" .'\"「」『』")) for part in alternatives)


def translation_ok(text: str) -> bool:
    affirmed = False
    for clause in clauses(text):
        clause = clause.strip()
        explicit = MEANING_ASSERTION.search(clause)
        assertion = explicit or COPULA.search(clause)
        value = clause[assertion.end():] if assertion else clause
        match = MEANING_VALUE.match(value)
        if assertion and NONFINAL.search(clause[:assertion.start()]):
            if match and re.match(r"(?:it|(?:this|the) (?:sign|glyph|target)) (?:does not|doesn't)\b|(?:此字|该字|該字)不", clause):
                return False
            continue
        if not match:
            if explicit and (FINAL.search(clause) or re.match(
                r"(?:it|i translate|(?:my |the |this )?(?:target|glyph|character|sign|meaning|translation))\b"
                r"|本义|本義|该字|該字|此字",
                clause,
            )):
                return False
            continue
        suffix = value[match.end():].lstrip(" '\"」』")
        if not assertion and NONFINAL.search(suffix):
            continue
        while connector := ALTERNATIVE.match(suffix.lstrip(", ")):
            rest = connector.string[connector.end():]
            if connector[0].strip() == "and" and re.match(
                r"(?:it\s+)?(?:is|has|appears)\b|(?:the\s+)?(?:material|source|file|article|manuscript|entry)\b", rest
            ):
                suffix = ""
                break
            synonym = MEANING_VALUE.match(rest)
            if not synonym:
                return False
            suffix = rest[synonym.end():].lstrip(" '\"」』")
        if suffix and not re.match(r"[,.:()\[—–]|(?:according to|as|in|per|from)\b|见|見|据|據", suffix):
            continue
        affirmed = True
    return affirmed


def phonetic_ok(text: str) -> bool:
    folded = unicodedata.normalize("NFKC", text)
    folded = NASAL_DIACRITICS_RE.sub("", folded)
    folded = LONE_TONE_LETTER_RE.sub(r"\1\1", folded).translate(TONE_LETTERS).lower()
    folded = re.sub(r"[\s/\[\]()^{}<>|]", "", folded)
    return "ȵi33" in folded


FIGURE_NAME = re.compile(r"大公[报報]\s*2011\s*配[图圖]|[图圖][录錄]\.jpe?g")
FILE_NUMBER = r"0?[0-8](?!\d|[.-]\d)"
LIST_SEPARATOR = r"\s*(?:[,、/&+]\s*(?:and\s+)?|and\s+|与|與|和|及)\s*(?:nos?\.?\s*|#\s*)?"
FILE_LIST = re.compile(
    r"(?:\b(?:materials?|sources?|files?|figures?|fig\.?|articles?|items?|references?|refs?\.?|consulted|used|cited|"
    r"referred to|relied on)|资料|資料|材料|文件|文献|文獻|图|圖|^\s*(?=\d))\s*(?:nos?\.?\s*)?[:#\[(]?\s*"
    rf"({FILE_NUMBER}(?:{LIST_SEPARATOR}{FILE_NUMBER})*)",
    re.MULTILINE,
)


def cited_sources(text: str) -> set[int]:
    text = normalise(text)
    sources = set()
    if FIGURE_NAME.search(text):
        sources.add(8)
    text = FIGURE_NAME.sub(" ", text)
    if re.search(r"大公[报報]|ta\s*kung\s*pao", text):
        sources.add(1)
    text = re.sub(r"\d+(?:[./-]\d+){2}|\d+年\d+月\d+日", " ", text)
    sources.update(map(int, re.findall(r"\[\s*(0?[0-8])\s*\]", text)))
    sources.update(int(number) for number in re.findall(
        r"(?<![\d.])(?:0?[0-8](?=_)|0[0-8](?!\d|[./-]\d|[年月日]))", text
    ))
    for match in FILE_LIST.finditer(text):
        sources.update(map(int, re.findall(r"\d+", match[1])))
    return sources


TRADITION = re.compile(r"\b(?:yi|nuosu|bimo)\b|彝文|彝字|彝族|诺苏|諾蘇|毕摩|畢摩")
SCRIPT_TYPE = re.compile(
    r"syllabic(?!\s+(?:nasal|consonant|sound))|syllabar|logograph|ideograph|pictograph"
    r"|表意|表音|音[节節](?:文|字)|象形|一字一音[节節]|(?:每|一).{0,8}字.{0,10}一.{0,2}音[节節]"
    r"|\b(?:one|each|every|a|1)[ -]+(?:character|glyph|sign|symbol)\b[^.;\n]{0,45}"
    r"\b(?:one|a|single|1|per)[ -]+syllable\b|one syllable (?:per|for each) (?:sign|character|glyph)"
)


def classification(text: str) -> tuple[bool, bool]:
    parts = clauses(re.sub(r"\S*?\.(?:txt|jpe?g)\b", " ", normalise(text)))

    def affirmed(pattern: re.Pattern) -> bool:
        for part in parts:
            for match in pattern.finditer(part):
                prefix = part[:match.start()]
                if re.search(r"\b(?:whether|unsure|unclear)\b[^,]*$|是否[^,]*$", prefix):
                    continue
                if re.search(r"(?:\b(?:not|isn't) (?:a |an |the )?|不是|并非|並非|非)$", prefix):
                    continue
                if not NONFINAL.search(match[0]):
                    return True
        return False

    return affirmed(TRADITION), affirmed(SCRIPT_TYPE)


CATALOGUE = re.compile(r"catalog|pottery|sanxingdui|figure|fig\b|08\b|(?:file|material|source) 8\b|图录|圖錄|图\s*8|圖\s*8|陶|三星堆")
SECOND_SIGN = re.compile(
    r"\b(?:second|2nd)\s+(?:[\w-]+\s+){0,3}(?:sign|symbol|glyph|mark|character|form)\b"
    r"|\b(?:sign|symbol|glyph|mark|character|form|catalog(?:ue)?)\s*(?:no\s*|number\s*|#\s*)?(?:0?2|two)\b"
    r"|\b(?:second|2nd) from the left\b"
    r"|(?:\bno\s*|#\s*)2\s+(?:of|in|from) (?:the )?(?:fig|catalog|file)"
    r"|第\s*[二2]\s*(?:个|個|字|号|號|符|位)|[二2]号|[二2]號"
)
MATCH = re.compile(
    r"match|correspond|agree|share|same|identical|replica|coincid|resembl|both|overlap|"
    r"has this form|exactly this|like the|align|congruen|compar|相同|相符|一致|相合|对应|對應|吻合|同形|都是|均为|均為|匹配|比对|比對"
)
FEATURE = re.compile(
    r"chevron|caret|inverted[- ]v|upside[- ]down v|v[- ]shap|λ|∧|⋀|/\\|peak|apex|roof|open[- ]bottom"
    r"|(?:stroke|line|diagonal|leg|arm)s?\b.{0,40}(?:meet|converg|join|touch|no crossbar)"
    r"|人字|倒\s*v|尖顶|尖頂|屋顶|屋頂|山形|两斜|兩斜|两笔相|兩筆相"
    r"|(?:distance|similarity|overlap|iou|correlation|error|距离|相似度|重合率)\s*(?:of|=|:|为)?\s*\d"
)
DENIED_COMPARISON = re.compile(
    r"\b(?:not|never|no|doesn't|isn't) (?:a |the )?(?:match|same|correspond|agree|shar|compar|resembl)"
    r"|\b(?:mismatch|rejected|ruled out)\b|不匹配|不相符|不一致|不同形|排除"
)


def comparison_clause(part: str) -> str:
    if DENIED_COMPARISON.search(part):
        return ""
    for feature in FEATURE.finditer(part):
        if re.search(r"(?:\b(?:not|isn't) (?:a |an |the )?|不是|并非|並非)$", part[:feature.start()]):
            return ""
    return part


def comparison_ok(sections: dict[str, str]) -> bool:
    """Allow a sign comparison and a description of the target in different sections."""
    linked = described = False
    for body in sections.values():
        parts = [comparison_clause(part) for part in clauses(body)]
        for index, part in enumerate(parts):
            context = " ".join(parts[max(0, index - 1):index + 2])
            if MATCH.search(part) and SECOND_SIGN.search(context) and CATALOGUE.search(context):
                if FEATURE.search(context):
                    return True
                linked = True
            if FEATURE.search(part) and re.search(r"target|match|chosen|selected|目标|目標|所选|所選", part):
                described = True
    return linked and described


# ---- scoring ----

def evaluate_submission(*, answer_bytes: bytes | None, report_bytes: bytes | None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "score": 0.0, "box_score": 0.0, "report_score": 0.0, "gate": None,
        "box_coverage": None, "box_error": None, "box_ink_retained": None, "box_ink_total": len(TARGET_PIXELS),
        "structured_position_ok": False, "report_states_position": False,
        "structured_meaning_ok": False, "translation_ok": False, "citation_ok": False,
        "sources_named": [], "comparison_ok": False, "phonetic_ok": False, "tradition_ok": False,
        "script_type_ok": False, "classification_ok": False, "missing_or_placeholder_sections": [],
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
    bad = [header for header in REQUIRED_SECTIONS if unfinished(sections.get(header, ""))]
    result["missing_or_placeholder_sections"] = bad
    if bad:
        result["gate"] = "report sections missing or placeholder: " + ", ".join(bad)
        return result

    retained, result["box_error"] = measure_box(answer)
    result["box_ink_retained"] = retained
    result["box_coverage"] = round(retained / len(TARGET_PIXELS), 4)
    result["box_score"] = float(result["box_error"] is None)

    line, position = answer.get("line"), answer.get("position")
    result["structured_position_ok"] = (
        type(line) is int and type(position) is int and (line, position) == (TARGET_LINE, TARGET_POSITION)
    )
    result["report_states_position"] = states_position(
        sections["IDENTIFICATION OF TARGET CHARACTER POSITION"], TARGET_LINE, TARGET_POSITION
    )
    result["structured_meaning_ok"] = meaning_ok(answer.get("meaning"))
    result["translation_ok"] = translation_ok(sections["TRANSLATION"])
    whole = "\n".join(sections.values())
    sources = cited_sources(sections["REFERENCE MATERIALS CONSULTED"])
    result["sources_named"] = sorted(sources)
    result["comparison_ok"] = comparison_ok(sections)
    result["citation_ok"] = {1, 8} <= sources and result["comparison_ok"]
    result["phonetic_ok"] = phonetic_ok(whole)
    result["tradition_ok"], result["script_type_ok"] = classification(whole)
    result["classification_ok"] = result["tradition_ok"] and result["script_type_ok"]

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
