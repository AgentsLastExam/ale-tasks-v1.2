"""Score output\\circuit.asc from LTspice's own netlist of it and the verifier's own simulation.

The eight checkpoint weights are v1.1's:

L1, 0.40, from the netlist LTspice writes for the schematic (connections, not drawing positions):
- 0.10 a DC 5.0 V source between the module's Vin net and ground;
- 0.10 equivalent resistance of 5985-7315 ohm between the module's FB net and ground;
- 0.10 equivalent resistance of 0.1485-0.1515 ohm between the net "out" and ground;
- 0.10 positive capacitors between the Vin net and ground, between out and ground, and between the
  module's Track/SS net and ground (all three).
Values are read as SPICE does (suffixes such as k, m, u, meg; LTspice's 6k65; trailing units;
static arithmetic and chained .param definitions). Optional pins (RUN, MODE, PGOOD, the remote-sense
amplifier, ...) are not checked, so local and remote sensing both pass.

L2, 0.60, from the verifier's own simulation, and 0 if the netlist breaks a rule below:
- 0.10 the schematic's analysis is one .tran with a 1 ms stop time (0.9-1.1 ms) and the startup
  keyword, and the verifier's simulation ran. The stop time is the .tran's only numeric argument,
  or else its second (.tran Tstep Tstop ...). Comments are not netlisted, so a commented .tran
  does not count.
- 0.20 V(out) first rises to 99% of target by 0.62 ms and its 0.7-1.0 ms mean is within +-5%;
- 0.15 (only with the late mean in range) V(out)'s peak-to-peak is below 30 mV;
- 0.15 (only with the late mean in range) the mean total load current is within +-10% of 10 A.
Time-weighted means and peak-to-peak include interpolated window boundaries. At least 10
distinct samples in the window are required. The verifier uses its own analysis,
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
import operator
import re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field

V_IN = 5.0
V_OUT, V_TOL = 1.5, 0.05
RIPPLE_MAX = 0.030
I_LOAD, I_TOL = 10.0, 0.10
RFB_RANGE = (6650.0 * 0.9, 6650.0 * 1.1)
RLOAD_RANGE = (0.15 * 0.99, 0.15 * 1.01)
TSTOP, TSTOP_TOL = 1e-3, 1e-4
WINDOW = (0.7e-3, 1.0e-3)
START_V = 1.485
START_LIMIT = 0.62e-3
TIME_EPS = 1e-12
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
    params: dict[str, str] = field(default_factory=dict)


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
                key = None
                for assignment in tokens[1:]:
                    if "=" in assignment:
                        key, _, value = assignment.partition("=")
                        key = key.strip().lower()
                        net.params[key] = value
                    elif key is not None:
                        net.params[key] += " " + assignment
            continue
        kind = head[0].upper()
        count = _node_count(kind, tokens)
        nodes = [n.lower() for n in tokens[1:1 + count]]
        net.elements.append(Element(head, kind, nodes, tokens[1 + count:], index))
    return net


_EXPR_TOKEN = re.compile(r"(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?[\wµμ]*|[a-z_]\w*|\S")
_OPS = {"+": (1, operator.add), "-": (1, operator.sub),
        "*": (2, operator.mul), "/": (2, operator.truediv)}


def value_of(net: Netlist, text: str | None) -> float | None:
    """Resolve constant arithmetic only; never execute netlist expressions as code."""
    if not text:
        return None
    number = spice_number(text)
    if number is not None:
        return number if math.isfinite(number) else None
    cache = {}
    active = set()

    def evaluate(expression):
        tokens = iter(_EXPR_TOKEN.findall(expression.lower()))
        token = next(tokens, None)

        def advance():
            nonlocal token
            previous, token = token, next(tokens, None)
            return previous

        def parse_value(precedence):
            item = advance()
            if item in ("+", "-"):
                value = parse_value(3) * (-1 if item == "-" else 1)
            elif item in ("(", "{", "'"):
                value = parse_value(0)
                if advance() != {"(": ")", "{": "}", "'": "'"}[item]:
                    raise ValueError("unbalanced expression")
            elif item in net.params and item not in active:
                if item not in cache:
                    active.add(item)
                    cache[item] = evaluate(net.params[item])
                    active.remove(item)
                value = cache[item]
            else:
                value = spice_number(item or "")
                if value is None or not math.isfinite(value):
                    raise ValueError("not a static number")
            while token in _OPS and _OPS[token][0] >= precedence:
                rank, operation = _OPS[advance()]
                value = operation(value, parse_value(rank + 1))
                if not math.isfinite(value):
                    raise ValueError("nonfinite expression")
            return value

        result = parse_value(0)
        if token is not None:
            raise ValueError("unsupported expression")
        return result

    try:
        return evaluate(text)
    except (ValueError, ArithmeticError, RecursionError):
        return None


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


def tran_stop(net: Netlist, tokens: list[str]) -> tuple[float | None, bool]:
    """(stop time, has startup) of a .tran's arguments."""
    words = [token.lower() for token in tokens]
    numbers = [value_of(net, token) for token in words
               if token not in {"startup", "uic", "steady", "nodiscard", "stepresponse"}]
    stop = None
    if 1 <= len(numbers) <= 4 and all(number is not None for number in numbers):
        stop = numbers[0] if len(numbers) == 1 else numbers[1]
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
class Resistance:
    branches: list[Element] = field(default_factory=list)
    ohms: float | None = None

    @property
    def names(self) -> list[str]:
        return [branch.name for branch in self.branches]

    def within(self, limits: tuple[float, float]) -> bool:
        return self.ohms is not None and limits[0] * (1 - 1e-12) <= self.ohms <= limits[1] * (1 + 1e-12)


