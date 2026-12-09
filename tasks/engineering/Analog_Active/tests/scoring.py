"""Score output\\circuit.asc from LTspice's own netlist of it and the verifier's own simulation.

The weights and thresholds are v1.1's. What is read, and from where, is new:

L1, 0.40, from the netlist LTspice writes for the schematic (connections, not drawing positions):
- 0.10 a DC 5.0 V source between the module's Vin net and ground;
- 0.10 a resistor of 5985-7315 ohm (6.65 k +-10%) between the module's FB net and ground;
- 0.10 a resistor of 0.1485-0.1515 ohm (0.15 +-1%) between the net "out" and ground;
- 0.10 capacitors between the Vin net and ground, between out and ground, and between the
  module's Track/SS net and ground (all three).
Values are read as SPICE does (suffixes such as k, m, u, meg; LTspice's 6k65; trailing units;
a {name} defined by a numeric .param). Optional pins (RUN, MODE, PGOOD, the remote-sense
amplifier, ...) are not checked, so local and remote sensing both pass.

L2, 0.60, from the verifier's own simulation, and 0 if the netlist breaks a rule below:
- 0.10 the schematic's analysis is one .tran with a 1 ms stop time (0.9-1.1 ms) and the startup
  keyword, and the verifier's simulation ran. The stop time is the .tran's only numeric argument,
  or else its second (.tran Tstep Tstop ...). Comments are not netlisted, so a commented .tran
  does not count.
- 0.20 the mean of V(out) over 0.7-1.0 ms is within +-5% of 1.5 V;
- 0.15 (only with the previous) V(out)'s peak-to-peak over that window is below 30 mV;
- 0.15 (only with the voltage) the mean |current| of the 0.15 ohm load resistor over that window
  is within +-10% of 10 A.
Means and peak-to-peak are over the raw file's points in the window, as in v1.1, which needs
at least 10 of them. The verifier simulates the schematic's circuit with its own analysis,
".tran 1m startup", whatever the schematic's own .tran says, and its own .save of V(out), the
currents of out's resistors to ground and of its meters (see the delivery gate);
it drops the schematic's other analyses, .save/.probe, .meas, .four, .step (one run, with the
.param defaults), .ferret, and .ic and every IC= instance value, so the startup transient starts
from zero (a 1 F output capacitor precharged to 1.5 V would otherwise hold out up over the
window with the module off).

Netlist rules (any break zeroes L2):
- exactly one subcircuit instance, the stock LTM4648 (model LTM4648, 38 ports), whose model
  file is the stock lib\\sub\\LTM4648.sub: the only .lib is the one LTspice adds for that
  symbol, and the simulation log lists no file outside the netlist and the stock library;
- no .subckt/.ends, .lib, .inc/.include, .model, .wave, .savestate/.loadstate,
  .savebias/.loadbias, .machine, .nodealias or .text, nor any dot command not named in this
  docstring;
- exactly one V source, DC 5.0 V (optionally with Rser/Cpar) between the module's Vin net and
  ground; besides it and the module only resistors, capacitors, inductors, their coupling (K)
  and diodes, none with a value that depends on time or on the circuit (time, V(), I(), or the
  R=/Q=/Flux= forms): such a part is a source (C out 0 Q=-10*time is an ideal 10 A source);
- out is not connected to the Vin net outside the module: removing the module, the input
  source and ground, no path of resistors, inductors, diodes or a capacitor's Rpar= joins them,
  inductors coupled by a K element counting as one part (a resistor, an Rpar or an ideal
  transformer from the input to out would otherwise make 1.5 V and 10 A with the module off).

Delivery gate (a failure also zeroes L2): the verifier's netlist moves the module's VOUT and
VIN ports to private nodes and joins each to its net with its own 0 V source, named so that no
name in the schematic is reused. Over the window, VOUT must carry at least 90% of the mean
current out draws through its resistors to ground, and VIN must take at least 90% of the mean
power they draw (with 10 mA / 10 mW of slack, so an output that draws nothing passes). This
measures that the module feeds the load whatever the topology: a helper resistor beside a
running module, or a resistor from the input into the module's SW pin (through its own
inductor, with the module off), fails it.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

V_IN = 5.0
V_OUT, V_TOL = 1.5, 0.05
RIPPLE_MAX = 0.030
I_LOAD, I_TOL = 10.0, 0.10
RFB_RANGE = (6650.0 * 0.9, 6650.0 * 1.1)
RLOAD_RANGE = (0.15 * 0.99, 0.15 * 1.01)
TSTOP, TSTOP_TOL = 1e-3, 1e-4
WINDOW = (0.7e-3, 1.0e-3)
MIN_POINTS = 10

# SpiceOrder -> pin name of the stock LTM4648.asy (the other ports have no pin).
MODULE_MODEL = "ltm4648"
MODULE_PORTS = 38
PIN = {"Track/SS": 1, "FB": 3, "Vout": 14, "GND": 18, "Vin": 26}

REJECTED = {
    ".subckt", ".ends", ".lib", ".inc", ".include", ".model", ".wave", ".savestate",
    ".loadstate", ".savebias", ".loadbias", ".machine", ".endmachine", ".nodealias", ".text",
}
ANALYSES = {".tran", ".ac", ".dc", ".op", ".noise", ".tf", ".net"}
DROPPED = ANALYSES | {
    ".save", ".probe", ".meas", ".measure", ".four", ".step", ".ic", ".ferret", ".end",
}
KEPT = {".param", ".params", ".options", ".option", ".opt", ".func", ".nodeset", ".temp",
        ".global", ".backanno"}
PASSIVE = set("RCLKD")  # besides the module (X) and the input source (V)
# A value that changes with time or with the circuit makes a passive part a source.
DYNAMIC = re.compile(r"\btime\b|\b[vi]\s*\(|^(?:r|q|flux)\s*=", re.I)
GROUND = "0"

_NUMBER = re.compile(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(.*)$")
_SCALE = (("meg", 1e6), ("mil", 25.4e-6), ("t", 1e12), ("g", 1e9), ("k", 1e3), ("m", 1e-3),
          ("u", 1e-6), ("µ", 1e-6), ("μ", 1e-6), ("n", 1e-9), ("p", 1e-12), ("f", 1e-15))


def spice_number(text: str) -> float | None:
    """A SPICE value: number, optional scale suffix, then units, which are ignored."""
    match = _NUMBER.match(text.strip())
    if not match:
        return None
    number, rest = match.group(1), match.group(2).lower()
    try:
        value = float(number)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    if not rest:
        return value
    for suffix, scale in _SCALE:
        if rest.startswith(suffix):
            tail = rest[len(suffix):]
            if tail.isdigit() and re.fullmatch(r"[+-]?\d+", number):
                return float(f"{number}.{tail}") * scale  # 6k65
            if tail and not tail.isalpha():
                return None
            return value * scale
    return value if rest.isalpha() else None


def decode(data: bytes) -> str:
    """LTspice text: UTF-16LE (with or without a mark), UTF-8 (with or without one) or Latin-1."""
    if data[:2] == b"\xff\xfe":
        return data[2:].decode("utf-16-le", errors="replace")
    if len(data) >= 4 and data[1] == 0 and data[3] == 0:
        return data.decode("utf-16-le", errors="replace")
    if data[:3] == b"\xef\xbb\xbf":
        data = data[3:]
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def tokenize(line: str) -> list[str]:
    """Split on blanks outside quotes, parentheses and braces; join "a = b" into "a=b"."""
    tokens, current, depth, quoted = [], "", 0, False
    for ch in line:
        if quoted:
            current += ch
            quoted = ch != '"'
            continue
        if ch == '"':
            quoted = True
        elif ch in "({":
            depth += 1
        elif ch in ")}":
            depth = max(0, depth - 1)
        if ch.isspace() and depth == 0:
            if current:
                tokens.append(current)
                current = ""
            continue
        current += ch
    if current:
        tokens.append(current)
    joined: list[str] = []
    for token in tokens:
        if joined and (token.startswith("=") or joined[-1].endswith("=")):
            joined[-1] += token
        else:
            joined.append(token)
    return joined


def _strip_comment(line: str) -> str:
    quoted = False
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif ch == ";" and not quoted:
            return line[:i]
    return line


@dataclass
class Element:
    name: str
    kind: str
    nodes: list[str]
    rest: list[str]          # tokens after the nodes
    line: int                # index into Netlist.lines

    @property
    def value(self) -> str | None:
        return self.rest[0] if self.rest else None


@dataclass
class Netlist:
    lines: list[str]                                  # logical lines, continuations joined
    elements: list[Element] = field(default_factory=list)
    directives: list[tuple[str, list[str], int]] = field(default_factory=list)
    comments: list[tuple[str, int]] = field(default_factory=list)
    params: dict[str, float] = field(default_factory=dict)


def _node_count(kind: str, tokens: list[str]) -> int:
    fixed = {"R": 2, "C": 2, "L": 2, "D": 2, "V": 2, "I": 2, "B": 2, "F": 2, "H": 2, "W": 2,
             "E": 4, "G": 4, "Q": 3, "J": 3, "U": 3, "Z": 3, "M": 4, "S": 4, "T": 4, "O": 4,
             "A": 8, "K": 0}
    if kind == "X":
        positional = [t for t in tokens[1:] if "=" not in t]
        return max(0, len(positional) - 1)  # the last positional token is the model
    return min(fixed.get(kind, 2), len(tokens) - 1)


def parse(text: str) -> Netlist:
    raw = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines: list[str] = []
    for line in raw:
        if line.startswith("+") and lines:
            lines[-1] += " " + line[1:]
        else:
            lines.append(line)
    net = Netlist(lines=lines)
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("*"):
            net.comments.append((stripped, index))
            continue
        tokens = tokenize(_strip_comment(stripped))
        if not tokens:
            continue
        head = tokens[0]
        if head.startswith("."):
            command = head.lower()
            net.directives.append((command, tokens[1:], index))
            if command in (".param", ".params"):
                for assignment in tokens[1:]:
                    if "=" in assignment:
                        key, _, value = assignment.partition("=")
                        number = spice_number(value.strip("{}"))
                        if number is not None:
                            net.params[key.strip().lower()] = number
            continue
        kind = head[0].upper()
        count = _node_count(kind, tokens)
        nodes = [n.lower() for n in tokens[1:1 + count]]
        net.elements.append(Element(head, kind, nodes, tokens[1 + count:], index))
    return net


def value_of(net: Netlist, text: str | None) -> float | None:
    if text is None:
        return None
    text = text.strip()
    if text.startswith("{") and text.endswith("}"):
        return net.params.get(text[1:-1].strip().lower())
    return spice_number(text)


def between(element: Element, a: str, b: str) -> bool:
    return len(element.nodes) == 2 and sorted(element.nodes) == sorted([a.lower(), b.lower()])


def dc_volts(net: Netlist, element: Element) -> float | None:
    """The DC value of a V source with no time-varying spec; extra Rser/Cpar are fine."""
    rest = list(element.rest)
    if rest and rest[0].lower() == "dc":
        rest = rest[1:]
    elif rest and rest[0].lower().startswith("dc="):
        rest[0] = rest[0][3:]
    if not rest:
        return None
    volts = value_of(net, rest[0])
    for token in rest[1:]:
        key = token.split("=", 1)[0].lower()
        if "=" not in token or key not in ("rser", "cpar"):
            return None
    return volts


@dataclass
class Module:
    element: Element
    vin: str
    fb: str
    ss: str
    vout: str


def find_module(net: Netlist) -> tuple[Module | None, list[str]]:
    instances = [e for e in net.elements if e.kind == "X"]
    problems = []
    if len(instances) != 1:
        problems.append(f"{len(instances)} subcircuit instances, expected exactly one LTM4648")
    modules = [e for e in instances if _model(e) == MODULE_MODEL]
    if not modules:
        if instances:
            problems.append("model " + ", ".join(repr(_model(e)) for e in instances) +
                            f" instead of {MODULE_MODEL.upper()}")
        return None, problems
    element = modules[0]
    if len(element.nodes) != MODULE_PORTS:
        problems.append(f"{element.name} has {len(element.nodes)} ports, the stock model {MODULE_PORTS}")
        return None, problems
    pin = lambda name: element.nodes[PIN[name] - 1]
    return Module(element, pin("Vin"), pin("FB"), pin("Track/SS"), pin("Vout")), problems


def _model(element: Element) -> str:
    return next((t.lower() for t in element.rest if "=" not in t), "")


def tran_stop(tokens: list[str]) -> tuple[float | None, bool]:
    """(stop time, has startup) of a .tran's arguments."""
    numbers = [spice_number(t) for t in tokens if spice_number(t) is not None]
    words = [t.lower() for t in tokens if spice_number(t) is None]
    stop = numbers[0] if len(numbers) == 1 else numbers[1] if len(numbers) >= 2 else None
    return stop, "startup" in words


