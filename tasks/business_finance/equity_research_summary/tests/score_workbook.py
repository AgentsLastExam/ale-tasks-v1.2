"""Layout-agnostic workbook scorer for business_finance/equity_research_summary.

Finds labels and section headers by scanning the worksheet instead of
requiring fixed cell coordinates. This allows the agent to use any layout.

Ported from v1.1 (rdi-berkeley/agents-last-exam 2e91edd, scripts/score_workbook.py); the 43
checks retain equal weights: the report sheet, 6 section headers (text, bold,
non-white fill), 10 exact FY2023 values, 14 formulas (recomputed from
the workbook's own operand cells in 49 perturbed input sets) and 12 market and valuation values.
Changes:

- Market and valuation values (audit F1). v1.1 accepted any finite number. Each now has to match
  a TSLA value that the staged Yahoo Finance pages (input/yahoo_snapshot/, captured 2026-10-27
  about 03:58 UTC) give for that field, within half the last digit they display it with. The sets
  are tests/assets/reference_manifest.json's "live_values"; check_live_sets() below holds the
  same list and the verifier refuses a manifest that differs from it. "visible" means shown in
  the page text; "embedded" means only in the data the page embeds (its sveltekit JSON).

  Current Price ($)        391.62 +-0.005    visible: "At close: October 26 at 4:00:00 PM EDT"
                           392.77 +-0.005    visible: "Overnight: 11:58:26 PM EDT"
                           392.68 +-0.005    embedded: statistics page, overnight/full-day price
                           393.2086 +-0.005  embedded: postMarketPrice (fmt 393.21)
  Market Cap ($B)          1548 +-0.5        visible: quote page "Market Cap (intraday) 1.548T";
                                             embedded raw 1,547,968,184,320
                           1550 +-5          embedded: the same raw value formatted "1.55T"
                           1470 +-5          visible: statistics table, Current column, "1.47T"
                                             (raw 1,471,285,217,550)
  Shares Outstanding (B)   3.95 +-0.005      visible: statistics "Shares Outstanding 3.95B";
                                             embedded 3,952,730,153 ("3.953B")
  52-Week High ($)         498.83 +-0.005    visible: "52 Week Range 297.38 - 498.83", statistics
  52-Week Low ($)          297.38 +-0.005    visible: as above
  Trailing P/E             409.03 +-0.005    visible: statistics table, Current (raw 409.032967)
                           407.94 +-0.005    visible: quote page "PE Ratio (TTM)" (raw 407.9375)
  Forward P/E              132.94 +-0.005    visible: statistics table, Current (raw 132.935714)
                           179.24342 +-0.005 embedded: summaryDetail.forwardPE (fmt 179.24)
                           179.62901 +-0.005 embedded: defaultKeyStatistics.forwardPE (fmt 179.63)
  PEG Ratio                36.69 +-0.005     visible: statistics "PEG Ratio (current)", Current
                           3.8 +-0.005       embedded: defaultKeyStatistics.pegRatio (fmt 3.80)
  Price / Sales            12.72 +-0.005     visible: statistics table, Current (raw 12.722398)
                           14.946106 +-0.005 embedded: priceToSalesTrailing12Months (fmt 14.95)
  Price / Book             16.48 +-0.005     visible: statistics table, Current (raw 16.477448)
                           17.337524 +-0.005 embedded: defaultKeyStatistics.priceToBook (17.34)
  EV / Revenue             13.93 +-0.005     visible: statistics table, Current (raw 13.933709)
                           14.674 +-0.005    embedded: enterpriseToRevenue (fmt 14.67)
  EV / EBITDA              151.65 +-0.005    visible: statistics table, Current (raw 151.651347)
                           154.483 +-0.005   embedded: enterpriseToEbitda (fmt 154.48)

  Not accepted, though on the pages: previous close 372.22, open 383.97, pre-market 383.80 (from
  before the October 26 open), bid 395.10 and ask 395.50, the day's range, the 1-year target
  409.27, moving averages, the chart meta's one-decimal 392.8, the five quarterly columns of the
  statistics table, enterprise value, float 2.82B, and every other ticker's data. Implied shares
  outstanding is also 3,952,730,153 on these pages, so it reads the same as shares outstanding.
  Values are in the unit the label names ($B, billions); 1548000 ($mm) is wrong. A formula in a
  market cell is not a value the pages give, as in v1.1 ("actual numeric values"). The dashboard
  formulas still use the workbook's own cells, so a wrong market value costs only its own check.

- Formulas (audit F4). Each check now stands alone: a formula the evaluator cannot assess fails that
  check instead of aborting the whole evaluation, and is never credited from the value the file
  declares for it (an agent can write any cached value). The evaluator covers every function the
  formulas library implements and defined names (formula_evaluator.py). ROUND, ROUNDUP, ROUNDDOWN
  or TRUNC inside IFERROR, IFNA or the selected IF branch is treated like an outer ROUND.
- Labels: use either neighbor, outside any merged span. Prefer the right for ambiguous ties.
- Section headers: the styled cell must not itself be one of the 43 fields' labels, so a bold,
  filled "Free Cash Flow" label is not the "Cash Flow" header; v1.1 counted it.
- The sheet check covers the TSLA name and one readable, organized report page.
  Support tabs are allowed, but not a second report. Financial credit stays independent.
- Fills (audit F4): a gradient fill counts as a coloured fill when any of its colour stops is not
  white; v1.1 raised on gradient fills.
- A workbook that cannot be read, or that exceeds v1.1's limits (2,000 archive entries, 64 MB
  unpacked, 200,000 cells in the sheet's extent), scores 0 instead of raising.
"""

