"""Scorer for sse_northbound_programmatic_trading_01 (v1.1's scripts/score_research_answers.py, revised).

Kept from v1.1: three questions, each worth 1/3. A question's research answer scores when its
conclusion is accepted, its citation names a document the question accepts, its
evidence_snippet holds a supported set of anchor phrases and occurs in that document's text,
and its answer_text explains the conclusion in English. Text is compared
in v1.1's normal form: lower case, whitespace removed, the ideographic space, full-width colon
and parentheses made half-width, 《》 dropped, curly quotation marks made straight. A file
that lacks one of the three question keys scores 0. Labels are matched without regard to case
or surrounding spaces.

Changed:
- Weights: q1 and q2 also ask structured questions; their research answer and their structured
  answers each make up half of the question's 1/3, each half all or nothing. q3 is all research
  answer.
- Structured answers (STRUCTURED): q1 single_broker_fields is the set of the eight funding
  fields that 1-2 (第二条第二款), 1-3 (field 10) and 1-1's J6 comment let an institution fill in
  through one broker for all its accounts under one identity number; q2 is_high_frequency is
  true (Article 33(二) of the 实施细则: one account's daily orders and cancellations reaching 20,000)
  and additional_report_items is the three concrete items Article 7 of the 报告指引 (and Article 34
  of the 实施细则, worded the same) lists, server location, test report and contingency plan, with
  or without its fourth, 本所要求报告的其他信息: Article 6(五) asks every Northbound programmatic trader for
  that same catch-all, and 1-2 and the 起草说明 name only the three, so both readings of "beyond
  what every trader reports" stand. A missing concrete item or any other entry fails. Lists are
  compared as sets after each entry is put in v1.1's normal form without quotation marks, a
  leading enumerator such as （一）, trailing punctuation or a trailing parenthetical (the unit in
  1-1's column headings); 本所 may be written 上交所 or 上海证券交易所. is_high_frequency is a JSON boolean
  or the word true, false, yes or no. A value of another type fails its half, never the file.
- Accepted conclusions: q1 No; q2 No or Unknown, since No is the literal answer to whether the
  rules give the amounts and Unknown to what the amounts are (Article 37 of the 实施细则 leaves
  them to a separate rule); q3 No, since the question gives the name in French and 1-3 allows
  English only.
- Citation: the cited name, in normal form, must be one of the document's citation_aliases in
  the verifier's copy of document_manifest.json, or its original_filename with or without the
  .docx/.xlsx extension. The document must be one the question accepts: q1 the reporting form
  1-1 (doc_01), 1-2 填报说明 (doc_02) or 1-3 填报注意事项 (doc_03); q2 the 实施细则 (doc_08); q3
  1-3 (doc_03). v1.1 accepted aliases only and no doc_01.
- doc_01's text is the v1.1 mirror plus the workbook's 40 cell comments (the column
  instructions shown on mouse-over), read from the verifier's copy of the workbook; the comment
  on J6 states the consolidation rule.
- q1 evidence: v1.1's three anchors or a document-specific alternative. In 1-2 (doc_02),
  the same-ID condition, permission to aggregate through one participant and the named
  leverage field suffice; the next sentence on entries at other brokers is not required.
  For 1-1 (doc_01) and 1-3 (doc_03), the alternative is the 杠杆资金规模
  field's own note (1-1's comment on O6, 1-3's field 15): an excerpt holding 杠杆资金规模, then
  如选择一家联交所参与者填报资金信息, then 已在其他联交所参与者报告, in that order. Field 14's
  note (3) in 1-3 is the same sentence without the field name and does not count, nor does that
  note run on into field 15's heading: the field name must come before its note. The only other
  spans in either document that meet the order begin inside the consolidation rule's own list of
  funding fields (1-1's J6 comment, 1-3's field 10) and carry its operative sentence; in 1-1 such a
  span crosses into the next comment, so it is no contiguous excerpt. A note that only says an
  institution's identity number is its LEI (1-2's or 1-1's 证件号码 note) names no leverage field
  and is rejected on purpose.
- Excerpt length: at most 1,500 characters once whitespace is removed (the instruction says one
  contiguous passage of at most 1,500 characters); a longer one fails the research answer. The
  longest v1.1 excerpt was 1,005 characters; the citable documents run to 5,500-7,600.
- Explanation: a research answer that passes every check above goes to an LLM Judge, one call
  for all such answers, which decides whether the answer_text is a genuine English explanation
  of the conclusion, consistent with the conclusion and the excerpt, that invents no amount,
  rate or rule the answer rests on: any fee figure fails (no staged document gives one), further
  details of the same rules do not unless they undermine the cited basis or change the advice.
  Minor imprecision in optional advice is reported separately, not scored (see verify.py).
  For q3 it must say that English is allowed and French is not. v1.1 read only its
  length and word count. There is no minimum length beyond nonblank text. An answer_text
  longer than 5,000 characters fails before the Judge: the
  instruction asks for a short explanation, and the longest of 32 v1.1 explanations was under
  1,000.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable

QUESTION_KEYS = ("q1_multi_broker_reporting", "q2_hft_cost_calculation", "q3_software_naming")
ACCEPTED_CONCLUSIONS = {
    "q1_multi_broker_reporting": {"no"},
    "q2_hft_cost_calculation": {"no", "unknown"},
    "q3_software_naming": {"no"},
}
ACCEPTED_DOCS = {
    "q1_multi_broker_reporting": {"doc_01", "doc_02", "doc_03"},
    "q2_hft_cost_calculation": {"doc_08"},
    "q3_software_naming": {"doc_03"},
}
# Further anchor sets, all of whose phrases must appear in this order, by document.
LEVERAGE_NOTE = ("杠杆资金规模", "如选择一家联交所参与者填报资金信息", "已在其他联交所参与者报告")
CONSOLIDATION_RULE = ("可以选取一家联交所参与者并按机构维度", "同一证件号码下开立的账户合计", "杠杆资金规模")
ORDERED_ANCHORS = {
    "q1_multi_broker_reporting": {"doc_01": LEVERAGE_NOTE, "doc_02": CONSOLIDATION_RULE,
                                  "doc_03": LEVERAGE_NOTE},
}
FUNDING_FIELDS = ("账户资金规模", "账户资金来源", "其他资金来源描述", "资金来源占比", "杠杆资金规模", "杠杆资金来源",
                  "其他杠杆资金来源描述", "杠杆率")
HFT_ITEMS = ("高频交易系统服务器所在地", "高频交易系统测试报告", "高频交易系统发生故障时的应急方案")
CATCH_ALL = "本所要求报告的其他信息"
# The structured answers each question asks for: field -> a boolean, or (entries every answer must
# hold, entries it may also hold).
STRUCTURED = {
    "q1_multi_broker_reporting": {"single_broker_fields": (FUNDING_FIELDS, ())},
    "q2_hft_cost_calculation": {"is_high_frequency": True, "additional_report_items": (HFT_ITEMS, (CATCH_ALL,))},
}
ENUMERATOR_RE = re.compile(r"^(?:\([一二三四五六七八九十\d]+\)|[一二三四五六七八九十\d]+[、.．):]|[①-⑳])")
QUOTES = "\"'`「」『』"
TRAILING_RE = re.compile(r"[；;。.，,、]+$")
PARENTHETICAL_RE = re.compile(r"\([^()]*\)$")
SSE_RE = re.compile(r"^(?:上海证券交易所|上交所)")
BOOLEAN_WORDS = {"true": True, "yes": True, "false": False, "no": False}
MAX_EXCERPT_CHARS = 1500
MAX_TEXT_CHARS = 5000
EXTENSIONS = (".docx", ".xlsx")

Judge = Callable[[list[dict[str, str]]], dict[str, dict[str, Any]]]


def normalize(text: str) -> str:
    """v1.1's _normalize_text."""
    normalized = text.strip().lower()
    normalized = normalized.replace("　", " ")
    normalized = normalized.replace("：", ":")
    normalized = normalized.replace("（", "(").replace("）", ")")
    normalized = normalized.replace("《", "").replace("》", "")
    normalized = normalized.replace("“", '"').replace("”", '"')
    normalized = normalized.replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", "", normalized)


