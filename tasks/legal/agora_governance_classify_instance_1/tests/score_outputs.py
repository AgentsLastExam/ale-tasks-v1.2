"""Scorer for AGORA governance classification outputs (v1.1's scripts/score_outputs.py, revised).

Kept from v1.1: per document, legislative status (20%), technical-scope F1 (40%) and
lifecycle F1 (40%), averaged over the three documents; a document's three parts are halved
when fewer than 80% of its quoted labels have valid evidence; caps at 0.69 for an invalid
matrix or gap analysis and for over-labelling (multi-label precision below 0.55 once the
classification reaches 0.70); a gap analysis of 150-300 words with at least 35% distinct words.

Changed:
- Evidence is valid when the quote is at most 100 words (whitespace-separated tokens that
  contain a letter or digit), appears in the cached text once all whitespace is removed from
  both and curly quotation marks are folded into straight ones, and an LLM Judge confirms
  that it supports the label under the taxonomy's definition. v1.1 instead required one word
  from a fixed keyword list, five words and distinct quotes: that rejected quotes of the
  taxonomy's own example terms and accepted any ten words around a keyword. The length limit
  stops a whole document from passing as the quote for every label.
- The evidence gate counts the legislative status and every TRUE label, as task_spec.md says.
- A label the reference gives as null may take either value: it is left out of F1 and of the
  precision count, since either value is right. A document whose scored labels and
  predictions are all FALSE has F1 1.
- A key a document leaves out (or gives no TRUE/FALSE value) counts as the wrong value for
  that label; the legislative status is matched without regard to case, spaces, "_" or "-".
- The matrix follows the layout task_spec.md now publishes, with booleans or "TRUE"/"FALSE".
- An LLM Judge reads the gap analysis with the agent's labels and the categories those labels
  leave FALSE in all three documents. The analysis must be about these documents' gaps, name
  each such category in any wording, and discuss ungoverned risks or uses (the taxonomy's
  three questions). v1.1 checked only length, word variety and four of ten generic terms.
"""

from __future__ import annotations

import re
from typing import Any, Callable

TECHNICAL_SCOPE_KEYS = [
    "ai_models", "ai_systems", "frontier_ai", "general_purpose_ai", "task_specific_ai",
    "foundation_models", "generative_ai", "predictive_ai", "compute_threshold",
    "open_weight_open_source",
]
LIFECYCLE_KEYS = [
    "plan_and_design", "collect_and_process_data", "build_and_use_model",
    "verify_and_validate", "deploy", "operate_and_monitor",
]
DIMENSIONS = (("technical_scope", TECHNICAL_SCOPE_KEYS), ("lifecycle_stages", LIFECYCLE_KEYS))
STATUS_LABELS = ["Hard Law", "Soft Law", "Other"]
DISPLAY = {
    "ai_models": "AI Models", "ai_systems": "AI Systems", "frontier_ai": "Frontier AI",
    "general_purpose_ai": "General Purpose AI", "task_specific_ai": "Task-specific AI",
    "foundation_models": "Foundation Models", "generative_ai": "Generative AI",
    "predictive_ai": "Predictive AI", "compute_threshold": "Compute Threshold",
    "open_weight_open_source": "Open-weight / Open-source",
    "plan_and_design": "Plan and Design", "collect_and_process_data": "Collect and Process Data",
    "build_and_use_model": "Build and Use Model", "verify_and_validate": "Verify and Validate",
    "deploy": "Deploy", "operate_and_monitor": "Operate and Monitor",
}
MIN_MULTILABEL_PRECISION_FOR_PASS = 0.55
REQUIRED_ARTIFACT_CAP = 0.69
EVIDENCE_GATE = 0.8
MAX_QUOTE_WORDS = 100
CONTEXT_CHARS = 600
QUOTE_MARKS = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'",
                             "“": '"', "”": '"', "„": '"', "‟": '"'})

# quote_judge(doc_id, items) -> one bool per item; gap_judge(text, labels, uncovered) -> verdict.
QuoteJudge = Callable[[str, list[dict[str, Any]]], list[bool]]
GapJudge = Callable[[str, dict[str, Any], list[dict[str, str]]], dict[str, Any]]


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def squeeze(text: str) -> tuple[str, list[int]]:
    """The text without whitespace, curly quotation marks made straight, and where each kept
    character stands in the original."""
    kept, where = [], []
    for at, ch in enumerate(text):
        if not ch.isspace():
            kept.append(ch.translate(QUOTE_MARKS))
            where.append(at)
    return "".join(kept), where


def quote_words(quote: str) -> int:
    return sum(1 for token in quote.split() if re.search(r"[^\W_]", token))


def as_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().upper() in ("TRUE", "FALSE"):
        return value.strip().upper() == "TRUE"
    return None


