"""Reference solution: compute the eleven cases' fees from the staged BAC PDFs, live.

Nothing here is a fee constant. The ordinary schedule (doc_02) and the fast-procedure schedule
(doc_06) are read with PyMuPDF's table finder; the fast procedure's scope (article 3 of the
fast-procedure rules, doc_08) with pypdf; the summary-procedure, party, contract and split rules
of the implementation rules (doc_03), the guarantee rule of the operating guide (doc_07) and
doc_06's three-arbitrator note from the PDFs' text with PyMuPDF; the amounts and facts from
cases.json:

- the amount: the RMB amount; a USD amount times the case's Bank of China conversion rate
  (doc_03 II(v)); or, where the principal debt and guarantee-liability claims for it are
  brought together, the principal debt (doc_07 II(iii)1);
- ordinary cases: arbitrator remuneration A and institution fee B from the doc_02 bracket
  holding the amount (lower bound exclusive, upper inclusive), with the doc_02 caps;
  - summary procedure agreed, amount above RMB 5 million (doc_03 III(iii)): A is 60% of the
    ordinary A, at least RMB 39,200; B unchanged;
  - surcharges (doc_03 IV): per side, RMB 2,000 for each party beyond three when the case was
    accepted; for consolidated underlying contracts, RMB 1,000 for each beyond five up to 30 and
    RMB 2,000 for each beyond 30; guarantee-liability claims (doc_07 II(iii)1) RMB 2,000 each,
    and the higher of that and the other surcharges together is charged; a surcharge goes half
    to A, half to B (doc_03 IV(ii));
- settled before applying for arbitration and agreed to ask the BAC for an award on the
  settlement (doc_08 article 3): A and B from doc_06's bracket,
  each times the bracket's rate (doc_06 note 1, C = (A + B) x rate; the rate cell is merged
  over several brackets, which form a rate band); note 1's floor: a band's fee is at least the
  highest fee of the next lower band, its fee at its upper bound, so the larger of the two
  applies; a sole arbitrator unless agreed otherwise (article 7(1)), and an agreed
  three-arbitrator tribunal adds 50% to A (note 2);
- each component rounded half-up to cents, the total their sum.

usage: solve.py <task base directory>
"""

import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import fitz  # PyMuPDF
import pypdf

