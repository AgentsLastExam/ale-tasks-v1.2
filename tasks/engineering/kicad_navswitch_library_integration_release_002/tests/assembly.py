"""Check placement and electrical test data against the measured board."""

import re
import xml.etree.ElementTree as ET

from fabcheck import FabError, placement_rows, text_of, unescape
from manufacturing import TOL, near, origins


def rotated(angle, expected):
    return abs((angle - expected + 180) % 360 - 180) <= TOL


def in_frame(points, probe):
    return any(all(near(point, (obj['x'] - ox, sign * (obj['y'] - oy))) for obj, point in points)
               for ox, oy in origins(probe) for sign in (-1, 1))


def electrical(probe):
    return {fp['ref']: fp for fp in probe['footprints'] if any(pad['number'] for pad in fp['pads'])}


def csv_check(data, probe):
    parts = {fp['ref']: fp for fp in probe['footprints']}
    required = {ref for ref, fp in electrical(probe).items() if not ref.startswith('JP')
                and any(pad['number'] and not pad['drill_x'] for pad in fp['pads'])}
    seen = set()
    points = []
    for row in placement_rows(data):
        ref = row['ref']
        if ref in seen or ref not in parts:
            raise FabError(f'duplicate or unknown placement {ref}')
        seen.add(ref)
        part = parts[ref]
        side = ('bottom', 'bot', 'b') if part['flipped'] else ('top', 'front', 'f')
        if row['side'].lower() not in side or not rotated(float(row['rot']), part['rot']):
            raise FabError(f'incorrect side or rotation for {ref}')
        if row['val'] != part['value'] or row['package'] != part['fpid'].split(':')[-1]:
            raise FabError(f'incorrect value or package for {ref}')
        points.append((part, float(row['posx']), float(row['posy'])))
    if required - seen:
        raise FabError(f'missing placements: {sorted(required - seen)}')
    for scale in (1, 25.4):
        for flip in (False, True):
            scaled = [(part, ((-px if flip and part['flipped'] else px)*scale, py*scale))
                      for part, px, py in points]
            if in_frame(scaled, probe):
                return
    raise FabError('placement coordinates do not match in one frame')


def ipc_check(data, probe):
    root = ET.fromstring(data)
    for node in root.iter():
        node.tag = node.tag.rsplit('}', 1)[-1]
    if root.tag != 'IPC-2581':
        raise FabError('not IPC-2581')
    scale = {'MILLIMETER': 1, 'INCH': 25.4, 'MICRON': 0.001}[root.find('.//CadHeader').get('units')]
    layers = {layer.get('name'): layer.get('side') for layer in root.iter('Layer')
              if layer.get('layerFunction') in ('CONDUCTOR', 'SIGNAL', 'PLANE', 'MIXED')}
    software = root.find('.//SoftwarePackage')
    version = software.get('revision', '') if software is not None else ''
    parts = electrical(probe)
    remaining = set(parts)
    points = []
    packages = {package.get('name') for package in root.iter('Package')}
    for item in root.iter('BomItem'):
        value = item.find('.//Textual[@textualCharacteristicName="Value"]')
        for designator in item.iter('RefDes'):
            ref = designator.get('name')
            if ref in parts and value is not None and value.get('textualCharacteristicValue') != parts[ref]['value']:
                raise FabError(f'incorrect IPC value for {ref}')

    def location(item):
        loc = item.find('Location')
        return float(loc.get('x'))*scale, float(loc.get('y'))*scale

    for component in root.iter('Component'):
        ref = component.get('refDes')
        if ref not in parts:
            continue
        remaining.remove(ref)
        part = parts[ref]
        package = component.get('packageRef', '')
        expected = part['fpid'].split(':')[-1]
        if package not in packages or not re.fullmatch(re.escape(expected) + r'(?:_\d+)?', package):
            raise FabError(f'incorrect IPC package for {ref}')
        transform = component.find('Xform')
        attrs = transform.attrib if transform is not None else {}
        angle = part['rot']
        if part['flipped']:
            if version.startswith('9.'):
                angle = -angle
            elif version != '10.0.0':
                angle = 180 - angle
        if (layers.get(component.get('layerRef')) != ('BOTTOM' if part['flipped'] else 'TOP')
                or (attrs.get('mirror') == 'true') != part['flipped']
                or not rotated(float(attrs.get('rotation', 0)), angle)):
            raise FabError(f'incorrect IPC component transform for {ref}')
        points.append((part, location(component)))
    if remaining:
        raise FabError(f'missing components: {sorted(remaining)}')
    pads = {(ref, pad['number'], side): pad for ref, fp in parts.items() for pad in fp['pads']
            for flag, side in (('front', 'TOP'), ('back', 'BOTTOM')) if pad['number'] and pad[flag]}
    for feature in root.iter('LayerFeature'):
        side = layers.get(feature.get('layerRef'))
        if side not in ('TOP', 'BOTTOM'):
            continue
        for group in feature.findall('Set'):
            for item in group.findall('Pad'):
                pin = item.find('PinRef')
                if pin is None or pin.get('pin', '').startswith(('NPTH', 'PAD')):
                    continue
                key = pin.get('componentRef'), pin.get('pin'), side
                pad = pads.pop(key)
                if unescape(group.get('net')) != unescape(pad['net']):
                    raise FabError(f'incorrect IPC net for {key}')
                points.append((pad, location(item)))
    if pads or not in_frame(points, probe):
        raise FabError('missing or misplaced IPC pins/components')


def d356_check(data, probe):
    text = text_of(data)
    if not text.rstrip().endswith('999'):
        raise FabError('missing IPC-D-356 end record')
    scale = 0.001 if re.search(r'P\s+UNITS\s+CUST\s+1', text) else 0.00254
    aliases = dict(re.findall(r'^P\s+NNAME(\S+)\s+(\S+)', text, re.M))
    pads = {(ref, pad['number']): pad for ref, fp in electrical(probe).items()
            for pad in fp['pads'] if pad['number']}
    points = []
    for line in text.splitlines():
        if not re.match(r'3\d\d', line) or line[26:27] != '-':
            continue
        key = line[20:26].strip(), line[27:31].strip()
        pad = pads.pop(key)
        expected = pad['net'].upper()
        net = line[3:17].strip()
        name = aliases.get(net, net).upper()
        if name not in (expected, expected[-14:]):
            raise FabError(f'incorrect IPC-D-356 net for {key}')
        access = '00' if pad['front'] and pad['back'] else '01' if pad['front'] else '02'
        match = re.search(r'A(\d\d)X([+-]?\d+)Y([+-]?\d+)', line[32:])
        if not match or match[1] != access:
            raise FabError(f'incorrect IPC-D-356 access for {key}')
        points.append((pad, (int(match[2])*scale, int(match[3])*scale)))
    if pads or not in_frame(points, probe):
        raise FabError('missing or misplaced IPC-D-356 test records')


def placements_ok(data, probe, details):
    problems = []
    for filename, check in [('placements.csv', csv_check), ('board.xml', ipc_check), ('board.d356', d356_check)]:
        try:
            check(data[filename], probe)
        except (FabError, ValueError, OverflowError, LookupError, AttributeError, TypeError, ET.ParseError) as error:
            problems.append(f'{filename}: {error}')
    details['placement_problems'] = problems
    return not problems