def connected_outside(net: Netlist, module: Module, source: Element | None, a: str, b: str) -> bool:
    """Whether nets a and b are joined by parts other than the module and the source, with
    ground taken out. A capacitor counts only through its Rpar= (a resistor across it), and
    inductors coupled by a K element count as one part joining all their nets."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def join(nodes: list[str]) -> None:
        nodes = [n for n in nodes if n != GROUND]
        for other in nodes[1:]:
            parent[find(nodes[0])] = find(other)

    inductors = {e.name.lower(): e for e in net.elements if e.kind == "L"}
    for element in net.elements:
        if element is module.element or element is source:
            continue
        if element.kind == "C":
            if any(t.lower().startswith("rpar=") for t in element.rest):
                join(element.nodes)
        elif element.kind == "K":
            join([n for t in element.rest if t.lower() in inductors for n in inductors[t.lower()].nodes])
        else:
            join(element.nodes)
    return find(a.lower()) == find(b.lower())


@dataclass
class Review:
    module: Module | None
    source: Element | None
    load: Element | None
    out_resistors: list[Element]
    checks: dict[str, bool]
    violations: list[str]
    tran: dict


def review(net: Netlist, stock_asy: str) -> Review:
    """L1 checks, the .tran check and the netlist rules, all from the netlist."""
    module, violations = find_module(net)
    out = "out"
    checks = {"source_5v_on_vin": False, "rfb_fb_to_ground": False, "rload_out_to_ground": False,
              "caps_vin_out_ss": False}
    good_sources = []
    if module:
        for e in net.elements:
            if e.kind == "V" and len(e.nodes) == 2:
                volts = dc_volts(net, e)
                if volts is None:
                    continue
                if (e.nodes == [module.vin, GROUND] and abs(volts - V_IN) <= 1e-6) or \
                        (e.nodes == [GROUND, module.vin] and abs(volts + V_IN) <= 1e-6):
                    good_sources.append(e)
        checks["source_5v_on_vin"] = bool(good_sources) and module.vin != GROUND
        checks["rfb_fb_to_ground"] = module.fb != GROUND and any(
            e.kind == "R" and between(e, module.fb, GROUND)
            and (v := value_of(net, e.value)) is not None and RFB_RANGE[0] <= v <= RFB_RANGE[1]
            for e in net.elements)
        caps = [e for e in net.elements if e.kind == "C"]
        checks["caps_vin_out_ss"] = all(
            node != GROUND and any(between(c, node, GROUND) for c in caps)
            for node in (module.vin, out, module.ss))
    loads = [e for e in net.elements if e.kind == "R" and between(e, out, GROUND)
             and (v := value_of(net, e.value)) is not None and RLOAD_RANGE[0] <= v <= RLOAD_RANGE[1]]
    checks["rload_out_to_ground"] = bool(loads)
    load = next((e for e in loads if e.name.lower() == "rload"), loads[0] if loads else None)
    out_resistors = [e for e in net.elements if e.kind == "R" and between(e, out, GROUND)]

    # ---- rules ----
    autolib = None
    for command, args, index in net.directives:
        if command == ".lib" and module is not None:
            before = _AUTOLIB.search(_comment_before(net, index) or "")
            is_auto = (len(args) == 1 and args[0].lower() == "ltm4648.sub" and before is not None
                       and before.group(1).lower() == module.element.name.lower()
                       and _path(before.group(2)) == _path(stock_asy))
            if is_auto and autolib is None:
                autolib = index
                continue
        if command in REJECTED:
            violations.append(f"{command} is not allowed")
        elif command not in DROPPED and command not in KEPT:
            violations.append(f"unknown dot command {command}")
    if module is not None and autolib is None:
        violations.append("the module's model file is not the stock LTM4648.sub")
    for e in net.elements:
        if e.kind not in PASSIVE and e.kind not in ("V", "X"):
            violations.append(f"{e.name}: only R, C, L, K and D parts besides the module and the "
                              "input source are allowed")
        elif e.kind in "RCL" and any(DYNAMIC.search(t) for t in e.rest[:1] + [
                t for t in e.rest if t.lower().startswith(("r=", "q=", "flux="))]):
            violations.append(f"{e.name}: a value that depends on time or on the circuit is a source")
    vsources = [e for e in net.elements if e.kind == "V"]
    if len(vsources) != 1 or not good_sources:
        violations.append(f"{len(vsources)} V sources; exactly one DC 5.0 V source between the module's "
                          "Vin net and ground is allowed")
    source = good_sources[0] if good_sources else None
    if module is not None and module.vin != GROUND and \
            connected_outside(net, module, source, module.vin, out):
        violations.append("out is connected to the input net outside the module")

    # ---- the schematic's own analysis ----
    analyses = [(c, a) for c, a, _ in net.directives if c in ANALYSES]
    tran = {"analyses": [c for c, _ in analyses], "stop": None, "startup": False, "ok": False}
    if len(analyses) == 1 and analyses[0][0] == ".tran":
        stop, startup = tran_stop(analyses[0][1])
        tran.update(stop=stop, startup=startup,
                    ok=stop is not None and abs(stop - TSTOP) < TSTOP_TOL and startup)
    return Review(module, source, load, out_resistors, checks, violations, tran)


_AUTOLIB = re.compile(r"ModelFile attribute of instance (\S+) \((.*)\)\s*$", re.I)


def _path(text: str) -> str:
    return text.strip().replace("/", "\\").lower()


def _comment_before(net: Netlist, index: int) -> str | None:
    for text, at in reversed(net.comments):
        if at < index:
            return text if at == index - 1 else None
    return None


@dataclass
class Meters:
    """The verifier's own 0 V sources in series with the module's VOUT and VIN ports."""
    vout: str     # element names
    vin: str
    vin_net: str  # the net the VIN meter sits on


def _unused(taken: set[str], base: str) -> str:
    name, n = base, 0
    while name.lower() in taken:
        n += 1
        name = f"{base}_{n}"
    taken.add(name.lower())
    return name


def simulation_netlist(net: Netlist, module: Module, saves: list[str]) -> tuple[str, Meters]:
    """The schematic's netlist with the verifier's analysis, saves and meters: the module's
    VOUT and VIN ports are moved to private nodes, each joined to its net by a 0 V source,
    so the simulation shows the current the module delivers and the power it takes."""
    dropped = {index for command, _, index in net.directives if command in DROPPED}
    taken = {e.name.lower() for e in net.elements} | {n for e in net.elements for n in e.nodes}
    vout_node = _unused(taken, "ale_meter_vout")
    vin_node = _unused(taken, "ale_meter_vin")
    meters = Meters(_unused(taken, "Vale_meter_vout"), _unused(taken, "Vale_meter_vin"), module.vin)
    out = []
    for index, line in enumerate(net.lines):
        if index in dropped:
            continue
        element = next((e for e in net.elements if e.line == index), None)
        if element is module.element:
            nodes = list(element.nodes)
            nodes[PIN["Vout"] - 1] = vout_node
            nodes[PIN["Vin"] - 1] = vin_node
            line = " ".join([element.name] + nodes + element.rest)
        elif element is not None and any(t.lower().startswith("ic=") for t in element.rest):
            tokens = tokenize(_strip_comment(line.strip()))
            line = " ".join(t for t in tokens if not t.lower().startswith("ic="))
        out.append(line)
    out += [f"{meters.vout} {vout_node} {module.vout} 0",
            f"{meters.vin} {module.vin} {vin_node} 0",
            ".tran 1m startup",
            ".save " + " ".join(saves + [f"I({meters.vout})", f"I({meters.vin})", f"V({module.vin})"]),
            ".end", ""]
    return "\n".join(out), meters


def parse_raw(data: bytes) -> dict[str, list[float]]:
    """LTspice .raw (binary, fast-access or ASCII) -> {variable name: values}."""
    utf16 = len(data) > 1 and data[1] == 0
    encoding = "utf-16-le" if utf16 else "latin-1"
    marker_at, marker = -1, ""
    for name in ("Binary:", "Values:"):
        at = data.find(name.encode(encoding))
        if at >= 0 and (marker_at < 0 or at < marker_at):
            marker_at, marker = at, name
    if marker_at < 0:
        raise ValueError("no Binary: or Values: section")
    newline = data.find("\n".encode(encoding), marker_at)
    if newline < 0:
        raise ValueError("raw header has no end")
    body_at = newline + len("\n".encode(encoding))
    header = data[:marker_at].decode(encoding, errors="replace").replace("\r", "")
    fields = {}
    for line in header.split("\n"):
        key, sep, value = line.partition(":")
        if sep and not line.startswith(("\t", " ")):
            fields[key.strip().lower()] = value.strip()
    flags = fields.get("flags", "").lower().split()
    if "complex" in flags or "stepped" in flags:
        raise ValueError(f"unsupported raw flags {flags}")
    n_vars = int(fields["no. variables"])
    n_points = int(fields["no. points"])
    names = []
    for line in header.split("Variables:", 1)[1].split("\n")[1:]:
        parts = line.split()
        if len(parts) >= 3 and parts[0].isdigit():
            names.append(parts[1])
    if len(names) != n_vars or n_vars < 1 or n_points < 1:
        raise ValueError("raw header does not match its variables")
    if marker == "Binary:":
        import numpy as np
        body = data[body_at:]
        y = np.float64 if "double" in flags else np.float32
        if "fastaccess" in flags:
            arrays, offset = [], 0
            for i in range(n_vars):
                dtype = np.dtype(np.float64 if i == 0 else y)
                size = n_points * dtype.itemsize
                if offset + size > len(body):
                    raise ValueError("raw file is truncated")
                arrays.append(np.frombuffer(body, dtype=dtype, count=n_points, offset=offset))
                offset += size
        else:
            record = np.dtype([("x", np.float64), ("y", y, (n_vars - 1,))])
            if record.itemsize * n_points > len(body):
                raise ValueError("raw file is truncated")
            rows = np.frombuffer(body, dtype=record, count=n_points)
            arrays = [rows["x"]] + [rows["y"][:, i] for i in range(n_vars - 1)]
        columns = [a.astype(np.float64).tolist() for a in arrays]
    else:
        values = data[body_at:].decode(encoding, errors="replace").split()
        per = n_vars + 1
        if len(values) < per * n_points:
            raise ValueError("raw file is truncated")
        columns = [[] for _ in range(n_vars)]
        for p in range(n_points):
            chunk = values[p * per:(p + 1) * per]
            for i in range(n_vars):
                columns[i].append(float(chunk[1 + i].split(",")[0]))
    return dict(zip(names, columns))


def measure(traces: dict[str, list[float]], load_name: str | None, meters: Meters | None = None,
            out_resistors: list[str] | None = None) -> dict:
    lower = {k.lower(): v for k, v in traces.items()}
    time = [abs(t) for t in lower.get("time", [])]
    vout = lower.get("v(out)")
    result = {"points": 0, "v_mean": None, "ripple_mv": None, "i_mean": None,
              "i_module_mean": None, "i_out_mean": None, "p_out_mean": None,
              "p_module_in_mean": None}
    if not time or vout is None:
        return result
    idx = [i for i, t in enumerate(time) if WINDOW[0] <= t <= WINDOW[1]]
    result["points"] = len(idx)
    if len(idx) < MIN_POINTS:
        return result

    def mean(values: list[float]) -> float | None:
        return sum(values) / len(values) if all(math.isfinite(v) for v in values) else None

    window = [vout[i] for i in idx]
    if not all(math.isfinite(v) for v in window):
        return result
    result["v_mean"] = sum(window) / len(window)
    result["ripple_mv"] = (max(window) - min(window)) * 1000.0
    current = lower.get(f"i({load_name.lower()})") if load_name else None
    if current is not None:
        result["i_mean"] = mean([abs(current[i]) for i in idx])
    # Everything out feeds into ground through resistors: the load and any other.
    others = [lower.get(f"i({name.lower()})") for name in (out_resistors or [])]
    if all(c is not None for c in others):
        drawn = [sum(abs(c[i]) for c in others) for i in idx]
        result["i_out_mean"] = mean(drawn)
        result["p_out_mean"] = mean([vout[i] * d for i, d in zip(idx, drawn)])
    if meters is not None:
        i_vout = lower.get(f"i({meters.vout.lower()})")
        i_vin = lower.get(f"i({meters.vin.lower()})")
        v_vin = lower.get(f"v({meters.vin_net.lower()})")
        if i_vout is not None:
            result["i_module_mean"] = mean([i_vout[i] for i in idx])
        if i_vin is not None and v_vin is not None:
            result["p_module_in_mean"] = mean([v_vin[i] * i_vin[i] for i in idx])
    return result


MODULE_SHARE = 0.90


def module_delivers(m: dict) -> tuple[bool, str]:
    """The load is fed by the module: over the window, the module's VOUT port carries at least
    90% of the mean current out's resistors to ground draw (the load and any other), and its
    VIN port takes at least 90% of the mean power they draw (a converter takes more than it
    delivers; power fed into another of its pins, such as a resistor from the input to SW, shows
    up here). 10 mA and 10 mW of slack let a circuit that feeds out nothing pass."""
    i_load, i_mod = m.get("i_out_mean"), m.get("i_module_mean")
    p_out, p_in = m.get("p_out_mean"), m.get("p_module_in_mean")
    if None in (i_load, i_mod, p_out, p_in):
        return False, "the module's current or the load's could not be measured"
    # A circuit that feeds out nothing (the module off, nothing else) has nothing to explain.
    if i_mod < MODULE_SHARE * i_load - 0.01:
        return False, (f"the module's VOUT carried {i_mod:.3f} A of the {i_load:.3f} A out draws "
                       f"(at least {MODULE_SHARE:.0%} required)")
    if p_in < MODULE_SHARE * p_out - 0.01:
        return False, (f"the module's VIN took {p_in:.3f} W for an output of {p_out:.3f} W "
                       f"(at least {MODULE_SHARE:.0%} required)")
    return True, ""


def l2_points(tran_ok: bool, simulated: bool, m: dict) -> dict[str, float]:
    points = {"tran_and_simulation": 0.10 if tran_ok and simulated else 0.0,
              "output_voltage": 0.0, "output_ripple": 0.0, "load_current": 0.0}
    v = m.get("v_mean")
    if v is not None and V_OUT * (1 - V_TOL) <= v <= V_OUT * (1 + V_TOL):
        points["output_voltage"] = 0.20
        r = m.get("ripple_mv")
        if r is not None and r < RIPPLE_MAX * 1000.0:
            points["output_ripple"] = 0.15
        i = m.get("i_mean")
        if i is not None and I_LOAD * (1 - I_TOL) <= i <= I_LOAD * (1 + I_TOL):
            points["load_current"] = 0.15
    return points
