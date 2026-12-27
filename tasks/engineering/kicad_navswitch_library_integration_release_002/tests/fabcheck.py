"""Shared KiCad, CSV, report and Gerber layer readers."""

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
    excluded = set()
    nodes = {}

    def connect(ref, pin, name):
        if (ref, pin) in nodes and nodes[ref, pin] != name:
            raise FabError(f'conflicting nets for {ref}.{pin}')
        nodes[ref, pin] = name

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
        excluded = {comp.get("ref") for comp in comps if comp.find("property[@name='exclude_from_board']") is not None}
        if len(components) != len(comps):
            raise FabError("duplicate component")
        for block in root.findall("nets"):
            for net in block.findall("net"):
                for node in net.findall("node"):
                    connect(node.get('ref'), node.get('pin'), unescape(net.get('name')))
    elif text.startswith("("):
        tree = parse_sexpr(text)
        if not tree or tree[0] != "export":
            raise FabError("netlist s-expression is not (export ...)")
        components, footprints = {}, {}
        for block in _children(tree, "components"):
            for comp in _children(block, "comp"):
                ref = _value(comp, "ref")
                if ref in components:
                    raise FabError("duplicate component")
                components[ref] = _value(comp, "value") or ""
                footprints[ref] = _value(comp, "footprint") or ""
        for block in _children(tree, "nets"):
            for net in _children(block, "net"):
                name = unescape(_value(net, "name"))
                for node in _children(net, "node"):
                    connect(_value(node, 'ref'), _value(node, 'pin'), name)
    else:
        raise FabError("not a KiCad netlist")
    if not components or not nodes:
        raise FabError("netlist has no components or nets")
    if not all(components) or any(not ref or not pin or not net for (ref, pin), net in nodes.items()):
        raise FabError("missing netlist identifier")
    return {"components": components, "footprints": footprints, "nodes": nodes, "excluded": excluded}


# ---- KiCad ERC and DRC reports ---------------------------------------------------------------

def kicad_report(data: bytes, kind: str, source: str) -> dict:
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
    return report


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
    if not out or not {"ref", "val", "package", "posx", "posy", "rot", "side"} <= set(out[0]):
        raise FabError("missing KiCad placement columns")
    return out
