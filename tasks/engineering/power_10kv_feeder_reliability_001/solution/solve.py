"""Reference solution: compute reliability_indices.json from the staged CIM/RDF XML and params.json.

Follows the instruction's planning model (normal-affine-v2.1.0) with the standard library only;
it copies no answer, and matches v1.1's reference to 1.7e-14 relative. Based on the audit's
independent solver, which was written from the contract rather than from v1.1's builder:
- membership through Equipment.EquipmentContainer or Equipment.EquipmentBelongtoFeeder, the
  energizing substation's feeder-voltage equipment added through its containment chain;
- transformers attached at the end whose base voltage is the feeder's; normal switch states;
- sections: union-find over every closed conductor except breakers, energized sections found by
  a breadth-first search from the source busbar over closed breakers (checked radial), each named
  by its smallest connectivity-node ID;
- a section outage interrupts every load in the section's subtree, cross-checked by removing it
  and searching again; a closed breaker's fault the subtree below it, an open tie none;
- each breaker row attributed to its energized end farthest from the source in breaker hops.

usage: solve.py INPUT_DIR OUTPUT_JSON
"""

import collections
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

RDF_ID = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}ID"
RDF_RESOURCE = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}resource"
SWITCHES = {"Breaker", "Disconnector", "Fuse"}
CONDUCTING = SWITCHES | {"ACLineSegment", "BusbarSection", "Junction"}
LINE_TYPES = {"PD_10100000": "overhead", "PD_20100000": "cable"}


def load(path):
    """{rdf:ID: (class, {property: [values]})}, references without '#'."""
    objects = {}
    for element in ET.parse(path).getroot():
        properties = collections.defaultdict(list)
        for child in element:
            value = child.get(RDF_RESOURCE)
            if value is None:
                value = child.text or ""
            properties[child.tag.rsplit("}", 1)[-1]].append(value.strip().lstrip("#"))
        objects[element.get(RDF_ID)] = (element.tag.rsplit("}", 1)[-1], properties)
    return objects


def one(properties, key, default=None):
    values = properties.get(key)
    return values[0] if values else default


class UnionFind:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


