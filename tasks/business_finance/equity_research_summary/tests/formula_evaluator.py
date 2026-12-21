"""Evaluate a bounded subset of workbook formulas without executing the workbook.

Ported from v1.1 (rdi-berkeley/agents-last-exam 2e91edd, tasks/business_finance/
equity_research_summary/scripts/formula_evaluator.py). Changes, each answering a valid workbook
that v1.1 aborted on (audit F4):

- Every function the formulas library implements is evaluated (SUMIF, SUMIFS, COUNTIF, VLOOKUP,
  INDEX/MATCH, XLOOKUP, CHOOSE, VALUE, ISNUMBER and the rest; the list is read from the library),
  besides v1.1's list. The library has no SUBTOTAL, so it is defined here over the library's own
  aggregates (function numbers 1-11 and 101-111; a scorer sees no hidden rows).
- A text cell that reads as a number ("96,773", "$1,548") is that number inside a formula, as in
  Excel: v1.1 passed such fixed values but then raised #VALUE! in every formula using them.
- In a multi-cell range, a cell that cannot be evaluated, such as the formula's own cell
  (=VLOOKUP("Trailing P/E",$A$1:$B$60,2,0) written inside A1:B60) or one that depends on it, is an
  error value that fails the formula only if the function uses it, as Calc evaluates such lookups
  and SUMIFs; v1.1 raised a circular dependency.
- A defined name (=Revenue-COGS) is evaluated as the single range it refers to, workbook- or
  sheet-scoped, ignoring case; v1.1 raised on every name.
- Whole-column lookup arguments end at the sheet's last used row and retain the same cell budgets.
"""

from __future__ import annotations

import math
import re

import numpy as np
from formulas import Parser
from formulas import functions as xl_functions
from formulas.tokens.operand import XlError
from openpyxl.formula import Tokenizer
from openpyxl.utils.cell import range_boundaries

SUPPORTED_FUNCTIONS = frozenset(
    {
        "ABS",
        "AND",
        "AVERAGE",
        "CEILING",
        "EXP",
        "FLOOR",
        "FALSE",
        "IF",
        "IFERROR",
        "IFNA",
        "INDIRECT",
        "INT",
        "LEN",
        "LET",
        "LN",
        "LOG",
        "LOG10",
        "MAX",
        "MIN",
        "MOD",
        "MROUND",
        "N",
        "NOT",
        "OR",
        "POWER",
        "PRODUCT",
        "ROUND",
        "ROUNDDOWN",
        "ROUNDUP",
        "SIGN",
        "SQRT",
        "SUM",
        "SUMPRODUCT",
        "TRUNC",
        "TRUE",
        # added to v1.1's list
        "ISNUMBER",
        "ISBLANK",
        "ISERROR",
        "VLOOKUP",
        "HLOOKUP",
        "INDEX",
        "MATCH",
        "XLOOKUP",
        "SUBTOTAL",
    }
)

_SUBTOTAL_FUNCTIONS = {
    1: "AVERAGE",
    2: "COUNT",
    3: "COUNTA",
    4: "MAX",
    5: "MIN",
    6: "PRODUCT",
    7: "STDEV",
    8: "STDEVP",
    9: "SUM",
    10: "VAR",
    11: "VARP",
}


def _subtotal(function_num, *references):
    number = np.asarray(function_num, dtype=object).ravel()
    if number.size != 1 or isinstance(number[0], (bool, str, XlError)):
        return XlError("#VALUE!")
    code = int(float(number[0]))
    name = _SUBTOTAL_FUNCTIONS.get(code % 100 if code > 100 else code)
    if name is None or not (1 <= code <= 11 or 101 <= code <= 111):
        return XlError("#VALUE!")
    return xl_functions.get_functions()[name](*references)


xl_functions.FUNCTIONS["SUBTOTAL"] = _subtotal

# Every function the formulas library implements, as a formula names it ("_xlfn." dropped).
LIBRARY_FUNCTIONS = frozenset(
    name.upper().removeprefix("_XLFN.").removeprefix("_XLWS.")
    for name, function in xl_functions.get_functions().items()
    if getattr(function, "__name__", "") != "not_implemented"
)
SUPPORTED_FUNCTIONS = SUPPORTED_FUNCTIONS | LIBRARY_FUNCTIONS


def text_number(value: str) -> float | None:
    """A text cell's number, as Excel reads "96,773", "$1,548" or "12.5%"; None otherwise."""
    cleaned = value.strip().replace(",", "").replace("$", "")
    scale = 1.0
    if cleaned.endswith("%"):
        cleaned, scale = cleaned[:-1].strip(), 0.01
    if not re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", cleaned):
        return None
    result = float(cleaned) * scale
    return result if math.isfinite(result) else None


