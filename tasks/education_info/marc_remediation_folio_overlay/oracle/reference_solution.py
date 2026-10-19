from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from catalog_remediation_lib import (
    add_datafield,
    control,
    datafields,
    first_subfield,
    normalize_oclc,
    q,
    set_control,
    subfield,
    subfields,
    write_csv,
    write_records,
)


PROFILES = {
    "folioRelease": "Sunflower R1 2025",
    "jobProfileName": "LIS Legacy MARC Remediation Overlay",
    "matchProfiles": [
        "MARC 035$a OCLC to Instance",
        "MARC 010$a LCCN to Instance",
        "MARC 020$a ISBN to Instance",
    ],
    "actionProfiles": [
        "Update instance",
        "Create instance",
        "Create/update holdings",
        "Create item",
        "Modify SRS MARC",
    ],
}
DECISION_COLUMNS = [
    "record_id", "normalized_oclc", "match_key", "matched_instance_hrid",
    "action", "reason",
]


def oclc_key(value: str) -> str:
    """Do not reinterpret identifiers owned by another agency as OCLC."""
    value = value.strip()
    if re.match(r"^\(\s*OCoLC\s*\)", value, re.IGNORECASE):
        return normalize_oclc(value)
    if re.fullmatch(r"(?:(?:ocm|ocn|on)\s*)?[\d\s.,-]+", value, re.IGNORECASE):
        return normalize_oclc(value)
    return ""


def lccn_key(value: str) -> str:
    value = re.sub(r"\s+", "", value).split("/", 1)[0].lower()
    match = re.fullmatch(r"([a-z]*\d{2}(?:\d{2})?)-(\d{1,6})", value)
    if match:
        return match[1] + match[2].zfill(6)
    return value.replace("-", "")


def isbn_key(value: str) -> str:
    # Qualifiers and prices are bibliographic content, not identifier digits.
    value = re.sub(r"^ISBN(?:-1[03])?\s*:?\s*", "", value.strip(), flags=re.I)
    match = re.match(r"[\dXx][\dXx\s-]*", value)
    return re.sub(r"[\s-]", "", match[0]).upper() if match else ""


NORMALIZERS = {"oclc": oclc_key, "lccn": lccn_key, "isbn": isbn_key}


def values(record: ET.Element, tag: str, code: str) -> list[str]:
    return [value for field in datafields(record, tag)
            for value in subfields(field, code) if value]


def identifiers(record: ET.Element) -> dict[str, list[str]]:
    oclcs = [oclc_key(value) for value in values(record, "035", "a")]
    oclcs = [value for value in oclcs if value]
    if not oclcs and control(record, "003").casefold() == "ocolc":
        value = oclc_key(control(record, "001"))
        if value:
            oclcs.append(value)
    return {
        "oclc": list(dict.fromkeys(oclcs)),
        "lccn": list(dict.fromkeys(filter(None, map(lccn_key, values(record, "010", "a"))))),
        "isbn": list(dict.fromkeys(filter(None, map(isbn_key, values(record, "020", "a"))))),
    }


def read_table(path: Path, columns: set[str]) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = columns - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path.name}: missing columns {', '.join(sorted(missing))}")
        rows = []
        for line_number, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{path.name}:{line_number}: malformed CSV row")
            rows.append({key: value.strip() for key, value in row.items()})
        return rows


def read_mnemonic(path: Path) -> list[ET.Element]:
    records = []
    record = None
    with path.open(encoding="utf-8-sig") as handle:
        for line_number, raw in enumerate(handle, 1):
            line = raw.rstrip("\r\n")
            if not line.strip():
                continue
            match = re.fullmatch(r"=(LDR|\d{3})  (.*)", line)
            if not match:
                raise ValueError(f"{path.name}:{line_number}: invalid mnemonic field")
            tag, text = match.groups()
            if tag == "LDR":
                record = ET.Element(q("record"))
                ET.SubElement(record, q("leader")).text = text.replace("\\", " ")
                records.append(record)
            elif record is None:
                raise ValueError(f"{path.name}:{line_number}: field before leader")
            elif int(tag) < 10:
                ET.SubElement(record, q("controlfield"), {"tag": tag}).text = text.replace("\\", " ")
            else:
                if len(text) < 2 or (text[2:] and not text[2:].startswith("$")):
                    raise ValueError(f"{path.name}:{line_number}: invalid datafield")
                pairs = re.findall(r"\$([a-z0-9])([^$]*)", text[2:])
                add_datafield(
                    record, tag, text[0].replace("\\", " "), text[1].replace("\\", " "),
                    [(code, value.replace("{dollar}", "$")) for code, value in pairs],
                )
    return records


