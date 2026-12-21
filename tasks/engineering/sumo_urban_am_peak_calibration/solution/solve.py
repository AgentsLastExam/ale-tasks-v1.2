"""Reference solution, run live from the inputs the way an agent would.

1. Repairs: the network is the starter network; the signal programs are rebuilt from the
   ATSPM data (yellow phases restored, actuated green phases with the observed min/max green);
   vehicle types get arterial car-following values (this solution's own choice, not tuned to
   any hidden value); one bus stop; the public loops; a sumocfg with the right option name.
2. Demand: every starter vehicle is kept. No starter route starts at, or passes through, zone
   A2 (edges A2A1 and A2B2), so that zone's trips are missing. Candidate routes join A2's two
   edges with every other edge (both directions, duarouter shortest paths); their chance of
   crossing each public loop is measured by simulation (instant induction loops over probe
   vehicles); per 15-minute bin, trip counts per candidate are fitted by bounded least squares
   to the public counts left unexplained by the kept vehicles, with a uniform prior over the
   candidates (the surviving trips' origins and destinations are spread evenly over the edges)
   and a soft total of control total minus the kept vehicles' completed trips.
3. Report: every number from this solution's own runs on seeds 101-103, defined as
   task_prompt.md says; sensitivity sweeps of three vehicle-type parameters.
"""
from __future__ import annotations

import csv
import json
import math
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.optimize import lsq_linear

BASE = Path(sys.argv[1])
INP = BASE / "input/starter_project/inputs"
OUT = BASE / "output"
SEEDS = [101, 102, 103]
BINS = [(0, 900), (900, 1800), (1800, 2700), (2700, 3600)]
CORRIDORS = {"NS_B_corridor": ["B0B1", "B1B2"], "EW_row1_corridor": ["A1B1", "B1C1", "C1D1"]}
WORK = Path(tempfile.mkdtemp(prefix="sumo_solve_"))
T0 = time.time()

VTYPES = """<additional>
  <!-- arterial car-following values: calmer than the starter's freeway preset -->
  <vType id="passenger" vClass="passenger" accel="2.0" decel="4.5" sigma="0.3" tau="1.2"
         length="5.0" minGap="2.5" maxSpeed="13.89"
         lcStrategic="1.0" lcCooperative="1.0" lcSpeedGain="0.7" lcKeepRight="0.8"/>
  <vType id="hgv" vClass="truck" accel="1.0" decel="4.0" sigma="0.3" tau="1.5"
         length="12.0" minGap="3.0" maxSpeed="11.11"
         lcStrategic="1.0" lcCooperative="1.0" lcSpeedGain="0.3" lcKeepRight="0.9"/>
</additional>
"""
BUS_STOPS = """<additional>
  <busStop id="bs_EW_center" lane="B1C1_0" startPos="50" endPos="70" friendlyPos="true"/>
</additional>
"""
SUMOCFG = """<configuration>
  <input>
    <net-file value="../network.net.xml"/>
    <route-files value="../demand/routes.rou.xml"/>
    <additional-files value="../additionals/vtypes.add.xml,../additionals/tlsLogic.add.xml,../additionals/bus_stops.add.xml,../additionals/detectors_public.add.xml"/>
  </input>
  <time>
    <begin value="0"/>
    <end value="3600"/>
  </time>
  <output>
    <tripinfo-output value="tripinfo.out.xml"/>
  </output>
  <report>
    <no-step-log value="true"/>
  </report>
</configuration>
"""


def run(cmd: list[str], cwd: Path = WORK) -> None:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr[-2000:]}")


def write_tls(path: Path) -> None:
    sig = json.loads((INP / "atspm/signals_reference.json").read_text())
    lines = ["<additional>"]
    for s in sig:
        lines.append(f'  <tlLogic id="{s["intersection_id"]}" programID="{s["programID"]}" '
                     f'type="{s["type"]}" offset="0">')
        for state, dur in zip(s["phase_states"], s["phase_splits_s"]):
            green = "y" not in state
            extra = f' minDur="{s["min_green_s"]}" maxDur="{s["max_green_s"]}"' if green else ""
            lines.append(f'    <phase duration="{dur}" state="{state}"{extra}/>')
        lines.append("  </tlLogic>")
    lines.append("</additional>")
    path.write_text("\n".join(lines) + "\n")


def vehicles(path: Path) -> list[ET.Element]:
    return ET.parse(path).getroot().findall("vehicle")


