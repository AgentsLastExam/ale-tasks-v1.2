"""Score output/submission.csv against the verifier's own copy of Table 1.

v1.1's scoring intent is kept: a row counts only when its molecule and both of its assay values
match the reference, and the reward is the share of the nine Table 1 compounds that match. What
changed, and why (the Task's conversion notes carry the same list):

- A censored value keeps its comparator but its operand is compared as a number, so compound 8's
  `<0.004` also accepts `<0.0040` and `<4E-3`; `<=0.004` and a bare `0.004` are still wrong. v1.1
  compared the whole censored cell as text while comparing plain numbers numerically.
- A Compound_ID loses a trailing footnote letter, and an ID that matches no reference row loses
  that row alone. v1.1 required the ID sets to be equal and scored the whole table 0 otherwise.
- The file is decoded by its byte-order mark, so a UTF-16 or UTF-32 CSV is read rather than rejected.
- An error while comparing one row's values fails that row, with its reason; in v1.1 a single
  unusable cell (a signalling NaN) aborted the loop and discarded every row already matched.

A record whose every cell is empty (a spreadsheet's trailing `,,` line) is skipped.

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
    "/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction"
    "/table1/output/submission.csv"
)
REFERENCE = Path("assets/reference.csv")
COLUMNS = ["Compound_ID", "SMILES", "IC50_uM", "Solubility_mM"]
MEASUREMENTS = ["IC50_uM", "Solubility_mM"]
COMPARATOR = re.compile(r"\A(<=|>=|<|>)\s*(.+)\Z")
ID_WITH_FOOTNOTE = re.compile(r"\A(\d+)[A-Za-z]*\Z")


def text(value: object) -> str:
    """Collapse whitespace, as v1.1 did before every comparison."""
    return " ".join(str(value).split())


def compound_id(value: str) -> str:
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
    """The text as a finite number, or None when it is not one."""
    candidate = value.replace(",", "").replace(" ", "").replace(" ", "")
    try:
        parsed = Decimal(candidate)
    except (InvalidOperation, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def measurement(value: str) -> tuple[str, str]:
    """A cell as (comparator, operand); the comparator is empty for a plain value."""
    body = text(value).replace("μ", "u").replace("µ", "u")
    match = COMPARATOR.match(body)
    return (match.group(1), match.group(2).strip()) if match else ("", body)


def same_measurement(agent: str, reference: str) -> bool:
    """Equal when the comparators are identical and the operands are the same number (or text)."""
    agent_operator, agent_operand = measurement(agent)
    reference_operator, reference_operand = measurement(reference)
    if agent_operator != reference_operator:
        return False
    left, right = number(agent_operand), number(reference_operand)
    if left is not None and right is not None:
        return left == right
    return agent_operand == reference_operand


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
    """Parse one CSV into {Compound_ID: row}, or return the reason it cannot be scored."""
    try:
        body = decode(raw)
    except UnicodeDecodeError as exc:
        return {}, f"the file is not UTF-8, UTF-16 or UTF-32 text: {exc}"
    try:
        reader = csv.DictReader(io.StringIO(body, newline=""))
        names = [text(name) for name in (reader.fieldnames or [])]
        if names != COLUMNS:
            return {}, f"the columns must be exactly {COLUMNS}, in that order; found {names}"
        rows: dict[str, dict[str, str]] = {}
        for record in reader:
            # A record whose every cell is empty, such as the trailing ',,' line a spreadsheet
            # export leaves, is not a row; v1.1 read it as a blank ID and scored the file 0.
            cells = [v for k, v in record.items() if k is not None and isinstance(v, str)]
            cells += [v for v in (record.get(None) or []) if isinstance(v, str)]
            if not any(text(v) for v in cells):
                continue
            row = {name: text(record.get(original, ""))
                   for name, original in zip(names, reader.fieldnames or [])}
            key = compound_id(row["Compound_ID"])
            if not key:
                return {}, "a row has a blank Compound_ID"
            if key in rows:
                return {}, f"two rows have Compound_ID {key}"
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
        for key, expected in reference.items():
            row = submitted.get(key)
            if row is None:
                results[key] = {"matched": False, "reason": "no row with this Compound_ID"}
                continue
            try:
                agent_key = molecule_key(row["SMILES"])
                same_molecule = agent_key is not None and agent_key == molecule_key(expected["SMILES"])
                checks = {column: same_measurement(row[column], expected[column])
                          for column in MEASUREMENTS}
            except Exception as exc:  # one unusable cell costs its own row, not the table
                results[key] = {"matched": False, "reason": f"{type(exc).__name__}: {exc}"}
                continue
            ok = same_molecule and all(checks.values())
            matched += int(ok)
            results[key] = {"matched": ok, "smiles_match": same_molecule,
                            "ic50_match": checks["IC50_uM"],
                            "solubility_match": checks["Solubility_mM"]}
        reward = min(1.0, max(0.0, matched / len(reference)))
        extra = sorted(set(submitted) - set(reference))
        write({"reward": reward, "matched_rows": matched, "total_rows": len(reference),
               "rows_not_in_table_1": extra, "rows": results})