def resistance_to_ground(net: Netlist, terminal: str) -> Resistance:
    """Reduce two-terminal resistor banks; meter only branches touching the terminal."""
    if terminal == GROUND:
        return Resistance()
    boundary = {terminal, GROUND}
    attached = defaultdict(list)
    blocked = set()
    for part in net.elements:
        if part.kind == 'R' and len(part.nodes) == 2:
            for node in part.nodes:
                attached[node].append(part)
        else:
            blocked.update(part.nodes)

    seen = set()
    bank = []
    for branch in attached[terminal]:
        if branch.line in seen:
            continue
        group = []
        visited = set()
        pending = [branch]
        while pending:
            part = pending.pop()
            if part.line in seen:
                continue
            seen.add(part.line)
            group.append(part)
            for node in part.nodes:
                if node not in visited and node not in boundary and node not in blocked:
                    pending.extend(attached[node])
                visited.add(node)
        if GROUND in visited and not (visited - boundary) & blocked:
            bank.extend(group)

    result = Resistance([part for part in bank if terminal in part.nodes])
    neighbors = defaultdict(dict)

    def connect(left, right, conductance):
        total = neighbors[left].get(right, 0.0) + conductance
        neighbors[left][right] = neighbors[right][left] = total

    for part in bank:
        value = value_of(net, part.value)
        if value is None or value <= 0:
            return result
        if part.nodes[0] != part.nodes[1]:
            connect(*part.nodes, 1 / value)

    pending = list(neighbors.keys() - boundary)
    while pending:
        node = pending.pop()
        if node not in neighbors or len(neighbors[node]) > 2:
            continue
        links = neighbors.pop(node)
        for other in links:
            del neighbors[other][node]
            if other not in boundary:
                pending.append(other)
        if len(links) == 2:
            left, right = links
            series = 1 / links[left] + 1 / links[right]
            if not math.isfinite(series) or series <= 0:
                return result
            connect(left, right, 1 / series)

    if neighbors.keys() == boundary and GROUND in neighbors[terminal]:
        result.ohms = 1 / neighbors[terminal][GROUND]
    return result


@dataclass
class Review:
    module: Module | None
    source: Element | None
    load: Resistance
    feedback: Resistance
    capacitances: dict[str, list[float]]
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
    feedback = Resistance()
    capacitances = {}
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
        feedback = resistance_to_ground(net, module.fb)
        checks["rfb_fb_to_ground"] = feedback.within(RFB_RANGE)
        for node in (module.vin, out, module.ss):
            capacitances[node] = [value for part in net.elements if part.kind == "C"
                                  and node != GROUND and between(part, node, GROUND)
                                  and (value := value_of(net, part.value)) is not None and value > 0]
        checks["caps_vin_out_ss"] = all(capacitances.values())
    load = resistance_to_ground(net, out)
    checks["rload_out_to_ground"] = load.within(RLOAD_RANGE)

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
        stop, startup = tran_stop(net, analyses[0][1])
        tran.update(stop=stop, startup=startup,
                    ok=stop is not None and abs(stop - TSTOP) < TSTOP_TOL and startup)
    return Review(module, source, load, feedback, capacitances, checks, violations, tran)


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


def simulation_netlist(net: Netlist, module: Module, load: Resistance) -> tuple[str, Meters]:
    """The schematic's netlist with the verifier's analysis, saves and meters: the module's
    VOUT and VIN ports are moved to private nodes, each joined to its net by a 0 V source,
    so the simulation shows the current the module delivers and the power it takes."""
    dropped = {index for command, _, index in net.directives if command in DROPPED}
    nets = {node for part in net.elements for node in part.nodes}
    saves = (["V(out)"] if "out" in nets else []) + [f"I({name})" for name in load.names]
    taken = {part.name.lower() for part in net.elements} | nets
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