from __future__ import annotations

import argparse
import base64
import colorsys
import hashlib
import json
import math
import random
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass, field
from decimal import ROUND_DOWN, ROUND_HALF_UP, ROUND_UP, Decimal, InvalidOperation
from io import BytesIO
from typing import Any
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.cell import Cell
from openpyxl.formula import Tokenizer
from openpyxl.styles.colors import COLOR_INDEX
from openpyxl.styles.fills import GradientFill
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.writer.theme import theme_xml

if __package__:
    from .formula_evaluator import FormulaCalculationError, FormulaEvaluationError, FormulaEvaluator, text_number
    from .print_layout import assess_print
else:
    from formula_evaluator import FormulaCalculationError, FormulaEvaluationError, FormulaEvaluator, text_number
    from print_layout import assess_print


@dataclass
class WorkbookScoreResult:
    score: float
    passed: bool
    reasons: list[str]
    checks_passed: int = 0
    checks_total: int = 43
    groups: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    layout: dict[str, Any] = field(default_factory=dict)


FORMULA_RULES = {
    "Gross Profit": ("difference", "Total Revenue", "Cost of Revenue"),
    "Gross Margin %": ("ratio", "Gross Profit", "Total Revenue"),
    "Operating Income": ("difference", "Gross Profit", "Operating Expenses"),
    "Operating Margin %": ("ratio", "Operating Income", "Total Revenue"),
    "Net Margin %": ("ratio", "Net Income", "Total Revenue"),
    "Total Equity": ("difference", "Total Assets", "Total Liabilities"),
    "Debt / Equity": ("ratio", "Total Debt", "Total Equity"),
    "Free Cash Flow": ("difference", "Operating Cash Flow", "Capital Expenditures"),
    "FCF Margin %": ("ratio", "Free Cash Flow", "Total Revenue"),
    "Market Cap / Revenue": ("billions_to_millions_ratio", "Market Cap ($B)", "Total Revenue"),
    "Trailing P/E (x)": ("copy", "Trailing P/E"),
    "ROE": ("ratio", "Net Income", "Total Equity"),
    "Free Cash Flow Yield": ("ratio_to_billions", "Free Cash Flow", "Market Cap ($B)"),
    "Debt / Total Assets": ("ratio", "Total Debt", "Total Assets"),
}

# The accepted market and valuation values, (value, tolerance), as the docstring lists them.
LIVE_SETS = {
    "Current Price ($)": [(391.62, 0.005), (392.77, 0.005), (392.68, 0.005), (393.2086, 0.005)],
    "Market Cap ($B)": [(1548.0, 0.5), (1550.0, 5.0), (1470.0, 5.0)],
    "Shares Outstanding (B)": [(3.95, 0.005)],
    "52-Week High ($)": [(498.83, 0.005)],
    "52-Week Low ($)": [(297.38, 0.005)],
    "Trailing P/E": [(409.03, 0.005), (407.94, 0.005)],
    "Forward P/E": [(132.94, 0.005), (179.24342, 0.005), (179.62901, 0.005)],
    "PEG Ratio": [(36.69, 0.005), (3.8, 0.005)],
    "Price / Sales": [(12.72, 0.005), (14.946106, 0.005)],
    "Price / Book": [(16.48, 0.005), (17.337524, 0.005)],
    "EV / Revenue": [(13.93, 0.005), (14.674, 0.005)],
    "EV / EBITDA": [(151.65, 0.005), (154.483, 0.005)],
}