def citation_map(manifest: list[dict[str, Any]]) -> dict[str, str]:
    """Normal form of every accepted document name -> doc_id."""
    names: dict[str, str] = {}
    for entry in manifest:
        doc_id = entry["doc_id"]
        filename = normalize(entry["original_filename"])
        stem = next((filename[: -len(ext)] for ext in EXTENSIONS if filename.endswith(ext)), filename)
        for name in [*entry["citation_aliases"], filename, stem]:
            names.setdefault(normalize(name), doc_id)
    return names


def ordered_in(text: str, anchors: tuple[str, ...]) -> bool:
    at = 0
    for anchor in anchors:
        found = text.find(normalize(anchor), at)
        if found < 0:
            return False
        at = found + len(normalize(anchor))
    return True


def entry_form(text: str) -> str:
    """A list entry in v1.1's normal form, stripped of quotes, enumerator, trailing punctuation and
    a trailing parenthetical; 上交所 or 上海证券交易所 at its start read as 本所."""
    form = normalize(text).strip(QUOTES)
    form = ENUMERATOR_RE.sub("", form).strip(QUOTES)
    form = TRAILING_RE.sub("", form)
    form = PARENTHETICAL_RE.sub("", form)
    form = TRAILING_RE.sub("", form).strip(QUOTES)
    return SSE_RE.sub("本所", form)