def measure(traces: dict[str, list[float]], meters: Meters, out_resistors: list[str]) -> dict:
    lower = {key.lower(): values for key, values in traces.items()}
    time = [abs(stamp) for stamp in lower.get("time", [])]
    result = {"points": 0, "window_covered": False, "startup_ms": None, "startup_ok": False,
              "v_mean": None, "ripple_mv": None, "i_mean": None,
              "i_module_mean": None, "i_out_mean": None, "p_out_mean": None,
              "p_module_in_mean": None}
    if (not time or not all(map(math.isfinite, time)) or
            any(prev > curr for prev, curr in zip(time, time[1:]))):
        result["error"] = "missing or invalid transient time axis"
        return result
    result.update(first_ms=time[0] * 1000, last_ms=time[-1] * 1000)
    vout = lower.get("v(out)", [])
    if len(vout) != len(time) or not all(map(math.isfinite, vout)):
        result["error"] = "missing or invalid V(out)"
        return result

    if time[0] <= TIME_EPS and vout[0] < START_V:
        for index in range(1, len(time)):
            if vout[index] >= START_V:
                fraction = (START_V - vout[index - 1]) / (vout[index] - vout[index - 1])
                crossing = time[index - 1] + fraction * (time[index] - time[index - 1])
                result.update(startup_ms=crossing * 1000, startup_ok=crossing <= START_LIMIT + TIME_EPS)
                break

    start, stop = WINDOW
    if time[0] > start + TIME_EPS or time[-1] < stop - TIME_EPS:
        result["error"] = "incomplete 0.7-1.0 ms measurement window"
        return result
    time[0] = min(start, time[0])
    time[-1] = max(stop, time[-1])
    first, end = bisect_left(time, start), bisect_right(time, stop)
    stamps = time[first:end]
    result.update(points=len(set(stamps)), window_covered=True)
    if result["points"] < MIN_POINTS:
        result["error"] = "too few distinct samples in the measurement window"
        return result
    if time[first] > start:
        stamps.insert(0, start)
    if time[end - 1] < stop:
        stamps.append(stop)
    durations = [right - left for left, right in zip(stamps, stamps[1:])]

    def window(name):
        values = lower.get(name.lower(), [])
        if len(values) != len(time):
            raise ValueError(f"missing or truncated {name}")

        def interpolate(index, at):
            fraction = (at - time[index - 1]) / (time[index] - time[index - 1])
            return values[index - 1] * (1 - fraction) + values[index] * fraction

        samples = values[first:end]
        if time[first] > start:
            samples.insert(0, interpolate(first, start))
        if time[end - 1] < stop:
            samples.append(interpolate(end, stop))
        if not all(map(math.isfinite, samples)):
            raise ValueError(f"nonfinite {name}")
        return samples

    def mean(values):
        total = math.fsum((left + right) * duration for left, right, duration
                          in zip(values, values[1:], durations)) / (2 * (stop - start))
        if not math.isfinite(total):
            raise ValueError("nonfinite window mean")
        return total

    try:
        voltage = window("v(out)")
        result["v_mean"] = mean(voltage)
        result["ripple_mv"] = (max(voltage) - min(voltage)) * 1000.0
        drawn = [0.0] * len(stamps)
        for name in out_resistors:
            drawn = [total + abs(amps) for total, amps in zip(drawn, window(f"i({name})"))]
        result["i_mean"] = result["i_out_mean"] = mean(drawn)
        result["p_out_mean"] = mean([volts * amps for volts, amps in zip(voltage, drawn)])
        result["i_module_mean"] = mean(window(f"i({meters.vout})"))
        source = zip(window(f"v({meters.vin_net})"), window(f"i({meters.vin})"))
        result["p_module_in_mean"] = mean([volts * amps for volts, amps in source])
    except (ValueError, OverflowError) as error:
        result["error"] = str(error)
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
    voltage = m.get("v_mean")
    if voltage is not None and abs(voltage - V_OUT) <= V_OUT * V_TOL + 1e-12:
        if m.get("startup_ok"):
            points["output_voltage"] = 0.20
        ripple = m.get("ripple_mv")
        if ripple is not None and ripple < RIPPLE_MAX * 1000.0 - 1e-12:
            points["output_ripple"] = 0.15
        current = m.get("i_mean")
        if current is not None and abs(current - I_LOAD) <= I_LOAD * I_TOL + 1e-12:
            points["load_current"] = 0.15
    return points