# Allowance for the binary representation of a value on a tolerance boundary (1548.5).
_BOUNDARY = 1e-9


def check_live_sets(manifest: dict[str, Any]) -> None:
    """Refuse a manifest whose accepted values differ from LIVE_SETS (this docstring's list)."""
    given = {
        label: sorted((float(item["value"]), float(item["tolerance"])) for item in items)
        for label, items in manifest.get("live_values", {}).items()
    }
    expected = {label: sorted(items) for label, items in LIVE_SETS.items()}
    if given != expected or list(manifest.get("live_labels", [])) != list(LIVE_SETS):
        raise ValueError("reference manifest live values differ from score_workbook.LIVE_SETS")


def _expected_formula_value(label: str, values: dict[str, float]) -> float:
    operation, *operands = FORMULA_RULES[label]
    first = values[operands[0]]
    if operation == "copy":
        return first
    second = values[operands[1]]
    if operation == "difference":
        return first - second
    if operation == "ratio":
        return first / second
    if operation == "billions_to_millions_ratio":
        return first * 1000 / second
    if operation == "ratio_to_billions":
        return first / (second * 1000)
    raise ValueError(f"Unknown formula operation: {operation}")


def _unwrap_guards(formula, evaluate):
    """Inspect rounding on the branch used on these inputs, not on the fallback."""
    while True:
        try:
            tokens = Tokenizer(formula).items
        except Exception as error:
            raise FormulaEvaluationError("Cannot parse formula") from error
        if not tokens or tokens[0].type != "FUNC" or tokens[0].subtype != "OPEN":
            return formula
        name = tokens[0].value[:-1].upper().removeprefix("_XLFN.")
        if name not in {"IF", "IFERROR", "IFNA"}:
            return formula
        depth = 0
        edges = [0]
        for index, token in enumerate(tokens):
            if token.subtype == "OPEN":
                depth += 1
            elif token.subtype == "CLOSE":
                depth -= 1
                if depth == 0 and index != len(tokens) - 1:
                    return formula
            elif token.type == "SEP" and token.subtype == "ARG" and depth == 1:
                edges.append(index)
        if len(edges) < 2:
            return formula
        edges.append(len(tokens) - 1)
        args = ["".join(token.value for token in tokens[start+1:end]).strip()
                for start, end in zip(edges, edges[1:])]
        if name == "IF":
            if evaluate is None or not re.search(r"\b(?:ROUND|ROUNDUP|ROUNDDOWN|TRUNC)\s*\(", formula, re.I):
                return formula
            branch = 1 if evaluate(f"IF({args[0]},1,0)") else 2
            if branch >= len(args):
                return formula
            formula = "=" + args[branch]
        else:
            formula = "=" + args[0]


