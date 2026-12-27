"""Calibration case: a second, independent solution with lxml and networkx, run live in the sandbox.

It exercises the instruction's software as the agent would (lxml parses the XML, networkx finds
the sections and the outage sets, pandas totals the tables), prints the package versions, and
writes sequential section ids S001.. used consistently in all three tables, values at 9
significant digits. Expected to score 1.

usage: solve.py INPUT_DIR OUTPUT_JSON
"""

import json
import os
import sys
from pathlib import Path

import lxml
import lxml.etree as etree
import networkx as nx
import numpy
import openpyxl
import pandas as pd

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"


def main(input_dir: Path, output: Path) -> None:
    print("python", sys.version.split()[0], "lxml", lxml.__version__, "networkx", nx.__version__,
          "pandas", pd.__version__, "numpy", numpy.__version__, "openpyxl", openpyxl.__version__,
          "OMP_NUM_THREADS", os.environ.get("OMP_NUM_THREADS"), file=sys.stderr)
    root = etree.parse(str(input_dir / "gis.null.xml")).getroot()
    params = json.loads((input_dir / "params.json").read_text())

    kind, props = {}, {}
    for el in root:
        rid = el.get(f"{{{RDF}}}ID")
        kind[rid] = etree.QName(el).localname
        p = {}
        for ch in el:
            ref = ch.get(f"{{{RDF}}}resource")
            p.setdefault(etree.QName(ch).localname, []).append(
                (ref if ref is not None else (ch.text or "")).strip().lstrip("#"))
        props[rid] = p

    def val(i, key, default=""):
        return props[i].get(key, [default])[0]

    (feeder,) = [i for i in kind if kind[i] == "Feeder" and val(i, "Feeder.IsCurrentFeeder").lower() == "true"]
    members = {i for i in kind for key in ("Equipment.EquipmentContainer", "Equipment.EquipmentBelongtoFeeder")
               if feeder in props[i].get(key, [])}
    lines = sorted(i for i in members if kind[i] == "ACLineSegment")
    loads = sorted(i for i in members if kind[i] == "PowerTransformer")
    (voltage,) = {val(i, "ConductingEquipment.BaseVoltage") for i in lines}
    conducting = {"ACLineSegment", "Breaker", "Disconnector", "Fuse", "BusbarSection", "Junction"}

    # Substation containment as a graph: everything reachable from the energizing substation.
    contain = nx.DiGraph()
    for i in kind:
        for key in ("Equipment.EquipmentContainer", "VoltageLevel.Substation", "Bay.VoltageLevel"):
            for parent in props[i].get(key, []):
                contain.add_edge(parent, i)
    station_root = val(feeder, "Feeder.NormalEnergizingSubstation")
    station = nx.descendants(contain, station_root) if station_root in contain else set()

    def feeder_voltage(i):
        return kind[i] in conducting and val(i, "ConductingEquipment.BaseVoltage") == voltage

    equipment = {i for i in members | station if feeder_voltage(i)}
    terminals = {i: (val(i, "Terminal.ConductingEquipment"), val(i, "Terminal.ConnectivityNode"))
                 for i in kind if kind[i] == "Terminal"}
    nodes_of = {}
    for t, (eq, cn) in sorted(terminals.items()):
        nodes_of.setdefault(eq, []).append(cn)
    load_node = {val(e, "PowerTransformerEnd.PowerTransformer"): terminals[val(e, "TransformerEnd.Terminal")][1]
                 for e in kind if kind[e] == "PowerTransformerEnd" and val(e, "TransformerEnd.BaseVoltage") == voltage}
    is_open = {i: val(i, "Switch.normalOpen").lower() == "true" for i in equipment if kind[i] in ("Breaker", "Disconnector", "Fuse")}

    # Conducting graph without breakers: its components are the sections.
    g = nx.Graph()
    for i in equipment:
        g.add_nodes_from(nodes_of.get(i, []))
        if kind[i] != "Breaker" and not is_open.get(i, False):
            cns = nodes_of[i]
            g.add_edges_from((cns[0], c) for c in cns[1:])
    g.add_nodes_from(load_node[t] for t in loads)
    section_of = {}
    for component in nx.connected_components(g):
        name = min(component)
        for cn in component:
            section_of[cn] = name
    (bus,) = [i for i in station if kind[i] == "BusbarSection" and feeder_voltage(i)]
    source = section_of[nodes_of[bus][0]]

    breakers = sorted(i for i in equipment if kind[i] == "Breaker")
    tree = nx.Graph()
    tree.add_node(source)
    for b in breakers:
        if not is_open[b]:
            a, c = (section_of[n] for n in nodes_of[b])
            tree.add_edge(a, c, breaker=b)
    live = nx.node_connected_component(tree, source)
    tree = tree.subgraph(live).copy()
    assert nx.is_tree(tree)
    hops = nx.single_source_shortest_path_length(tree, source)
    load_section = {t: section_of[load_node[t]] for t in loads}
    assert set(load_section.values()) <= live and all(section_of[nodes_of[l][0]] in live for l in lines)

    def lost_if_removed(sections=(), edge=None):
        h = tree.copy()
        if edge:
            h.remove_edge(*edge)
        h.remove_nodes_from(sections)
        reach = nx.node_connected_component(h, source) if source in h else set()
        return sum(1 for t in loads if load_section[t] not in reach)

    lf, so, dv = params["line_fault"], params["scheduled_outage"], params["device_fault"]
    line_type = {l: {"PD_10100000": "overhead", "PD_20100000": "cable"}[val(l, "PowerSystemResource.PSRType")] for l in lines}
    raw = {l: val(l, "IdentifiedObject.Length").strip() for l in lines}
    lines_df = pd.DataFrame({
        "line": lines,
        "section": [section_of[nodes_of[l][0]] for l in lines],
        "type": [line_type[l] for l in lines],
        "km": [float(raw[l]) / 1000 if raw[l] else 0.0 for l in lines],
        "missing": [not raw[l] for l in lines],
    })
    rate = {"overhead": lf["lambda_overhead"], "cable": lf["lambda_cable"]}
    srate = {"overhead": so["lambda_scheduled_overhead"], "cable": so["lambda_scheduled_cable"]}
    sdur = {"overhead": so["t_scheduled_overhead_h"], "cable": so["t_scheduled_cable_h"]}
    lines_df["lam"] = lines_df["km"] * lines_df["type"].map(rate)
    lines_df["slam"] = lines_df["km"] * lines_df["type"].map(srate)
    lines_df["slam_r"] = lines_df["slam"] * lines_df["type"].map(sdur)
    per_section = lines_df.groupby("section")[["km", "lam", "slam", "slam_r"]].sum()

    ids = {s: f"S{k:03d}" for k, s in enumerate(sorted(live), start=1)}
    users = {s: lost_if_removed(sections=[s]) for s in live}
    n_t = len(loads)
    t_iso, r_line = lf["t_manual_isolation_h"], lf["t_repair_h"] + lf["t_manual_isolation_h"]
    fault_rows, sched_rows, device_rows = [], [], []
    for s in sorted(live, key=lambda s: ids[s]):
        km, lam, slam, slam_r = (per_section.loc[s].tolist() if s in per_section.index else [0.0] * 4)
        fault_rows.append({"name": s, "section": ids[s], "length_km": km, "lambda_i": lam, "perm_users": users[s],
                           "t_iso_h": t_iso, "r_i_h": r_line, "lambda_N": lam * users[s],
                           "lambda_N_r": lam * users[s] * r_line})
        sched_rows.append({"name": s, "section": ids[s], "length_km": km, "users": users[s],
                           "lambda_N": slam * users[s], "lambda_N_r": slam_r * users[s]})
    local = pd.Series(load_section).value_counts()
    for s, count in sorted(local.items(), key=lambda kv: ids[kv[0]]):
        lam_t = int(count) * dv["lambda_transformer"]
        device_rows.append({"type": "transformer", "section": ids[s], "name": s, "device_count": int(count),
                            "lambda_per_device": dv["lambda_transformer"], "affected_users": 1,
                            "t_repair_h": dv["t_repair_transformer_h"], "lambda_N": lam_t,
                            "lambda_N_r": lam_t * dv["t_repair_transformer_h"]})
    r_breaker = dv["t_repair_breaker_h"] + t_iso
    for b in breakers:
        ends = [section_of[n] for n in nodes_of[b]]
        energized_ends = [e for e in ends if e in live]
        far = min(energized_ends, key=lambda e: (-hops[e], e))
        affected = 0 if is_open[b] else lost_if_removed(edge=ends)
        device_rows.append({"type": "switch", "section": ids[far], "name": b, "device_count": 1,
                            "lambda_per_device": dv["lambda_breaker"], "affected_users": affected,
                            "t_repair_h": r_breaker, "lambda_N": dv["lambda_breaker"] * affected,
                            "lambda_N_r": dv["lambda_breaker"] * affected * r_breaker})

    totals = {}
    for suffix, rows in (("F", fault_rows), ("D", device_rows), ("S", sched_rows)):
        frame = pd.DataFrame(rows)
        totals[f"SAIFI_{suffix}"] = float(frame["lambda_N"].sum()) / n_t
        totals[f"SAIDI_{suffix}_h"] = float(frame["lambda_N_r"].sum()) / n_t
        totals[f"SAIDI_{suffix}_min"] = totals[f"SAIDI_{suffix}_h"] * 60
    saifi = totals["SAIFI_F"] + totals["SAIFI_D"] + totals["SAIFI_S"]
    saidi = totals["SAIDI_F_h"] + totals["SAIDI_D_h"] + totals["SAIDI_S_h"]
    caidi = saidi / saifi if saifi else 0.0

    terms = []
    for row in lines_df[lines_df["missing"]].itertuples():
        u = users[row.section]
        f = u * rate[row.type] / n_t
        sch = u * srate[row.type] / n_t
        terms.append({"line_id": row.line, "line_type": row.type, "SAIFI_F_per_km": f, "SAIDI_F_h_per_km": f * r_line,
                      "SAIFI_S_per_km": sch, "SAIDI_S_h_per_km": sch * sdur[row.type]})
    recorded = lines_df[~lines_df["missing"]].groupby("type")["km"].sum()
    result = {
        "missing_exposure_terms": terms,
        "data_quality": {
            "assessment_scope": "recorded_line_exposure_subtotal",
            "line_exposure_complete": not terms,
            "missing_length_line_ids": [t["line_id"] for t in terms],
            "missing_length_count": len(terms),
            "recorded_length_km_by_type": {k: float(recorded.get(k, 0.0)) for k in ("overhead", "cable")},
            "full_feeder_point_estimate_available": not any(
                t[c] > 0 for t in terms for c in ("SAIFI_F_per_km", "SAIDI_F_h_per_km", "SAIFI_S_per_km", "SAIDI_S_h_per_km")),
        },
        "scheduled_rows": sched_rows, "device_fault_rows": device_rows, "fault_rows": fault_rows,
        "ASAI": 1 - saidi / 8760, "CAIDI_min": caidi * 60, "CAIDI_h": caidi, "SAIDI_min": saidi * 60,
        "SAIDI_h": saidi, "SAIFI": saifi, **totals, "N_T": n_t, "feeder": val(feeder, "IdentifiedObject.name"),
    }

    def sig9(x):
        if isinstance(x, bool):
            return x
        if isinstance(x, float):
            return float(f"{x:.9g}")
        if isinstance(x, dict):
            return {k: sig9(v) for k, v in x.items()}
        if isinstance(x, list):
            return [sig9(v) for v in x]
        return x

    output.write_text(json.dumps(sig9(result), indent=2))
    print(f"wrote {output}: {len(live)} sections, N_T {n_t}, SAIFI {saifi:.6f}", file=sys.stderr)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
