"""Portable libraries, saved schematic versus export, and KiCad rule evidence."""

import collections
import json
import posixpath
import re

from fabcheck import FabError, _children, _value, parse_sexpr


def single(items, name):
    if len(items) != 1:
        raise FabError(f"expected one {name}")
    return items[0]


def tree(data, kind):
    if not data:
        raise FabError(f"missing {kind}")
    root = parse_sexpr(data.decode('utf-8-sig'))
    if not root or root[0] != kind:
        raise FabError(f"not a {kind}")
    return root


def table(data, kind, nickname, filename):
    root = tree(data, kind)
    entry = single([lib for lib in _children(root, 'lib') if _value(lib, 'name') == nickname], nickname)
    uri = (_value(entry, 'uri') or '').removeprefix('${KIPRJMOD}/')
    if (_value(entry, 'type') != 'KiCad' or _children(entry, 'disabled') or '..' in uri.split('/')
            or posixpath.normpath(uri) != filename):
        raise FabError(f"{nickname} does not resolve locally to {filename}")


def pins(lib, name):
    symbol = single([part for part in _children(lib, 'symbol') if part[1] == name], name)
    return collections.Counter((_value(pin, 'number'), _value(pin, 'name'), pin[1],
                                tuple(map(float, single(_children(pin, 'at'), 'pin position')[1:])))
                               for unit in _children(symbol, 'symbol') for pin in _children(unit, 'pin'))


def module_pads(data, name):
    root = tree(data, 'footprint')
    if root[1] != name:
        raise FabError(f"wrong module for {name}")
    pads = []
    for pad in _children(root, 'pad'):
        position = list(map(float, single(_children(pad, 'at'), 'pad position')[1:]))
        if len(position) == 2:
            position.append(0)
        position[2] %= 360
        pads.append((tuple(pad[1:4]), tuple(position), tuple(map(float, single(_children(pad, 'size'), 'size')[1:])),
                     tuple(sorted(single(_children(pad, 'layers'), 'layers')[1:])),
                     float(_value(pad, 'drill') or 0), float(_value(pad, 'roundrect_rratio') or 0)))
    return collections.Counter(pads)


def instance(root, kind, ref):
    return single([item for item in _children(root, kind) if any(
        prop[1:3] == ['Reference', ref] for prop in _children(item, 'property'))], ref)


def local_project(data, basename, gold, read_local, assignments):
    settings = json.loads(data[basename + '.kicad_pro'])
    if (not isinstance(settings, dict) or not all(isinstance(settings.get(key), dict)
            for key in ('meta', 'board', 'net_settings', 'schematic', 'erc'))
            or not isinstance(settings['meta'].get('version'), int)
            or not isinstance(settings['board'].get('design_settings'), dict)):
        raise FabError('invalid project settings')
    schematic = tree(data[basename + '.kicad_sch'], 'kicad_sch')
    board = tree(data[basename + '.kicad_pcb'], 'kicad_pcb')
    cached = single(_children(schematic, 'lib_symbols'), 'schematic symbol cache')
    filename = 'nav_local_symbols.kicad_sym'
    library = tree(data[filename], 'kicad_symbol_lib')
    original = tree((gold / filename).read_bytes(), 'kicad_symbol_lib')
    for ref, name in (('U4', 'PCA9554PW_local'), ('SW2', 'SF303GJ26_3_local')):
        symbol = instance(schematic, 'symbol', ref)
        qualified = _value(symbol, 'lib_id') or ''
        nickname, _, part = qualified.partition(':')
        table(data['sym-lib-table'], 'sym_lib_table', nickname, filename)
        expected = pins(original, name)
        if pins(library, part) != expected or pins(cached, qualified) != expected:
            raise FabError(f'{ref} symbol pins are incompatible')
        footprint = instance(board, 'footprint', ref)
        symbol_id = _value(symbol, 'uuid')
        paths = (f'/{symbol_id}', f"/{_value(schematic, 'uuid')}/{symbol_id}")
        if footprint[1] != assignments[ref] or not symbol_id or _value(footprint, 'path') not in paths:
            raise FabError(f'{ref} is not linked to the schematic instance')
        nickname, part = assignments[ref].split(':')
        table(data['fp-lib-table'], 'fp_lib_table', nickname, 'nav_local_footprints.pretty')
        module = f'nav_local_footprints.pretty/{part}.kicad_mod'
        if module_pads(read_local(module), part) != module_pads((gold / module).read_bytes(), part):
            raise FabError(f'{ref} module pads are incompatible')