def _rounded_expected(formula: str, expected: float, evaluate=None) -> tuple[float, str | None]:
    formula = _unwrap_guards(formula, evaluate)
    match = re.fullmatch(
        r"\s*=\s*(ROUND|ROUNDUP|ROUNDDOWN|TRUNC)\s*\(.+,\s*([+-]?\d+(?:\.0+)?)\s*\)\s*",
        formula,
        re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return expected, None
    try:
        tokens = Tokenizer(formula).items
    except Exception as error:
        raise FormulaEvaluationError("Cannot parse rounded formula") from error
    depth = 0
    separator = None
    for index, token in enumerate(tokens):
        if token.subtype == "OPEN":
            depth += 1
        elif token.subtype == "CLOSE":
            depth -= 1
            if depth == 0 and index != len(tokens) - 1:
                return expected, None
        elif token.type == "SEP" and token.subtype == "ARG" and depth == 1:
            separator = index
    operation, places = match.groups()
    places = int(float(places))
    if not -20 <= places <= 20:
        raise FormulaEvaluationError("Rounding precision is outside the supported range")
    mode = {
        "ROUND": ROUND_HALF_UP,
        "ROUNDUP": ROUND_UP,
        "ROUNDDOWN": ROUND_DOWN,
        "TRUNC": ROUND_DOWN,
    }
    try:
        result = Decimal(str(expected)).quantize(
            Decimal(1).scaleb(-places), rounding=mode[operation.upper()]
        )
        single_round = (
            len(
                re.findall(
                    r"\b(?:ROUND|ROUNDUP|ROUNDDOWN|TRUNC|MROUND|CEILING|FLOOR)\s*\(",
                    formula,
                    re.IGNORECASE,
                )
            )
            == 1
        )
        expression = (
            "".join(token.value for token in tokens[1:separator]).strip()
            if single_round and separator
            else None
        )
        return float(result), expression
    except InvalidOperation as error:
        raise FormulaEvaluationError("Cannot assess rounded formula") from error


def _parse_numeric(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        result = float(value)
        return result if math.isfinite(result) else None
    if isinstance(value, str):
        return text_number(value)
    return None


def _color_rgb(color, workbook) -> str | None:
    if color is None:
        return None
    if color.type == "rgb":
        value = color.rgb
    elif color.type == "indexed":
        index = color.indexed
        palette = workbook._colors or COLOR_INDEX
        value = palette[index] if isinstance(index, int) and 0 <= index < len(palette) else None
    elif color.type == "theme":
        theme_order = (
            "lt1",
            "dk1",
            "lt2",
            "dk2",
            "accent1",
            "accent2",
            "accent3",
            "accent4",
            "accent5",
            "accent6",
            "hlink",
            "folHlink",
        )
        index = color.theme
        if not isinstance(index, int) or not 0 <= index < len(theme_order):
            return None
        namespace = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        root = ElementTree.fromstring(workbook.loaded_theme or theme_xml)
        entry = root.find(f".//a:clrScheme/a:{theme_order[index]}", namespace)
        node = next(iter(entry), None) if entry is not None else None
        value = (node.get("lastClr") or node.get("val")) if node is not None else None
    else:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})", value):
        return None
    rgb = value[-6:].upper()
    if color.tint:
        channels = [int(rgb[offset : offset + 2], 16) / 255 for offset in (0, 2, 4)]
        hue, lightness, saturation = colorsys.rgb_to_hls(*channels)
        lightness = (
            lightness * (1 + color.tint)
            if color.tint < 0
            else lightness * (1 - color.tint) + color.tint
        )
        channels = colorsys.hls_to_rgb(hue, lightness, saturation)
        rgb = "".join(f"{round(channel * 255):02X}" for channel in channels)
    return rgb


def _has_fill(cell) -> bool:
    fill = cell.fill
    workbook = cell.parent.parent
    try:
        if getattr(fill, "tagname", None) == GradientFill.tagname:  # cell.fill is a StyleProxy
            colours = [_color_rgb(stop.color, workbook) for stop in fill.stop]
            return any(rgb is not None and rgb != "FFFFFF" for rgb in colours)
        if not getattr(fill, "fill_type", None):
            return False
        rgb = _color_rgb(fill.fgColor, workbook)
    except (ElementTree.ParseError, ValueError, TypeError, AttributeError):
        return False  # a theme or colour the scorer cannot resolve shows no fill it can confirm
    return rgb is not None and rgb != "FFFFFF"


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(text)).strip().casefold())


def _build_label_map(ws) -> dict[str, tuple[str, Any]]:
    """Map normalized text to (label coordinate, adjacent value cell)."""
    merged_last_column = {
        (merged.min_row, merged.min_col): merged.max_col for merged in ws.merged_cells.ranges
    }
    left_anchors = {(row, last): first for (row, first), last in merged_last_column.items()}
    label_map = {}
    scores = {}
    width = ws.max_column
    for position in sorted(ws._cells):
        cell = ws._cells[position]
        if not isinstance(cell.value, str) or not cell.value or cell.value.startswith('='):
            continue
        norm = _normalize(cell.value)
        right = merged_last_column.get(position, cell.column) + 1
        left = left_anchors.get((cell.row, cell.column - 1), cell.column - 1)
        for column in (right, left):
            if not 1 <= column <= width:
                continue
            neighbor = ws.cell(cell.row, column)
            score = int(neighbor.data_type == 'f' or _parse_numeric(neighbor.value) is not None)
            if score > scores.get(norm, -1):
                label_map[norm] = (cell.coordinate, neighbor)
                scores[norm] = score
    return label_map


