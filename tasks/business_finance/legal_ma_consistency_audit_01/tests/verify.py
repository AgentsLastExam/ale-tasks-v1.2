"""Score audit_report.md with report_scoring.py against the page-labelled text of the four
filings (assets/extracted_text, the agent's copy). An LLM Judge does two things: it confirms
that the passage credited with a required finding states that conflict itself (the values and
quotes are checked without it), and it reads every other passage with the report's outline and
the text of the pages the passage cites, deciding whether it reports an inconsistency and
whether the cited text supports it. A Judge failure or an incomplete reply raises, so the
verification errs rather than scoring the report."""

from pathlib import Path

from orbit_verify import judge, write
from report_scoring import DOC_LABELS, load_pages, score_report

OUTPUT = Path("/media/user/data/agenthle/business_finance/legal_ma_consistency_audit_01/base/output/audit_report.md")
BATCH_CHARS = 60_000

FILINGS = """\
The report audits four Chinese securities filings about one share transfer: the Announcement
(公告) of 银川新华百货商业集团股份有限公司 and three simplified equity-change reports
(简式权益变动报告书), by Buyer 1 (杭州景祺, 受让方1), Buyer 2 (厦门联芯美, 受让方2) and the Seller
(物美科技, 转让方)."""

CONFIRM_PROMPT = FILINGS + """

Each item below is one passage of the report (a headed section or a numbered item), with one
or more claims labelled by letter. For each claim, decide:

states: true if the passage itself reports this inconsistency or error in its own words (its
title or its explanation): it identifies the conflicting values or statements, or the wrong
term, and says that they conflict or differ or that one of them is wrong. false if the passage
does not say so: for example, it only reproduces filing text that happens to contain both
values, or lists the values or quotes without saying that they conflict, or reports a
different problem. A passage may report several inconsistencies; judge only the claim asked.
Do not judge whether the passage is right about which filing says what, its evidence, its
page references or its wording.

Items:
{items}"""

CONFIRM_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdicts"],
    "properties": {"verdicts": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["id", "claim", "states", "reason"],
        "properties": {"id": {"type": "integer"}, "claim": {"type": "string", "enum": ["A", "B", "C", "D"]},
                       "states": {"type": "boolean"}, "reason": {"type": "string"}}}}},
}

ASSESS_PROMPT = FILINGS + """ The filings are as published, so they may contain real drafting
defects.

Each item below is one passage of the report (a headed section, a numbered item, or a
section's text before its numbered items), shown with the report headings above it and the
filing pages it cites; the text of those pages follows the items (pages are physical PDF
pages; table cells may appear out of order in the extraction). A numbered item is shown with
the opening of the section it belongs to; judge the item's own point. The report's outline, its
headings and numbered items in order, comes first.

For each item decide:

finding: true if the passage reports an inconsistency, discrepancy, error or defect in the
filings: a conflict between filings, a contradiction within one filing, a wrong figure, name or
term, or an omission it presents as a problem. false if it reports none: an introduction, a
description of method or scope, a list of facts found consistent, a remark that a difference
is not an inconsistency, or a summary, recap or conclusion that only restates findings the
report states elsewhere under their own heading or numbered item (see the outline). Decide by
what the passage says, not by its title: a problem that a summary or conclusion reports and
that the report states nowhere else is a finding.

supported (decide it for every item; it only matters when finding is true): true if the cited
page text bears out what the passage reports: the statements it attributes to the filings are
there in substance (translation and paraphrase are fine), and the inconsistency or error it
reports exists when the cited text is read in context. A minor but real drafting defect is
supported, and so is a passage whose central claim holds although a detail is overstated.
false if the central claim is not borne out: a statement it attributes to a filing is absent
from or contradicted by the cited pages, the cited text itself resolves a conflict the passage
claims between two figures (for example, the pages show that the two figures measure
different things), or it cites no page that shows it. Do not judge materiality, severity,
wording or the proposed correction.

Report outline:
<<<
{outline}
>>>

Items:
{items}

Filing pages cited by these items:
{pages}"""

ASSESS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdicts"],
    "properties": {"verdicts": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["id", "finding", "supported", "reason"],
        "properties": {"id": {"type": "integer"}, "finding": {"type": "boolean"},
                       "supported": {"type": "boolean"}, "reason": {"type": "string"}}}}},
}

LETTERS = {"target_a": "A", "target_b": "B", "target_c": "C", "target_d": "D"}