class FormulaEvaluationError(RuntimeError):
    """A workbook formula cannot be assessed reliably by this evaluator."""


class FormulaCalculationError(FormulaEvaluationError):
    """The workbook formula produces a definite spreadsheet calculation error."""


class FormulaEvaluator:
    def __init__(self, workbook, worksheet):
        self.workbook = workbook
        self.worksheet = worksheet
        self.compiled = {}
        self.rounding_cells = set()
        self.nested_rounding_cells = set()
        self.remaining_cells = 0

    def _bounded_lookups(self, tokens):
        arguments = []
        lookup_ranges = {'VLOOKUP': {1}, 'XLOOKUP': {1, 2}, 'MATCH': {1}, 'INDEX': {0}}
        for token in tokens:
            if token.subtype == 'OPEN':
                arguments.append([token.value[:-1].upper().removeprefix('_XLFN.'), 0])
            elif token.subtype == 'CLOSE':
                arguments.pop()
            elif token.type == 'SEP' and token.subtype == 'ARG' and arguments:
                arguments[-1][1] += 1
            elif token.subtype == 'RANGE' and arguments:
                name, position = arguments[-1]
                if position not in lookup_ranges.get(name, ()):
                    continue
                prefix, separator, address = token.value.rpartition('!')
                columns = re.fullmatch(r'(\$?[A-Za-z]{1,3})(?:\$?1)?:(\$?[A-Za-z]{1,3})(?:\$?1048576)?', address)
                if not columns:
                    continue
                title = prefix.strip("'").replace("''", "'") if separator else self.worksheet.title
                sheet = next((item for item in self.workbook if item.title.casefold() == title.casefold()), None)
                if sheet is None:
                    raise FormulaEvaluationError('Unknown worksheet reference')
                first, last = columns.groups()
                token.value = f'{prefix}{separator}{first}1:{last}{max(2, sheet.max_row)}'
        return '=' + ''.join(token.value for token in tokens)

    def _defined_name(self, name):
        """The (worksheet, A1 range) a defined name stands for; None if the name is not defined."""
        lowered = name.casefold()
        for names in (getattr(self.worksheet, "defined_names", {}), self.workbook.defined_names):
            for key in list(names):
                if key.casefold() != lowered:
                    continue
                try:
                    destinations = list(names[key].destinations)
                except Exception as error:
                    raise FormulaEvaluationError("Unsupported defined name") from error
                if len(destinations) != 1:
                    raise FormulaEvaluationError("Unsupported defined name")
                title, reference = destinations[0]
                matches = [item for item in self.workbook.worksheets if item.title == title]
                if len(matches) != 1:
                    raise FormulaEvaluationError("Defined name refers to an unknown worksheet")
                return matches[0], reference
        return None

    def _reference_value(self, reference, overrides, cache, stack):
        if not isinstance(reference, str) or "[" in reference or "]" in reference:
            raise FormulaEvaluationError("External or unsupported workbook reference")
        sheet = self.worksheet
        named = None if "!" in reference else self._defined_name(reference)
        if named is not None:  # checked first: a name such as OCF is not column OCF
            sheet, reference = named
        elif "!" in reference:
            sheet_name, reference = reference.rsplit("!", 1)
            sheet_name = sheet_name.strip("'").replace("''", "'")
            matches = [
                item
                for item in self.workbook.worksheets
                if item.title.casefold() == sheet_name.casefold()
            ]
            if len(matches) != 1:
                raise FormulaEvaluationError("Unknown worksheet reference")
            sheet = matches[0]
        try:
            min_col, min_row, max_col, max_row = range_boundaries(reference.replace("$", ""))
        except ValueError as error:
            raise FormulaEvaluationError("Unsupported named or dynamic reference") from error
        if None in (min_col, min_row, max_col, max_row):
            raise FormulaEvaluationError("Unbounded or unsupported reference")
        cell_count = (max_col - min_col + 1) * (max_row - min_row + 1)
        if cell_count > 10000 or cell_count > self.remaining_cells:
            raise FormulaEvaluationError("Formula reference is too large")
        self.remaining_cells -= cell_count
        single = min_row == max_row and min_col == max_col
        values = [
            [
                self._range_member(sheet, row, column, overrides, cache, stack, single)
                for column in range(min_col, max_col + 1)
            ]
            for row in range(min_row, max_row + 1)
        ]
        return (
            values[0][0]
            if min_row == max_row and min_col == max_col
            else np.asarray(values, dtype=object)
        )

    def _range_member(self, sheet, row, column, overrides, cache, stack, single):
        """A cell's value inside a reference. In a multi-cell range, a cell whose own formula is
        being evaluated (the lookup table holding the lookup formula) or that cannot be evaluated
        is an error value, which fails the formula only if it is used, as in Calc."""
        if (row, column) not in sheet._cells:
            return 0
        cell = sheet._cells[(row, column)]
        if single:
            return self._cell_value(cell, overrides, cache, stack)
        if (sheet.title, cell.coordinate) in stack:
            return XlError("#REF!")
        try:
            return self._cell_value(cell, overrides, cache, stack)
        except FormulaEvaluationError:
            return XlError("#REF!")

    def _cell_value(self, cell, overrides, cache, stack):
        key = (cell.parent.title, cell.coordinate)
        if key in overrides:
            return overrides[key]
        if key in cache:
            if key in self.rounding_cells:
                self.rounding_cells.update(stack)
                self.nested_rounding_cells.update(stack)
            return cache[key]
        if key in stack or len(stack) >= 100:
            raise FormulaEvaluationError("Circular or excessively deep formula dependency")
        value = cell.value
        if cell.data_type != "f":
            if cell.data_type == "e":
                return XlError(value)
            if isinstance(value, str):
                number = text_number(value)
                return value if number is None else number
            return 0 if value is None else value
        if not isinstance(value, str) or len(value) > 8192:
            raise FormulaEvaluationError("Unsupported or excessively long formula")
        stack.add(key)
        expression_key = (key, value)
        if re.search(
            r"\b(?:ROUND|ROUNDUP|ROUNDDOWN|TRUNC|MROUND|CEILING|FLOOR)\s*\(", value, re.IGNORECASE
        ):
            self.rounding_cells.update(stack)
            self.nested_rounding_cells.update(stack - {key})
        try:
            if expression_key not in self.compiled:
                tokens = Tokenizer(value).items
                if len(tokens) > 1024:
                    raise FormulaEvaluationError("Formula has too many tokens")
                functions = {
                    token.value[:-1].upper().removeprefix("_XLFN.").removeprefix("_XLWS.")
                    for token in tokens
                    if token.type == "FUNC" and token.subtype == "OPEN"
                }
                if functions - SUPPORTED_FUNCTIONS:
                    raise FormulaEvaluationError("Unsupported spreadsheet function")
                for index, token in enumerate(tokens):
                    name = token.value[:-1].upper().removeprefix("_XLFN.")
                    if (
                        token.type != "FUNC"
                        or token.subtype != "OPEN"
                        or name not in {"ROUND", "ROUNDUP", "ROUNDDOWN", "TRUNC"}
                    ):
                        continue
                    depth = 1
                    separator = None
                    for position in range(index + 1, len(tokens)):
                        current = tokens[position]
                        if current.subtype == "OPEN":
                            depth += 1
                        elif current.subtype == "CLOSE":
                            depth -= 1
                            if depth == 0:
                                break
                        elif current.type == "SEP" and current.subtype == "ARG" and depth == 1:
                            separator = position
                    if separator is None:
                        if name == "TRUNC":
                            continue
                        raise FormulaEvaluationError("Unsupported rounding precision")
                    precision = "".join(
                        item.value for item in tokens[separator + 1 : position]
                    ).strip()
                    if (
                        not re.fullmatch(r"[+-]?\d{1,2}(?:\.0+)?", precision)
                        or abs(float(precision)) > 20
                    ):
                        raise FormulaEvaluationError("Unsupported rounding precision")
                self.compiled[expression_key] = Parser().ast(self._bounded_lookups(tokens))[1].compile()
            function = self.compiled[expression_key]
            arguments = [
                self._reference_value(ref, overrides, cache, stack) for ref in function.inputs
            ]
            result = function(*arguments)
            if isinstance(result, np.ndarray):
                if result.size != 1:
                    raise FormulaEvaluationError("Formula does not resolve to one value")
                result = result.item()
            cache[key] = result
            return result
        except FormulaEvaluationError:
            raise
        except Exception as error:
            raise FormulaEvaluationError(
                "Unsupported or unassessable spreadsheet formula"
            ) from error
        finally:
            stack.remove(key)

    def numeric(self, cell, overrides, cache):
        self.remaining_cells = 20000
        value = self._cell_value(cell, overrides, cache, set())
        if isinstance(value, XlError):
            if str(value) == "#DIV/0!":
                raise FormulaCalculationError("Formula divides by zero")
            raise FormulaEvaluationError(f"Formula returned a spreadsheet error: {value}")
        if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
            if cell.data_type == "f":
                raise FormulaCalculationError("Formula returned a non-numeric value")
            if isinstance(value, str):
                value = text_number(value)
                if value is None:
                    raise FormulaCalculationError("Input is not a number")
            else:
                raise FormulaCalculationError("Input is not a number")
        result = float(value)
        if not math.isfinite(result):
            raise FormulaEvaluationError("Formula returned a non-finite number")
        return result