def _find_label(label_map: dict[str, tuple[str, Any]], target: str) -> tuple[str, Any] | None:
    required_labels = {"Market Cap / Revenue": "Market Cap / Revenue (x)"}
    normalized = _normalize(required_labels.get(target, target))
    exact = label_map.get(normalized)
    if exact is not None:
        return exact
    pattern = re.compile(rf"^{re.escape(normalized)}\s+(?:—|–|-|\|)\s+(.+)$")
    for text, result in label_map.items():
        match = pattern.fullmatch(text)
        if match and not re.search(
            r"\b(?:no|not|prior|previous|forecast|projected|estimate)\b", match.group(1)
        ):
            return result
    return None


def _field_labels(manifest: dict[str, Any]) -> list[str]:
    """The normalized labels of the 43 checks' fields (Market Cap / Revenue as the instruction's)."""
    required_labels = {"Market Cap / Revenue": "Market Cap / Revenue (x)"}
    entries = (
        manifest.get("fixed_values", [])
        + manifest.get("formula_cells", [])
        + manifest.get("dashboard_formulas", [])
    )
    labels = [entry["label"] for entry in entries] + list(manifest.get("live_labels", []))
    return [_normalize(required_labels.get(label, label)) for label in labels]


def _is_field_label(text: str, field_labels: list[str]) -> bool:
    """Whether a cell is one of the fields' labels, as _find_label reads labels."""
    normalized = _normalize(text)
    return any(
        normalized == label or re.fullmatch(rf"{re.escape(label)}\s+(?:—|–|-|\|)\s+.+", normalized)
        for label in field_labels
    )


def _find_header_candidates(ws, target: str, field_labels: list[str]) -> list[Any]:
    normalized_target = _normalize(target)
    return [
        cell
        for row in ws.iter_rows()
        for cell in row
        if isinstance(cell.value, str)
        and not cell.value.startswith("=")
        and normalized_target in _normalize(cell.value)
        and not _is_field_label(cell.value, field_labels)
    ]


def _match_distinct_headers(groups: list[list[Any]]) -> dict[int, str]:
    assigned: dict[str, int] = {}

    def assign(index: int, visited: set[str]) -> bool:
        for candidate in groups[index]:
            coordinate = candidate.coordinate
            if coordinate in visited:
                continue
            visited.add(coordinate)
            if coordinate not in assigned or assign(assigned[coordinate], visited):
                assigned[coordinate] = index
                return True
        return False

    for index in range(len(groups)):
        assign(index, set())
    return {index: address for address, index in assigned.items()}


def _sections(manifest):
    live = manifest['live_labels']
    fixed = [item['label'] for item in manifest['fixed_values']]
    formulas = [item['label'] for item in manifest['formula_cells']]
    return {
        'Market Data': live[:5],
        'Valuation Metrics': live[5:],
        'Income Statement': fixed[:4] + formulas[:5],
        'Balance Sheet': fixed[4:8] + formulas[5:7],
        'Cash Flow': fixed[8:] + formulas[7:],
        'Key Metrics Dashboard': [item['label'] for item in manifest['dashboard_formulas']],
    }


def _additional_reports(ws, sections):
    """Identify another dashboard or multi-section summary, not a list of source inputs."""
    reports = {}
    for other in ws.parent.worksheets:
        if other is ws:
            continue
        pairs = _build_label_map(other)
        populated = {text: pair for text, pair in pairs.items()
                     if pair[1].data_type == 'f' or _parse_numeric(pair[1].value) is not None}
        blocks = {}
        for name, labels in sections.items():
            present = {label for label in labels if _find_label(populated, label)}
            complete = len(present) == len(labels)
            if complete or (len(present) >= 2 and any(text.startswith(_normalize(name)) for text in pairs)):
                blocks[name] = present
        dashboard = 'Key Metrics Dashboard'
        outputs = sum(len(fields.intersection(FORMULA_RULES)) for fields in blocks.values())
        if (len(blocks.get(dashboard, ())) == len(sections[dashboard])
                or (len(blocks) >= 2 and outputs >= 2)):
            reports[other.title] = list(blocks)
    return reports


