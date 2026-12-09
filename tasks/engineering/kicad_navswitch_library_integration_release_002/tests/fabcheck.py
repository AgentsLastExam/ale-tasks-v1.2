"""Readers for the release package: KiCad netlists, Gerber X2, Excellon, the placement CSV,
IPC-2581 and IPC-D-356. Each reader takes bytes the agent wrote and either returns what it found
or raises FabError; a file it cannot read never raises anything else.
"""

from __future__ import annotations

import csv
import io
import json
import re
import xml.etree.ElementTree as ET


class FabError(Exception):
    """An agent file that is not what it should be."""


def text_of(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


# ---- KiCad netlists (s-expression or XML) ----------------------------------------------------

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)


def parse_sexpr(text: str):
    """A KiCad s-expression as nested lists of strings."""
    stack: list[list] = [[]]
    pos = 0
    size = len(text)
    while pos < size:
        match = _TOKEN.match(text, pos)
        if not match:
            if text[pos:].strip():
                raise FabError("not an s-expression")
            break
        pos = match.end()
        if match.group(1):
            stack.append([])
            if len(stack) > 200:
                raise FabError("s-expression nested too deeply")
        elif match.group(2):
            if len(stack) == 1:
                raise FabError("unbalanced s-expression")
            done = stack.pop()
            stack[-1].append(done)
        elif match.group(3) is not None:
            stack[-1].append(re.sub(r"\\(.)", r"\1", match.group(3)))
        else:
            stack[-1].append(match.group(4))
    if len(stack) != 1 or len(stack[0]) != 1 or not isinstance(stack[0][0], list):
        raise FabError("not a single s-expression")
    return stack[0][0]


def _children(node, head):
    return [c for c in node if isinstance(c, list) and c and c[0] == head]


def _value(node, head):
    for c in _children(node, head):
        if len(c) > 1 and isinstance(c[1], str):
            return c[1]
    return None


_ESCAPES = {"{dblquote}": '"', "{quote}": "'", "{lt}": "<", "{gt}": ">", "{backslash}": "\\",
            "{slash}": "/", "{bar}": "|", "{colon}": ":", "{space}": " ", "{dollar}": "$",
            "{tab}": "\t", "{return}": "\n", "{comma}": ",", "{brace}": "{"}


def unescape(name: str | None) -> str | None:
    """A KiCad net name without KiCad's {slash}-style escapes (the s-expression netlist keeps
    them, the XML netlist does not)."""
    if name is None:
        return None
    return re.sub(r"\{[a-z]+\}", lambda m: _ESCAPES.get(m.group(0), m.group(0)), name)


def read_netlist(data: bytes) -> dict:
    """{"components": {ref: value}, "footprints": {ref: footprint}, "nodes": {(ref, pin): net}} from
    a KiCad netlist in either of KiCad's own formats (the s-expression default or KiCad XML)."""
    text = text_of(data).lstrip("\ufeff").strip()
    if text.startswith("<"):
        try:
            root = ET.fromstring(text)
        except ET.ParseError as error:
            raise FabError(f"netlist XML does not parse: {error}") from None
        if root.tag != "export":
            raise FabError("XML netlist root is not <export>")
        comps = [c for block in root.findall("components") for c in block.findall("comp")]
        components = {c.get("ref"): (c.findtext("value") or "") for c in comps}
        footprints = {c.get("ref"): (c.findtext("footprint") or "") for c in comps}
        nodes = {}
        for block in root.findall("nets"):
            for net in block.findall("net"):
                for node in net.findall("node"):
                    nodes[(node.get("ref"), node.get("pin"))] = unescape(net.get("name"))
    elif text.startswith("("):
        tree = parse_sexpr(text)
        if tree[0] != "export":
            raise FabError("netlist s-expression is not (export ...)")
        components, footprints = {}, {}
        for block in _children(tree, "components"):
            for comp in _children(block, "comp"):
                ref = _value(comp, "ref")
                components[ref] = _value(comp, "value") or ""
                footprints[ref] = _value(comp, "footprint") or ""
        nodes = {}
        for block in _children(tree, "nets"):
            for net in _children(block, "net"):
                name = unescape(_value(net, "name"))
                for node in _children(net, "node"):
                    nodes[(_value(node, "ref"), _value(node, "pin"))] = name
    else:
        raise FabError("not a KiCad netlist")
    if not components or not nodes:
        raise FabError("netlist has no components or nets")
    return {"components": components, "footprints": footprints, "nodes": nodes}


# ---- KiCad ERC and DRC reports ---------------------------------------------------------------