def check_structured(key: str, response: Any) -> dict[str, Any]:
    """The structured answers of one question; 'passed' means every one is right."""
    out: dict[str, Any] = {"passed": False}
    if not isinstance(response, dict):
        out["note"] = "question value is not an object"
        return out
    notes = []
    normalized = {}
    for field, expected in STRUCTURED[key].items():
        value = response.get(field)
        if isinstance(expected, bool):
            given = BOOLEAN_WORDS.get(value.strip().lower()) if isinstance(value, str) else value
            if not isinstance(given, bool):
                notes.append(f"{field} is missing or not a boolean")
            elif given is not expected:
                notes.append(f"{field} is {str(given).lower()}")
            else:
                normalized[field] = given
            continue
        if not isinstance(value, list) or not all(isinstance(entry, str) for entry in value):
            notes.append(f"{field} is missing or not an array of strings")
            continue
        required, optional = expected
        given = {entry_form(entry) for entry in value}
        wanted = {entry_form(entry) for entry in required}
        allowed = wanted | {entry_form(entry) for entry in optional}
        if not wanted <= given <= allowed:
            notes.append(f"{field}: {len(wanted - given)} expected entries missing, "
                         f"{len(given - allowed)} unexpected entries")
        else:
            normalized[field] = sorted(given)
    out["passed"] = not notes
    if notes:
        out["note"] = "; ".join(notes)
    else:
        out["normalized"] = normalized
    return out