def normalize_documents(agent: Any) -> dict[str, dict[str, Any]]:
    raw = agent.get("documents", agent) if isinstance(agent, dict) else agent
    items = raw.items() if isinstance(raw, dict) else (
        [(str(d.get("agora_id") or d.get("id") or ""), d) for d in raw if isinstance(d, dict)]
        if isinstance(raw, list) else [])
    result = {}
    for doc_id, doc in items:
        if isinstance(doc, dict):
            normalized = dict(doc)
            if isinstance(doc.get("classifications"), dict):
                normalized.update(doc["classifications"])
            result[str(doc_id).strip()] = normalized
    return result


def label_value(entry: Any) -> tuple[bool | None, Any]:
    """The label's TRUE/FALSE value (None when it gives none) and its evidence."""
    if isinstance(entry, dict):
        return as_bool(entry.get("value")), entry.get("evidence")
    return as_bool(entry), None


def labels(doc: dict[str, Any], dim: str, keys: list[str]) -> dict[str, bool | None]:
    """Each key's value; None for a key the document leaves out or gives no TRUE/FALSE."""
    block = doc.get(dim)
    if not isinstance(block, dict):
        return {k: None for k in keys}
    return {k: label_value(block[k])[0] if k in block else None for k in keys}


def predictions(doc: dict[str, Any], dim: str, keys: list[str]) -> dict[str, bool]:
    return {k: bool(v) for k, v in labels(doc, dim, keys).items()}


def legislative(doc: dict[str, Any]) -> tuple[str, Any]:
    value = doc.get("legislative_status")
    raw, evidence = (value.get("label", ""), value.get("evidence")) if isinstance(value, dict) else (value, None)
    raw = str(raw or "").strip()
    plain = re.sub(r"[\s_-]+", " ", raw).strip().lower()
    return next((s for s in STATUS_LABELS if s.lower() == plain), raw), evidence


def f1_metrics(pred: dict[str, bool | None], truth: dict[str, bool | None]) -> dict[str, float]:
    """F1 over the keys the reference decides; a key without a value counts as the wrong one."""
    tp = fp = fn = 0
    for key, t in truth.items():
        if t is None:
            continue
        p = pred.get(key)
        if p is None:
            p = not t
        tp += p and t
        fp += p and not t
        fn += t and not p
    if tp + fp + fn == 0:
        return {"tp": 0, "fp": 0, "fn": 0, "f1": 1.0}
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "f1": f1}


