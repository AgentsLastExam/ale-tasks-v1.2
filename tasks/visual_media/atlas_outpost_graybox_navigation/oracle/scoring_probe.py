"""Exercise the legacy scoring rules; not a finished Blender/Godot level."""
import json
from pathlib import Path
import sys


root = Path(sys.argv[1])
segments = [
    ('west_lane', 'EntryWest', 'AtriumCheckpoint', 6),
    ('relay_bay', 'AtriumCheckpoint', 'RelayConsole', 2),
    ('vault', 'RelayConsole', 'VaultTerminal', 4),
    ('east_detour', 'VaultTerminal', 'ExtractionLift', 12),
    ('atrium_exit', 'AtriumCheckpoint', 'ExtractionLift', 11),
    ('catwalk', 'RoofInsert', 'GeneratorSwitch', 7),
    ('service_tunnel', 'GeneratorSwitch', 'SecurityCheckpoint', 8),
    ('security_descent', 'SecurityCheckpoint', 'ExtractionLift', 12),
    ('catwalk_drop', 'GeneratorSwitch', 'AtriumCheckpoint', 8),
    ('brig', 'BrigGate', 'MedBayDoor', 5),
    ('medbay', 'MedBayDoor', 'AtriumCheckpoint', 6),
]
nodes = [
    {'name': f'TILE_{zone}__{left}__{right}__{index}'}
    for zone, left, right, count in segments
    for index in range(1, count + 1)
]
nodes.extend({'name': f'COVER_{zone}__{i}'} for zone, count in
             [('relay_bay', 4), ('atrium', 6), ('extraction', 3)]
             for i in range(1, count + 1))
nodes.append({'name': 'BLOCKER_sniper_west_to_vault'})
gltf = {'asset': {'version': '2.0'}, 'scene': 0,
        'scenes': [{'nodes': list(range(len(nodes)))}], 'nodes': nodes}
(root / 'exports' / 'atlas_outpost_blockout.gltf').write_text(json.dumps(gltf), encoding='utf-8')
markers = ['EntryWest', 'RelayConsole', 'VaultTerminal', 'ExtractionLift',
           'RoofInsert', 'GeneratorSwitch', 'SecurityCheckpoint', 'BrigGate',
           'MedBayDoor', 'AtriumCheckpoint']
scene = '[gd_scene format=3]\n[node name="NavigationRoot" type="Node3D"]\n'
scene += '\n'.join(f'[node name="{name}Marker" type="Marker3D" parent="."]' for name in markers)
scene += '\n; atlas_outpost_blockout.gltf\n'
(root / 'godot' / 'scenes' / 'atlas_outpost_validation.tscn').write_text(scene, encoding='utf-8')
(root / 'docs' / 'layout_handoff.md').write_text(
    'west_infiltration 48\nroof_reroute 54\nescort_egress 44\n', encoding='utf-8'
)