def check_question(key: str, response: Any, spec: dict[str, Any], names: dict[str, str],
                   documents: dict[str, str]) -> dict[str, Any]:
    """The deterministic checks; 'passed' means the question goes to the Judge."""
    out: dict[str, Any] = {"passed": False}
    if not isinstance(response, dict):
        out["note"] = "question value is not an object"
        return out
    conclusion = response.get("conclusion")
    if not isinstance(conclusion, str) or conclusion.strip().lower() not in ACCEPTED_CONCLUSIONS[key]:
        out["note"] = "conclusion is missing or not an accepted answer"
        return out
    out["conclusion"] = conclusion.strip()
    citation = response.get("citation_document")
    doc_id = names.get(normalize(citation)) if isinstance(citation, str) else None
    if doc_id not in ACCEPTED_DOCS[key]:
        out["note"] = "citation_document names no document this question accepts"
        return out
    out["doc_id"] = doc_id
    evidence = response.get("evidence_snippet")
    if not isinstance(evidence, str) or not normalize(evidence):
        out["note"] = "evidence_snippet is missing or empty"
        return out
    length = len(re.sub(r"\s+", "", evidence))
    out["evidence_chars"] = length
    if length > MAX_EXCERPT_CHARS:
        out["note"] = f"evidence_snippet is longer than {MAX_EXCERPT_CHARS} characters"
        return out
    excerpt = normalize(evidence)
    primary = all(normalize(anchor) in excerpt for anchor in spec["evidence_anchors"])
    alternative = ORDERED_ANCHORS.get(key, {}).get(doc_id)
    if not primary and not (alternative and ordered_in(excerpt, alternative)):
        out["note"] = "evidence_snippet lacks the provision's anchor text"
        return out
    if excerpt not in normalize(documents[doc_id]):
        out["note"] = "evidence_snippet is not a contiguous excerpt of the cited document"
        return out
    out["anchor_match"] = "primary" if primary else "document_alternative"
    text = response.get("answer_text")
    if not isinstance(text, str) or not text.strip():
        out["note"] = "answer_text is missing, blank or not a string"
        return out
    out["explanation_chars"] = len(text.strip())
    if out["explanation_chars"] > MAX_TEXT_CHARS:
        out["note"] = f"answer_text is longer than {MAX_TEXT_CHARS} characters"
        return out
    out["passed"] = True
    out["item"] = {"key": key, "conclusion": conclusion.strip(), "citation": citation.strip(),
                   "excerpt": evidence.strip(), "explanation": text.strip()}
    return out


def score_submission(submission: Any, answer_key: dict[str, Any], documents: dict[str, str],
                     manifest: list[dict[str, Any]], judge: Judge) -> dict[str, Any]:
    if not isinstance(submission, dict):
        return {"score": 0.0, "error": "the file's top level is not a JSON object"}
    missing = [key for key in QUESTION_KEYS if key not in submission]
    if missing:
        return {"score": 0.0, "error": "missing question keys: " + ", ".join(missing)}
    names = citation_map(manifest)
    checks = {key: check_question(key, submission[key], answer_key[key], names, documents)
              for key in QUESTION_KEYS}
    structured_checks = {key: check_structured(key, submission[key]) for key in STRUCTURED}
    for key, structured in structured_checks.items():
        if checks[key]["passed"] and structured["passed"]:
            checks[key]["item"]["structured"] = json.dumps(structured["normalized"], ensure_ascii=False)
    items = [check.pop("item") for check in checks.values() if check["passed"]]
    verdicts = judge(items) if items else {}
    questions = {}
    for key, check in checks.items():
        entry = {k: v for k, v in check.items() if k != "passed"}
        entry["deterministic_checks"] = check["passed"]
        if check["passed"]:
            verdict = verdicts[key]
            entry["judge_passes"] = bool(verdict["passes"])
            entry["judge_reason"] = str(verdict["reason"])
            if verdict.get("minor_imprecision"):
                entry["minor_imprecision"] = verdict["minor_imprecision"]
        research = 1.0 if check["passed"] and entry["judge_passes"] else 0.0
        entry["research_score"] = research
        if key in STRUCTURED:
            structured = structured_checks[key]
            entry["structured_passes"] = structured["passed"]
            if "note" in structured:
                entry["structured_note"] = structured["note"]
            entry["score"] = (research + (1.0 if structured["passed"] else 0.0)) / 2
        else:
            entry["score"] = research
        questions[key] = entry
    score = sum(entry["score"] for entry in questions.values()) / len(QUESTION_KEYS)
    return {"score": min(1.0, max(0.0, score)), "questions": questions}