def kicad_report(data: bytes, kind: str, source: str) -> None:
    """FabError unless `data` is KiCad's JSON ERC ("erc") or DRC ("drc") report of the file named
    `source` (the report's "source", any directory)."""
    try:
        report = json.loads(text_of(data).lstrip("\ufeff"))
    except ValueError:
        raise FabError(f"{kind}.json is not JSON") from None
    if not isinstance(report, dict):
        raise FabError(f"{kind}.json is not a KiCad report")
    schema = str(report.get("$schema", ""))
    lists = ("sheets",) if kind == "erc" else ("violations", "unconnected_items")
    if f"{kind}." not in schema.rsplit("/", 1)[-1] or not all(isinstance(report.get(k), list) for k in lists):
        raise FabError(f"{kind}.json is not KiCad's {kind.upper()} report")
    named = str(report.get("source", "")).replace("\\", "/").rsplit("/", 1)[-1]
    if named != source:
        raise FabError(f"{kind}.json reports on {named!r}, not {source}")


# ---- Gerber X2 ---------------------------------------------------------------------------------

_FS = re.compile(r"%FS([LT])([AI])X(\d)(\d)Y(\d)(\d)\*%")
_FUNCTION = re.compile(r"(?:%TF\.FileFunction,([^*%]*)\*%|G04 #@! TF\.FileFunction,([^*%]*)\*)")


def gerber_function(text: str) -> str | None:
    match = _FUNCTION.search(text)
    if not match:
        return None
    return (match.group(1) or match.group(2)).strip()


def classify_function(function: str | None) -> str | None:
    """'copper_top', 'copper_bottom', 'mask_top', ... from a Gerber X2 FileFunction value."""
    if not function:
        return None
    parts = [p.strip().lower() for p in function.split(",")]
    side = "top" if "top" in parts else "bottom" if "bot" in parts else None
    kind = parts[0]
    if kind == "copper" and side:
        return f"copper_{side}"
    if kind == "soldermask" and side:
        return f"mask_{side}"
    if kind == "legend" and side:
        return f"silk_{side}"
    if kind == "paste" and side:
        return f"paste_{side}"
    if kind == "profile":
        return "outline"
    return None


def gbrjob_functions(data: bytes) -> dict:
    """{file name: FileFunction} from a KiCad .gbrjob."""
    try:
        job = json.loads(text_of(data))
        files = job.get("FilesAttributes", [])
        return {str(f["Path"]).replace("\\", "/").rsplit("/", 1)[-1]: str(f["FileFunction"])
                for f in files if isinstance(f, dict) and "Path" in f and "FileFunction" in f}
    except (ValueError, TypeError, AttributeError, KeyError):
        return {}


def gerber_pads(text: str) -> list[tuple[float, float]]:
    """Flash positions (D03) and region centres (G36/G37 bounding-box centres), in mm, in the
    Gerber frame (y up)."""
    fs = _FS.search(text)
    if not fs:
        raise FabError("Gerber file has no format specification")
    if fs.group(2) != "A":
        raise FabError("incremental Gerber coordinates are not supported")
    xdec, ydec = int(fs.group(4)), int(fs.group(6))
    scale = 25.4 if "%MOIN*%" in text else 1.0
    body = re.sub(r"%[^%]*%", "", text)
    x = y = 0.0
    points: list[tuple[float, float]] = []
    region: list[tuple[float, float]] | None = None
    for raw in body.split("*"):
        word = raw.strip()
        if not word or word.startswith("G04"):
            continue
        if word.startswith("G36"):
            region = []
            continue
        if word.startswith("G37"):
            if region:
                xs = [p[0] for p in region]
                ys = [p[1] for p in region]
                points.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2))
            region = None
            continue
        mx = re.search(r"X([+-]?\d+)", word)
        my = re.search(r"Y([+-]?\d+)", word)
        if mx:
            x = int(mx.group(1)) / 10 ** xdec * scale
        if my:
            y = int(my.group(1)) / 10 ** ydec * scale
        if region is not None and (mx or my):
            region.append((x, y))
        if word.endswith("D03") or word.endswith("D3"):
            points.append((x, y))
    return points


# ---- Excellon ------------------------------------------------------------------------------------

def excellon_hits(text: str) -> tuple[int, str | None]:
    """(holes drilled, plating attribute) from an Excellon file: one per drill hit, one per routed
    slot (G00 ... M15 G01 M16) and one per G85 slot."""
    lines = [line.strip() for line in text.splitlines()]
    if "M48" not in lines[:5]:
        raise FabError("not an Excellon file")
    plating = None
    for line in lines:
        match = re.match(r";\s*#@!\s*TF\.FileFunction,([^\s]*)", line)
        if match:
            value = match.group(1).lower()
            plating = "npth" if "nonplated" in value else "pth" if "plated" in value else "mixed"
    try:
        start = next(i for i, line in enumerate(lines) if line in ("%", "M95"))
    except StopIteration:
        raise FabError("Excellon header does not end") from None
    hits = 0
    routing = False
    for line in lines[start + 1:]:
        if not line or line.startswith(";"):
            continue
        if line.startswith("M30"):
            break
        if line.startswith("G00"):
            hits += 1
            routing = True
            continue
        if line.startswith("G05") or line.startswith("M16") and False:
            routing = False
            continue
        if line.startswith(("M15", "M16", "M17", "G01", "G90", "G91", "T")):
            if line.startswith("T"):
                routing = False
            continue
        if re.match(r"[XY]", line):
            if routing:
                continue
            hits += 1
    return hits, plating


