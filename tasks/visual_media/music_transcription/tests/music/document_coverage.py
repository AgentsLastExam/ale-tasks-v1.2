"""Sounding-part inventory for the document Judge and the check of its coverage answer
(v1.1's document_coverage.py).

Changes from v1.1: the inventory reads notes as leniently as notation.py does (a note with an
unreadable duration is left out, a part missing from the part list keeps its id as its name),
and a repeated part id gets a suffix so that every inventory entry has its own id.
"""

from fractions import Fraction

from .notation import _read_document


def sounding_part_inventory(content):
    document = _read_document(content)
    definitions = {part.get("id"): part for part in document.findall("part-list/score-part")}
    inventory = []
    seen = set()
    for part in document.findall("part"):
        divisions = 1
        sounding = []
        for index, measure in enumerate(part.findall("measure"), start=1):
            try:
                divisions = int(measure.findtext("attributes/divisions", str(divisions)))
            except ValueError:
                pass
            notes = []
            for note in measure.findall("note"):
                if note.find("rest") is not None or note.find("cue") is not None:
                    continue
                pitch = note.find("pitch")
                written = "unpitched" if pitch is None else "".join(pitch.findtext(field, "") for field in ("step", "alter", "octave"))
                try:
                    quarters = str(Fraction(note.findtext("duration", "0")) / divisions)
                except (ValueError, ZeroDivisionError):
                    continue
                notes.append({"pitch": written, "quarters": quarters, "staff": note.findtext("staff", "1")})
            if notes:
                sounding.append({"measure": measure.get("number", str(index)), "notes": notes})
        if not sounding:
            continue
        definition = definitions.get(part.get("id"), part)
        identity = part.get("id") or "part"
        while identity in seen:
            identity += "+"
        seen.add(identity)
        inventory.append({
            "part_id": identity,
            "name": definition.findtext("part-name", part.get("id")),
            "abbreviation": definition.findtext("part-abbreviation", ""),
            "sounding_measures": [measure["measure"] for measure in sounding],
            "first": sounding[0],
            "last": sounding[-1],
        })
    return inventory


def validate_part_coverage(response, inventory, page_count):
    coverage = response.get("part_coverage")
    expected = {part["part_id"]: len(part["sounding_measures"]) for part in inventory}
    if not isinstance(coverage, list) or len(coverage) != len(expected):
        raise RuntimeError("Document judge did not review every sounding part")
    seen = set()
    missing = 0.0
    for entry in coverage:
        if not isinstance(entry, dict) or entry.get("part_id") not in expected or entry["part_id"] in seen:
            raise RuntimeError("Document judge returned invalid part identities")
        seen.add(entry["part_id"])
        loss = entry.get("missing_measures")
        if type(loss) not in (int, float) or not 0 <= loss <= expected[entry["part_id"]]:
            raise RuntimeError("Document judge returned an invalid sounding-measure loss")
        missing += loss
        if not isinstance(entry.get("evidence"), str) or not entry["evidence"].strip():
            raise RuntimeError("Document judge returned invalid part evidence")
        if loss == 0:
            for field in ("first_page", "last_page"):
                if type(entry.get(field)) is not int or not 1 <= entry[field] <= page_count:
                    raise RuntimeError("Document judge omitted submitted-page coverage")
            if not isinstance(entry.get("staff"), str) or not entry["staff"].strip():
                raise RuntimeError("Document judge omitted visible staff identification")
    total = sum(expected.values())
    return (total - missing) / total if total else 0.0
