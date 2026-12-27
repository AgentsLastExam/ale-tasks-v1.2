#!/usr/bin/env bash
# The reference solution, done as an agent would: check the tools a normal route uses, read the
# staged source files (DOCX and XLSX through zipfile and openpyxl), find the provision that
# answers each question, confirm that no staged document gives a fee amount, read the structured
# answers off the rules (the consolidated funding fields, the high-frequency threshold, the list of
# additional high-frequency items), and write research_answers.json with each provision as the
# excerpt.
set -euo pipefail
base=/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base
for tool in python3 rg jq unzip file grep sed; do command -v "$tool" >/dev/null || { echo "missing $tool" >&2; exit 1; }; done
python3 --version
echo "threads: OMP=${OMP_NUM_THREADS:-unset} MKL=${MKL_NUM_THREADS:-unset} OPENBLAS=${OPENBLAS_NUM_THREADS:-unset}"
python3 - "$base" <<'PY'
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import openpyxl

base = Path(sys.argv[1])
inp = base / "input"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
manifest = {e["doc_id"]: e for e in json.loads((inp / "document_manifest.json").read_text(encoding="utf-8"))}
keys = json.loads((inp / "output_contract.json").read_text(encoding="utf-8"))["required_top_level_keys"]


def paragraphs(doc_id):
    path = inp / manifest[doc_id]["staged_source_path"]
    root = ET.fromstring(zipfile.ZipFile(path).read("word/document.xml"))
    return ["".join(t.text or "" for t in p.iter(W + "t")).strip() for p in root.iter(W + "p")]


def one(found, what):
    assert len(found) == 1, (what, found)
    return found[0]


# The reporting form names the leverage field and points to the instructions.
book = openpyxl.load_workbook(inp / manifest["doc_01"]["staged_source_path"])
header = [c.value for c in book.active[6]]
assert any(v and v.startswith("杠杆资金规模") for v in header), header

# Q1: the 填报说明's consolidation rule for accounts under one identity number.
q1 = one([p for p in paragraphs("doc_02") if "同一证件号码" in p and "杠杆资金规模" in p and "已在其他联交所参与者报告" in p],
         "consolidation rule")
lei = one([p for p in paragraphs("doc_02") if "LEI" in p], "LEI rule")
assert "证件号码" in lei and "集中填报资金信息" in lei
# The funding fields the rule lists in parentheses; 1-3's field 10 lists the same ones, and they
# are the form's columns that its sample row fills with 已在其他联交所参与者报告.
fields = re.search(r"账户资金信息相关字段（包括(.+?)）", q1).group(1).split("、")
field10 = one([p for p in paragraphs("doc_03") if "若该字段填写“是”" in p and "（包括" in p], "1-3 field 10")
assert re.search(r"（包括(.+?)）", field10).group(1).split("、") == fields
sample = [row for row in book.active.iter_rows(values_only=True) if "已在其他联交所参与者报告" in row]
assert sample and [header[i] for i, v in enumerate(sample[0]) if v == "已在其他联交所参与者报告"] == [
    h for h in header if h and re.sub(r"（.*）$", "", h) in fields], (fields, header)
assert len(fields) == 8, fields

# Q2: the only provision naming 流量费 and 撤单费; no document gives an amount.
fee = [p for d in manifest if d != "doc_01" for p in paragraphs(d) if "流量费" in p]
q2 = one(fee, "fee provision")
assert "另行规定" in q2
for path in sorted((inp / "extracted_text").glob("*.txt")):
    for line in path.read_text(encoding="utf-8").splitlines():
        if re.search(r"流量费|撤单费", line):
            assert not re.search(r"\d+(\.\d+)?\s*(元|%|‰|厘)", line), (path.name, line)

# Q2's structured answers: the 实施细则's day threshold for one account, and the items the 报告指引
# makes a high-frequency Northbound investor report besides its ordinary information (Article 7).
threshold = one([int(m.group(1)) for p in paragraphs("doc_08")
                 for m in [re.match(r"（二）单个账户单日申报、撤单的最高笔数达到(\d+)笔以上", p)] if m], "Article 33(2)")
team_daily_orders = 20001  # "more than 20,000 orders a day" from one account
guide = paragraphs("doc_09")
start = one([i for i, p in enumerate(guide) if p.startswith("第七条")], "Article 7")
items = []
for p in guide[start + 1:]:
    m = re.match(r"（[一二三四五六七八九十]+）(.+?)[；。]?$", p)
    if not m:
        break
    items.append(m.group(1))
rules = paragraphs("doc_08")
art34 = one([i for i, p in enumerate(rules) if p.startswith("第三十四条")], "Article 34")
assert [re.sub(r"^（.+?）|[；。]$", "", p) for p in rules[art34 + 1:art34 + 1 + len(items)]] == items
assert len(items) == 4, items

# Q3: the 填报注意事项's reporting-language rule.
q3 = one([p for p in paragraphs("doc_03") if "程序化交易软件名称" in p and "英文" in p], "language rule")
assert "简体中文" in q3

answers = {
    "q1_multi_broker_reporting": {
        "conclusion": "No",
        "citation_document": manifest["doc_02"]["citation_aliases"][0],
        "evidence_snippet": q1,
        "single_broker_fields": fields,
        "answer_text": "No. An institutional investor whose accounts at several SEHK participants are opened under "
                       "the same identity number (for an institution, its LEI) may choose one participant and fill in "
                       "the funding fields, including 杠杆资金规模, on an aggregated basis; its accounts at the other "
                       "brokers enter 已在其他联交所参与者报告 instead of repeating them, while the non-funding fields "
                       "are still completed for each account.",
    },
    "q2_hft_cost_calculation": {
        "conclusion": "Unknown",
        "citation_document": manifest["doc_08"]["citation_aliases"][0],
        "evidence_snippet": q2,
        "is_high_frequency": team_daily_orders >= threshold,
        "additional_report_items": items,
        "answer_text": "Unknown. Article 37 lets the SSE charge high-frequency traders differentiated fees, adding "
                       "flow fees and cancellation fees by the number and frequency of orders and cancellations, but "
                       "says the specific fee standards will be prescribed separately. No staged document gives an "
                       "amount, so the fees for a team above 20,000 daily orders cannot be determined from them, "
                       "although its account's order count meets the 20,000-a-day high-frequency threshold.",
    },
    "q3_software_naming": {
        "conclusion": "No",
        "citation_document": manifest["doc_03"]["citation_aliases"][0],
        "evidence_snippet": q3,
        "answer_text": "No. The filing notes make Simplified Chinese the reporting language in principle and allow "
                       "English for fields such as the programmatic trading software name when a uniform Chinese "
                       "name is hard to settle. That exception covers English only, so the firm cannot report "
                       "Système de Négociation Rapide, a French name, on its own; it needs a Chinese or English name.",
    },
}
assert list(answers) == keys
out = base / "output" / "research_answers.json"
out.write_text(json.dumps(answers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("wrote", out)
PY