def write_routes(vs: list[ET.Element], path: Path) -> None:
    root = ET.Element("routes")
    for v in sorted(vs, key=lambda v: float(v.attrib["depart"])):
        root.append(v)
    ET.indent(root, space="  ")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def public_counts() -> dict:
    root = ET.parse(INP / "detectors/counts_AM_peak.xml").getroot()
    return {(o.attrib["detector_id"], int(o.attrib["begin"]), int(o.attrib["end"])): float(o.attrib["vehicles_mean"])
            for o in root.findall("observation")}


DETS = [(d.attrib["id"], d.attrib["lane"], d.attrib["pos"])
        for d in ET.parse(INP / "detectors/detectors_public.add.xml").getroot().iter("inductionLoop")]


def analysis_adds(tag: str, vtypes: Path) -> tuple[str, Path, Path]:
    """The submission's additionals, with the loops writing to this run's own files and an
    edgeData output over the corridor edges (the simulation itself is the submitted one)."""
    d = WORK / tag
    d.mkdir(parents=True, exist_ok=True)
    det_out, ed_out = d / "loops.xml", d / "edges.xml"
    (d / "loops.add.xml").write_text("<additional>\n" + "".join(
        f'  <inductionLoop id="{i}" lane="{l}" pos="{p}" freq="900" file="{det_out}"/>\n' for i, l, p in DETS)
        + f'  <edgeData id="corr" freq="3600" file="{ed_out}" '
          f'edges="{" ".join(sorted({e for es in CORRIDORS.values() for e in es}))}"/>\n</additional>\n')
    adds = ",".join(str(p) for p in (vtypes, OUT / "additionals/tlsLogic.add.xml",
                                     OUT / "additionals/bus_stops.add.xml", d / "loops.add.xml"))
    return adds, det_out, ed_out


def simulate(routes: Path, seed: int, tag: str, vtypes: Path | None = None) -> dict:
    vtypes = vtypes or OUT / "additionals/vtypes.add.xml"
    adds, det_out, ed_out = analysis_adds(f"{tag}_{seed}", vtypes)
    trip_out = det_out.parent / "trips.xml"
    run(["sumo", "-n", str(OUT / "network.net.xml"), "-r", str(routes), "-a", adds, "--begin", "0",
         "--end", "3600", "--seed", str(seed), "--no-step-log", "--tripinfo-output", str(trip_out)])
    counts = {}
    for iv in ET.parse(det_out).getroot().iter("interval"):
        counts[(iv.attrib["id"], int(float(iv.attrib["begin"])), int(float(iv.attrib["end"])))] = \
            int(iv.attrib.get("nVehContrib", 0))
    edge_tt = {e.attrib["id"]: float(e.attrib["traveltime"])
               for e in ET.parse(ed_out).getroot().iter("edge") if "traveltime" in e.attrib}
    trips = sum(1 for _ in ET.parse(trip_out).getroot().iter("tripinfo"))
    shutil.rmtree(det_out.parent, ignore_errors=True)
    return {"counts": counts, "edge_tt": edge_tt, "trips": trips}


# ---------------------------------------------------------------- repairs

