"""Read the scenario's FDS namelist fields; FDS itself checks input admissibility.

FDS reads a record from a line whose first non-blank character is ``&``, followed by the
namelist group name, up to the first ``/`` outside quotes; everything else is a comment. A
record's parameters are ``NAME=value[,value...]``; values are separated by commas or blanks,
strings are quoted with ' or ", and names are case-insensitive. ``parse`` follows those rules,
and every check below compares the parsed numbers, never the spelling.

The instruction's "FDS Deck" rules fall in two parts (``check``):

- the gate, that the deck describes this scenario: the required records, no placeholder, and
  what comes straight from the inputs: CHID, T_END, the one MESH's IJK and XB, SURF FIRE_SURF
  with RAMP_Q='HRR_RAMP', VENT FIRE_VENT with SURF_ID='FIRE_SURF', HRR_RAMP records, each
  opening as an OPEN vent on its boundary plane, each obstruction's XB, each detector's DEVC
  at its XYZ. With FDS 6.10.1 set-up (``setup_problems``), a failure scores the scenario 0;
- graded checks of what the agent computes: each of the nine HRR_RAMP points, no other
  HRR_RAMP point, HRRPUA, the fire vent's square, and each detector's PROP (quantity and
  values). The deck's score is the share of them that pass.

Tolerances, stated in the instruction: lengths 0.005 m, ramp times 0.01 s, ramp fractions
1e-4, T_END 0.01 s, HRRPUA 0.5 %, fire vent area 5 %, horizontal span difference
0.02 m, PROP values 0.05. ``setup_input`` changes only the TIME record's end time.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

REQUIRED_GROUPS = ("HEAD", "TIME", "MESH", "REAC", "SURF", "RAMP", "VENT", "OBST", "DEVC", "SLCF")
PLACEHOLDERS = ("TODO", "TBD", "PLACEHOLDER", "__")
LENGTH_TOL = 0.005
RAMP_T_TOL, RAMP_F_TOL = 0.01, 1e-4
T_END_TOL = 0.01
HRRPUA_REL_TOL = 0.005
FIRE_AREA_REL_TOL = 0.05
FIRE_SPAN_TOL = 4 * LENGTH_TOL
VECTOR_LENGTHS = {"IJK": 3, "XYZ": 3, "XB": 6}
PROP_TOL = 0.05
EPS = 1e-9  # a value exactly at a tolerance passes, whatever the binary rounding
SMOKE, HEAT = "CHAMBER OBSCURATION", "LINK TEMPERATURE"


@dataclass
class Record:
    group: str
    params: dict[str, list] = field(default_factory=dict)
    start: int = 0  # character offsets of the record in the deck text, '&' to '/'
    end: int = 0

    def text(self, name: str) -> str | None:
        values = self.params.get(name)
        if not values or len(values) != 1 or not isinstance(values[0], str):
            return None
        return values[0]

    def numbers(self, name: str) -> list[float] | None:
        values = self.params.get(name)
        if not values or not all(isinstance(v, float) for v in values):
            return None
        return values

    def number(self, name: str) -> float | None:
        values = self.numbers(name)
        return values[0] if values and len(values) == 1 else None


class DeckError(ValueError):
    pass


_NAME = re.compile(r"([A-Za-z][A-Za-z0-9_]*)\s*(\([^)=]*\))?\s*=")
_NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eEdD][+-]?\d+)?")


def _record_end(text: str, pos: int) -> int:
    """Index of the '/' that ends the record starting before ``pos``."""
    quote = None
    while pos < len(text):
        ch = text[pos]
        if quote:
            if ch == quote:
                if pos + 1 < len(text) and text[pos + 1] == quote:  # doubled quote inside a string
                    pos += 1
                else:
                    quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "/":
            return pos
        pos += 1
    raise DeckError("a record is not terminated by '/'")


def _split_values(raw: str) -> list:
    """Values of one parameter: quoted strings, numbers (Fortran D exponents, r*c repeats) or
    other tokens (logicals) as upper-case strings prefixed with '.' so they never equal an ID."""
    values, pos = [], 0
    while pos < len(raw):
        ch = raw[pos]
        if ch in " \t\r\n,":
            pos += 1
            continue
        if ch in "'\"":
            end, chunks = pos + 1, []
            while True:
                stop = raw.find(ch, end)
                if stop < 0:
                    raise DeckError("unterminated string")
                chunks.append(raw[end:stop])
                if stop + 1 < len(raw) and raw[stop + 1] == ch:
                    chunks.append(ch)
                    end = stop + 2
                    continue
                pos = stop + 1
                break
            values.append("".join(chunks))
            continue
        match = re.compile(r"[^\s,]+").match(raw, pos)
        token = match.group(0)
        pos = match.end()
        repeat = re.fullmatch(r"(\d+)\*(.+)", token)
        count, token = (int(repeat.group(1)), repeat.group(2)) if repeat else (1, token)
        if _NUMBER.fullmatch(token):
            number = float(token.replace("d", "e").replace("D", "e"))
            if not math.isfinite(number):
                raise DeckError(f"non-finite number {token}")
            values.extend([number] * min(count, 10000))
        else:
            values.extend(["." + token.upper().strip(".")] * min(count, 10000))
    return values


def _mask_strings(body: str) -> str:
    """``body`` with every quoted string (quotes included) replaced by 'Q's of the same length,
    so that names and separators are found outside strings only."""
    out, quote = [], None
    for ch in body:
        if quote:
            out.append("Q")
            if ch == quote:
                quote = None  # a doubled quote reopens at once, which masks the same
        elif ch in "'\"":
            quote = ch
            out.append("Q")
        else:
            out.append(ch)
    if quote:
        raise DeckError("unterminated string")
    return "".join(out)


def _assign_vector(params: dict[str, list], name: str, index: str, values: list) -> None:
    size = VECTOR_LENGTHS[name]
    section = re.fullmatch(r"\((\d+)(?::(\d+)(?::([+-]?\d+))?)?\)", re.sub(r"\s+", "", index))
    if not section:
        raise DeckError(f"unsupported {name} index {index[:40]}")
    first, last, stride = section.groups()
    start, stop, step = int(first), int(last or size), int(stride or 1)
    if not (1 <= start <= size and 1 <= stop <= size and step):
        raise DeckError(f"invalid {name} index {index[:40]}")
    positions = range(start - 1, stop if step > 0 else stop - 2, step)
    if len(values) > len(positions):
        raise DeckError(f"too many values for {name}{index[:40]}")
    vector = params.setdefault(name, [])
    vector.extend([None] * (size - len(vector)))
    for position, value in zip(positions, values):
        vector[position] = value


def _parse_params(body: str) -> dict[str, list]:
    """``NAME=values`` pairs of a record body."""
    masked = _mask_strings(body)
    starts = [m for m in _NAME.finditer(masked)
              if m.start() == 0 or masked[m.start() - 1] in " \t\r\n,"]
    if not starts:
        if masked.strip():
            raise DeckError("record text without NAME=value")
        return {}
    if masked[: starts[0].start()].strip():
        raise DeckError(f"text before the first parameter: {body[: starts[0].start()].strip()[:40]!r}")
    params: dict[str, list] = {}
    for i, match in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(body)
        name = match.group(1).upper()
        values = _split_values(body[match.end():end])
        if name == "T_END" and match.group(2):
            raise DeckError("T_END must be a scalar")
        if match.group(2) and name in VECTOR_LENGTHS:
            _assign_vector(params, name, match.group(2), values)
        elif match.group(2):
            params.setdefault(name, []).extend(values)
        else:
            params[name] = values
    return params


def parse(text: str) -> list[Record]:
    records = []
    pos = 0
    line_start = 0
    while line_start < len(text):
        line_end = text.find("\n", line_start)
        line_end = len(text) if line_end < 0 else line_end
        line = text[line_start:line_end]
        stripped = line.lstrip(" \t")
        if stripped.startswith("&"):
            amp = line_start + (len(line) - len(stripped))
            match = re.compile(r"&([A-Za-z]+)").match(text, amp)
            if match:
                end = _record_end(text, match.end())
                body = text[match.end():end]
                records.append(Record(match.group(1).upper(), _parse_params(body), amp, end + 1))
                pos = end + 1
                next_line = text.find("\n", pos)
                line_start = len(text) if next_line < 0 else next_line + 1
                continue
        line_start = line_end + 1
    return records


def setup_input(text: str, records: list[Record]) -> str:
    """Set only the checked T_END value to zero, leaving other options for FDS to check."""
    (time,) = [r for r in records if r.group == "TIME"]
    masked = _mask_strings(text[time.start:time.end - 1])
    assignment = list(re.finditer(r"(?i)(?<!\w)T_END\s*=[\s,]*([^\s,]+)", masked))[-1]
    return text[:time.start + assignment.start(1)] + "0." + text[time.start + assignment.end(1):]


def _close(a: float | None, b: float, tol: float) -> bool:
    return a is not None and math.isfinite(a) and abs(a - b) <= tol + EPS


def _box(values: list[float] | None) -> list[float] | None:
    """XB as (min, max) pairs, as FDS orders them."""
    if not values or len(values) != 6:
        return None
    return [v for a in range(3) for v in sorted(values[2 * a: 2 * a + 2])]


def _same_box(values: list[float] | None, expected: list[float]) -> bool:
    box = _box(values)
    return box is not None and all(abs(a - b) <= LENGTH_TOL + EPS for a, b in zip(box, expected))


def opening_plane(xb: str, room: list[float]) -> list[float]:
    """The OPEN vent an opening volume becomes: its thinnest dimension collapsed onto the
    exterior mesh boundary it touches (the instruction's rule)."""
    c = [float(v) for v in xb.split(",")]
    axis = min(range(3), key=lambda a: c[2 * a + 1] - c[2 * a])
    if abs(c[2 * axis]) <= 1e-9:
        wall = 0.0
    elif abs(c[2 * axis + 1] - room[axis]) <= 1e-9:
        wall = room[axis]
    else:
        raise ValueError(f"opening {xb} does not touch the mesh boundary")
    c[2 * axis] = c[2 * axis + 1] = wall
    return c


def _one(records: list[Record], group: str, ident: str) -> list[Record]:
    return [r for r in records if r.group == group and r.text("ID") == ident]


def _quantity(value: str | None) -> str | None:
    return " ".join(value.upper().split()) if value is not None else None


def check(text: str, brief: dict, geometry: dict, detectors: list[dict], ramp: list[tuple[float, float]],
          peak_hrr_kw: float) -> tuple[list[Record] | None, list[str], list[tuple[str, bool]]]:
    """The deck's records, the gate rules it breaks (any one scores the scenario 0) and the
    graded checks as (what, passed). ``ramp`` is the nine reference (T, F) points;
    ``detectors`` the datasheet rows."""
    gate: list[str] = []
    for bad in PLACEHOLDERS:
        if bad in text:
            gate.append(f"unresolved placeholder {bad!r} in the deck")
    try:
        records = parse(text)
    except DeckError as exc:
        return None, gate + [f"the deck cannot be read as FDS input: {exc}"], []
    groups = {r.group for r in records}
    for group in REQUIRED_GROUPS:
        if group not in groups:
            gate.append(f"no {group} record")

    heads = [r for r in records if r.group == "HEAD"]
    if not any(r.text("CHID") == brief["case_id"] for r in heads):
        gate.append(f"HEAD CHID is not {brief['case_id']!r}")
    times = [r for r in records if r.group == "TIME"]
    if len(times) != 1 or not _close(times[0].number("T_END"), float(brief["simulation_end_s"]), T_END_TOL):
        gate.append(f"not one TIME record with T_END={float(brief['simulation_end_s'])}")

    room = [float(v) for v in geometry["room_m"]]
    meshes = [r for r in records if r.group == "MESH"]
    ijk = meshes[0].numbers("IJK") if len(meshes) == 1 else None
    if (len(meshes) != 1 or ijk is None or [int(v) for v in ijk] != [int(v) for v in geometry["ijk"]]
            or any(v != int(v) for v in ijk)
            or not _same_box(meshes[0].numbers("XB"), [0.0, room[0], 0.0, room[1], 0.0, room[2]])):
        gate.append(f"not one MESH with IJK={geometry['ijk']} and XB=0,{room[0]},0,{room[1]},0,{room[2]}")

    surfs = _one(records, "SURF", "FIRE_SURF")
    if len(surfs) != 1 or surfs[0].text("RAMP_Q") != "HRR_RAMP":
        gate.append("not one SURF FIRE_SURF with RAMP_Q='HRR_RAMP'")
    fire = _one(records, "VENT", "FIRE_VENT")
    if len(fire) != 1 or fire[0].text("SURF_ID") != "FIRE_SURF":
        gate.append("not one VENT FIRE_VENT with SURF_ID='FIRE_SURF'")
    points = []
    for r in records:
        if r.group == "RAMP" and r.text("ID") == "HRR_RAMP":
            t, f = r.number("T"), r.number("F")
            points.append((t if t is not None else math.nan, f if f is not None else math.nan))
    if not points:
        gate.append("no RAMP HRR_RAMP record")

    for vent in geometry["vents"]:
        found = _one(records, "VENT", vent["id"])
        plane = opening_plane(vent["xb"], room)
        if len(found) != 1 or found[0].text("SURF_ID") != "OPEN" or not _same_box(found[0].numbers("XB"), plane):
            gate.append(f"VENT {vent['id']} is not SURF_ID='OPEN' on the boundary plane "
                        + ",".join(f"{v:g}" for v in plane))
    for obst in geometry["obstructions"]:
        found = _one(records, "OBST", obst["id"])
        expected = [float(v) for v in obst["xb"].split(",")]
        if len(found) != 1 or not _same_box(found[0].numbers("XB"), expected):
            gate.append(f"OBST {obst['id']} is not XB={obst['xb']}")
    devices = {}
    for det in detectors:
        did = det["detector_id"]
        found = _one(records, "DEVC", did)
        xyz = [float(det["x_m"]), float(det["y_m"]), float(det["z_m"])]
        where = found[0].numbers("XYZ") if len(found) == 1 else None
        if where is None or len(where) != 3 or not all(abs(a - b) <= LENGTH_TOL + EPS for a, b in zip(where, xyz)):
            gate.append(f"DEVC {did} is missing, repeated or not at XYZ={xyz}")
        else:
            devices[did] = found[0]
    if len(times) != 1:
        return None, gate, []

    # Graded: what the agent computes.
    graded: list[tuple[str, bool]] = []
    for et, ef in ramp:
        graded.append((f"HRR_RAMP point T={et:.2f}, F={ef:.4f}",
                       any(_close(t, et, RAMP_T_TOL) and _close(f, ef, RAMP_F_TOL) for t, f in points)))
    graded.append((f"exactly {len(ramp)} HRR_RAMP records", len(points) == len(ramp)))
    hrrpua = peak_hrr_kw / float(geometry["fire_area_m2"])
    graded.append((f"FIRE_SURF HRRPUA={hrrpua:.3f}",
                   len(surfs) == 1 and _close(surfs[0].number("HRRPUA"), hrrpua, HRRPUA_REL_TOL * hrrpua)))
    ox, oy, oz = (float(v) for v in geometry["fire_origin_m"])
    box = _box(fire[0].numbers("XB")) if len(fire) == 1 else None
    area = float(geometry["fire_area_m2"])
    graded.append((f"FIRE_VENT a horizontal square of {area} m2 centred on ({ox}, {oy}, {oz})",
                   box is not None
                   and abs(box[4] - oz) <= LENGTH_TOL + EPS and abs(box[5] - oz) <= LENGTH_TOL + EPS
                   and abs((box[0] + box[1]) / 2 - ox) <= 2 * LENGTH_TOL + EPS
                   and abs((box[2] + box[3]) / 2 - oy) <= 2 * LENGTH_TOL + EPS
                   and abs((box[1] - box[0]) - (box[3] - box[2])) <= FIRE_SPAN_TOL + EPS
                   and abs((box[1] - box[0]) * (box[3] - box[2]) - area) <= FIRE_AREA_REL_TOL * area + EPS))

    props = {}
    for r in records:
        if r.group == "PROP" and r.text("ID") is not None:
            props.setdefault(r.text("ID"), []).append(r)
    for det in detectors:
        did = det["detector_id"]
        devc = devices.get(did)
        prop_id = devc.text("PROP_ID") if devc is not None else None
        found = props.get(prop_id, []) if prop_id is not None else []
        prop = found[0] if len(found) == 1 else None
        quantity = (_quantity(devc.text("QUANTITY")) or _quantity(prop.text("QUANTITY"))) if prop else None
        if det["detector_type"].strip().lower() == "heat":
            graded.append((f"DEVC {did}: PROP QUANTITY '{HEAT}', RTI={det['rti_sqrt_ms']}",
                           quantity == HEAT and _close(prop.number("RTI"), float(det["rti_sqrt_ms"]), PROP_TOL)))
            graded.append((f"DEVC {did}: PROP QUANTITY '{HEAT}', ACTIVATION_TEMPERATURE={det['activation_temperature_c']}",
                           quantity == HEAT and _close(prop.number("ACTIVATION_TEMPERATURE"),
                                                       float(det["activation_temperature_c"]), PROP_TOL)))
        else:
            obscuration = 100.0 * (1.0 - 10.0 ** (-float(det["soot_threshold_od_per_m"])))
            graded.append((f"DEVC {did}: PROP QUANTITY '{SMOKE}', ACTIVATION_OBSCURATION={obscuration:.4f} (%/m)",
                           quantity == SMOKE and _close(prop.number("ACTIVATION_OBSCURATION"), obscuration, PROP_TOL)))
    return records, gate, graded


ERROR_LINE = re.compile(r"ERROR")
ECHO_LINE = re.compile(r"^\s*(Job TITLE|Job ID string)\b")
SETUP_DONE = "STOP: Set-up only"


def setup_problems(log: str) -> list[str]:
    """What FDS set-up output says is wrong: any ERROR line (FDS's own echo of the deck's TITLE
    and CHID excepted), or no 'STOP: Set-up only'."""
    problems = [line.strip()[:300] for line in log.splitlines()
                if ERROR_LINE.search(line) and not ECHO_LINE.match(line)]
    if SETUP_DONE not in log:
        problems.append("FDS did not reach 'STOP: Set-up only'")
    return problems[:10]