def read_batch(case_dir: Path) -> list[ET.Element]:
    xml_path = case_dir / "legacy_records.xml"
    if not xml_path.exists():
        return read_mnemonic(case_dir / "legacy_records.mrk")
    root = ET.parse(xml_path).getroot()
    # Accept both standard MARCXML and the same structure without a namespace.
    for element in root.iter():
        if not element.tag.startswith("{"):
            element.tag = q(element.tag)
    if root.tag == q("record"):
        return [root]
    if root.tag != q("collection"):
        raise ValueError(f"{xml_path.name}: expected a MARCXML collection or record")
    return list(root.findall(q("record")))


def completeness(record: ET.Element) -> int:
    agency = first_subfield(record, "040", "a")
    return sum((
        bool(datafields(record, "100")),
        bool(datafields(record, "300")),
        bool(agency) and agency.upper() != "VENDOR",
    ))


def survivor_indices(records: list[ET.Element], keys: list[dict]) -> dict[int, int]:
    """Map each input position to its survivor; never key provenance by 001."""
    winners = {}
    for index, record in enumerate(records):
        oclc = next(iter(keys[index]["oclc"]), "")
        if oclc and (oclc not in winners
                     or completeness(record) > completeness(records[winners[oclc]])):
            winners[oclc] = index
    return {
        index: winners.get(next(iter(keys[index]["oclc"]), ""), index)
        for index in range(len(records))
    }


def ensure_subfield(field: ET.Element, code: str, value: str) -> bool:
    existing = field.findall(f"{q('subfield')}[@code='{code}']")
    changed = not existing
    if not existing:
        existing = [ET.SubElement(field, q("subfield"), {"code": code})]
    for element in existing:
        if (element.text or "").strip() != value:
            element.text = value
            changed = True
    return changed


def normalize_record_identifiers(record: ET.Element) -> None:
    for field in datafields(record, "035"):
        for element in field.findall(f"{q('subfield')}[@code='a']"):
            normalized = oclc_key(element.text or "")
            if normalized:
                element.text = normalized
    if control(record, "003").casefold() == "ocolc":
        normalized = oclc_key(control(record, "001"))
        if normalized:
            set_control(record, "001", normalized.removeprefix("(OCoLC)"))
            set_control(record, "003", "OCoLC")


def convert_rda(record: ET.Element) -> bool:
    changed = False
    fields = datafields(record, "040")
    if not fields:
        fields = [add_datafield(record, "040")]
        changed = True
    for field in fields:
        for code, value in (("b", "eng"), ("e", "rda")):
            changed = ensure_subfield(field, code, value) or changed
    for field in datafields(record, "245"):
        for element in list(field):
            if element.get("code") == "h":
                field.remove(element)
                changed = True
    online = (
        any(value.upper() == "ONLINE" for value in values(record, "949", "a"))
        or any("online resource" in value.casefold() for value in values(record, "300", "a"))
    )
    rda_fields = (
        ("336", "text", "txt", "rdacontent"),
        ("337", "computer" if online else "unmediated", "c" if online else "n", "rdamedia"),
        ("338", "online resource" if online else "volume", "cr" if online else "nc", "rdacarrier"),
    )
    for tag, term, code, source in rda_fields:
        fields = datafields(record, tag)
        if not fields:
            fields = [add_datafield(record, tag)]
            changed = True
        for field in fields:
            for subcode, value in (("a", term), ("b", code), ("2", source)):
                changed = ensure_subfield(field, subcode, value) or changed
    return changed


def apply_authorities(record: ET.Element, authorities: dict) -> int:
    replacements = 0
    for tag in ("100", "700", "650"):
        for field in datafields(record, tag):
            changed = False
            for element in field.findall(f"{q('subfield')}[@code='a']"):
                mapping = authorities.get((tag, (element.text or "").strip()))
                if mapping is None:
                    continue
                if (element.text or "").strip() != mapping["authorized_form"]:
                    element.text = mapping["authorized_form"]
                    changed = True
                if mapping["uri"] not in subfields(field, "0"):
                    ET.SubElement(field, q("subfield"), {"code": "0"}).text = mapping["uri"]
                    changed = True
            replacements += changed
    return replacements


def inventory_indices(rows: list[dict]) -> dict:
    indices = {key: {} for key in NORMALIZERS}
    for row in rows:
        for key, normalize in NORMALIZERS.items():
            value = normalize(row[key])
            if value:
                indices[key].setdefault(value, []).append(row)
    return indices


def find_match(keys: dict, indices: dict, notes: list[str], record_id: str) -> tuple[str, dict | None]:
    for key in ("oclc", "lccn", "isbn"):
        for value in keys[key]:
            matches = indices[key].get(value, [])
            if matches:
                if len(matches) > 1:
                    notes.append(
                        f"Record {record_id}: multiple inventory rows share {key} {value}; "
                        f"selected the first snapshot row ({matches[0]['instance_hrid']})."
                    )
                return key, matches[0]
    return "no_match", None