def solve(input_dir):
    objects = load(input_dir / "gis.null.xml")
    params = json.loads((input_dir / "params.json").read_text(encoding="utf-8"))

    feeders = [i for i, (kind, p) in objects.items()
               if kind == "Feeder" and one(p, "Feeder.IsCurrentFeeder", "").lower() == "true"]
    assert len(feeders) == 1, feeders
    feeder = feeders[0]
    membership = ("Equipment.EquipmentContainer", "Equipment.EquipmentBelongtoFeeder")
    assigned = {i for i, (_, p) in objects.items() if any(feeder in p.get(f, []) for f in membership)}
    lines = sorted(i for i in assigned if objects[i][0] == "ACLineSegment")
    loads = sorted(i for i in assigned if objects[i][0] == "PowerTransformer")
    voltages = {one(objects[i][1], "ConductingEquipment.BaseVoltage") for i in lines}
    assert len(voltages) == 1, voltages
    voltage = voltages.pop()

    def at_voltage(i):
        return objects[i][0] in CONDUCTING and one(objects[i][1], "ConductingEquipment.BaseVoltage") == voltage

    # The energizing substation and everything it contains, through containers, voltage levels and bays.
    contained = {one(objects[feeder][1], "Feeder.NormalEnergizingSubstation")}
    grown = True
    while grown:
        grown = False
        for i, (_, p) in objects.items():
            if i not in contained and any(
                v in contained
                for f in ("Equipment.EquipmentContainer", "VoltageLevel.Substation", "Bay.VoltageLevel")
                for v in p.get(f, [])
            ):
                contained.add(i)
                grown = True
    station = {i for i in contained if at_voltage(i)}
    equipment = {i for i in assigned if at_voltage(i)} | station

    terminal_node = {}
    nodes_of = collections.defaultdict(list)
    for i, (kind, p) in objects.items():
        if kind == "Terminal":
            terminal_node[i] = one(p, "Terminal.ConnectivityNode")
            nodes_of[one(p, "Terminal.ConductingEquipment")].append(terminal_node[i])

    def normally_open(i):
        return one(objects[i][1], "Switch.normalOpen", "").lower() in ("true", "1")

    load_node = {}
    for i, (kind, p) in objects.items():
        if kind == "PowerTransformerEnd" and one(p, "TransformerEnd.BaseVoltage") == voltage:
            transformer = one(p, "PowerTransformerEnd.PowerTransformer")
            assert transformer not in load_node, transformer
            load_node[transformer] = terminal_node[one(p, "TransformerEnd.Terminal")]
    head = one(objects[feeder][1], "Feeder.NormalHeadTerminal")
    if head:
        source_node = terminal_node[head]
    else:
        busbars = [i for i in station if objects[i][0] == "BusbarSection"]
        assert len(busbars) == 1, busbars
        source_node = nodes_of[busbars[0]][0]

    # Sections: closed conductors other than breakers join their terminals' nodes.
    uf = UnionFind()
    all_nodes = set()
    for i in equipment:
        nodes = nodes_of[i]
        all_nodes.update(nodes)
        for node in nodes:
            uf.find(node)
        if objects[i][0] == "Breaker" or (objects[i][0] in SWITCHES and normally_open(i)):
            continue
        for node in nodes[1:]:
            uf.union(nodes[0], node)
    for t in loads:
        uf.find(load_node[t])
        all_nodes.add(load_node[t])

    breakers = sorted(i for i in equipment if objects[i][0] == "Breaker")
    closed = [b for b in breakers if not normally_open(b)]
    adjacent = collections.defaultdict(set)
    for b in closed:
        a, c = (uf.find(n) for n in nodes_of[b])
        adjacent[a].add((c, b))
        adjacent[c].add((a, b))
    root = uf.find(source_node)
    depth, parent, order = {root: 0}, {root: None}, []
    queue = collections.deque([root])
    while queue:
        s = queue.popleft()
        order.append(s)
        for neighbour, b in sorted(adjacent[s]):
            if neighbour not in depth:
                depth[neighbour], parent[neighbour] = depth[s] + 1, (s, b)
                queue.append(neighbour)
    energized = set(depth)
    tree_edges = [b for b in closed if all(uf.find(n) in energized for n in nodes_of[b])]
    assert len(tree_edges) == len(energized) - 1, "closed breakers do not form a radial tree"

    members = collections.defaultdict(list)
    for node in all_nodes:
        if uf.find(node) in energized:
            members[uf.find(node)].append(node)
    name = {s: min(nodes) for s, nodes in members.items()}
    section_of_line = {l: uf.find(nodes_of[l][0]) for l in lines}
    section_of_load = {t: uf.find(load_node[t]) for t in loads}
    assert all(s in energized for s in section_of_line.values()), "a line is not source-connected"
    assert all(s in energized for s in section_of_load.values()), "a load is not source-connected"

    local = collections.Counter(section_of_load.values())
    below = {s: local[s] for s in energized}
    for s in reversed(order):
        if parent[s]:
            below[parent[s][0]] += below[s]

    def lost(without_sections=(), without_breakers=()):
        seen = set() if root in without_sections else {root}
        queue = collections.deque(seen)
        while queue:
            s = queue.popleft()
            for neighbour, b in adjacent[s]:
                if b not in without_breakers and neighbour not in without_sections and neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
        return sum(1 for t in loads if section_of_load[t] not in seen)

    for s in energized:
        assert lost(without_sections={s}) == below[s], s

    kind_of, length_of, missing = {}, {}, []
    for l in lines:
        p = objects[l][1]
        kind_of[l] = LINE_TYPES[one(p, "PowerSystemResource.PSRType")]
        raw = one(p, "IdentifiedObject.Length", "").strip()
        if raw:
            length_of[l] = float(raw) / 1000.0
            assert math.isfinite(length_of[l]) and length_of[l] >= 0, l
        else:
            missing.append(l)

    lf, so, dv = params["line_fault"], params["scheduled_outage"], params["device_fault"]
    t_iso = lf["t_manual_isolation_h"]
    fault_rate = {"overhead": lf["lambda_overhead"], "cable": lf["lambda_cable"]}
    sched_rate = {"overhead": so["lambda_scheduled_overhead"], "cable": so["lambda_scheduled_cable"]}
    sched_time = {"overhead": so["t_scheduled_overhead_h"], "cable": so["t_scheduled_cable_h"]}
    n_t = len(loads)

    km = {s: {"overhead": 0.0, "cable": 0.0} for s in energized}
    for l, length in length_of.items():
        km[section_of_line[l]][kind_of[l]] += length

    fault_rows, scheduled_rows, device_rows = [], [], []
    for s in sorted(energized, key=name.get):
        lengths, users = km[s], below[s]
        lam = math.fsum(lengths[k] * fault_rate[k] for k in lengths)
        r = lf["t_repair_h"] + t_iso
        fault_rows.append({"section": name[s], "name": name[s], "length_km": math.fsum(lengths.values()),
                           "lambda_i": lam, "perm_users": users, "t_iso_h": t_iso, "r_i_h": r,
                           "lambda_N": lam * users, "lambda_N_r": lam * users * r})
        scheduled_rows.append({
            "section": name[s], "name": name[s], "length_km": math.fsum(lengths.values()), "users": users,
            "lambda_N": users * math.fsum(lengths[k] * sched_rate[k] for k in lengths),
            "lambda_N_r": users * math.fsum(lengths[k] * sched_rate[k] * sched_time[k] for k in lengths),
        })
        if local[s]:
            lam_t = local[s] * dv["lambda_transformer"]
            device_rows.append({"type": "transformer", "section": name[s], "name": name[s],
                                "device_count": local[s], "lambda_per_device": dv["lambda_transformer"],
                                "affected_users": 1, "t_repair_h": dv["t_repair_transformer_h"],
                                "lambda_N": lam_t, "lambda_N_r": lam_t * dv["t_repair_transformer_h"]})
    for b in breakers:
        ends = [uf.find(n) for n in nodes_of[b]]
        live = [e for e in ends if e in energized]
        attributed = sorted(live, key=lambda e: (-depth[e], name[e]))[0]
        if normally_open(b):
            affected = 0
        else:
            affected = below[max(ends, key=depth.get)]
            assert lost(without_breakers={b}) == affected, b
        r = dv["t_repair_breaker_h"] + t_iso
        device_rows.append({"type": "switch", "section": name[attributed], "name": b, "device_count": 1,
                            "lambda_per_device": dv["lambda_breaker"], "affected_users": affected,
                            "t_repair_h": r, "lambda_N": dv["lambda_breaker"] * affected,
                            "lambda_N_r": dv["lambda_breaker"] * affected * r})

    out = {"feeder": one(objects[feeder][1], "IdentifiedObject.name"), "N_T": n_t}
    for suffix, rows in (("F", fault_rows), ("D", device_rows), ("S", scheduled_rows)):
        out[f"SAIFI_{suffix}"] = math.fsum(row["lambda_N"] for row in rows) / n_t
        out[f"SAIDI_{suffix}_h"] = math.fsum(row["lambda_N_r"] for row in rows) / n_t
        out[f"SAIDI_{suffix}_min"] = 60 * out[f"SAIDI_{suffix}_h"]
    out["SAIFI"] = out["SAIFI_F"] + out["SAIFI_D"] + out["SAIFI_S"]
    out["SAIDI_h"] = out["SAIDI_F_h"] + out["SAIDI_D_h"] + out["SAIDI_S_h"]
    out["SAIDI_min"] = 60 * out["SAIDI_h"]
    out["CAIDI_h"] = out["SAIDI_h"] / out["SAIFI"] if out["SAIFI"] else 0.0
    out["CAIDI_min"] = 60 * out["CAIDI_h"]
    out["ASAI"] = 1 - out["SAIDI_h"] / 8760
    out["fault_rows"], out["device_fault_rows"], out["scheduled_rows"] = fault_rows, device_rows, scheduled_rows

    terms = []
    for l in missing:
        k, users = kind_of[l], below[section_of_line[l]]
        per_km_fault = users * fault_rate[k] / n_t
        per_km_sched = users * sched_rate[k] / n_t
        terms.append({"line_id": l, "line_type": k,
                      "SAIFI_F_per_km": per_km_fault, "SAIDI_F_h_per_km": per_km_fault * (lf["t_repair_h"] + t_iso),
                      "SAIFI_S_per_km": per_km_sched, "SAIDI_S_h_per_km": per_km_sched * sched_time[k]})
    recorded = {"overhead": 0.0, "cable": 0.0}
    for l, length in length_of.items():
        recorded[kind_of[l]] += length
    coefficients = ("SAIFI_F_per_km", "SAIDI_F_h_per_km", "SAIFI_S_per_km", "SAIDI_S_h_per_km")
    out["data_quality"] = {
        "assessment_scope": "recorded_line_exposure_subtotal",
        "line_exposure_complete": not missing,
        "missing_length_line_ids": missing,
        "missing_length_count": len(missing),
        "recorded_length_km_by_type": recorded,
        "full_feeder_point_estimate_available": not any(t[c] > 0 for t in terms for c in coefficients),
    }
    out["missing_exposure_terms"] = terms
    return out


if __name__ == "__main__":
    result = solve(Path(sys.argv[1]))
    output = Path(sys.argv[2])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"wrote {output}: N_T={result['N_T']} sections={len(result['fault_rows'])} "
          f"SAIFI={result['SAIFI']:.6f} SAIDI_h={result['SAIDI_h']:.6f} ASAI={result['ASAI']:.8f}")
