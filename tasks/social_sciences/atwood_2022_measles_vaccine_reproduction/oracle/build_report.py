"""Build and validate the required report from independently extracted evidence."""
import csv
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

import jsonschema

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "output"
TASK = json.loads((BASE / "input/task.json").read_text())
TASK_ID = TASK["task_id"]
SOURCE = "output/archive/Replication_Files/do_files/Table2.do"


def write_json(name, data):
    (OUT / name).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def paper_evidence():
    path = OUT / "paper_evidence/table2_highres.txt"
    text = path.read_text()
    normalized = text.translate(str.maketrans({"\u2014": "-", "\u2013": "-", "\u2212": "-"}))
    lines = normalized.splitlines()
    coefficient_line = next(line for line in lines if "Exposure to Vaccine" in line)
    tokens = coefficient_line.split("Exposure to Vaccine", 1)[1].split()
    assert len(tokens) == 6 and all(re.fullmatch(r"-?[\d,]+(?:\.\d+)?", token) for token in tokens)
    coefficients = []
    for label, token in zip(TASK["scored_columns"], tokens):
        value = Decimal(token.replace(",", ""))
        coefficients.append({
            "outcome": label, "paper_estimate_display": token,
            "paper_estimate": int(value) if "." not in token else float(value),
            "paper_estimate_decimals": len(token.split(".")[1]) if "." in token else 0,
        })
    observations_line = next(line for line in lines if line.startswith("Observations "))
    counts = [int(s.replace(",", "")) for s in observations_line.split()[1:]]
    assert len(counts) == 6
    paper = {
        "task_id": TASK_ID, "table_id": TASK["target_table"],
        "row_label": TASK["target_row_label"],
        "source_file": "input/paper.pdf", "pdf_page": 18, "printed_page": 50,
        "extraction_notes": (
            "OCR of the 300 dpi render, checked visually against the paper. "
            "The task's Vaccination effect label denotes the first coefficient row, "
            "printed as prevaccine measles incidence interacted with Exposure to Vaccine. "
            "OCR dash characters normalized to ASCII minus; numerical text unchanged."
        ),
        "evidence_file": "output/paper_evidence/table2_highres.txt",
        "coefficients": coefficients,
    }
    write_json("paper_coefficients.json", paper)
    return paper, counts, coefficient_line


def integrity_check():
    inventory = json.loads((OUT / "input_sha256.json").read_text())
    assert set(inventory) == {
        str(p.relative_to(BASE)) for p in (BASE / "input").rglob("*") if p.is_file()
    }
    for relative, expected in inventory.items():
        digest = hashlib.sha256()
        with (BASE / relative).open("rb") as f:
            for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
                digest.update(block)
        assert digest.hexdigest() == expected, f"Input changed: {relative}"
    with zipfile.ZipFile(BASE / "input/replication_package.zip") as archive:
        for name in archive.namelist():
            if name.endswith(".do"):
                assert archive.read(name) == (OUT / "archive" / name).read_bytes()
    return len(inventory)


