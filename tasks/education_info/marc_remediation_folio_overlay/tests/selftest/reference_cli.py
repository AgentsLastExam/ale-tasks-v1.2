"""Reference CLI for the MARC remediation and FOLIO overlay Task.

Written from the instruction, OUTPUT_CONTRACT.md and cataloging_policy.md (it is the audit's
independent implementation, which reproduces v1.1's three reference outputs exactly). Standard
library only.

usage: python scripts/remediate_catalog.py --case-dir <case_dir> --output-dir <output_dir>
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

NS = "http://www.loc.gov/MARC21/slim"
ET.register_namespace("", NS)

COLUMNS = ["record_id", "normalized_oclc", "match_key", "matched_instance_hrid", "action", "reason"]
PROFILES = {
    "folioRelease": "Sunflower R1 2025",
    "jobProfileName": "LIS Legacy MARC Remediation Overlay",
    "matchProfiles": ["MARC 035$a OCLC to Instance", "MARC 010$a LCCN to Instance", "MARC 020$a ISBN to Instance"],
    "actionProfiles": ["Update instance", "Create instance", "Create/update holdings", "Create item", "Modify SRS MARC"],
}
CARRIERS = {
    False: [("337", [("a", "unmediated"), ("b", "n"), ("2", "rdamedia")]),
            ("338", [("a", "volume"), ("b", "nc"), ("2", "rdacarrier")])],
    True: [("337", [("a", "computer"), ("b", "c"), ("2", "rdamedia")]),
           ("338", [("a", "online resource"), ("b", "cr"), ("2", "rdacarrier")])],
}


def q(tag: str) -> str:
    return f"{{{NS}}}{tag}"


def controlfield(record: ET.Element, tag: str) -> ET.Element | None:
    for field in record.findall(q("controlfield")):
        if field.get("tag") == tag:
            return field
    return None


def datafields(record: ET.Element, tag: str) -> list[ET.Element]:
    return [field for field in record.findall(q("datafield")) if field.get("tag") == tag]


def subfields(field: ET.Element, code: str) -> list[ET.Element]:
    return [sub for sub in field.findall(q("subfield")) if sub.get("code") == code]


def first(field: ET.Element | None, code: str) -> str:
    if field is None:
        return ""
    found = subfields(field, code)
    return (found[0].text or "").strip() if found else ""


def digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def normalize_lccn(value: str | None) -> str:
    """LCCN for matching: no blanks, no suffix after '/', a hyphenated year-serial padded to 6."""
    value = (value or "").strip().split("/")[0].replace(" ", "")
    if "-" in value:
        prefix, serial = value.split("-", 1)
        value = prefix + re.sub(r"\D", "", serial).zfill(6)
    return re.sub(r"[^0-9a-z]", "", value.lower())


def normalize_isbn(value: str | None) -> str:
    """ISBN for matching: the first token, digits and X only."""
    value = (value or "").strip().split(" ")[0]
    return re.sub(r"[^0-9Xx]", "", value).upper()


def add_field(record: ET.Element, tag: str, pairs: list[tuple[str, str]]) -> ET.Element:
    field = ET.SubElement(record, q("datafield"), {"tag": tag, "ind1": " ", "ind2": " "})
    for code, text in pairs:
        ET.SubElement(field, q("subfield"), {"code": code}).text = text
    return field


def describe(record: ET.Element) -> dict:
    """Identifiers and completeness of one incoming record."""
    f001, f003 = controlfield(record, "001"), controlfield(record, "003")
    record_id = (f001.text or "").strip() if f001 is not None else ""
    owner = (f003.text or "").strip() if f003 is not None else ""
    oclc = ""
    for field in datafields(record, "035"):
        for sub in subfields(field, "a"):
            if "ocolc" in (sub.text or "").lower() and digits(sub.text):
                oclc = oclc or digits(sub.text)
    if not oclc and owner.upper() == "OCOLC":
        oclc = digits(record_id)
    vendor = any(first(field, "a").upper() == "VENDOR" for field in datafields(record, "040"))
    rank = int(bool(datafields(record, "100"))) + int(bool(datafields(record, "300"))) + int(not vendor)
    return {"record": record, "record_id": record_id, "owner": owner, "oclc": oclc, "rank": rank}


def rda_state(record: ET.Element) -> list:
    """Comparable content of the fields affected by the RDA rules."""
    state = []
    for tag in ("040", "245", "336", "337", "338"):
        for field in datafields(record, tag):
            values = [(sub.get("code"), (sub.text or "").strip()) for sub in field.findall(q("subfield"))]
            state.append((tag, field.get("ind1"), field.get("ind2"), sorted(values, key=lambda pair: pair[0])))
    return state


def remediate(item: dict, authority: list[dict]) -> tuple[int, bool]:
    """Return the number of authority applications and whether RDA content changed."""
    record = item["record"]
    before = rda_state(record)
    if item["owner"].upper() == "OCOLC":
        controlfield(record, "001").text = digits(item["record_id"])
    for field in datafields(record, "035"):
        for sub in subfields(field, "a"):
            if "ocolc" in (sub.text or "").lower():
                sub.text = "(OCoLC)" + digits(sub.text)
    f040 = datafields(record, "040") or [add_field(record, "040", [])]
    for code, value in (("b", "eng"), ("e", "rda")):
        found = subfields(f040[0], code)
        if found:
            found[0].text = value
        else:
            ET.SubElement(f040[0], q("subfield"), {"code": code}).text = value
    for field in datafields(record, "245"):
        for sub in subfields(field, "h"):
            field.remove(sub)
    online = any(first(field, "a").upper() == "ONLINE" for field in datafields(record, "949"))
    if not online:
        online = any("online resource" in (sub.text or "").lower()
                     for field in datafields(record, "300") for sub in subfields(field, "a"))
    for tag in ("336", "337", "338"):
        for field in datafields(record, tag):
            record.remove(field)
    add_field(record, "336", [("a", "text"), ("b", "txt"), ("2", "rdacontent")])
    for tag, pairs in CARRIERS[online]:
        add_field(record, tag, pairs)
    applied = 0
    for tag in ("100", "700", "650"):
        for field in datafields(record, tag):
            found = subfields(field, "a")
            if not found:
                continue
            heading = (found[0].text or "").strip()
            for row in authority:
                if row["tag"].strip() == tag and row["wrong_form"].strip() == heading:
                    found[0].text = row["authorized_form"].strip()
                    ET.SubElement(field, q("subfield"), {"code": "0"}).text = row["uri"].strip()
                    applied += 1  # identity rows count too: they add $0
                    break
    return applied, before != rda_state(record)


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    case, out = Path(args.case_dir), Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    records = ET.parse(case / "legacy_records.xml").getroot().findall(q("record"))
    instances = read_csv(case / "folio_instances.csv")
    authority = read_csv(case / "authority_map.csv")
    locations = {row["local_code"].strip().upper(): row for row in read_csv(case / "location_map.csv")}
    by_oclc = {digits(row["oclc"]): row for row in instances if digits(row["oclc"])}
    by_lccn = {normalize_lccn(row["lccn"]): row for row in instances if normalize_lccn(row["lccn"])}
    by_isbn = {normalize_isbn(row["isbn"]): row for row in instances if normalize_isbn(row["isbn"])}

    items = [describe(record) for record in records]
    survivor = {}  # normalized OCLC -> index of the most complete record; ties keep the earlier one
    for index, item in enumerate(items):
        if item["oclc"]:
            best = survivor.get(item["oclc"])
            if best is None or item["rank"] > items[best]["rank"]:
                survivor[item["oclc"]] = index

    qa = dict(records_received=len(items), active_records=0, duplicate_suppressions=0, update_instance_actions=0,
              create_instance_actions=0, rda_conversions=0, authority_replacements=0, holdings_payloads=0,
              item_payloads=0)
    rows, plan_records, active = [], [], []
    for index, item in enumerate(items):
        record = item["record"]
        oclc = f"(OCoLC){item['oclc']}" if item["oclc"] else ""
        if item["oclc"] and survivor[item["oclc"]] != index:
            rows.append(dict(record_id=item["record_id"], normalized_oclc=oclc, match_key="duplicate_oclc",
                             matched_instance_hrid="", action="suppress_duplicate",
                             reason="Weaker duplicate of a more complete record with the same OCLC number."))
            qa["duplicate_suppressions"] += 1
            continue
        match, key = None, "no_match"
        if item["oclc"] in by_oclc:
            match, key = by_oclc[item["oclc"]], "oclc"
        if match is None:
            for field in datafields(record, "010"):
                lccn = normalize_lccn(first(field, "a"))
                if lccn in by_lccn:
                    match, key = by_lccn[lccn], "lccn"
                    break
        if match is None:
            for field in datafields(record, "020"):
                isbn = normalize_isbn(first(field, "a"))
                if isbn in by_isbn:
                    match, key = by_isbn[isbn], "isbn"
                    break
        action = "update_instance" if match else "create_instance"
        qa["update_instance_actions" if match else "create_instance_actions"] += 1
        hrid = match["instance_hrid"] if match else ""
        rows.append(dict(record_id=item["record_id"], normalized_oclc=oclc, match_key=key, matched_instance_hrid=hrid,
                         action=action, reason=(f"Matched FOLIO instance on {key}." if match
                                                else "No FOLIO instance matched; create.")))

        applied, converted = remediate(item, authority)
        qa["authority_replacements"] += applied
        qa["rda_conversions"] += int(converted)
        active.append(record)

        title = ""
        for field in datafields(record, "245"):
            title = re.sub(r"[\s/:.]+$", "", first(field, "a"))
            break
        f949 = (datafields(record, "949") or [None])[0]
        location = locations.get(first(f949, "a").upper(), {})
        holdings = {"source": "MARC 949 mapping", "callNumber": first(f949, "b"),
                    "permanentLocationId": location.get("permanent_location_id", "")}
        if match:
            holdings["holdingsHrid"] = match["holdings_hrid"]
        plan_records.append({
            "record_id": item["record_id"], "action": action, "match_key": key, "matched_instance_hrid": hrid,
            "source_record_id": match["source_record_id"] if match else "",
            "instance": {"source": "MARC", "status": "Cataloged", "title": title},
            "holdings": holdings,
            "item": {"barcode": first(f949, "e"), "materialTypeId": location.get("material_type_id", ""),
                     "permanentLoanTypeId": location.get("loan_type_id", ""), "status": {"name": "Available"}},
            "srs": {"normalizedOclc": oclc, "rdaConverted": converted},
        })
    qa["active_records"] = qa["holdings_payloads"] = qa["item_payloads"] = len(active)

    collection = ET.Element(q("collection"))
    collection.extend(active)
    ET.indent(ET.ElementTree(collection), space="  ")
    ET.ElementTree(collection).write(out / "remediated_records.xml", encoding="utf-8", xml_declaration=True)
    with (out / "overlay_decisions.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    plan = {**PROFILES, "records": plan_records}
    (out / "folio_import_plan.json").write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "qa_report.json").write_text(json.dumps(qa, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    memo = [
        "# Cataloging handoff", "", "## Decisions", "",
        f"- {qa['records_received']} records received; {qa['active_records']} active after suppressing "
        f"{qa['duplicate_suppressions']} weaker duplicates.",
        f"- {qa['update_instance_actions']} overlays onto existing instances, {qa['create_instance_actions']} new instances.",
        f"- Job profile: {plan['jobProfileName']}",
        "- Match profiles: " + "; ".join(plan["matchProfiles"]),
        "- Action profiles: " + "; ".join(plan["actionProfiles"]),
        "", "## Unresolved assumptions", "",
        "- Duplicate survivor ranking counts the presence of 100, 300 and a non-VENDOR 040$a; ties keep the earlier record.",
        "",
    ]
    (out / "remediation_summary.md").write_text("\n".join(memo), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