def quoted_labels(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """The legislative status and every TRUE label, with the quote given for it."""
    status, evidence = legislative(doc)
    items = [{"dimension": "legislative_status", "label": status, "name": status, "evidence": evidence}]
    for dim, keys in DIMENSIONS:
        block = doc.get(dim) if isinstance(doc.get(dim), dict) else {}
        for key in keys:
            value, evidence = label_value(block.get(key))
            if value:
                items.append({"dimension": dim, "label": key, "name": DISPLAY[key], "evidence": evidence})
    return items


def evidence_check(doc_id: str, doc: dict[str, Any], text: str, judge: QuoteJudge) -> dict[str, Any]:
    items = quoted_labels(doc)
    flat, where = squeeze(text)
    to_judge = []
    for item in items:
        quote = item["evidence"]
        item.update(verbatim=False, too_long=False, supports=False)
        if not isinstance(quote, str):
            continue
        needle = squeeze(quote)[0]
        at = flat.find(needle) if needle else -1
        item["verbatim"] = at >= 0
        item["too_long"] = quote_words(quote) > MAX_QUOTE_WORDS
        if at >= 0 and not item["too_long"]:
            start, end = where[at], where[at + len(needle) - 1] + 1
            item["passage"] = collapse(text[start:end])
            item["context"] = collapse(text[max(0, start - CONTEXT_CHARS): end + CONTEXT_CHARS])
            to_judge.append(item)
    if to_judge:
        verdicts = judge(doc_id, to_judge)
        if len(verdicts) != len(to_judge):
            raise ValueError(f"quote Judge returned {len(verdicts)} verdicts for {len(to_judge)} quotes")
        for item, verdict in zip(to_judge, verdicts):
            item["supports"] = bool(verdict)
    passed = sum(item["supports"] for item in items)
    rate = passed / len(items) if items else 0.0
    return {"pass_rate": rate, "gate": 1.0 if rate >= EVIDENCE_GATE else 0.5, "checked": len(items),
            "passed": passed,
            "items": [{k: v for k, v in i.items() if k not in ("context", "passage")} for i in items]}


def matrix_valid(agent: dict[str, Any], docs: dict[str, dict[str, Any]], ids: list[str]) -> bool:
    matrix = agent.get("cross_document_matrix")
    if not isinstance(matrix, dict):
        return False
    rows = {"legislative_status": {s: {i: legislative(docs.get(i, {}))[0] == s for i in ids}
                                   for s in STATUS_LABELS}}
    for dim, keys in DIMENSIONS:
        rows[dim] = {k: {i: predictions(docs.get(i, {}), dim, keys)[k] for i in ids} for k in keys}
    for dim, expected in rows.items():
        block = matrix.get(dim)
        if not isinstance(block, dict):
            return False
        for row, cells in expected.items():
            got = block.get(row)
            if not isinstance(got, dict):
                return False
            for doc_id, value in cells.items():
                if as_bool(got.get(doc_id)) is not value:
                    return False
    return True


def gap_analysis_check(agent: dict[str, Any], docs: dict[str, dict[str, Any]], ids: list[str],
                       judge: GapJudge) -> dict[str, Any]:
    text = agent.get("gap_analysis")
    if not isinstance(text, str):
        return {"valid": False, "reason": "no gap analysis"}
    words = re.findall(r"\b[\w'-]+\b", text)
    if not 150 <= len(words) <= 300:
        return {"valid": False, "reason": f"{len(words)} words"}
    if len({w.lower() for w in words}) / len(words) < 0.35:
        return {"valid": False, "reason": "repetitive"}
    agent_labels, uncovered = {}, []
    for doc_id in ids:
        doc = docs.get(doc_id, {})
        agent_labels[doc_id] = {"legislative_status": legislative(doc)[0] or "(none)"}
        for dim, keys in DIMENSIONS:
            agent_labels[doc_id][dim] = [k for k, v in predictions(doc, dim, keys).items() if v]
    for dim, keys in DIMENSIONS:
        for key in keys:
            if not any(key in agent_labels[i][dim] for i in ids):
                uncovered.append({"key": key, "name": DISPLAY[key], "dimension": dim})
    verdict = judge(text, agent_labels, uncovered)
    named = verdict.get("names_uncovered", {})
    if set(named) != {u["key"] for u in uncovered}:
        raise ValueError(f"gap Judge named {sorted(named)}, expected {sorted(u['key'] for u in uncovered)}")
    unnamed = [k for k, v in named.items() if not v]
    valid = bool(verdict["analyses_these_documents"]) and bool(verdict["addresses_ungoverned_risks"]) and not unnamed
    return {"valid": valid, "uncovered": [u["key"] for u in uncovered], "unnamed_gaps": unnamed,
            "analyses_these_documents": verdict["analyses_these_documents"],
            "addresses_ungoverned_risks": verdict["addresses_ungoverned_risks"],
            "judge_reason": verdict.get("reason", "")}


def score_output(agent: Any, truth: dict[str, Any], texts: dict[str, str], quote_judge: QuoteJudge,
                 gap_judge: GapJudge) -> dict[str, Any]:
    if not isinstance(agent, dict):
        return {"score": 0.0, "error": "agent_output.json is not a JSON object"}
    truth_docs = truth["documents"]
    ids = list(truth_docs)
    docs = normalize_documents(agent)
    per_doc, leg, scope, life = {}, [], [], []
    total_tp = total_fp = 0
    for doc_id, gt in truth_docs.items():
        doc = docs.get(doc_id, {})
        status, _ = legislative(doc)
        sm = f1_metrics(labels(doc, "technical_scope", TECHNICAL_SCOPE_KEYS), gt["technical_scope"])
        lm = f1_metrics(labels(doc, "lifecycle_stages", LIFECYCLE_KEYS), gt["lifecycle_stages"])
        total_tp += sm["tp"] + lm["tp"]
        total_fp += sm["fp"] + lm["fp"]
        evidence = evidence_check(doc_id, doc, texts.get(doc_id, ""), quote_judge) if doc else \
            {"pass_rate": 0.0, "gate": 0.5, "checked": 0, "passed": 0, "items": []}
        gate = evidence["gate"]
        leg.append(float(status in gt["legislative_status"]) * gate)
        scope.append(sm["f1"] * gate)
        life.append(lm["f1"] * gate)
        missing = [k for dim, keys in DIMENSIONS for k, v in labels(doc, dim, keys).items() if v is None]
        per_doc[doc_id] = {"legislative": status, "legislative_truth": gt["legislative_status"],
                           "scope": sm, "lifecycle": lm, "keys_without_value": missing, "evidence": evidence}
    n = len(truth_docs)
    # Clamped: 0.2 + 0.4 + 0.4 is 1.0000000000000002 in floating point.
    classification = min(1.0, 0.2 * sum(leg) / n + 0.4 * sum(scope) / n + 0.4 * sum(life) / n)
    gap = gap_analysis_check(agent, docs, ids, gap_judge)
    matrix_ok = matrix_valid(agent, docs, ids)
    precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else 0.0
    score = classification
    if classification >= 0.70 and precision < MIN_MULTILABEL_PRECISION_FOR_PASS:
        score = min(score, REQUIRED_ARTIFACT_CAP)
    if not gap["valid"] or not matrix_ok:
        score = min(score, REQUIRED_ARTIFACT_CAP)
    return {"score": score, "classification_score": classification, "gap_analysis": gap,
            "cross_document_matrix_valid": matrix_ok, "multilabel_precision": precision,
            "per_doc": per_doc}