def local_payloads(record: ET.Element, locations: dict, match: dict | None) -> tuple[dict, dict]:
    fields = datafields(record, "949")
    if len(fields) != 1:
        raise ValueError(
            f"Record {control(record, '001')}: expected one 949 for the singular "
            f"holdings/item contract, found {len(fields)}"
        )
    field = fields[0]
    code = subfield(field, "a").upper()
    if code not in locations:
        raise ValueError(f"Record {control(record, '001')}: unmapped 949$a location {code!r}")
    location = locations[code]
    holdings = {
        "source": "MARC 949 mapping",
        "callNumber": subfield(field, "b"),
        "permanentLocationId": location["permanent_location_id"],
    }
    if match is not None:
        holdings["holdingsHrid"] = match["holdings_hrid"]
    item = {
        "barcode": subfield(field, "e"),
        "materialTypeId": location["material_type_id"],
        "permanentLoanTypeId": location["loan_type_id"],
        "status": {"name": "Available"},
    }
    return holdings, item


def build_package(case_dir: Path) -> tuple[list, list, dict, dict, list[str]]:
    # Policies are supplied with every case; rules below implement their schema.
    (case_dir / "cataloging_policy.md").read_text(encoding="utf-8")
    records = read_batch(case_dir)
    inventory = read_table(case_dir / "folio_instances.csv", {
        "instance_hrid", "source_record_id", "oclc", "isbn", "lccn", "holdings_hrid", "status",
    })
    authority_rows = read_table(case_dir / "authority_map.csv", {
        "wrong_form", "authorized_form", "uri", "tag",
    })
    location_rows = read_table(case_dir / "location_map.csv", {
        "local_code", "permanent_location_id", "loan_type_id", "material_type_id",
    })
    authorities = {}
    for row in authority_rows:
        key = (row["tag"], row["wrong_form"])
        if key in authorities and authorities[key] != row:
            raise ValueError(f"Conflicting authority mappings for {key}")
        authorities[key] = row
    locations = {}
    for row in location_rows:
        code = row["local_code"].upper()
        if code in locations and locations[code] != row:
            raise ValueError(f"Conflicting location mappings for {code}")
        locations[code] = row
    original_ids = []
    for position, record in enumerate(records, 1):
        field = record.find(f"{q('controlfield')}[@tag='001']")
        if field is None or not (field.text or "").strip():
            raise ValueError(f"Input record {position}: missing 001 provenance")
        original_ids.append(field.text)
    keys = [identifiers(record) for record in records]
    survivors = survivor_indices(records, keys)
    indices = inventory_indices(inventory)
    active, decisions, payloads, notes = [], [], [], []
    qa = dict.fromkeys([
        "records_received", "active_records", "duplicate_suppressions",
        "update_instance_actions", "create_instance_actions", "rda_conversions",
        "authority_replacements", "holdings_payloads", "item_payloads",
    ], 0)
    qa["records_received"] = len(records)
    for index, record in enumerate(records):
        record_id = original_ids[index]
        normalized_oclc = next(iter(keys[index]["oclc"]), "")
        if survivors[index] != index:
            winner = survivors[index]
            decisions.append({
                "record_id": record_id, "normalized_oclc": normalized_oclc,
                "match_key": "duplicate_oclc", "matched_instance_hrid": "",
                "action": "suppress_duplicate",
                "reason": (
                    f"Same normalized OCLC as retained input record {winner + 1} "
                    f"({original_ids[winner]}); completeness score "
                    f"{completeness(record)} versus {completeness(records[winner])}. "
                    "Input order breaks equal-score ties."
                ),
            })
            qa["duplicate_suppressions"] += 1
            continue
        match_key, match = find_match(keys[index], indices, notes, record_id)
        action = "update_instance" if match is not None else "create_instance"
        decision = {
            "record_id": record_id,
            "normalized_oclc": normalized_oclc,
            "match_key": match_key,
            "matched_instance_hrid": match["instance_hrid"] if match is not None else "",
            "action": action,
            "reason": (
                f"Matched inventory by {match_key}; set instance status to Cataloged."
                if match is not None else "No normalized OCLC, LCCN, or ISBN inventory match."
            ),
        }
        normalize_record_identifiers(record)
        converted = convert_rda(record)
        qa["authority_replacements"] += apply_authorities(record, authorities)
        holdings, item = local_payloads(record, locations, match)
        payloads.append({
            **{key: decision[key] for key in (
                "record_id", "action", "match_key", "matched_instance_hrid",
            )},
            "source_record_id": match["source_record_id"] if match is not None else "",
            "instance": {
                "source": "MARC", "status": "Cataloged",
                "title": first_subfield(record, "245", "a").rstrip(" /:.\t\r\n"),
            },
            "holdings": holdings,
            "item": item,
            "srs": {"normalizedOclc": normalized_oclc, "rdaConverted": converted},
        })
        decisions.append(decision)
        active.append(record)
        qa[action + "_actions"] += 1
        qa["rda_conversions"] += converted
    qa["active_records"] = len(active)
    qa["holdings_payloads"] = len(payloads)
    qa["item_payloads"] = len(payloads)
    return active, decisions, {**PROFILES, "records": payloads}, qa, notes