UNIT = {"万": Decimal(10_000), "亿": Decimal(100_000_000)}
WORDS = {w: n for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
FORMULA = re.compile(r"(\d+)元(?:加争议金额([\d.]+)([万亿])元以上部分的([\d.]+)%)?")
CENT = Decimal("0.01")


def squeeze(text: str | None) -> str:
    return re.sub(r"\s+", "", text or "")


def formulas(text: str) -> list[tuple[Decimal, Decimal, Decimal]]:
    """(base, threshold, rate) for each 'N 元[加争议金额 X 以上部分的 r%]' in a column's text."""
    out = []
    for base, amount, unit, rate in FORMULA.findall(text):
        threshold = Decimal(amount) * UNIT[unit] if amount else Decimal(0)
        out.append((Decimal(base), threshold, Decimal(rate) / 100 if rate else Decimal(0)))
    return out


def column_of(header: list[str], word: str) -> int:
    hits = [i for i, cell in enumerate(header) if word in squeeze(cell)]
    if len(hits) != 1:
        raise SystemExit(f"header has no single column for {word}: {header}")
    return hits[0]


def ordinary_schedule(pdf: Path):
    """doc_02: brackets [(lower, A formula, B formula)] in ascending order, and the caps."""
    page = fitz.open(pdf)[0]
    tables = page.find_tables().tables
    if len(tables) != 1:
        raise SystemExit(f"{pdf.name}: expected one table, found {len(tables)}")
    rows = tables[0].extract()
    header = rows[0]
    starts = sorted((column_of(header, w), w) for w in ("争议金额", "仲裁员报酬", "机构费用"))
    text = {w: "" for _, w in starts}
    for row in rows[1:]:
        for i, cell in enumerate(row):
            group = [w for start, w in starts if start <= i][-1]
            text[group] += squeeze(cell)
    arb, inst = formulas(text["仲裁员报酬"]), formulas(text["机构费用"])
    if len(arb) != len(inst) or len(arb) < 10:
        raise SystemExit(f"{pdf.name}: {len(arb)} arbitrator and {len(inst)} institution formulas")
    brackets = []
    for a, b in zip(arb, inst):
        if a[1] != b[1]:
            raise SystemExit(f"{pdf.name}: thresholds differ {a} {b}")
        brackets.append((a[1], a, b))
    # The amount column states each bracket's bounds ("25 万元至 50 万元（含 50 万元）"): its lower
    # ends must be the formulas' thresholds, its upper ends inclusive.
    bounds = [Decimal(x) * UNIT[u] for x, u, _, _ in
              re.findall(r"([\d.]+)([万亿])元至([\d.]+)([万亿])元（含", text["争议金额"])]
    if bounds != [lower for lower, _, _ in brackets[1:-1]]:
        raise SystemExit(f"{pdf.name}: bracket bounds {bounds} do not match the formulas")
    full = squeeze(page.get_text())
    cap = re.search(r"争议金额([\d.]+)亿元（含）以上时，机构费用封顶为([\d.]+)万元；"
                    r"争议金额([\d.]+)亿元（含）以上时，仲裁员报酬封顶为([\d.]+)万元", full)
    if not cap:
        raise SystemExit(f"{pdf.name}: no cap sentence")
    caps = {"inst": (Decimal(cap[1]) * UNIT["亿"], Decimal(cap[2]) * UNIT["万"]),
            "arb": (Decimal(cap[3]) * UNIT["亿"], Decimal(cap[4]) * UNIT["万"])}
    return brackets, caps


def fast_schedule(pdf: Path):
    """doc_06: [(lower, A formula, B formula, rate, band lower)] ascending.

    The table lists brackets from high to low; a rate cell starts a rate band and is merged
    down over the band's brackets, so each bracket takes the rate above it. Each bracket also
    carries its band's lower bound, the upper bound (inclusive) of the next lower band.
    """
    doc = fitz.open(pdf)
    rows = [row for page in doc for table in page.find_tables().tables for row in table.extract()]
    header = next(r for r in rows if any("仲裁员报酬计算基数" in squeeze(c) for c in r))
    a_col, b_col = column_of(header, "仲裁员报酬"), column_of(header, "机构费用")
    c_col = column_of(header, "收费金额")
    out, rate, band = [], None, -1
    for row in rows:
        a = formulas(squeeze(row[a_col])) if len(row) > c_col else []
        if len(a) != 1:
            continue
        b = formulas(squeeze(row[b_col]))
        cell = re.fullmatch(r"(\d+)%", squeeze(row[c_col]))
        if cell:
            rate, band = Decimal(cell[1]) / 100, band + 1
        if rate is None or len(b) != 1:
            raise SystemExit(f"{pdf.name}: unreadable row {row}")
        out.append((a[0][1], a[0], b[0], rate, band))
    lowest: dict[int, Decimal] = {}
    for lower, *_, band in out:
        lowest[band] = min(lowest.get(band, lower), lower)
    return sorted(((lo, a, b, r, lowest[band]) for lo, a, b, r, band in out), key=lambda r: r[0])


def scope_article(pdf: Path) -> str:
    """Article 3 (scope) of the fast-procedure rules, read with pypdf."""
    text = squeeze("".join(p.extract_text() or "" for p in pypdf.PdfReader(pdf).pages))
    text = re.sub(r"—\d+—", "", text)  # page numbers inside the article
    hit = re.search(r"第三条适用范围(申请仲裁前.*?适用本规则。)", text)
    if not hit:
        raise SystemExit(f"{pdf.name}: no scope article")
    return hit[1]


def page_text(pdf: Path) -> str:
    """The PDF's text, whitespace and page numbers ("-3-") removed."""
    return re.sub(r"-\d+-", "", squeeze("".join(page.get_text() for page in fitz.open(pdf))))


def rule(text: str, pattern: str, name: str) -> re.Match:
    hit = re.search(pattern, text)
    if not hit:
        raise SystemExit(f"no {name} rule")
    return hit


def surcharge_rules(doc_03: Path, doc_07: Path, doc_06: Path) -> dict:
    """The summary-procedure, surcharge, guarantee and three-arbitrator figures, from the text."""
    rules3, rules7, rules6 = page_text(doc_03), page_text(doc_07), page_text(doc_06)
    summary = rule(rules3, r"争议金额超过(\d+)万元，当事人约定或者同意适用简易程序的，按照适用普通程序"
                           r"应当收取的仲裁员报酬的(\d+)%收取仲裁员报酬，但最低不低于(\d+)元；机构费用"
                           r"按照普通程序的标准正常收取", "summary-procedure")
    split = rule(rules3, r"加收的仲裁费用中仲裁员报酬和机构费用各占(\d+)%", "surcharge split")
    parties = rule(rules3, r"任意一方当事人的数量超过(\d+)个的，每超过一个，加收仲裁费用(\d+)元，"
                           r"各方加收的仲裁费用应分别计算", "party")
    free = rule(rules3, r"基础合同的数量为(\d+)份以内（含\d+份）的，不加收仲裁费用", "contract allowance")
    per = rule(rules3, r"基础合同的数量超过\d+份的，每超过一份，加收仲裁费用(\d+)元", "contract rate")
    many = rule(rules3, r"本会同意合并立案的，对(\d+)份以内（含\d+份）的部分，按照第1项第（2）目的规定执行;"
                        r"超过\d+份的部分，每超过一份，加收仲裁费用(\d+)元", "contracts beyond 30")
    rule(rules7, r"既请求主债务人承担主债务，又请求担保人承担担保责任的，以主债务的金额作为争议金额",
         "guarantee amount")
    guarantee = rule(rules7, r"每请求一项担保责任，收取仲裁费用(\d+)元", "guarantee")
    rule(rules7, r"二者择高值收取", "guarantee-or-surcharge")
    three = rule(rules6, r"当事人约定由三名仲裁员组成仲裁庭的，仲裁员报酬加收(\d+)%", "three-arbitrator")
    rule(rules3, r"以外币为货币单位的，以提起仲裁申请当日中国银行外汇牌价公布的中行折算价为基准", "currency")
    return {
        "summary": (Decimal(summary[1]) * UNIT["万"], Decimal(summary[2]) / 100, Decimal(summary[3])),
        "split": Decimal(split[1]) / 100,
        "parties": (int(parties[1]), Decimal(parties[2])),
        "contracts": (int(free[1]), Decimal(per[1]), int(many[1]), Decimal(many[2])),
        "guarantee": Decimal(guarantee[1]),
        "three": Decimal(three[1]) / 100,
    }


def count(text: str, noun: str) -> int:
    """'two claimants' -> 2; 34 underlying contracts -> 34; absent -> 0."""
    hit = re.search(rf"\b(\d+|{'|'.join(WORDS)})\s+{noun}", text, re.I)
    if not hit:
        return 0
    word = hit[1].lower()
    return int(word) if word.isdigit() else WORDS[word]


def pick(brackets, amount):
    """The bracket holding amount: lower bound exclusive, upper bound (the next lower) inclusive."""
    chosen = brackets[0]
    for bracket in brackets[1:]:
        if amount > bracket[0]:
            chosen = bracket
    return chosen


def value(formula, amount):
    base, threshold, rate = formula
    return base + (amount - threshold) * rate if rate else base


def cents(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def main(base: Path) -> None:
    inp = base / "input"
    manifest = {d["document_id"]: inp / d["relative_path"]
                for d in json.loads((inp / "document_manifest.json").read_text())["documents"]}
    ordinary, caps = ordinary_schedule(manifest["doc_02"])
    fast = fast_schedule(manifest["doc_06"])
    if [(f[0], f[1], f[2]) for f in fast] != ordinary:
        raise SystemExit("doc_06's bases differ from doc_02's schedule")
    scope = scope_article(manifest["doc_08"])
    if "达成和解协议或者调解协议" not in scope or "约定向本会申请根据和解协议或者调解协议的内容" not in scope:
        raise SystemExit(f"unexpected scope article: {scope}")
    rules = surcharge_rules(manifest["doc_03"], manifest["doc_07"], manifest["doc_06"])

    def bases(amount, table):
        bracket = pick(table, amount)
        a, b = value(bracket[1], amount), value(bracket[2], amount)
        if amount >= caps["arb"][0]:
            a = min(a, caps["arb"][1])
        if amount >= caps["inst"][0]:
            b = min(b, caps["inst"][1])
        return bracket, a, b

    def fast_fee(amount):
        """doc_06: (A x rate, B x rate) of amount's bracket, or note 1's floor where it is higher.

        Listed from high to low, a band's fee is at least the highest fee of the next lower band.
        Within a band the fee rises with the amount, so that highest fee is the lower band's fee
        at its upper bound, this band's lower bound, itself floored the same way. Where the floor
        is higher the case pays that fee, with its components. Returns the bracket, the two
        components and the bound whose fee was taken (None when the bracket's own fee stands).
        """
        bracket, a, b = bases(amount, fast)
        a, b = a * bracket[3], b * bracket[3]
        top = bracket[4]
        if top > fast[0][0]:  # there is a lower band
            _, fa, fb, _ = fast_fee(top)
            if fa + fb > a + b:
                return bracket, fa, fb, top
        return bracket, a, b, None

    def surcharge(facts: str) -> tuple[Decimal, list[str]]:
        """doc_03 IV(iii) and (v), doc_07 II(iii)1: the surcharge the facts call for."""
        beyond, per_party = rules["parties"]
        free, per_contract, many, per_extra = rules["contracts"]
        parties = sum(max(0, count(facts, side) - beyond) * per_party
                      for side in (r"claimants?\b", r"respondents?\b"))
        contracts = count(facts, "underlying contracts")
        if contracts > many:
            if not re.search(r"BAC agreed to accept", facts):
                raise SystemExit(f"more than {many} contracts without the BAC's consent: {facts}")
            by_contract = (many - free) * per_contract + (contracts - many) * per_extra
        else:
            by_contract = max(0, contracts - free) * per_contract
        why = [f"parties {parties}", f"contracts {by_contract}"]
        total = parties + by_contract
        claims = count(facts, "guarantee-liability claims")
        if claims:
            total = max(total, claims * rules["guarantee"])
            why.append(f"guarantee claims {claims * rules['guarantee']}, the higher charged")
        return total, why

    results = []
    for case in json.loads((inp / "cases.json").read_text())["cases"]:
        condition = case.get("special_condition") or ""
        amount_note = ""
        if case.get("amount_in_dispute_rmb") is not None:
            amount = Decimal(case["amount_in_dispute_rmb"])
        elif count(condition, "guarantee-liability claims"):
            principal = rule(condition, r"principal debt of RMB ([\d,]+\.\d+)", "principal debt")[1]
            amount = Decimal(principal.replace(",", ""))
            amount_note = f"principal debt RMB {amount:.2f} is the amount in dispute (doc_07 II(iii)1); "
        else:
            usd = Decimal(case["amount_in_dispute_usd"])
            rate = Decimal(rule(condition, r"中行折算价.*?RMB ([\d.]+) per US dollar", "conversion rate")[1])
            amount = usd * rate
            amount_note = f"USD {usd} x {rate} (doc_03 II(v)) = RMB {amount:.2f}; "
        settled_first = re.search(r"settlement agreement", condition, re.I) and \
            re.search(r"before applying for arbitration", condition, re.I) and \
            re.search(r"agreed to ask the BAC to make an award", condition, re.I)
        three = re.search(r"three arbitrators", condition, re.I)
        if settled_first:
            bracket, a, b, floored_at = fast_fee(amount)
            rate = bracket[3]
            note = (f"Fast procedure (doc_08 art. 3: settled before applying, award on it agreed); "
                    f"doc_06 bracket from {bracket[0]}: (A + B) x {rate:.0%}")
            if floored_at is not None:
                note += f"; note 1 floor: the next lower band's fee at {floored_at}"
            if three:
                a *= 1 + rules["three"]
                note += f"; three arbitrators agreed: A + {rules['three']:.0%} (note 2)"
            else:
                note += ", sole arbitrator (art. 7)"
        else:
            bracket, a, b = bases(amount, ordinary)
            note = f"Ordinary schedule doc_02, bracket from {bracket[0]}"
            threshold, share, minimum = rules["summary"]
            if re.search(r"summary procedure", condition, re.I) and amount > threshold:
                a = max(a * share, minimum)
                note += f"; summary procedure: A = max({share:.0%} of A, {minimum})"
            extra, why = surcharge(condition)
            if extra:
                a += extra * rules["split"]
                b += extra * (1 - rules["split"])
                note += f"; surcharge {extra} ({', '.join(why)}), half to each component"
        arb, inst = cents(a), cents(b)
        note = amount_note + note
        results.append({
            "case_id": case["case_id"],
            "amount_in_dispute_rmb": f"{amount:.2f}",
            "institution_fee_rmb": f"{inst:.2f}",
            "arbitrator_remuneration_rmb": f"{arb:.2f}",
            "total_fee_rmb": f"{inst + arb:.2f}",
            "notes": note,
        })
    out = base / "output" / "arbitration_fee_results.json"
    out.write_text(json.dumps({"cases": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out.read_text())


if __name__ == "__main__":
    main(Path(sys.argv[1]))