def repairs() -> None:
    for d in ("additionals", "demand", "simulation"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    shutil.copy(INP / "network/starter.net.xml", OUT / "network.net.xml")
    write_tls(OUT / "additionals/tlsLogic.add.xml")
    (OUT / "additionals/vtypes.add.xml").write_text(VTYPES)
    (OUT / "additionals/bus_stops.add.xml").write_text(BUS_STOPS)
    shutil.copy(INP / "detectors/detectors_public.add.xml", OUT / "additionals/detectors_public.add.xml")
    (OUT / "simulation/sumocfg.sumocfg").write_text(SUMOCFG)


# ---------------------------------------------------------------- demand

def missing_zone(kept: list[ET.Element]) -> str:
    used = set()
    for v in kept:
        used.update(v.find("route").attrib["edges"].split())
    zones = [z.attrib["id"] for z in ET.parse(INP / "od/taz.xml").getroot().iter("taz")]
    net_edges = [e.attrib["id"] for e in ET.parse(INP / "network/starter.net.xml").getroot().iter("edge")
                 if e.attrib.get("function") != "internal"]
    missing = [z for z in zones if not any(e in used for e in net_edges if e.startswith(z))]
    assert len(missing) == 1, missing
    return missing[0]


def candidates(zone: str) -> list[list[str]]:
    net_edges = [e.attrib["id"] for e in ET.parse(INP / "network/starter.net.xml").getroot().iter("edge")
                 if e.attrib.get("function") != "internal"]
    zone_edges = [e for e in net_edges if e.startswith(zone)]
    trips = ET.Element("routes")
    i = 0
    for a in zone_edges:
        for e in net_edges:
            if e in zone_edges:
                continue
            for f, t in ((a, e), (e, a)):
                ET.SubElement(trips, "trip", {"id": f"c{i}", "depart": "0", "from": f, "to": t})
                i += 1
    ET.ElementTree(trips).write(WORK / "cand.trips.xml", encoding="utf-8", xml_declaration=True)
    run(["duarouter", "-n", str(OUT / "network.net.xml"), "--route-files", "cand.trips.xml",
         "-o", "cand.rou.xml", "--ignore-errors", "--no-step-log"])
    seen, out = set(), []
    for v in vehicles(WORK / "cand.rou.xml"):
        r = v.find("route").attrib["edges"]
        if r not in seen:
            seen.add(r)
            out.append(r.split())
    return out


def response_matrix(kept: list[ET.Element], cands: list[list[str]], k: int = 8) -> np.ndarray:
    rng = random.Random(5)
    probes = []
    for ri, r in enumerate(cands):
        for j in range(k):
            v = ET.Element("vehicle", {"id": f"probe_{ri}_{j}", "type": "passenger",
                                       "depart": f"{(j + rng.random()) * 3600.0 / k:.2f}"})
            ET.SubElement(v, "route", {"edges": " ".join(r)})
            probes.append(v)
    write_routes(kept + probes, WORK / "probe.rou.xml")
    (WORK / "instant.add.xml").write_text("<additional>\n" + "".join(
        f'  <instantInductionLoop id="I_{d}" lane="{l}" pos="{p}" file="instant.out.xml"/>\n' for d, l, p in DETS)
        + "</additional>\n")
    index = {f"I_{d}": i for i, (d, _, _) in enumerate(DETS)}
    A = np.zeros((len(DETS), len(cands)))
    for s in SEEDS:
        prefix = f"probe_{s}_"
        run(["sumo", "-n", str(OUT / "network.net.xml"), "-r", "probe.rou.xml", "-a",
             f"{OUT / 'additionals/vtypes.add.xml'},{OUT / 'additionals/tlsLogic.add.xml'},instant.add.xml",
             "--begin", "0", "--end", "3600", "--seed", str(s), "--no-step-log", "--output-prefix", prefix])
        for ev in ET.parse(WORK / f"{prefix}instant.out.xml").getroot().iter("instantOut"):
            vid = ev.attrib.get("vehID", "")
            if vid.startswith("probe_") and ev.attrib.get("state") == "enter":
                A[index[ev.attrib["id"]], int(vid.split("_")[1])] += 1.0 / (k * len(SEEDS))
    return A


def calibrate_demand() -> dict:
    kept = vehicles(INP / "starter/routes_broken.rou.xml")
    zone = missing_zone(kept)
    write_routes(kept, WORK / "kept.rou.xml")
    kept_runs = [simulate(WORK / "kept.rou.xml", s, "kept") for s in SEEDS]
    kept_trips = statistics.mean(r["trips"] for r in kept_runs)
    obs = public_counts()
    control = json.loads((INP / "od/control_totals.json").read_text())["am_peak_trip_total"]
    n_total = control - kept_trips
    cands = candidates(zone)
    A = response_matrix(kept, cands)
    mu, x0 = 0.2, np.ones(len(cands))
    rng = random.Random(1)
    new = []
    for bi, (b0, b1) in enumerate(BINS):
        resid = np.array([max(obs[(d, b0, b1)] - statistics.mean(r["counts"].get((d, b0, b1), 0) for r in kept_runs), 0.0)
                          for d, _, _ in DETS])
        nb = n_total / len(BINS)
        prior = x0 / x0.sum() * nb
        M = np.vstack([A, math.sqrt(mu) * np.eye(len(cands)), 3.0 * np.ones((1, len(cands)))])
        y = np.concatenate([resid, math.sqrt(mu) * prior, [3.0 * nb]])
        x = lsq_linear(M, y, bounds=(0, np.inf)).x
        for ri, xi in enumerate(x):
            n = int(xi) + (1 if rng.random() < xi - int(xi) else 0)
            for j in range(n):
                v = ET.Element("vehicle", {"id": f"{zone.lower()}_{bi}_{ri}_{j}", "type": "passenger",
                                           "depart": f"{rng.uniform(b0, b1):.2f}"})
                ET.SubElement(v, "route", {"edges": " ".join(cands[ri])})
                new.append(v)
    write_routes(kept + new, OUT / "demand/routes.rou.xml")
    return {"zone": zone, "kept_vehicles": len(kept), "kept_trips": kept_trips, "control": control,
            "candidates": len(cands), "added": len(new)}


# ---------------------------------------------------------------- report

def geh(m: float, c: float) -> float:
    return 0.0 if m + c == 0 else math.sqrt(2 * (m - c) ** 2 / (m + c))


def public_metrics(runs: list[dict]) -> dict:
    obs = public_counts()
    rows = []
    passing = 0
    for d, lane, _ in DETS:
        flows = [sum(n for (i, _, _), n in r["counts"].items() if i == d) for r in runs]  # veh in one hour
        m, c = statistics.mean(flows), sum(v for (i, _, _), v in obs.items() if i == d)
        passing += geh(m, c) < 5
        rows.append({"detector_id": d, "edge": lane.rsplit("_", 1)[0], "lane": lane.rsplit("_", 1)[1],
                     "observed_flow_vph": round(c, 3), "simulated_flow_vph_mean": round(m, 3),
                     "simulated_flow_vph_std": round(statistics.pstdev(flows), 3),
                     "geh_statistic": round(geh(m, c), 4), "rel_error_pct": round(100 * (m - c) / c, 3)})
    sq, ob = [], []
    for (d, b, e), c in obs.items():
        sim = statistics.mean(r["counts"].get((d, b, e), 0) for r in runs) * 3600 / (e - b)
        sq.append((sim - c * 3600 / (e - b)) ** 2)
        ob.append(c * 3600 / (e - b))
    rmse = math.sqrt(statistics.mean(sq))
    return {"rows": rows, "geh_frac": passing / len(rows),
            "rmse": rmse, "rmse_pct": 100 * rmse / statistics.mean(ob)}


def bluetooth() -> dict[str, float]:
    rows = list(csv.DictReader(open(INP / "travel_times/bluetooth_corridors.csv")))
    out = {}
    for cid in CORRIDORS:
        r = [x for x in rows if x["corridor_id"] == cid]
        out[cid] = sum(float(x["mean_tt_s"]) * int(x["obs_count"]) for x in r) / sum(int(x["obs_count"]) for x in r)
    return out


def corridor_rows(runs: list[dict]) -> list[dict]:
    bt, rows = bluetooth(), []
    for cid, edges in CORRIDORS.items():
        tt = [sum(r["edge_tt"][e] for e in edges) for r in runs]
        rmse = math.sqrt(statistics.mean((v - bt[cid]) ** 2 for v in tt))
        rows.append({"corridor_id": cid, "edges": edges, "bluetooth_tt_mean_s": round(bt[cid], 3),
                     "simulated_tt_mean_s": round(statistics.mean(tt), 3),
                     "simulated_tt_std_s": round(statistics.pstdev(tt), 3),
                     "tt_rmse_s": round(rmse, 3), "tt_rmse_pct": round(100 * rmse / bt[cid], 3)})
    return rows


def tls_rows() -> list[dict]:
    loaded = {tl.attrib["id"]: tl for tl in ET.parse(OUT / "additionals/tlsLogic.add.xml").getroot().iter("tlLogic")}
    rows = []
    for s in json.loads((INP / "atspm/signals_reference.json").read_text()):
        ph = loaded[s["intersection_id"]].findall("phase")
        dur = [float(p.attrib["duration"]) for p in ph]
        states = [p.attrib["state"] for p in ph]
        doubled = states + states
        match = len(states) == len(s["phase_states"]) and any(
            doubled[i:i + len(states)] == s["phase_states"] for i in range(len(states)))
        rows.append({"intersection_id": s["intersection_id"], "atspm_cycle_s": s["cycle_s"],
                     "simulated_cycle_s": int(round(sum(dur))), "cycle_delta_s": int(round(sum(dur) - s["cycle_s"])),
                     "per_phase_split_delta_s": [int(round(a - b)) for a, b in zip(dur, s["phase_splits_s"])],
                     "phase_state_sequence_match": match, "phase_states": states})
    return rows


def sens_point(args) -> tuple[float, dict]:
    vtype, attr, value = args
    t = ET.parse(OUT / "additionals/vtypes.add.xml")
    for v in t.getroot().iter("vType"):
        if v.attrib["id"] == vtype:
            v.attrib[attr] = str(value)
    path = WORK / f"vt_{vtype}_{attr}_{value}.add.xml"
    t.write(path, encoding="utf-8", xml_declaration=True)
    runs = [simulate(OUT / "demand/routes.rou.xml", s, f"sens_{vtype}_{attr}_{value}", path) for s in SEEDS]
    metrics = public_metrics(runs)
    flows = {row["detector_id"]: row["simulated_flow_vph_mean"] for row in metrics["rows"]}
    return round(metrics["geh_frac"], 4), flows


def report(demand: dict) -> None:
    runs = [simulate(OUT / "demand/routes.rou.xml", s, "final") for s in SEEDS]
    pm = public_metrics(runs)
    trips = statistics.mean(r["trips"] for r in runs)
    control = demand["control"]
    specs = [("passenger", "sigma", [0.2, 0.3, 0.5]), ("passenger", "tau", [1.0, 1.2, 1.5]),
             ("hgv", "accel", [0.8, 1.0, 1.4])]
    jobs = [(vt, at, v) for vt, at, vals in specs for v in vals]
    with ProcessPoolExecutor(max_workers=4) as ex:
        res = list(ex.map(sens_point, jobs))
    sens = []
    for vt, at, vals in specs:
        points = [point for job, point in zip(jobs, res) if job[:2] == (vt, at)]
        sens.append({"parameter": f"{vt}.{at}", "values_tested": vals,
                     "metric": "geh_lt5_fraction_public_detectors",
                     "metric_values": [point[0] for point in points],
                     "hourly_flows": [point[1] for point in points]})
    doc = {
        "schema_version": "1.0",
        "calibration_method": "other",
        "calibration_method_detail": "bounded least squares of 15-minute counts over candidate routes "
                                     "of the missing zone, responses measured by simulation",
        "agent_seeds": SEEDS,
        "runtime_seconds": round(time.time() - T0, 1),
        "summary": {"geh_lt5_fraction_public_detectors": round(pm["geh_frac"], 4),
                    "flow_rmse_vph": round(pm["rmse"], 4), "flow_rmse_pct_of_mean": round(pm["rmse_pct"], 4),
                    "am_peak_trip_total_simulated": round(trips, 3), "am_peak_trip_total_control": control,
                    "am_peak_trip_rel_error_pct": round(100 * (trips - control) / control, 4)},
        "detectors_public": pm["rows"],
        "corridors": corridor_rows(runs),
        "tls": tls_rows(),
        "sensitivity": sens,
    }
    (OUT / "calibration_report.json").write_text(json.dumps(doc, indent=2) + "\n")
    (OUT / "DECISIONS.md").write_text(f"""# Modeling decisions

- Configuration: the starter misspelled `additional-files`, so SUMO refused to start; the
  submitted sumocfg loads the network, the routes and every additional file by its right name.
- Signals: the starter programs had no yellow phases. `tlsLogic.add.xml` rebuilds all four
  programs from `atspm/signals_reference.json` (states and durations as observed, actuated green
  phases with the observed 10-30 s green range).
- Vehicle types: the starter's freeway preset is replaced by arterial values (passenger accel 2.0,
  sigma 0.3, tau 1.2; HGV accel 1.0, tau 1.5). The loops change little across realistic values
  (see the sensitivity rows).
- Demand: no starter vehicle starts at or passes zone {demand['zone']}; its trips were stripped. All
  {demand['kept_vehicles']} starter vehicles are kept (they complete {demand['kept_trips']:.0f} trips
  against the control total {control}). {demand['candidates']} candidate routes join the zone's
  edges with every other edge; their crossing rates at the 12 public loops were measured by
  simulation, and per 15-minute bin the trip counts were fitted by bounded least squares to the
  counts the kept vehicles leave unexplained, with a uniform prior over the candidates (the
  surviving trips spread evenly over the network's edges) and a soft total of the missing trips.
  {demand['added']} trips were added.
- Report: every number comes from SUMO runs of this configuration on seeds {SEEDS}.
""")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    repairs()
    d = calibrate_demand()
    report(d)
    shutil.rmtree(WORK, ignore_errors=True)
    print(json.dumps(d))
