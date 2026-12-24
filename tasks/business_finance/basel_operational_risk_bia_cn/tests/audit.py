"""Check the audit trail against the income statement and the capital submission."""

import math
import re
import unicodedata


SOURCES = (
    "operational_risk_events", "loss_event_categories", "business_line_mapping",
    "business_line_policy", "capital_calculation_params",
)
YEARS = ("2021", "2022", "2023")
STATEMENT_MILLIONS = {
    3: (2955, 3149, 104), 4: (2410, 2690, 1240), 5: (6390, 6880, 5960),
    6: (-3980, -4190, -4720), 7: (416, 438, 352), 8: (512, 531, 468),
    9: (-96, -93, -116), 10: (102, 8, -916), 11: (38, 26, -1436),
    12: (64, -18, 520), 13: (-21, -12, -598), 14: (7, -22, -14),
    15: (41, 47, 40), 16: (41, 47, 40), 17: (-2368, -2529, -3118),
    18: (-35, -38, -31), 19: (-1680, -1745, -1702), 20: (-92, -101, -97),
    21: (-620, -710, -1350), 22: (-33, -36, -35), 23: (587, 620, -3014),
    24: (23, 12, 70), 25: (23, 0, 70), 26: (-8, -15, -12),
    27: (602, 617, -2956), 28: (-140, -145, 730), 29: (462, 472, -2226),
}
COMPONENTS = (4, 7, 11, 13, 14)
ADJUSTED = (3, -12, -16)
NUMBER = re.compile(r"(?<![\w.])(?:[-+]\s*)?(?:\d+(?:\.\d+)?|\.\d+)(?:e[-+]?\d+)?%?")
YEAR_LINE = re.compile(
    r"^(?:(?:signed )?(?:gi|gross income)\s*)?(?:fy\s*)?(202[123])\b\s*"
    r"(?:(?:components?|subtotal|gross income|gi)\b\s*)?(?=[(:=|+\d-]|$)(.*)"
)
FIELDS = {
    "positive_gi_sum_cny": r"(?:positive\b.*?(?:sum|numerator)|numerator)\b",
    "average_annual_gi_cny": r"(?:average|mean)\b",
    "or_regulatory_capital_cny": r"(?:(?:or|operational[- ]risk|regulatory|bia)\s+)*capital\b",
    "number_of_years": r"(?:number of years|denominator)\b",
    "alpha_coefficient": r"(?:alpha|α)\b",
}


def amounts(text):
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"(?<=\d)([-+])", r" \1", text)
    for match in NUMBER.finditer(text):
        raw = re.sub(r"\s+", "", match.group())
        yield float(raw.rstrip("%")) / (100 if raw.endswith("%") else 1)


def statement_values(rows, year):
    column = YEARS.index(year)
    return [STATEMENT_MILLIONS[abs(row)][column] * (1 if row > 0 else -1) * 1_000_000 for row in rows]


ROW_TERM = re.compile(r"([+-]?)\s*r?\s*([0-9]{1,2})(?!\d)")
ROW_HEADER = re.compile(r"\bgi[ _]+rows\s*[:=]")
ROW_CAPTION = re.compile(
    r"^(?:(?:fy\s*)?2021\s*(?:[-–—]|to)\s*(?:fy\s*)?2023\s+)?"
    r"(?:gross income|gi)\s*[:=]\s*"
)
ROW_LABEL = re.compile(r"\(\s*([^\W\d_][^()]*)\)\s*")
ROW_REFERENCE = re.compile(r"\br\s*(\d{1,2})\b")


def descriptive(text):
    """Row numbers may be cited in a legend. An operator before one extends the formula."""
    # A hyphenated range in prose (R17-R22) is a reference, not a subtraction.
    text = re.sub(r"\br\d+[-/]r\d+\b", "", text)
    return bool(re.search(r"[^\W\d_]", ROW_REFERENCE.sub("", text))) and not (
        ROW_HEADER.search(text) or re.search(
            r"[+*×÷]|[-/]\s*(?:r\s*)?\d|=\s*[-+]?(?:r\s*)?\d|\b(?:plus|minus|add|subtract)\b", text
        )
    )


def row_exclusions(note):
    """Associate explicit exclusions with the row(s) described by that clause."""
    for clause in re.split(r"[;,]|\.\s+", note):
        if match := re.search(r"\bexclud(?:e|ed|es|ing)\b", clause):
            before, after = clause[:match.start()], clause[match.end():]
            if re.search(r"\bnot\s*$", before):
                continue
            # "R3 excludes R12" and "R12 is excluded from R3" name the same deduction.
            refs = ROW_REFERENCE.findall(before) if match[0] == "excluded" else []
            yield from map(int, refs or ROW_REFERENCE.findall(after))


