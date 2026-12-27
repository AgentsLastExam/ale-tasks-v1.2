"""Fill docs/layout_handoff.md from the layout spec: each route's shortest path, 2 m per tile.

usage: python3 write_handoff.py <spec.json> <handoff.md>
"""

import heapq
import json
import sys
from collections import defaultdict

ROUTES = {
    "west_infiltration": ["EntryWest", "RelayConsole", "VaultTerminal", "ExtractionLift"],
    "roof_reroute": ["RoofInsert", "GeneratorSwitch", "SecurityCheckpoint", "ExtractionLift"],
    "escort_egress": ["BrigGate", "MedBayDoor", "AtriumCheckpoint", "ExtractionLift"],
}
spec = json.load(open(sys.argv[1]))
graph = defaultdict(list)
for strip in spec["strips"]:
    graph[strip["a"]].append((strip["b"], 2.0 * strip["tiles"]))
    graph[strip["b"]].append((strip["a"], 2.0 * strip["tiles"]))


def shortest(a, b):
    best, queue = {a: 0.0}, [(0.0, a)]
    while queue:
        cost, node = heapq.heappop(queue)
        if node == b:
            return cost
        for nxt, w in graph[node]:
            if cost + w < best.get(nxt, float("inf")):
                best[nxt] = cost + w
                heapq.heappush(queue, (cost + w, nxt))
    raise SystemExit(f"no path {a} -> {b}")


length = {r: sum(shortest(a, b) for a, b in zip(c, c[1:])) for r, c in ROUTES.items()}
tunnel_tiles = sum(strip['tiles'] for strip in spec['strips']
                   if {strip['a'], strip['b']} == {'GeneratorSwitch', 'SecurityCheckpoint'})
covers = {z: len(v) for z, v in spec["covers"].items()}
text = f"""# Atlas Outpost Graybox Handoff

Route lengths are shortest paths over the tile strips, 2 m per tile.

## west_infiltration
- route_length_m: {length['west_infiltration']:.1f}
- relay_cover_count: {covers['relay_bay']}
- blocker_note: BLOCKER_sniper_west_to_vault cuts the EntryWest-to-VaultTerminal sightline at eye height.

## roof_reroute
- route_length_m: {length['roof_reroute']:.1f}
- service_tunnel_tile_count: {tunnel_tiles}
- descent_note: the route stays on the catwalk and service tunnel and descends only at SecurityCheckpoint.

## escort_egress
- route_length_m: {length['escort_egress']:.1f}
- atrium_cover_count: {covers['atrium']}
- extraction_cover_count: {covers['extraction']}
- extraction_note: The cover at ExtractionLift leaves the roof_to_extract sightline open.
"""
open(sys.argv[2], "w").write(text)
print("HANDOFF", length)
