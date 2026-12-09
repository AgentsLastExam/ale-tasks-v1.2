"""Reference solution: the hangzhou-discrete-event-v2 model, written from input/simulation_contract.md.

It does not use the verifier's code. It reads the staged inputs, runs the one-day model with the
seed given on the command line and writes the three deliverables to output/, or, given an
operation parameters file and an output directory, runs that scenario and writes there:

    python simulate.py <task base dir> <seed> [<operation parameters JSON> <output dir>]

Sections follow the contract: geometry and running times, the routing graph and route options,
the seeded multinomial-logit draw, the timetable, entry admission, and the train/platform event
loop. Takes about a minute and 1.5 GB on the Task's machine.
"""

from __future__ import annotations

import csv
import hashlib
import heapq
import json
import math
import sys
from collections import defaultdict
from itertools import islice
from pathlib import Path

import networkx as nx

VERSION = "hangzhou-discrete-event-v2"
EARTH_RADIUS_M = 6371008.8
COLUMNS = [
    "card_id", "o_station", "d_station", "start_time", "end_time_simulate",
    "transfer_times", "end_time_real", "duration_simulation", "duration_real",
]


def minutes(clock: str) -> int:
    hours, mins = clock.split(":")
    return int(hours) * 60 + int(mins)


def great_circle_m(a, b) -> float:
    lon1, lat1, lon2, lat2 = (math.radians(v) for v in (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    h = min(1.0, max(0.0, h))
    return 2 * EARTH_RADIUS_M * math.atan2(math.sqrt(h), math.sqrt(1 - h))


def station_chainage(point, polyline) -> float:
    """Chainage of the projection with the least squared degree distance (ties: smaller chainage)."""
    px, py = point
    candidates = []
    before = 0.0
    for (ax, ay), (bx, by) in zip(polyline, polyline[1:]):
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        f = 0.0 if length2 == 0 else min(1.0, max(0.0, ((px - ax) * dx + (py - ay) * dy) / length2))
        error = (px - (ax + f * dx)) ** 2 + (py - (ay + f * dy)) ** 2
        segment = great_circle_m((ax, ay), (bx, by))
        candidates.append((error, before + f * segment))
        before += segment
    return min(candidates)[1]


def load(inp: Path, parameters: Path):
    params = json.loads(parameters.read_text(encoding="utf-8"))
    lines = json.loads((inp / "gis/hangzhou_lines.json").read_text(encoding="utf-8"))
    points = json.loads((inp / "gis/hangzhou_stations.json").read_text(encoding="utf-8"))
    polylines = {f["properties"]["linename"]: f["geometry"]["coordinates"] for f in lines["features"]}
    station_xy = {
        (f["properties"]["linename"], f["properties"]["stationnames"]): f["geometry"]["coordinates"]
        for f in points["features"]
    }
    rows_by_line = defaultdict(list)
    gis_name = {}
    with open(inp / "network_config/station_sequence.csv", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            rows_by_line[row["line_id"]].append((int(row["station_order"]), row["station_name"]))
            gis_name[row["line_id"]] = row["line_name_cn"] + "(" + row["direction"] + ")"
    metres_per_minute = params["metro_speed_kmh"] * 1000 / 60
    services = {}
    for line_id, rows in rows_by_line.items():
        stations = [name for _, name in sorted(rows)]
        name = gis_name[line_id]
        chain = [station_chainage(station_xy[(name, s)], polylines[name]) for s in stations]
        assert all(b > a for a, b in zip(chain, chain[1:])), line_id
        running = [max(1, math.ceil((b - a) / metres_per_minute)) for a, b in zip(chain, chain[1:])]
        services[line_id] = (stations, running)
    return params, services


def routing_graph(services, dwell):
    graph = nx.DiGraph()
    graph.add_nodes_from(sorted({s for stations, _ in services.values() for s in stations}))
    segments = sorted((line_id, i) for line_id, (stations, _) in services.items() for i in range(len(stations) - 1))
    graph.add_nodes_from(segments)
    for line_id, i in segments:
        stations, running = services[line_id]
        graph.add_edge(stations[i], (line_id, i), weight=running[i] + dwell)
        graph.add_edge((line_id, i), stations[i + 1], weight=0)
    return graph


def options_for(graph, services, origin, destination, params):
    """[(legs, T, F)] for the first k simple paths; a leg is (line_id, board index, alight index)."""
    if origin == destination:
        return [((), 0, 0)]
    k = params["route_choice"]["k_shortest_paths"]
    dwell = params["station_stop_time_minutes"]
    walk = params["transfer_time_minutes"]
    found = []
    for path in islice(nx.shortest_simple_paths(graph, origin, destination, weight="weight"), k):
        segments = [node for node in path if isinstance(node, tuple)]
        legs = []
        for line_id, i in segments:
            if legs and legs[-1][0] == line_id and legs[-1][2] == i:
                legs[-1][2] = i + 1
            else:
                legs.append([line_id, i, i + 1])
        ride = 0
        for line_id, board, alight in legs:
            running = services[line_id][1]
            ride += sum(running[board:alight]) + dwell * (alight - board - 1)
        transfers = len(legs) - 1
        found.append((tuple(tuple(leg) for leg in legs), ride + walk * transfers, transfers))
    return found


def probabilities(options, params):
    choice = params["route_choice"]
    utilities = [
        choice["logit_epsilon"] + choice["logit_beta_travel_time"] * t + choice["logit_beta_transfer_times"] * f
        for _, t, f in options
    ]
    top = max(utilities)
    weights = [math.exp(u - top) for u in utilities]
    total = sum(weights)
    return [w / total for w in weights]


def draw(seed: int, row: int) -> float:
    digest = hashlib.sha256(f"{VERSION}:{seed}:{row}".encode("ascii")).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def terminal_departures(params):
    start = minutes(params["operation_hours"]["start"])
    end = minutes(params["operation_hours"]["end"])
    periods = [(minutes(p["start"]), minutes(p["end"]), p["headway_minutes"]) for p in params["peak_periods"]]
    out = []
    nominal = float(start)
    while nominal <= end:
        out.append(math.ceil(nominal))
        headway = params["default_headway_minutes"]
        for lo, hi, h in periods:
            if lo <= nominal < hi:
                headway = h
                break
        nominal += headway
    return out


def main() -> None:
    base = Path(sys.argv[1])
    seed = int(sys.argv[2])
    assert 0 <= seed < 2**64
    inp = base / "input"
    parameters = Path(sys.argv[3]) if len(sys.argv) > 3 else inp / "network_config/operation_parameters.json"
    out = Path(sys.argv[4]) if len(sys.argv) > 4 else base / "output"
    params, services = load(inp, parameters)
    dwell = params["station_stop_time_minutes"]
    walk = params["transfer_time_minutes"]
    capacity = params["train_capacity"]
    limit = params["station_entry_flow_limit_per_minute"]
    open_at = minutes(params["operation_hours"]["start"])
    close_at = minutes(params["operation_hours"]["end"])
    graph = routing_graph(services, dwell)

    trips = []
    with open(inp / "data/afc_hangzhou.csv", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            trips.append((row["card_id"], row["o_station"], row["d_station"],
                          int(row["start_time"]), int(row["end_time"])))
    n = len(trips)

    # Route choice: one draw per input row, in CSV order.
    cache = {}
    legs, transfers = [None] * n, [0] * n
    for row, (_, origin, destination, _, _) in enumerate(trips):
        key = (origin, destination)
        if key not in cache:
            opts = options_for(graph, services, origin, destination, params)
            cache[key] = (opts, probabilities(opts, params))
        opts, probs = cache[key]
        u = draw(seed, row)
        chosen = opts[-1]
        cumulative = 0.0
        for option, p in zip(opts, probs):
            cumulative += p
            if cumulative > u:
                chosen = option
                break
        legs[row], transfers[row] = chosen[0], chosen[2]

    # Entry admission per station: FIFO by (start, row), at most `limit` per minute from opening.
    end = [None] * n
    queues = defaultdict(list)  # (line_id, station index) -> heap of (ready minute, row)
    by_station = defaultdict(list)
    for row, trip in enumerate(trips):
        by_station[trip[1]].append((trip[3], row))
    admitted = 0
    for entrants in by_station.values():
        entrants.sort()
        bucket, used = open_at, 0
        for start, row in entrants:
            if start > bucket:
                bucket, used = start, 0
            elif limit and used == limit:
                bucket, used = bucket + 1, 0
            if bucket > close_at:
                break
            used += 1
            admitted += 1
            if not legs[row]:
                end[row] = bucket + 2
            else:
                line_id, board, _ = legs[row][0]
                queues[(line_id, board)].append((bucket + 1, row))
    for heap in queues.values():
        heapq.heapify(heap)

    # Train events: arrivals (phase 0) before departures (phase 1) at a minute, then
    # (line_id, departure number, station index).
    events = []
    for line_id, (stations, running) in services.items():
        for number, depart in enumerate(terminal_departures(params)):
            t = depart
            events.append((t, 1, line_id, number, 0))
            for station in range(1, len(stations)):
                t += running[station - 1]
                events.append((t, 0, line_id, number, station))
                if station < len(stations) - 1:
                    t += dwell
                    events.append((t, 1, line_id, number, station))
    events.sort()

    leg_at = [0] * n
    riding = defaultdict(lambda: defaultdict(list))  # train -> alight station -> rows
    load_of = defaultdict(int)
    boarded = alighted = 0
    for t, phase, line_id, number, station in events:
        train = (line_id, number)
        if phase == 0:
            leaving = riding[train].pop(station, [])
            load_of[train] -= len(leaving)
            alighted += len(leaving)
            for row in leaving:
                leg_at[row] += 1
                if leg_at[row] == len(legs[row]):
                    end[row] = t + 1
                else:
                    next_line, board, _ = legs[row][leg_at[row]]
                    heapq.heappush(queues[(next_line, board)], (t + walk, row))
        else:
            heap = queues.get((line_id, station))
            while heap and heap[0][0] <= t and load_of[train] < capacity:
                _, row = heapq.heappop(heap)
                riding[train][legs[row][leg_at[row]][2]].append(row)
                load_of[train] += 1
                boarded += 1
            assert 0 <= load_of[train] <= capacity
    still_queued = sum(len(heap) for heap in queues.values())
    completed = sum(e is not None for e in end)
    assert boarded == alighted and not any(load_of.values()) and completed + still_queued == admitted

    # Deliverables.
    out.mkdir(parents=True, exist_ok=True)
    count = sum_real = sum_real2 = sum_diff = sum_diff2 = 0
    with open(out / "passenger_records.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(COLUMNS)
        for row, (card, origin, destination, start, end_real) in enumerate(trips):
            if end[row] is None:
                continue
            real = end_real - start
            if real < 0:
                real += 1440
            simulated = end[row] - start
            writer.writerow([card, origin, destination, start, end[row], transfers[row], end_real, simulated, real])
            diff = simulated - real
            count += 1
            sum_real += real
            sum_real2 += real * real
            sum_diff += diff
            sum_diff2 += diff * diff
    spread = count * sum_real2 - sum_real * sum_real
    r2 = 1 - count * sum_diff2 / spread if spread > 0 else 0.0
    rmse = math.sqrt(sum_diff2 / count)
    std = math.sqrt((count * sum_diff2 - sum_diff * sum_diff) / count**2)
    (out / "validation_report.txt").write_text(
        f"R2 = {r2:.6f}\nRMSE = {rmse:.6f} minutes\nTotal passengers = {count}\nstd(sim-real) = {std:.6f}\n",
        encoding="utf-8",
    )
    (out / "simulation_manifest.json").write_text(json.dumps({"contract_version": VERSION, "seed": seed}), encoding="utf-8")
    print(f"{parameters.name} seed {seed}: demand {n}, admitted {admitted}, completed {completed}, queued {still_queued}, "
          f"boardings {boarded}; R2 {r2:.6f} RMSE {rmse:.6f} std {std:.6f}", file=sys.stderr)


if __name__ == "__main__":
    main()