# ---- placement CSV -------------------------------------------------------------------------------

def placement_rows(data: bytes) -> list[dict]:
    text = text_of(data).lstrip("\ufeff")
    try:
        rows = list(csv.DictReader(io.StringIO(text)))
    except csv.Error as error:
        raise FabError(f"placement CSV does not parse: {error}") from None
    out = []
    for row in rows:
        clean = {str(k).strip().strip('"').lower(): str(v).strip().strip('"') for k, v in row.items()
                 if k is not None and v is not None}
        out.append(clean)
    if not out or not {"ref", "posx", "posy", "side"} <= set(out[0]):
        raise FabError("placement CSV lacks Ref, PosX, PosY and Side columns")
    return out


# ---- IPC-2581 and IPC-D-356 -------------------------------------------------------------------

_UNITS_2581 = {"MILLIMETER": 1.0, "INCH": 25.4, "MICRON": 0.001}


def _local(element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def ipc2581_pads(data: bytes, ref: str) -> dict:
    """What an IPC-2581 document says about component `ref`: {"side": the component's layer is a
    bottom conductor, "pads": {pin: [(x mm, y mm), ...] on bottom conductor layers}}, or FabError."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        raise FabError(f"board.xml does not parse: {error}") from None
    if _local(root) != "IPC-2581":
        raise FabError(f"board.xml root is <{_local(root)}>, not <IPC-2581>")
    header = next((e for e in root.iter() if _local(e) == "CadHeader"), None)
    scale = _UNITS_2581.get((header.get("units") if header is not None else "") or "", None)
    if scale is None:
        raise FabError("board.xml has no CadHeader units")
    bottom = {e.get("name") for e in root.iter() if _local(e) == "Layer" and e.get("side") == "BOTTOM"
              and e.get("layerFunction") in ("CONDUCTOR", "SIGNAL", "PLANE", "MIXED")}
    components = [e for e in root.iter() if _local(e) == "Component" and e.get("refDes") == ref]
    if not components:
        raise FabError(f"board.xml has no Component {ref}")
    pads: dict = {}
    for feature in root.iter():
        if _local(feature) != "LayerFeature" or feature.get("layerRef") not in bottom:
            continue
        for pad in feature.iter():
            if _local(pad) != "Pad":
                continue
            pins = [c.get("pin") for c in pad if _local(c) == "PinRef" and c.get("componentRef") == ref]
            where = next((c for c in pad if _local(c) == "Location"), None)
            if not pins or where is None:
                continue
            try:
                xy = (float(where.get("x", "")) * scale, float(where.get("y", "")) * scale)
            except ValueError:
                continue
            for pin in pins:
                pads.setdefault(pin, []).append(xy)
    return {"side": all(c.get("layerRef") in bottom for c in components), "pads": pads}


def d356_pads(data: bytes, ref: str) -> dict:
    """{pin: [(access code, x mm, y mm), ...]} for component `ref` among the IPC-D-356 test records
    (3xx lines: reference designator in columns 21-26, pin in 28-31, then the access code and
    coordinates), or FabError. Units follow the "P  UNITS CUST" record (0 and 2: 0.0001 inch,
    1: 0.001 mm)."""
    lines = text_of(data).splitlines()
    if not any(line.startswith("999") for line in lines):
        raise FabError("board.d356 has no end record (999)")
    scale = 0.00254
    for line in lines:
        match = re.match(r"P\s+UNITS\s+CUST\s+(\d)", line)
        if match:
            scale = 0.001 if match.group(1) == "1" else 0.00254
    pads: dict = {}
    records = 0
    for line in lines:
        if not re.match(r"3[0-9]{2}", line) or len(line) < 31:
            continue
        records += 1
        if line[20:26].strip() != ref or line[26:27] != "-":
            continue
        tail = re.search(r"A(\d\d)X([+-]?\d+)Y([+-]?\d+)", line[32:])
        if not tail:
            continue
        pads.setdefault(line[27:31].strip(), []).append(
            (tail.group(1), int(tail.group(2)) * scale, int(tail.group(3)) * scale))
    if not records:
        raise FabError("board.d356 has no test records")
    return pads
