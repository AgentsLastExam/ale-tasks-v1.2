"""Score output/submission.csv against the verifier's own copy of Table 2.

v1.1's scoring intent is kept: a row counts only when its molecule and its potency both match the
reference, and the reward is the share of the 17 Table 2 compounds that match. What changed, and
why (the Task's conversion notes carry the same list):

- The potency is compared as a number, not as the printed string. The table prints `45,000` and
  `15,540`; v1.1 stored `45000` and `15540` and rejected every other spelling, so a submission that
  transcribed the table, or that passed its values through a float, lost those rows.
- A Ligand_ID loses a trailing footnote letter (`35a` is compound 35, whose footnote marks a
  diastereomeric mixture), and an ID that matches no reference row loses that row alone. v1.1
  required the ID sets to be equal and scored the whole table 0 otherwise.
- The file is decoded by its byte-order mark, so a UTF-16 or UTF-32 CSV is read rather than rejected.
- An error while comparing one row's values fails that row, with its reason; v1.1 let it abort the
  loop and discard every row already matched.

A record whose every cell is empty (a spreadsheet's trailing `,,` line) is skipped.
Extra fields in any other record invalidate the table. Counts of readable and distinct
structures for Table 2 IDs are diagnostics only, using the same keys as the comparison.

Blank or duplicate IDs, a missing file, an unparsable file and wrong columns remain whole-file
failures, as in v1.1. A failure inside this scorer that is not the submission's fault raises, so
the Episode records a verifier error rather than a silent 0.
"""

from __future__ import annotations

import csv
import io
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from rdkit import Chem, RDLogger

from orbit_verify import write

RDLogger.DisableLog("rdApp.*")

OUTPUT = Path(
    "/media/user/data/agenthle/physical_sciences/lenacapavir_sar_table2_extraction"
    "/table2/output/submission.csv"
)
REFERENCE = Path("assets/reference.csv")
COLUMNS = ["Ligand_ID", "SMILES", "EC50_MT4"]
ID_WITH_FOOTNOTE = re.compile(r"\A(\d+)[A-Za-z]*\Z")


def text(value: object) -> str:
    """Collapse whitespace, as v1.1 did before every comparison."""
    return " ".join(str(value).split())


def ligand_id(value: str) -> str:
    """The compound number: a trailing footnote letter is not part of the ID."""
    normalized = text(value)
    match = ID_WITH_FOOTNOTE.match(normalized)
    return match.group(1) if match else normalized


def decode(raw: bytes) -> str:
    """UTF-8 (BOM or not), or UTF-32 or UTF-16 when the file starts with that byte-order mark.

    UTF-32's little-endian mark begins with UTF-16's, so it is checked first."""
    if raw[:4] in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"):
        return raw.decode("utf-32")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def number(value: str) -> Decimal | None:
    """The cell as a finite number, or None when it is not one.

    Thousands separators and the spaces around them are not part of the value, so `45,000`,
    `45 000`, `45000` and `45000.0` are the same potency; `4.5e4` is too.
    """
    candidate = text(value).replace(",", "").replace(" ", "").replace(" ", "")
    try:
        parsed = Decimal(candidate)
    except (InvalidOperation, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def same_value(agent: str, reference: str) -> bool:
    """Equal as numbers when both are numbers, else equal as text."""
    left, right = number(agent), number(reference)
    if left is not None and right is not None:
        return left == right
    return text(agent) == text(reference)


def molecule_key(smiles: str) -> str | None:
    """The InChIKey of the molecule a SMILES describes, or None when RDKit cannot read it."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    try:
        return Chem.MolToInchiKey(mol)
    except Exception:  # InChI refuses some valid molecules; fall back as v1.1 did
        return Chem.MolToSmiles(mol, canonical=True, isomericSmiles=True)


def read_table(raw: bytes) -> tuple[dict[str, dict[str, str]], str | None]:
    """Parse one CSV into {Ligand_ID: row}, or return the reason it cannot be scored."""
    try:
        body = decode(raw)
    except UnicodeDecodeError as exc:
        return {}, f"the file is not UTF-8, UTF-16 or UTF-32 text: {exc}"
    try:
        reader = csv.reader(io.StringIO(body, newline=""))
        names = [text(name) for name in next(reader, [])]
        if names != COLUMNS:
            return {}, f"the columns must be exactly {COLUMNS}, in that order; found {names}"
        rows: dict[str, dict[str, str]] = {}
        for record in reader:
            # A record whose every cell is empty, such as the trailing ',,' line a spreadsheet
            # export leaves, is not a row; v1.1 read it as a blank ID and scored the file 0.
            cells = [text(cell) for cell in record]
            if not any(cells):
                continue
            if len(cells) > len(names):
                return {}, (f"CSV record ending on line {reader.line_num} has {len(cells)} fields; "
                            f"expected {len(names)}")
            row = dict.fromkeys(names, "")
            row.update(zip(names, cells))
            key = ligand_id(row["Ligand_ID"])
            if not key:
                return {}, "a row has a blank Ligand_ID"
            if key in rows:
                return {}, f"two rows have Ligand_ID {key}"
            rows[key] = row
    except csv.Error as exc:
        return {}, f"the file is not readable as CSV: {exc}"
    if not rows:
        return {}, "the file has no compound rows"
    return rows, None


reference, problem = read_table(REFERENCE.read_bytes())
if problem is not None:
    raise RuntimeError(f"the verifier's own reference table is unusable: {problem}")

if not OUTPUT.is_file():
    write({"reward": 0.0, "error": f"no file at {OUTPUT}"})
else:
    submitted, problem = read_table(OUTPUT.read_bytes())
    if problem is not None:
        write({"reward": 0.0, "error": problem})
    else:
        results: dict[str, dict[str, object]] = {}
        matched = 0
        structure_keys: list[str] = []
        for key, expected in reference.items():
            row = submitted.get(key)
            if row is None:
                results[key] = {"matched": False, "reason": "no row with this Ligand_ID"}
                continue
            try:
                submitted_key = molecule_key(row["SMILES"])
                if submitted_key:
                    structure_keys.append(submitted_key)
                same_molecule = submitted_key is not None and submitted_key == molecule_key(expected["SMILES"])
                same_potency = same_value(row["EC50_MT4"], expected["EC50_MT4"])
            except Exception as exc:  # one unusable cell costs its own row, not the table
                results[key] = {"matched": False, "reason": f"{type(exc).__name__}: {exc}"}
                continue
            if same_molecule and same_potency:
                matched += 1
            results[key] = {"matched": same_molecule and same_potency,
                            "smiles_match": same_molecule, "ec50_match": same_potency}
        reward = min(1.0, max(0.0, matched / len(reference)))
        extra = sorted(set(submitted) - set(reference))
        write({"reward": reward, "matched_rows": matched, "total_rows": len(reference),
               "readable_structure_rows": len(structure_keys),
               "distinct_structures": len(set(structure_keys)),
               "rows_not_in_table_2": extra, "rows": results})