def valid_rows(formula, expected):
    """Parse signed terms first. A delimited note may describe, but not extend, the sum."""
    remaining = ROW_CAPTION.sub("", formula.strip(), count=1)
    # Some logs list named rows first and give the actual signs separately.
    inventory = []
    excluded_rows = set()
    if legend := re.match(r"(.+?),\s*with signs\s*:\s*", remaining):
        for item in legend[1].split("+"):
            entry = re.fullmatch(r"(.+?)\s+r(\d{1,2})", item.strip())
            if not entry or not descriptive(entry[1]):
                return False
            inventory.append(int(entry[2]))
        remaining = remaining[legend.end():]
    rows = []
    while term := ROW_TERM.match(remaining):
        sign, number = term.groups()
        if rows and not sign:
            return False
        rows.append((-1 if sign == "-" else 1) * int(number))
        remaining = remaining[term.end():].lstrip()
        if label := ROW_LABEL.match(remaining):
            excluded_rows.update(row_exclusions(label[1]))
            if not descriptive(label[1]):
                return False
            remaining = remaining[label.end():]
    if len(rows) < 2 or excluded_rows.intersection(rows):
        return False
    if inventory and sorted(inventory) != sorted(map(abs, rows)):
        return False
    if remaining not in ("", ".", "。"):
        # Require a prose boundary, never discard unparsed arithmetic or another declaration.
        note = re.fullmatch(r"(?:[,.:。–—]|-\s+)\s*([^\W\d_].*)|\(([^\W\d_].*?)\)\.?", remaining)
        if not note:
            return False
        prose = note[1] or note[2]
        # A separately labelled exclusions list is not part of the signed sum.
        if excluded := re.fullmatch(r"excluded?\s*:\s*(.+)", prose):
            if not all(descriptive(label) for label in ROW_LABEL.findall(excluded[1])):
                return False
            note = ROW_LABEL.sub("", excluded[1])
            if re.search(r"[+*=×÷()-]|\b(?:add|plus|minus|subtract)\b", note):
                return False
            if any(int(row) in rows for row in ROW_REFERENCE.findall(note)):
                return False
        elif not descriptive(prose) or set(row_exclusions(prose)).intersection(rows):
            return False
    return all(abs(row) in STATEMENT_MILLIONS for row in rows) and all(
        sum(statement_values(rows, year)) == expected[year] for year in YEARS
    )


def allocation_rules(text):
    prose = re.sub(r"\b(?:" + "|".join(SOURCES) + r")(?:\.(?:xlsx|md))?\b", "", text).replace("_", " ")
    statements = re.split(r"\n\s*\n|[.;]\s+|\n\s*(?=(?:el|bl)\s*[:=])", prose)
    event_basis = r"\b(?:description\w*|narrative\w*|caus\w*|mechanism|conduct|loss type|event type|incident|facts)\b"
    assignment = r"\b(?:match\w*|classif\w*|assign\w*|map\w*|select\w*|cho\w*|based on|by|according to|us(?:e|ed|ing))\b|->|→"
    column_mapping = r"\bevent description(?: cn)?\s*(?:->|→)\s*definition\b"
    el = bool(re.search(column_mapping, prose)) or any(
        re.search(r"\b(?:el\d?|categor\w*)\b", statement) and re.search(event_basis, statement)
        and (re.search(assignment, statement) or re.search(r"\bel\s*[:=]", statement))
        for statement in statements
    )
    activity = r"\b(?:activity|activities|service|product)\b"
    department = r"\b(?:department|dept)\b"
    lower_priority = r"\s+(?:is\s+)?(?:secondary to|subordinate to|comes? after)\s+(?:the\s+)?"
    higher_priority = r"\s+(?:overrides?|takes? precedence over|comes? before)\s+(?:the\s+)?"
    if (re.search(activity + lower_priority + department, prose)
            or re.search(department + higher_priority + activity, prose)):
        return el, False
    orders = re.findall(r"\bbl\s*[:=]\s*([1-3])\s*(?:->|>|→)\s*([1-3])\s*(?:->|>|→)\s*([1-3])\b", prose)
    if orders:
        return el, all(order == ("1", "2", "3") for order in orders)
    prose = re.sub(department + lower_priority + activity, "activity then department", prose)
    for paragraph in re.split(r"\n\s*\n", prose):
        start = 0
        for pattern in (activity, department, r"\bbl5\b"):
            match = re.search(pattern, paragraph[start:])
            if not match:
                break
            start += match.end()
        else:
            return el, True
    return el, False