def handoff_memo(qa: dict, notes: list[str]) -> str:
    lines = [
        "# MARC Remediation Handoff", "", "## Decisions", "",
        f"- Received {qa['records_received']} records; retained {qa['active_records']} "
        f"and suppressed {qa['duplicate_suppressions']} incoming OCLC duplicates.",
        f"- Planned {qa['update_instance_actions']} instance updates and "
        f"{qa['create_instance_actions']} creates; all active instances are Cataloged.",
        f"- Completed {qa['rda_conversions']} RDA conversions and "
        f"{qa['authority_replacements']} authority field updates (including URI additions).",
        f"- Emitted {qa['holdings_payloads']} holdings and {qa['item_payloads']} item payloads.",
        "- Normalized OCLC 035$a and OCLC-owned 001; retained local 001/003, "
        "leaders, fixed fields, and other bibliographic content. LCCN/ISBN normalization "
        "is for matching only; original 010/020 values remain in MARC.",
        "- Matched OCLC before LCCN before ISBN. Applied tag-specific exact authority "
        "crosswalks, retaining relationship terms and adding authority URIs.",
        "- Ensured 040$b eng and 040$e rda, removed every 245$h, and supplied "
        "336/337/338 terms, codes, and vocabulary sources. ONLINE in 949$a overrides "
        "printed-page descriptions; otherwise 'online resource' in 300$a selects online.",
        "- Location mappings supply material and loan types; 949$c/$d hints do not "
        "override them. Original 300 and 949 fields are preserved.",
        "", "## Unresolved assumptions", "",
        "- Duplicate completeness awards one point each for 100, 300, and a nonempty "
        "non-VENDOR 040$a; equal scores retain the earliest input record. Records "
        "without an OCLC key are not deduplicated on missing values, LCCN, or ISBN.",
        "- The first usable 035$a OCLC is the duplicate key; OCLC-owned 001 is a "
        "fallback. All usable identifiers are considered for inventory matching. "
        "Equal-priority matches use input identifier order, then snapshot row order.",
        "- The interchange schema supports one 949 holdings/item pair per active "
        "record. Missing/multiple 949 fields or unmapped locations stop the run "
        "rather than inventing IDs or silently discarding holdings.",
        "- XML is authoritative when both source formats exist; mnemonic input is "
        "used when XML is absent. No live tenant or authority service was contacted.",
        "- Source and holdings HRIDs are taken from the supplied snapshot; new IDs "
        "are left for FOLIO. Payloads are the specified interchange format, not live API bodies.",
    ]
    lines.extend(f"- {note}" for note in notes)
    lines.extend([
        "", "## FOLIO profiles", "",
        f"- Release: {PROFILES['folioRelease']}",
        f"- Job: {PROFILES['jobProfileName']}",
    ])
    lines.extend(f"- Match: {name}" for name in PROFILES["matchProfiles"])
    lines.extend(f"- Action: {name}" for name in PROFILES["actionProfiles"])
    return "\n".join(lines) + "\n"


def remediate(case_dir: Path, output_dir: Path) -> dict:
    active, decisions, plan, qa, notes = build_package(case_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_records(output_dir / "remediated_records.xml", active)
    write_csv(output_dir / "overlay_decisions.csv", decisions, DECISION_COLUMNS)
    for name, data in (("folio_import_plan.json", plan), ("qa_report.json", qa)):
        (output_dir / name).write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
        )
    (output_dir / "remediation_summary.md").write_text(handoff_memo(qa, notes), encoding="utf-8")
    return qa


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--case-dir",
        required=True,
        help=(
            "Directory containing legacy_records.xml, legacy_records.mrk, "
            "folio_instances.csv, authority_map.csv, location_map.csv, and "
            "cataloging_policy.md. Process each supplied case directory "
            "with the same schema through this argument."
        ),
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        help="Directory where the five required output artifacts must be written.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    case_dir = Path(args.case_dir)
    output_dir = Path(args.output_dir)
    try:
        qa = remediate(case_dir, output_dir)
    except (OSError, ValueError, ET.ParseError, csv.Error) as error:
        print(f"Remediation failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps(qa, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
