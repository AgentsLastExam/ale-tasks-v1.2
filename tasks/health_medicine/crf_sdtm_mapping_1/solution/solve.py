"""Reference solution: derive the CM mapping from the source documents, as an agent would.

It reads every page of the annotated CRF with pdftotext, finds the Concomitant Medications
forms by their title, and assigns each CM/SUPPCM annotation on a form to the numbered question
it sits under (a header annotation above question 1 is a form-header constant; an annotation
below a question's "End Date:" line belongs to that unnumbered follow-up). Fields are named by
the instruction's aCRF:<page>:<question> locators, because the PDFs' text layer drops letters
("dentifier", "Med cat on") in both CRFs. Origins, code lists and data types come from
sdtm_define.xml (lxml), the SUPPCM value-level item through VL.SUPPCM.QVAL and its QNAM
WhereClause; annotated constants are matched against the variable's code list where it has one.
Roles follow the instruction's convention. It writes rules with the Ongoing branch and notes
citing the aCRF page, the sample CRF page and the ItemDef.
"""

import csv
import re
import subprocess
import sys
from pathlib import Path

from lxml import etree

BASE = Path("/media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base")
DOCS = BASE / "input" / "source_documents"
OUTPUT = BASE / "output" / "cm_mapping.csv"
NS = {"o": "http://www.cdisc.org/ns/odm/v1.3", "def": "http://www.cdisc.org/ns/def/v2.0"}
COLUMNS = ["crf_form", "crf_field_label", "crf_item_or_placeholder", "sdtm_dataset", "sdtm_variable",
           "role", "origin", "mapping_rule", "controlled_terms_or_expected_values", "goes_to_suppqual",
           "notes"]
TITLE = re.compile(r"C4591001:\s*(CONCOMITANT MEDICATIONS - .*?\([^)]*\))\s*-\s*Repeating Form")
QUESTION = re.compile(r"^\s*(\d+)\.\s+\S")
TOKEN = re.compile(r"(?<![A-Za-z0-9_])(CM[A-Z]{2,6})(?![A-Za-z0-9_])")
ROLE = {"CMSPID": "Identifier", "CMTRT": "Topic", "CMCAT": "Grouping Qualifier",
        "CMSCAT": "Grouping Qualifier", "CMDECOD": "Synonym Qualifier", "CMDOSE": "Record Qualifier",
        "CMDOSTXT": "Record Qualifier", "CMDOSU": "Variable Qualifier", "CMDOSFRQ": "Variable Qualifier",
        "CMROUTE": "Variable Qualifier", "CMSTDTC": "Timing", "CMENDTC": "Timing", "CMENRTPT": "Timing",
        "CMENTPT": "Timing"}


def pages(pdf: Path) -> list[str]:
    info = subprocess.run(["pdfinfo", str(pdf)], check=True, capture_output=True, text=True).stdout
    count = int(re.search(r"^Pages:\s*(\d+)", info, re.M).group(1))
    return [subprocess.run(["pdftotext", "-layout", "-f", str(n), "-l", str(n), str(pdf), "-"],
                           check=True, capture_output=True, text=True).stdout for n in range(1, count + 1)]


class Define:
    def __init__(self, path: Path):
        self.root = etree.parse(str(path)).getroot()

    def one(self, xpath: str, **values):
        found = self.root.xpath(xpath, namespaces=NS, **values)
        if len(found) != 1:
            raise LookupError(f"{xpath} {values}: {len(found)} matches")
        return found[0]

    def item(self, dataset: str, variable: str):
        """(ItemDef, OID) of a CM variable, or of the SUPPCM QVAL value-level item for a QNAM."""
        if dataset == "CM":
            return self.one("//o:ItemDef[@OID=$oid]", oid=f"IT.CM.{variable}")
        clause = self.one("//def:WhereClauseDef[o:RangeCheck[@def:ItemOID='IT.SUPPCM.QNAM']"
                          "/o:CheckValue=$q]", q=variable)
        ref = self.one("//def:ValueListDef[@OID='VL.SUPPCM.QVAL']/o:ItemRef"
                       "[def:WhereClauseRef/@WhereClauseOID=$wc]", wc=clause.get("OID"))
        return self.one("//o:ItemDef[@OID=$oid]", oid=ref.get("ItemOID"))

    def codelist_values(self, oid: str) -> list[str]:
        return [item.get("CodedValue") for item in self.root.xpath(
            "//o:CodeList[@OID=$oid]/o:CodeListItem", namespaces=NS, oid=oid)]


def segments(line: str, start: int) -> list[str]:
    """Text runs of a layout line that begin at or right of column start."""
    return [m.group(0).strip() for m in re.finditer(r"\S+(?: \S+)*", line) if m.start() >= start]


def parse_form(text: str):
    """The form's title and its annotations: (question, follow-up, variable, dataset, constant text)."""
    lines = text.splitlines()
    title_line = next(i for i, line in enumerate(lines) if TITLE.search(line))
    title = TITLE.search(lines[title_line]).group(1)
    question, follow_up, found = "header", False, []
    for index, line in enumerate(lines[title_line + 1:], title_line + 1):
        match = QUESTION.match(line)
        if match:
            question, follow_up = match.group(1), False
        if question != "header" and "End Date:" in line:
            follow_up = True
        for token in TOKEN.finditer(line):
            variable = token.group(1)
            rest = line[token.end():]
            dataset = "SUPPCM" if re.match(r"\s+in\s+SUPPCM\b", rest) else "CM"
            constant = wrapped = None
            assigned = re.match(r"\s*=\s*(.+?)(?=\s+CM[A-Z]{2,6}\s*=|\s{2,}|$)", rest)
            if assigned:
                constant = assigned.group(1).strip()
                below = lines[index + 1] if index + 1 < len(lines) else ""
                # the text the next line has in the same column, where a long constant wraps
                runs = [m for m in re.finditer(r"\S+(?: \S+)*", below) if abs(m.start() - token.start()) <= 3]
                wrapped = runs[0].group(0) if runs else None
            found.append({"question": question, "follow_up": follow_up, "variable": variable,
                          "dataset": dataset, "constant": constant, "wrapped": wrapped})
    return title, lines, found