def batches(costs: list[int]) -> list[list[int]]:
    out: list[list[int]] = [[]]
    size = 0
    for n, cost in enumerate(costs):
        if out[-1] and size + cost > BATCH_CHARS:
            out.append([])
            size = 0
        out[-1].append(n)
        size += cost
    return out


def confirm(items: list[dict]) -> list[dict]:
    replies: list[dict] = [{} for _ in items]
    groups = batches([len(item["text"]) for item in items])
    for b, group in enumerate(groups, 1):
        listing = "\n\n".join(
            f"[{k}] report headings: {' > '.join(items[n]['path']) or '(none)'}\npassage:\n<<<\n{items[n]['text']}\n>>>\n"
            + "claims:\n" + "\n".join(f"{LETTERS[t]}: {claim}" for t, claim in items[n]["claims"])
            for k, n in enumerate(group, 1))
        reply = judge("llm", f"required findings stated {b}/{len(groups)}", prompt=CONFIRM_PROMPT.format(items=listing),
                      output_schema=CONFIRM_SCHEMA)
        got = {(v["id"], v["claim"]): v for v in reply["verdicts"]}
        asked = {(k, LETTERS[t]) for k, n in enumerate(group, 1) for t, _ in items[n]["claims"]}
        if set(got) != asked:
            raise ValueError(f"Judge answered {sorted(got)}, asked {sorted(asked)}")
        for k, n in enumerate(group, 1):
            replies[n] = {t: {"states": got[(k, LETTERS[t])]["states"], "reason": got[(k, LETTERS[t])]["reason"]}
                          for t, _ in items[n]["claims"]}
    return replies


def assess(items: list[dict], outline: str, pages: dict) -> list[dict]:
    """Batches of items with the text of the pages they cite, each page once per batch."""
    groups: list[list[int]] = [[]]
    size, shown = 0, set()
    for n, item in enumerate(items):
        new = [key for key in item["pages"] if key not in shown]
        cost = len(item["text"]) + len(item["context"]) + sum(len(pages[d][p].text) for d, p in new)
        if groups[-1] and size + cost > BATCH_CHARS:
            groups.append([])
            size, shown = 0, set()
            cost = len(item["text"]) + len(item["context"]) + sum(len(pages[d][p].text) for d, p in item["pages"])
        groups[-1].append(n)
        shown.update(item["pages"])
        size += cost
    verdicts: list[dict | None] = [None] * len(items)
    for b, group in enumerate(groups, 1):
        listing, cited = [], []
        for k, n in enumerate(group, 1):
            item = items[n]
            context = f"the section this numbered item belongs to opens:\n<<<\n{item['context']}\n>>>\n" if item["context"] else ""
            refs = ", ".join(f"{DOC_LABELS[d].split(' (')[0]} p.{p}" for d, p in item["pages"]) or "(the passage cites no page)"
            listing.append(f"[{k}] report headings: {' > '.join(item['path']) or '(none)'}\n{context}"
                           f"passage:\n<<<\n{item['text']}\n>>>\ncited pages: {refs}")
            cited += [key for key in item["pages"] if key not in cited]
        page_text = "\n\n".join(f"--- {DOC_LABELS[d]}, page {p} ---\n{pages[d][p].text.strip()}" for d, p in cited) or "(none)"
        reply = judge("llm", f"further findings {b}/{len(groups)}",
                      prompt=ASSESS_PROMPT.format(outline=outline, items="\n\n".join(listing), pages=page_text),
                      output_schema=ASSESS_SCHEMA)
        by_id = {v["id"]: v for v in reply["verdicts"]}
        if set(by_id) != set(range(1, len(group) + 1)):
            raise ValueError(f"Judge returned verdicts for {sorted(by_id)}, expected 1..{len(group)}")
        for k, n in enumerate(group, 1):
            verdicts[n] = {"finding": by_id[k]["finding"], "supported": by_id[k]["supported"], "reason": by_id[k]["reason"]}
    return verdicts  # type: ignore[return-value]


def main() -> None:
    pages = load_pages(Path("assets/extracted_text"))
    if not OUTPUT.is_file():
        write({"reward": 0.0, "error": "audit_report.md is missing"})
        return
    report = OUTPUT.read_bytes().decode("utf-8", errors="replace")
    result = score_report(report, pages, confirm, lambda items, outline: assess(items, outline, pages))
    write({"reward": float(result.pop("score")), **result})


if __name__ == "__main__":
    main()