def bridge_terms(line):
    line = re.sub(r"\(exclude[^()=]*\)", "", line)
    line = re.sub(r"(?<=[\d)])\s+-\s+[a-z][a-z -]*?\(?(-?\d[\d,]*)\)?",
                  lambda match: " " + str(-float(match[1].replace(",", ""))), line)
    line = re.sub(r"-\s*\(\s*(-?[\d,.]+(?:e[-+]?\d+)?)\s*\)",
                  lambda match: " " + (match[1][1:] if match[1].startswith("-") else "-" + match[1]), line)
    line = re.sub(r"-\s*-\s*(?=\d)", "+", line)
    return list(amounts(line))


def annual_record(lines, index, year, body):
    """Keep each equality operand separate, including parenthesized cross-checks.

    A signed figure can occur on either side or between two calculations.
    Only join lines within this annual record, before splitting its equations.
    """
    parts = [body.strip().lstrip(":= ")]
    for offset in range(index + 1, len(lines)):
        line = lines[offset]
        if not line or YEAR_LINE.match(line) or any(
            re.match(pattern, line.replace("_", " ")) for pattern in FIELDS.values()
        ):
            break
        if not re.match(r"\(?\s*[+=-]", line):
            if "=" in parts[-1] or len(bridge_terms(parts[-1])) == 1:
                break
        parts.append(line)
    text = " ".join(parts)
    # Parenthetical label/value pairs name components, not whole-year equalities.
    text = re.sub(r"(^|[+-])\s*\([^()=]*[a-z][^()=]*=\s*([-+\d,.]+)\)", r"\1 (\2) ", text)
    text = re.sub(rf"\b(?:fy\s*)?{year}\b", "", text)
    return [bridge_terms(side) for side in text.split("=")]


def statement_bridge(terms, year):
    terms = sorted(value for value in terms if value != 0)
    return any(terms == sorted(statement_values(rows, year)) for rows in (COMPONENTS, ADJUSTED))


# Only the restricted, numeric BIA sum is parsed. In particular a comma
# between arguments is not a thousands separator in max(0, 123).
CNY = r"[+-]?\s*(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:e[-+]?\d+)?"
SUM_TERM = re.compile(rf"(?:max\s*\(\s*({CNY})\s*,\s*({CNY})\s*\)|({CNY}))")
SUM_SEPARATOR = re.compile(r"\s*\+\s*")
SUM_RESULT = re.compile(rf"\s*({CNY})\s*(?:cny|yuan)?\.?\s*")


def positive_formula(line, targets):
    """Read a sum of floored annual incomes, validating the signed inputs too."""
    def value(token):
        return float(re.sub(r"[\s,]", "", token))

    parts = re.split(r"[:=]", line)
    if len(parts) != 3 or not (result := SUM_RESULT.fullmatch(parts[-1])):
        return None
    expression = parts[1].strip()
    contributions = []
    incomes = [targets[year] for year in YEARS]
    pos = 0
    while term := SUM_TERM.match(expression, pos):
        left, right, literal = term.groups()
        if literal is not None:
            amount = value(literal)
        else:
            pair = [value(left), value(right)]
            if 0 not in pair:
                return None
            pair.remove(0)
            amount = pair[0]
        # A literal zero is the already-evaluated contribution. A max call
        # must cite a real annual income, even if a wrong loss would floor to zero.
        if literal is None or amount != 0:
            source = next((v for v in incomes if abs(v - amount) <= 100), None)
            if source is None:
                return None
            incomes.remove(source)
        contributions.append(amount if literal is not None else max(amount, 0))
        pos = term.end()
        if pos == len(expression):
            return [*contributions, value(result[1])]
        separator = SUM_SEPARATOR.match(expression, pos)
        if not separator:
            return None
        pos = separator.end()
    return None