def check_rule_settings(settings, baseline, kind):
    def group(project):
        return project['erc'] if kind == 'erc' else project['board']['design_settings']

    actual, original = group(settings), group(baseline)
    levels = {'ignore': 0, 'warning': 1, 'error': 2}
    for rule, level in actual.get('rule_severities', {}).items():
        previous = original['rule_severities'].get(rule, 'ignore')
        if levels[level] < levels[previous]:
            raise FabError(f'project weakens {rule} from {previous} to {level}')
    key = f'{kind}_exclusions'
    if any(item not in original.get(key, []) for item in actual.get(key, [])):
        raise FabError(f'new {kind.upper()} exclusions in project')
    if kind == 'drc':
        for rule, minimum in original['rules'].items():
            if rule.startswith('min_') and actual.get('rules', {}).get(rule, minimum) < minimum:
                raise FabError(f'project lowers {rule}')
    elif 'pin_map' in actual:
        for row, entries in enumerate(original['pin_map']):
            if any(actual['pin_map'][row][col] < level for col, level in enumerate(entries)):
                raise FabError('project weakens electrical pin conflict rules')


def netlist_problems(export, saved, expected):
    problems = []
    for key in ('components', 'footprints', 'nodes'):
        omitted = (saved['excluded'] & expected['excluded']) - export[key].keys() if key != 'nodes' else set()
        different = [str(item) for item in (export[key].keys() | saved[key].keys()) - omitted
                     if export[key].get(item) != saved[key].get(item)]
        if different:
            problems.append(f"{key} differ from schematic: {sorted(different)[:10]}")
    if saved['nodes'] != expected['nodes'] or saved['components'].keys() != expected['components'].keys():
        problems.append('schematic connectivity or component set changed')
    if saved['components'].get('U4') != expected['components']['U4']:
        problems.append('U4 value changed')
    return problems


def findings(report, section):
    groups = [sheet['violations'] for sheet in report['sheets']] if section == 'erc' else [report.get(section, [])]
    found = collections.Counter()
    for group in groups:
        if not isinstance(group, list):
            raise FabError('invalid finding list')
        for item in group:
            kind = item['type']
            if section == 'schematic_parity' and kind == 'footprint_symbol_field_mismatch':
                continue
            affected = []
            for obj in item['items']:
                identity = obj.get('uuid') or obj['description']
                if kind == 'power_pin_not_driven':
                    match = re.search(r'Symbol (?:#PWR\d+ Hidden pin 1|U4 Pin (?:8|16)) \[(3\.3V|GND|VSS|VDD),',
                                      obj['description'])
                    if match:
                        identity = {'VSS': 'GND', 'VDD': '3.3V'}.get(match[1], match[1])
                affected.append(identity)
            found[item['severity'], kind, tuple(sorted(affected))] += 1
    return found


def differences(found, expected):
    return {f"{severity}/{kind}: {','.join(items)}": count
            for (severity, kind, items), count in (found - expected).most_common(12)}


def legacy_drc(report):
    """Only known older filler/checker differences on this design, not whole rule types."""
    items = []
    for violation in report['violations']:
        kind = violation['type']
        descriptions = [obj.get('description', '') for obj in violation['items']]
        if kind == 'hole_clearance' and 'NPTH pad of D2' in descriptions:
            continue
        if any(desc.startswith('Zone [GND]') for desc in descriptions):
            if kind == 'starved_thermal' and 'Pad 2 [GND] of SW2 on F.Cu' in descriptions:
                continue
            if kind == 'copper_edge_clearance' and 'Rectangle on Edge.Cuts' in descriptions:
                continue
        items.append(violation)
    return dict(report, violations=items)


def reconcile_report(report, rerun, kind):
    severities = set(report.get('included_severities', ['error', 'warning']))
    if not severities.intersection({'error', 'warning'}):
        raise FabError('no reported errors or warnings selected')
    if kind == 'drc' and report.get('kicad_version') in ('9.0.9', '10.0.0'):
        report, rerun = legacy_drc(report), legacy_drc(rerun)
    sections = ['erc'] if kind == 'erc' else ['violations', 'unconnected_items']
    if kind == 'drc' and report.get('schematic_parity'):
        sections.append('schematic_parity')
    for section in sections:
        actual = findings(report, section)
        expected = collections.Counter({key: count for key, count in findings(rerun, section).items()
                                        if key[0] in severities})
        if actual != expected:
            raise FabError(f'{section}: {sum((actual - expected).values())} unexpected, '
                           f'{sum((expected - actual).values())} missing findings')