def category_values(lines: list[str], start: int, stop: int, column: int, allowed: list[str]) -> list[str]:
    """CMCAT options printed in the answer column of the Category question (lines start..stop)."""
    values = []
    for line in lines[start:stop]:
        for text in segments(line, column):
            text = TOKEN.sub("", text).strip()
            if text in allowed and text not in values:
                values.append(text)
    return values


def main() -> None:
    define = Define(DOCS / "sdtm_define.xml")
    acrf = pages(DOCS / "annotated_crf.pdf")
    sample = pages(DOCS / "sample_crf.pdf")
    sample_page = {TITLE.search(text).group(1): number for number, text in enumerate(sample, 1)
                   if TITLE.search(text)}
    rows = []
    for page, text in enumerate(acrf, 1):
        if not TITLE.search(text):
            continue
        title, lines, annotations = parse_form(text)
        question_lines = {}
        for index, line in enumerate(lines):
            match = QUESTION.match(line)
            if match:
                question_lines.setdefault(match.group(1), (index, match.start(1)))
        for note in annotations:
            variable, dataset, question = note["variable"], note["dataset"], note["question"]
            item = define.item(dataset, variable)
            origin = item.find("def:Origin", NS).get("Type")
            codelist = item.find("o:CodeListRef", NS)
            codelist = codelist.get("CodeListOID") if codelist is not None else ""
            constants = []
            if variable == "CMCAT":
                index, column = question_lines[question]
                following = [i for i, _ in question_lines.values() if i > index]
                constants = category_values(lines, index, min(following, default=len(lines)),
                                            column + 20, define.codelist_values(codelist))
            elif note["constant"]:
                constant = note["constant"]
                if codelist:  # an annotated constant is a term of the variable's code list
                    allowed = define.codelist_values(codelist)
                    if constant not in allowed and note["wrapped"]:
                        constant = f"{constant} {note['wrapped']}"
                    if constant not in allowed:
                        raise LookupError(f"{variable} constant {constant!r} is not in {codelist}")
                constants = [constant]
            if constants:
                controlled = "; ".join(constants)
            elif codelist:
                controlled = codelist
            elif item.get("DataType") in ("date", "datetime"):
                controlled = "ISO 8601 date/datetime"
            else:
                controlled = ""
            locator = f"aCRF:{page}:{question}" + (":1" if note["follow_up"] else "")
            description = " ".join(item.find("o:Description/o:TranslatedText", NS).text.split())
            if question == "header":
                where = "form header"
            elif note["follow_up"]:
                where = f"End Date follow-up of question {question}"
            else:
                where = f"question {question}"
            if dataset == "SUPPCM":
                role = "Supplemental Qualifier"
                rule = (f"Create one SUPPCM record per CM record with QNAM = {variable}, QLABEL = "
                        f"'{description}' and QVAL = the dictionary code, linked to the parent record by IDVAR/IDVARVAL.")
            else:
                role = ROLE[variable]
                rule = rule_for(variable, description, controlled)
            rows.append({
                "crf_form": title, "crf_field_label": locator, "crf_item_or_placeholder": locator,
                "sdtm_dataset": dataset, "sdtm_variable": variable, "role": role, "origin": origin,
                "mapping_rule": rule, "controlled_terms_or_expected_values": controlled,
                "goes_to_suppqual": "YES" if dataset == "SUPPCM" else "NO",
                "notes": (f"aCRF physical page {page}, {where} ({title}); sample CRF page {sample_page[title]}; "
                          f"sdtm_define.xml {item.get('OID')} (Origin {origin})."),
            })
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} rows from {len({row['crf_form'] for row in rows})} forms -> {OUTPUT}", file=sys.stderr)


def rule_for(variable: str, description: str, controlled: str) -> str:
    """The transfer rule; Ongoing? is the question whose YES answer the aCRF annotates with
    CMENRTPT/CMENTPT and whose NO answer opens the End Date follow-up."""
    if variable == "CMCAT":
        return f"Assign CMCAT from the category printed on this form ({controlled})."
    if variable == "CMSCAT":
        return f"Assign CMSCAT = '{controlled}' to every record collected on this form (form-header annotation)."
    if variable == "CMENRTPT":
        return f"When Ongoing? is answered YES, set CMENRTPT = '{controlled}'."
    if variable == "CMENTPT":
        return f"When Ongoing? is answered YES (CMENRTPT = 'ONGOING'), set CMENTPT = '{controlled}'."
    if variable == "CMENDTC":
        return "When Ongoing? is answered NO, convert the collected End Date to ISO 8601 and store it in CMENDTC."
    if variable == "CMSTDTC":
        return "Convert the collected start date to ISO 8601 and store it in CMSTDTC."
    if variable in ("CMDOSE", "CMDOSTXT"):
        return (f"Map the collected Dose to {variable}; the aCRF annotates this field to both CMDOSE and "
                "CMDOSTXT, and the define gives no further rule.")
    if variable == "CMDECOD":
        return "Populate CMDECOD with the standardized medication name from dictionary coding."
    return f"Copy the collected value to {variable} ({description}) as recorded on the form."


if __name__ == "__main__":
    main()