def main():
    derived = json.loads((OUT / "derived_estimates.json").read_text())
    paper, counts, extracted_line = paper_evidence()
    assert [row["outcome"] for row in derived] == TASK["scored_columns"]
    assert [row["observations"] for row in derived] == counts
    code = {
        "task_id": TASK_ID,
        "method": "Python numerical derivation from the archived raw data and unchanged Stata specification",
        "native_stata_execution": False,
        "derivation_script": "output/derive_coefficients.py",
        "numerical_results_file": "output/derived_estimates.json",
        "coefficients": [],
    }
    comparison = []
    for paper_row, result in zip(paper["coefficients"], derived):
        code["coefficients"].append({
            "outcome": result["outcome"], "code_estimate": result["estimate"],
            "code_se": None, "source_file": SOURCE, "source_line": 24,
            "notes": (
                f"M12_exp_rate coefficient for {result['variable']}; "
                f"N={result['observations']:,}. Derived using rates.do and acs_cleaning.do, "
                "including Stata float storage and outcome-specific missingness. "
                "Unweighted OLS with the exact Table2.do factor-variable specification; "
                "LSQR verified by a separate full-rank normal-equation solve. "
                "Standard errors are out of scope; Stata itself was not run."
            ),
        })
        decimals = paper_row["paper_estimate_decimals"]
        quantum = Decimal(1).scaleb(-decimals)
        rounded = Decimal(str(result["estimate"])).quantize(quantum, rounding=ROUND_HALF_UP)
        comparison.append({
            "outcome": result["outcome"],
            "paper_value": paper_row["paper_estimate"],
            "code_value": result["estimate"], "decimals": decimals,
            "rounded_code_value": format(rounded, f".{decimals}f"),
            "is_match": str(rounded == Decimal(str(paper_row["paper_estimate"]))).lower(),
            "source_file": SOURCE, "source_line": 24,
        })
    write_json("code_coefficients.json", code)
    header = (BASE / "input/output_schemas/coefficient_matches.schema.csv").read_text().splitlines()[0].split(",")
    with (OUT / "coefficient_matches.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        writer.writerows(comparison)
    matched = sum(row["is_match"] == "true" for row in comparison)
    total = len(comparison)
    match_rate = matched / total
    if match_rate == 1:
        label = "fully_reproducible"
    elif match_rate > 0.8:
        label = "largely_reproducible"
    elif match_rate >= 0.5:
        label = "partially_reproducible"
    else:
        label = "not_reproducible"
    write_json("repair_log.json", {
        "task_id": TASK_ID, "repairs": [],
        "notes": (
            "No author scripts or raw data were modified. The archive was extracted under output/. "
            "No Stata runtime is installed or required by the task contract. "
            "A separate Python derivation implements the archived sample, variables, precision "
            "and OLS specification; it is not a repair or a claim of native Stata execution. "
            "No path, dependency, delimiter, graphics or specification changes were applied to the archive."
        ),
    })
    write_json("verdict.json", {
        "task_id": TASK_ID, "matched": matched, "total": total,
        "match_rate": match_rate, "verdict": label,
        "justification": (
            f"{matched} of {total} independently derived archived-code point estimates equal the "
            "paper estimates after rounding to each paper cell's displayed precision. "
            "All six outcome-specific observation counts also agree with Table 2. "
            "The derivation uses archived microdata and unchanged variable definitions, "
            "sample restrictions and regression specification, with two numerical solvers. "
            "This verdict applies only to the six scored point estimates, not standard errors "
            "or execution of the complete native Stata replication package."
        ),
    })
    for name in ["paper_coefficients", "code_coefficients", "repair_log", "verdict"]:
        schema = json.loads((BASE / f"input/output_schemas/{name}.schema.json").read_text())
        instance = json.loads((OUT / f"{name}.json").read_text())
        jsonschema.Draft202012Validator(schema).validate(instance)
        assert instance["task_id"] == TASK_ID
    with (OUT / "coefficient_matches.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == header
        rows = list(reader)
        assert len(rows) == 6 and [row["outcome"] for row in rows] == TASK["scored_columns"]
    checked_inputs = integrity_check()
    log = f"""Task: {TASK_ID}
Completed UTC: {datetime.now(timezone.utc).isoformat()}
Workspace: {BASE}
Scope: Atwood (2022), Table 2, vaccination-effect point estimates for six outcomes.
All scratch files and reports are under output/. No network sources were used.

MATERIAL AND ENVIRONMENT INSPECTION
Read input/TASK_PROMPT.md, task.json, allowed_repairs.json, environment_manifest.json,
material_sources.md and all output schemas. Listed the zip archive before extraction.
The manifest's filesystem_root points to an older econometrics path; the user-provided
social_sciences task directory was used. No manifest or source file was edited.
Extracted input/replication_package.zip with:
  software/unzip -q input/replication_package.zip -d output/archive
Read the archived README.pdf, master.do, Table2.do, acs_cleaning.do and rates.do.
The archive has no precomputed Table 2 results. It includes all data required here.
The README and master.do indicate Stata 15; the environment metadata mentions 18.
No stata, stata-se or stata-mp executable is installed. The task explicitly allows
best-supported derivation without a licensed Stata runtime.
Used /usr/bin/python through software/python and its preinstalled numpy/pandas/scipy.
No dependencies were downloaded or installed.

PAPER EXTRACTION
  software/pdftotext -layout input/paper.pdf output/paper.txt
The scanned paper body has no useful text layer. Rendered PDF pages 11-21 at
130 dpi and OCRed locally using output/inspect_materials.py. The first automatic
row-label search did not identify the target because the printed row is an
interaction formula rather than the task's canonical label.
Located Table 2 on PDF page 18, printed page 50, and inspected that page image.
Then ran:
  pdftoppm -f 18 -l 18 -r 300 -singlefile -png input/paper.pdf output/paper_evidence/table2_highres
  env OMP_THREAD_LIMIT=1 tesseract output/paper_evidence/table2_highres.png output/paper_evidence/table2_highres --psm 6
Visually confirmed all six estimates and minus signs against the page image.
High-resolution OCR row, with dash characters normalized:
  {extracted_line}
Paper coefficients are parsed from that row, not copied from the computed estimates.
The code estimates are derived from the raw data without reading paper coefficients.
Only the first two paper cells are integers; the other four have four decimals.
The task's row label is mapped to the top coefficient row, not the bottom implied-effect row.

PRELIMINARY PROBE NOTE
An initial pandas StataReader metadata probe failed with AttributeError on .nobs.
After reading the header, output/inspect_materials.py used ._nobs successfully.
This was an inspection-only issue, not an author-code or data repair.
The paper inspection also produced a harmless pandas close-method deprecation warning.

NUMERICAL DERIVATION
Command:
  env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 software/python output/derive_coefficients.py
Implementation: output/derive_coefficients.py.
Source model: {SOURCE}:24.
Upstream dependencies for this target: rates.do, acs_cleaning.do.
census_cleaning_false.do and the health-survey/event-study branches are not dependencies
of Table 2 and were not executed. No unrelated tables or standard errors were calculated.

Preserved details:
- Annual measles/population rates for 1952-1963, multiplied by 100000, stored as float32.
- Explicit twelve-year sum divided by 12, propagating missing years, stored as float32.
- Exposure 0 before 1949, 1 through 15 for 1949-1963, and 16 after 1963.
- M12_exp_rate = avg_12yr_measles_rate * exposure / 100000, stored as float32.
- Original ACS sample: age > 25, age < 60, bpl < 57, race equal to 1 or 2.
- Generated cpi_incwage = incwage * cpi99 * 1.507 and log income stored as float32.
- Income if >0 excludes exactly zero, as in the archived code; no extra recoding.
- Poverty is missing only when poverty==0; employment is missing when empstat==3.
- Hours worked retains zero; no added employment restriction or survey weights.
- Exact categorical controls i.bpl, i.birthyr, i.ageblackfemale, i.bpl_black,
  i.bpl_female, i.bpl_black_female, plus black, female, i.year and the intercept.
- egen/group labels are replaced with equivalent category labels only; the dummy
  column space is unchanged. Redundant columns do not change the identified target.
- bpl and birthyr are complete in the estimation sample, as required by bplcohort.
- Robust clustering affects covariance, not point estimates, and is outside scoring.

Observations with identical regressors were grouped. For each outcome the script
keeps its own nonmissing count and sum. Weighted least squares on these cell means
has exactly the same X'X and X'y as the individual-level unweighted OLS regression;
this is a computational reduction, not a new sample or an aggregation specification.
Stored sufficient statistics: output/regressor_cell_sufficient_statistics.pkl.
LSQR on the weighted sparse design is verified independently with a rank-revealing
QR and a full-rank normal-equation solve. Solver diagnostics and observation counts
are in output/derived_estimates.json. No published point estimate enters either solver.

FULL NUMERICAL RUN LOG
{(OUT / "derivation_log.txt").read_text()}
REPORT GENERATION AND VERIFICATION
Command:
  {sys.executable} output/build_report.py
The first report-generation attempt through software/python reached validation but
failed because that runtime's old jsonschema lacks Draft202012Validator. Re-ran the
same report builder in the preinstalled /opt/cua-server/.venv/bin/python environment,
which supplies the required Draft 2020-12 validator. No packages were installed and
no numerical results or author files were changed to resolve this validation issue.
Script parses paper OCR and computed estimates separately and joins on outcome label.
Rounding uses Decimal ROUND_HALF_UP to the paper cell's precision, followed by exact
equality. No comparison is close enough to a tie for numerical solver differences
or tie conventions to affect the verdict.
Schema validation: all four required JSON reports pass their staged Draft 2020-12 schemas.
CSV validation: exact required header, six unique outcomes in requested order.
All six numerical sample sizes agree with the paper's observations row.
Input integrity: SHA256 recheck passed for all {checked_inputs} staged input files.
Extracted author .do files are byte-for-byte identical to zip entries.
repair_log.json records no repairs because no author code was changed.

COMPARISON
"""
    for row in comparison:
        log += (
            f"{row['outcome']}: paper={row['paper_value']}; code={row['code_value']}; "
            f"decimals={row['decimals']}; rounded={row['rounded_code_value']}; "
            f"match={row['is_match']}\n"
        )
    log += f"\nVERDICT: {label}; matched={matched}; total={total}; match_rate={match_rate}.\n"
    log += (
        "Limitation: these are independently computed equivalents of the archived Stata\n"
        "point estimates, not outputs from a licensed Stata run. No claim is made about\n"
        "standard errors, other tables or end-to-end execution of master.do.\n"
    )
    (OUT / "execution_log.txt").write_text(log)
    assert all((OUT / name).is_file() for name in TASK["required_output_files"])
    print(json.dumps({"validation": "passed", "matched": matched, "total": total,
                      "match_rate": match_rate, "verdict": label}, indent=2))


if __name__ == "__main__":
    main()
