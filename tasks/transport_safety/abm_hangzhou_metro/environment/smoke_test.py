"""Build-time smoke test, run as the agent: the locked packages, the GIS files through GeoPandas,
NetworkX path enumeration on the contract's routing graph, a Matplotlib PNG, and the task files
(the rebuilt contract, prompt and output contract, and both scenarios' operation parameters)."""

import csv
import importlib.metadata as metadata
import itertools
import json
import os
import sys
import tempfile
from pathlib import Path

LOCK = {
    "networkx": "3.6.1", "numpy": "2.4.4", "pandas": "3.0.2", "matplotlib": "3.10.8",
    "geopandas": "1.1.3", "shapely": "2.1.2", "pyproj": "3.7.2", "pyogrio": "0.12.1",
    "certifi": "2026.2.25", "contourpy": "1.3.3", "cycler": "0.12.1", "fonttools": "4.62.1",
    "kiwisolver": "1.5.0", "packaging": "26.1", "pillow": "12.2.0", "pyparsing": "3.3.2",
    "python-dateutil": "2.9.0.post0", "six": "1.17.0",
}
base = Path(sys.argv[1])
inp = base / "input"
assert sys.version_info[:2] == (3, 12), sys.version
installed = {name: metadata.version(name) for name in LOCK}
assert installed == LOCK, installed

import geopandas
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
import pyproj

lines = geopandas.read_file(inp / "gis/hangzhou_lines.json")
stations = geopandas.read_file(inp / "gis/hangzhou_stations.json")
assert len(lines) == 8 and len(stations) == 172, (len(lines), len(stations))
metres = lines.to_crs(pyproj.CRS.from_epsg(32651)).length
assert 220_000 < metres.sum() < 236_000, metres.sum()  # 228 km of directional line geometry

sequence = pd.read_csv(inp / "network_config/station_sequence.csv")
assert len(sequence) == 172
graph = nx.DiGraph()
graph.add_nodes_from(sorted(set(sequence["station_name"])))
for line_id, group in sorted(sequence.groupby("line_id")):
    names = list(group.sort_values("station_order")["station_name"])
    for index, (a, b) in enumerate(itertools.pairwise(names)):
        graph.add_edge(a, (line_id, index), weight=3)
        graph.add_edge((line_id, index), b, weight=0)
paths = list(itertools.islice(nx.shortest_simple_paths(graph, "湘湖", "城站", weight="weight"), 15))
assert len(paths) == 3 and all(p[0] == "湘湖" and p[-1] == "城站" for p in paths), paths  # 3 simple paths here

afc = pd.read_csv(inp / "data/afc_hangzhou.csv", usecols=["start_time", "end_time"], nrows=200_000)
figure, axes = plt.subplots()
axes.hist(np.asarray(afc["end_time"] - afc["start_time"]), bins=50)
with tempfile.TemporaryDirectory() as tmp:
    figure.savefig(Path(tmp) / "smoke.png")
    assert (Path(tmp) / "smoke.png").stat().st_size > 1000

params = json.loads((inp / "network_config/operation_parameters.json").read_text())
assert params["train_capacity"] == 2592 and params["route_choice"]["k_shortest_paths"] == 15
congested = json.loads((inp / "network_config/operation_parameters_congested.json").read_text())
changed = {key for key in params if congested[key] != params[key] and not key.endswith("_note")}
assert set(congested) == set(params) and changed == {"operation_hours", "train_capacity", "station_entry_flow_limit_per_minute"}, changed
assert (congested["train_capacity"], congested["station_entry_flow_limit_per_minute"], congested["operation_hours"]["end"]) == (1460, 100, "23:00")
assert "The last admission bucket is the operation-end minute itself" in (inp / "simulation_contract.md").read_text()
with open(inp / "data/afc_hangzhou.csv", encoding="utf-8-sig", newline="") as handle:
    rows = sum(1 for _ in csv.reader(handle)) - 1
assert rows == 1264325, rows
contract = json.loads((inp / "output_contract.json").read_text())
assert "at least two decimal places" in json.dumps(contract), "output_contract.json is not the rebuilt one"
assert [s["output_directory"] for s in contract["scenarios"]] == ["output", "output/congested"]
assert "writing the same three files under `output/congested/`" in (inp / "task_prompt.md").read_text()
assert os.access(base / "output", os.W_OK) and not any((base / "output").iterdir())
assert not list(base.glob("reference*"))
print("smoke ok: Python", sys.version.split()[0], "packages", installed["networkx"], installed["numpy"],
      installed["pandas"], installed["geopandas"], "; 8 lines, 172 stations, 3 routes, 1,264,325 AFC rows,"
      " congested parameters 1460 / 100 / 23:00")