def _report_layout(ws, manifest, headers, label_map, values):
    spans = {ws.cell(span.min_row, span.min_col).coordinate: span.max_col
             for span in ws.merged_cells.ranges}
    required = {cell.coordinate: name for name, cell in headers.items()}
    sections = _sections(manifest)
    layout = {'tabs': len(ws.parent.sheetnames), 'additional_reports': _additional_reports(ws, sections),
              'misplaced': [], 'missing': [], 'empty_neighbors': {}, 'invisible': []}
    for name, labels in sections.items():
        if name not in headers:
            layout['missing'].append(name)
        for label in labels:
            found = _find_label(label_map, label)
            if found is None:
                layout['missing'].append(label)
                continue
            address, value = found
            cell = ws[address]
            required[address] = 'Market Cap / Revenue (x)' if label == 'Market Cap / Revenue' else label
            if value.value is not None:
                required[value.coordinate] = None
            else:
                layout['empty_neighbors'][address] = value.coordinate
            left = min(cell.column, value.column)
            right = max(spans.get(address, cell.column), spans.get(value.coordinate, value.column))
            above = [header for header in headers.values() if header.row < cell.row
                     and header.column <= right and spans.get(header.coordinate, header.column) >= left]
            if name in headers and (not above or headers[name].row != max(header.row for header in above)
                                    or headers[name] not in above):
                layout['misplaced'].append(label)
    for address in required:
        cell = ws[address]
        foreground = _color_rgb(cell.font.color, ws.parent)
        background = _color_rgb(cell.fill.fgColor, ws.parent) if cell.fill.fill_type == 'solid' else None
        if foreground and (foreground == background or (not cell.fill.fill_type and foreground == 'FFFFFF')):
            layout['invisible'].append(address)
    if required and ws.sheet_state == 'visible':
        layout.update(assess_print(ws, values, required))
    else:
        layout.update(pages=0, unreadable=list(required), smallest_print_pt=None)
    return layout


def _assess_formula(label, cell, inputs, scenarios, scenario_caches, evaluator, wb, ws):
    """v1.1's perturbation test of one formula; returns a failure reason or None. Raises
    FormulaEvaluationError when the formula cannot be assessed this way."""
    raw_evaluator = FormulaEvaluator(wb, ws)
    for scenario_index, (overrides, cache) in enumerate(zip(scenarios, scenario_caches)):
        def evaluate(expression):
            raw_cell = Cell(ws, row=cell.row, column=cell.column, value="=" + expression)
            return raw_evaluator.numeric(raw_cell, overrides, {})

        try:
            values = {
                name: evaluator.numeric(source, overrides, cache)
                for name, source in inputs.items()
            }
            raw_expected = _expected_formula_value(label, values)
            actual = evaluator.numeric(cell, overrides, cache)
            expected, rounded_expression = _rounded_expected(cell.value, raw_expected, evaluate)
            if (
                scenario_index == 0
                and rounded_expression is not None
                and expected == 0.0
                and raw_expected != 0.0
            ):
                return f"formula_value_mismatch:{label}"
            if rounded_expression is not None:
                raw_actual = evaluate(rounded_expression)
                if not math.isclose(raw_actual, raw_expected, rel_tol=1e-7, abs_tol=1e-7):
                    if (ws.title, cell.coordinate) in raw_evaluator.rounding_cells:
                        raise FormulaEvaluationError(
                            f"Cannot reliably assess rounded formula: {label}"
                        )
                    return f"formula_value_mismatch:{label}"
        except (FormulaCalculationError, ZeroDivisionError) as error:
            if scenario_index == 0:
                return f"formula_calculation_error:{label}"
            raise FormulaEvaluationError(f"Cannot assess perturbed formula: {label}") from error
        if not math.isclose(actual, expected, rel_tol=1e-7, abs_tol=1e-7):
            key = (ws.title, cell.coordinate)
            if key in evaluator.rounding_cells and (
                rounded_expression is None or key in evaluator.nested_rounding_cells
            ):
                raise FormulaEvaluationError(f"Cannot reliably assess rounded formula: {label}")
            return f"formula_value_mismatch:{label}"
    return None


def _zero(reason: str, total: int) -> WorkbookScoreResult:
    return WorkbookScoreResult(score=0.0, passed=False, reasons=[reason], checks_total=total)


def _check_count(manifest: dict[str, Any]) -> int:
    return (
        1
        + len(manifest.get("section_headers", []))
        + len(manifest.get("fixed_values", []))
        + len(manifest.get("formula_cells", []))
        + len(manifest.get("dashboard_formulas", []))
        + len(manifest.get("live_labels", []))
    )