def summary_record(line, records, targets, errors):
    if line.startswith("capital_calculation"):
        return
    line = line.replace("_", " ")
    field = next((name for name, pattern in FIELDS.items() if re.match(pattern, line)), None)
    if not field:
        return
    if re.search(r"\b(?:nan|inf(?:inity)?)\b", line):
        errors.append(f"invalid log result: {field}")
        return
    if field == "positive_gi_sum_cny" and re.search(r"\bmax\s*\(", line):
        values = positive_formula(line, targets)
        if values is None:
            errors.append("invalid positive-income formula")
            return
    else:
        line = re.sub(r"\([^()]*[a-z][^()]*\)", "", line)
        values = list(amounts(line.replace("x", " x ")))
    if not values:
        return
    records[field].append(values[-1])
    if field == "positive_gi_sum_cny" and len(values) > 1:
        contributions = sorted(value for value in values[:-1] if value != 0)
        positive = sorted(targets[year] for year in YEARS if targets[year] > 0)
        if len(contributions) != len(positive) or any(
            abs(amount - target) > 100 for amount, target in zip(contributions, positive)
        ):
            errors.append("inconsistent positive-income contributions")
    if field == "average_annual_gi_cny" and len(values) > 1:
        if len(values) != 3 or not re.search(r"[/÷]", line):
            errors.append("invalid average calculation")
        else:
            records["positive_gi_sum_cny"].append(values[0])
            records["number_of_years"].append(values[1])
    if field == "or_regulatory_capital_cny" and len(values) > 1:
        if len(values) != 3 or not re.search(r"[x×*]", line):
            errors.append("invalid capital calculation")
        else:
            factor, base = sorted(values[:2])
            records["alpha_coefficient"].append(factor)
            records["average_annual_gi_cny"].append(base)


def matches(value, target, field):
    absolute = 0 if field in ("number_of_years", "alpha_coefficient") else 100
    relative = 0 if field in YEARS else 0.001
    return math.isfinite(value) and abs(value - target) <= max(absolute, abs(target) * relative)


def reconciles(values):
    positive = sum(max(values[year], 0) for year in YEARS)
    average = values["positive_gi_sum_cny"] / values["number_of_years"]
    capital = values["average_annual_gi_cny"] * values["alpha_coefficient"]
    return all(matches(values[field], computed, field) for field, computed in (
        ("positive_gi_sum_cny", positive), ("average_annual_gi_cny", average),
        ("or_regulatory_capital_cny", capital),
    ))


def check_audit(text, expected, stated):
    text = unicodedata.normalize("NFKC", text).lower().replace("−", "-")
    errors = ["missing source: " + name for name in SOURCES if name not in text]
    el, bl = allocation_rules(text)
    if not el:
        errors.append("missing event-category rule")
    if not bl:
        errors.append("missing ordered business-line rules")

    # Semicolons inside row labels separate explanations, not log fields.
    lines = []
    for line in text.split("\n"):
        if ROW_HEADER.search(line):
            line = re.sub(r"\([^()]*\)", lambda m: m[0].replace(";", ","), line)
        lines.extend(re.sub(r"^[-*]\s+(?=[a-z])", "", part.strip()) for part in line.split(";"))
    targets = {**expected["gross_income_years"], **{field: expected[field] for field in FIELDS}}
    records = {field: [] for field in targets}
    bridged = set()
    for index, line in enumerate(lines):
        if formula := ROW_HEADER.search(line):
            expression = line[formula.end():]
            if index + 1 < len(lines) and re.match(r"[+-]\s*(?:r\s*)?\d", lines[index + 1]):
                errors.append("unexpected continuation of Income_Statement formula")
            if valid_rows(expression, targets):
                bridged.update(YEARS)
            else:
                errors.append("invalid Income_Statement row reconciliation")
        elif annual := YEAR_LINE.match(line):
            year, body = annual.groups()
            if contribution := re.search(r"\s*\((?:positive |bia |numerator )?contribution\b([^()]*)\)", body):
                values = list(amounts(contribution[1]))
                if len(values) != 1 or not matches(values[0], max(targets[year], 0), year):
                    errors.append(f"inconsistent contribution for {year}")
                body = body.replace(contribution[0], "")
            if re.search(r"\b(?:nan|inf(?:inity)?)\b", body):
                errors.append(f"invalid log result: {year}")
            for terms in annual_record(lines, index, year, body):
                if len(terms) == 1:
                    records[year].append(terms[0])
                elif terms:
                    if not matches(sum(terms), targets[year], year):
                        errors.append(f"inconsistent statement terms for {year}")
                    if statement_bridge(terms, year):
                        bridged.add(year)
        else:
            summary_record(line, records, targets, errors)

    for year in YEARS:
        if year not in bridged:
            errors.append(f"missing statement reconciliation for {year}")
    for field, target in targets.items():
        reported = stated.get(field, target)
        if field in YEARS and target < 0 and reported == 0:
            reported = target
        if not records[field]:
            errors.append(f"missing log result: {field}")
        elif not all(matches(value, target, field) and matches(value, reported, field)
                     for value in records[field]):
            errors.append(f"inconsistent log result: {field}")
    if not errors and not reconciles({field: values[0] for field, values in records.items()}):
        errors.append("log totals do not reconcile")
    if not errors and stated.keys() >= targets.keys() and not reconciles(stated):
        errors.append("JSON totals do not reconcile")
    return errors