def score_workbook_bytes(agent_bytes: bytes, manifest: dict[str, Any]) -> WorkbookScoreResult:
    check_live_sets(manifest)
    expected_total = _check_count(manifest)
    try:
        with ZipFile(BytesIO(agent_bytes)) as archive:
            members = archive.infolist()
            if (
                len(members) > 2000
                or sum(member.file_size for member in members) > 64 * 1024 * 1024
            ):
                return _zero("workbook_over_size_limit", expected_total)
        wb = load_workbook(BytesIO(agent_bytes), data_only=False)
    except Exception as exc:  # any malformed file: openpyxl raises many types
        return _zero(f"unreadable_workbook:{type(exc).__name__}:{str(exc)[:200]}", expected_total)

    ws = wb.active
    if not isinstance(ws, Worksheet):
        return _zero("active_sheet_not_a_worksheet", expected_total)
    if ws.max_row * ws.max_column > 200_000:
        return _zero("worksheet_over_size_limit", expected_total)
    reasons: list[str] = []
    notes: list[str] = []
    groups = {"sheet": 0, "headers": 0, "fixed": 0, "formulas": 0, "live": 0}
    total = 0
    passed = 0

    sheet_check = manifest.get("sheet_name_contains", "")
    total += 1
    named = sheet_check.lower() in (ws.title or "").lower()
    if not named:
        reasons.append(f"sheet_name_missing:{sheet_check}")

    label_map = _build_label_map(ws)
    field_labels = _field_labels(manifest)

    valid_headers = []
    report_headers = {}
    for header in manifest.get("section_headers", []):
        total += 1
        text = header["text"]
        candidates = _find_header_candidates(ws, text, field_labels)
        if not candidates:
            reasons.append(f"header_missing:{text}")
            continue
        candidates.sort(
            key=lambda candidate: (
                int(bool(header.get("bold")) and not (candidate.font and candidate.font.bold))
                + int(bool(header.get("fill")) and not _has_fill(candidate)),
                len(_normalize(candidate.value)),
            ),
        )
        cell = candidates[0]
        report_headers[text] = cell
        ok = True
        if header.get("bold") and not (cell.font and cell.font.bold):
            reasons.append(f"header_not_bold:{text}")
            ok = False
        if header.get("fill") and not _has_fill(cell):
            reasons.append(f"header_no_fill:{text}")
            ok = False
        if ok:
            valid_headers.append(
                (
                    text,
                    [
                        candidate
                        for candidate in candidates
                        if (not header.get("bold") or bool(candidate.font and candidate.font.bold))
                        and (not header.get("fill") or _has_fill(candidate))
                    ],
                )
            )

    matched_headers = _match_distinct_headers([candidates for _, candidates in valid_headers])
    for index, address in matched_headers.items():
        report_headers[valid_headers[index][0]] = ws[address]
    passed += len(matched_headers)
    groups["headers"] += len(matched_headers)
    for index, (text, _) in enumerate(valid_headers):
        if index not in matched_headers:
            reasons.append(f"header_not_distinct:{text}")

    for entry in manifest.get("fixed_values", []):
        total += 1
        label = entry["label"]
        expected = entry["value"]
        result = _find_label(label_map, label)
        if result is None:
            reasons.append(f"fixed_label_missing:{label}")
            continue
        _, cell = result
        actual = _parse_numeric(cell.value)
        if actual is None:
            reasons.append(f"fixed_value_not_numeric:{label}")
            continue
        if actual != expected:
            reasons.append(f"fixed_value_mismatch:{label}:{actual}!={expected}")
        else:
            passed += 1
            groups["fixed"] += 1

    evaluator = FormulaEvaluator(wb, ws)
    scenarios = [{}]
    combined_scenarios = [{}, {}, {}, {}]
    generator = random.Random(hashlib.sha256(agent_bytes).digest())
    perturbations = [(1.137, 13.7), (0.863, 7.3)] + [
        (generator.uniform(0.9, 1.1), generator.uniform(3.0, 12.0)) for _ in range(2)
    ]
    for label in [entry["label"] for entry in manifest.get("fixed_values", [])] + manifest.get(
        "live_labels", []
    ):
        found = _find_label(label_map, label)
        if found is None:
            continue
        cell = found[1]
        value = _parse_numeric(cell.value)
        if value is not None:
            key = (ws.title, cell.coordinate)
            for index, (combined, (scale, offset)) in enumerate(
                zip(combined_scenarios, perturbations)
            ):
                replacement = value * scale + offset
                if index < 2:
                    scenarios.append({key: replacement})
                combined[key] = replacement
    scenarios.extend(combined_scenarios)
    scenario_caches = [{} for _ in scenarios]
    invalid_formula_cells = set()

    for entry in manifest.get("formula_cells", []) + manifest.get("dashboard_formulas", []):
        total += 1
        label = entry["label"]
        must_ref_labels = entry["must_reference"]
        result = _find_label(label_map, label)
        if result is None:
            reasons.append(f"formula_label_missing:{label}")
            continue
        _, cell = result
        if not isinstance(cell.value, str) or not cell.value.startswith("="):
            reasons.append(f"not_a_formula:{label}")
            continue
        inputs = {}
        for ref_label in must_ref_labels:
            ref_result = _find_label(label_map, ref_label)
            if ref_result is None:
                reasons.append(f"formula_ref_label_missing:{label}->{ref_label}")
                break
            if (ws.title, ref_result[1].coordinate) in invalid_formula_cells:
                reasons.append(f"formula_ref_invalid:{label}->{ref_label}")
                invalid_formula_cells.add((ws.title, cell.coordinate))
                break
            inputs[ref_label] = ref_result[1]
        else:
            try:
                reason = _assess_formula(
                    label, cell, inputs, scenarios, scenario_caches, evaluator, wb, ws
                )
            except (FormulaEvaluationError, ArithmeticError) as error:
                notes.append(f"formula_unassessable:{label}:{str(error)[:120]}")
                reason = f"formula_unassessable:{label}"
            if reason is None:
                passed += 1
                groups["formulas"] += 1
            else:
                reasons.append(reason)
                if reason.startswith("formula_calculation_error:"):
                    invalid_formula_cells.add((ws.title, cell.coordinate))

    live_sets = manifest.get("live_values", {})
    for label in manifest.get("live_labels", []):
        total += 1
        result = _find_label(label_map, label)
        if result is None:
            reasons.append(f"live_label_missing:{label}")
            continue
        _, cell = result
        actual = _parse_numeric(cell.value) if cell.data_type == "n" else None
        if actual is None:
            reasons.append(f"live_value_not_numeric:{label}")
        elif any(
            abs(actual - float(item["value"])) <= float(item["tolerance"]) + _BOUNDARY
            for item in live_sets.get(label, [])
        ):
            passed += 1
            groups["live"] += 1
        else:
            reasons.append(f"live_value_not_on_snapshot:{label}:{actual!r}")

    layout = _report_layout(ws, manifest, report_headers, label_map, scenario_caches[0])
    if layout['additional_reports']:
        reasons.append('additional_report:see_layout')
    if layout['pages'] != 1 or any(layout[key] for key in ('missing', 'misplaced', 'invisible', 'unreadable')):
        reasons.append('report_not_one_readable_page:see_layout')
    elif named and not layout['additional_reports']:
        passed += 1
        groups['sheet'] += 1

    score = round(passed / total, 4) if total > 0 else 0.0
    score = min(max(score, 0.0), 1.0)
    return WorkbookScoreResult(
        score=score,
        passed=(score >= 1.0),
        reasons=reasons,
        checks_passed=passed,
        checks_total=total,
        groups=groups,
        notes=notes,
        layout=layout,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent")
    parser.add_argument("--manifest")
    parser.add_argument("--stdin", action="store_true")
    args = parser.parse_args()

    if args.stdin:
        if args.agent or args.manifest:
            parser.error("--stdin cannot be combined with file arguments")
        payload = json.load(sys.stdin)
        agent_bytes = base64.b64decode(payload["workbook"], validate=True)
        manifest = payload["manifest"]
    else:
        if not args.agent or not args.manifest:
            parser.error("--agent and --manifest are required without --stdin")
        with open(args.agent, "rb") as f:
            agent_bytes = f.read()
        with open(args.manifest, "r", encoding="utf-8") as f:
            manifest = json.load(f)

    result = score_workbook_bytes(agent_bytes=agent_bytes, manifest=manifest)
    print(json.dumps(asdict(result), indent=2))


if __name__ == "__main__":
    main()
