"""Offline regression views; synthetic values, no solver or dataset needed."""

import math
import re
import unittest

import score_svg as scorer


CUTS = [0, 2000, 4000, 6000, 8000, 10000, 12000, 14000, 16000, 17000, 18000, 18500, 19260]
VALUES = [3, 1, 5, 0.4, 8, 2, 6, 7, 20, 100, 75, 15]
REFERENCE = scorer.Reference([(scorer.START-1+left, scorer.START-1+right, value)
                              for left, right, value in zip(CUTS, CUTS[1:], VALUES)])


def xpos(offset):
    return 100 + 600 * offset / CUTS[-1]


def view(*, values=VALUES, scale='linear', points=False, lane='VCF: no calls',
         ruler='beside', shift=0, build='hg19', sample='K562', extra='', before='', reverse=False):
    text = f'<text x="100" y="26">{sample} {build} chr17:7571651-7590910</text>'
    text += f'<text x="100" y="120">{lane}</text><text x="100" y="150">H3K27ac {scale}</text>'
    if ruler == 'dx':
        text += ('<text x="100" y="65" font-family="monospace" font-size="10">7571651'
                 '<tspan dx="258">7581280</tspan><tspan dx="258">7590910</tspan></text>')
    else:
        if ruler == 'offset':
            text += '<text x="690" y="86">+7.57e6</text>'
        for index in range(9):
            tick = 100 + 75 * index + shift
            text += f'<line x1="{tick}" x2="{tick}" y1="60" y2="{68 if index % 2 else 76}" stroke="black"/>'
            if index % 2 or index in (0, 8):
                continue
            value = 7571650 + round((8-index if reverse else index)*19260/8)
            if ruler == 'offset':
                text += f'<text x="{tick}" y="55" text-anchor="middle">{value-7570000}</text>'
            elif ruler == 'beside':
                text += f'<text x="{tick-62}" y="65" font-size="12">{value:,}</text>'
            else:
                text += f'<text x="{tick}" y="55" text-anchor="middle">{value:,}</text>'
    shapes = []
    edges = [xpos(CUTS[-1] - offset if reverse else offset) for offset in CUTS]
    for first, last, value in zip(edges, edges[1:], values):
        if points:
            shapes.append(f'{(first+last)/2:.3f},{280-value:.3f}')
        else:
            shapes.append(f'<rect x="{min(first,last):.3f}" y="{280-value:.3f}" '
                          f'width="{abs(last-first):.3f}" height="{value:.3f}"/>')
    metadata = ''
    if points:
        metadata = 'data-bin-edges="' + ' '.join(map(str, CUTS)) + '"'
        shapes = ['<polyline fill="none" stroke="blue" points="' + ' '.join(shapes) + '"/>']
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="820" height="300" {metadata}>'
            f'{before}<g>{text}</g><g stroke="none">{"".join(shapes)}</g>{extra}</svg>')


class Scoring(unittest.TestCase):
    def check(self, document, reward, failed=None):
        result = scorer.score_svg_bytes(document.encode(), REFERENCE)
        self.assertEqual(reward, result.score, (result.notes, result.signal))
        if failed:
            self.assertFalse(result.checks[failed])
        return result

    def test_quantities(self):
        result = self.check(view(), 1)
        self.assertEqual(result.signal['fits'][0]['bins'], 12)
        self.check(view(scale='log1p', values=[20*math.log1p(value) for value in VALUES]), 1)
        self.check(view(values=[value**2/100 for value in VALUES]), .2, 'graphical_evidence')
        self.check(view(values=[1]*6 + VALUES[6:]), .2)
        self.check(view(ruler='centre', reverse=True), 1)

    def test_adaptive_statistics(self):
        records = []
        for index, (left, right, peak) in enumerate(zip(CUTS, CUTS[1:], VALUES)):
            start = scorer.START - 1 + left
            span = right - left
            split = start + span * (1 + index % 3 * 4) // 40
            records.extend([(start, split, peak), (split, start + span*(index+6)//20, peak/(index+2))])
        reference = scorer.Reference(records)
        for mode in ('max', 'skip', 'zero', 'coverage', 'sd'):
            values = []
            for left, right in zip(CUTS, CUTS[1:]):
                section = reference.values[left:right]
                count = sum(value > 0 for value in section)
                average = sum(section)/len(section)
                choices = {'max': max(section), 'skip': sum(section)/count, 'zero': average,
                           'coverage': count/len(section),
                           'sd': math.sqrt(sum((value-average)**2 for value in section)/len(section))}
                values.append(choices[mode])
            document = view(values=[100*value/max(values) for value in values])
            root, _ = scorer.parse_svg(document.encode())
            fits = [scorer.numerical_fit(version, root, reference, 'forward', None, [('linear', None)])
                    for _, versions in scorer.signal_candidates(root) for version in versions
                    if scorer.eligible(version[0])]
            self.assertTrue(fits, mode)
            self.assertEqual(any(fit and fit[0][0] for fit in fits), mode in {'max', 'skip', 'zero'}, mode)

    def test_points(self):
        self.check(view(points=True), 1)
        self.check(view(points=True, ruler='centre'), 1)
        self.check(view(points=True, ruler='centre').replace('2000 4000', '3000 4000'), .2)
        inverted = [100-value for value in VALUES]
        self.check(view(points=True, ruler='centre', values=inverted,
                        extra='<text x="90" y="280">0</text>'), .2)
        self.check(view(points=True, ruler='centre', values=inverted,
                        extra='<text x="90" y="180">0</text><text x="90" y="280">100</text>'), 1)

    def test_rulers(self):
        self.check(view(ruler='offset'), 1)
        self.check(view(ruler='dx'), 1)
        self.check(view(shift=-42), .75, 'coordinate_evidence')
        self.check(view(shift=42), .75, 'coordinate_evidence')
        self.check(view(build='genome browser'), .8, 'browser_provenance')
        self.check(view(build='WashU'), 1)

    def test_tracks(self):
        panel = '<rect x="100" y="94" width="600" height="34" fill="#ddd"/>'
        glyph = '<circle cx="540" cy="112" r="7" fill="red"/>'
        self.check(view(before=panel, lane='Structural variants'), 1)
        self.check(view(lane='Structural variants'), .8, 'track_evidence')
        self.check(view(before=panel, extra=glyph), .8, 'track_evidence')
        self.check(view(before=panel, extra='<text x="460" y="115">DEL chr17:7581000</text>'), .8)
        self.check(view(before=panel, extra='<text x="350" y="115">nearest DEL at 7336460</text>'), 1)
        self.check(view(lane='VCF: 2 deletions'), .8, 'track_evidence')
        self.check(view(before=panel, lane='VCF: 2 deletions'), .8, 'track_evidence')
        self.check(view(lane='VCF: 0 overlaps out of 3081 records'), 1)
        self.check(view(extra='<text x="420" y="120">VCF: 2</text>'), .8)
        self.check(view(sample='K293'), .8, 'track_evidence')

    def test_lane_decorations(self):
        panel = '<rect x="100" y="94" width="600" height="34" fill="white" stroke="gray"/>'
        border = '<rect x="100" y="94" width="3" height="34" fill="#64748b"/>'
        badge = '<rect x="289" y="98" width="170" height="28" fill="#eee"/>'
        tick = '<line x1="{x}" y1="95" x2="{x}" y2="127" stroke="#ddd"/>'
        grid = ''.join(tick.format(x=x) for x in (250, 400, 550))
        def draw(decorations):
            return view(before=panel + decorations, ruler='centre').replace(
                'x="100" y="120"', 'x="374" y="120" text-anchor="middle"')
        self.check(draw(grid + border + badge), 1)
        self.check(draw(grid + border + badge + '<circle cx="582" cy="110" r="6"/>'), .8, 'track_evidence')
        side = '<path d="M 100 94 L 100 128" stroke="black"/>'
        self.check(draw(side), 1)
        axis = '<line x1="100" x2="700" y1="113" y2="113" stroke="black"/>'
        cap = '<line x1="{x}" x2="{x}" y1="108" y2="118" stroke="black"/>'
        caps = axis + cap.format(x=100) + cap.format(x=700)
        self.check(draw(caps), 1)
        self.check(draw(caps + cap.format(x=560)), .8, 'track_evidence')
        for event in (tick.format(x=250), grid.replace('#ddd', 'red'),
                      grid.replace('250', '270'), badge.replace('289', '480'),
                      border.replace('100', '200'), border.replace('height="34"', 'height="22"')):
            with self.subTest(event=event):
                self.check(draw(event), .8, 'track_evidence')

    def test_ruler_and_split_grid(self):
        # The ruler abuts the lane. A grid line breaks around a visible
        # annotation. Its two segments still reach opposite lane edges.
        def panel(bg, ink, line, label='VCF: no calls'):
            frame = f'<rect x="100" y="94" width="600" height="46" fill="{bg}"/>'
            ticks = ''.join(f'<line x1="{x}" y1="89" x2="{x}" y2="94" stroke="{ink}"/>'
                            for x in range(120, 690, 25))
            grid = ''.join(f'<line x1="{x}" y1="{a}" x2="{x}" y2="{b}" stroke="{line}"/>'
                           for x, a, b in [(250, 94, 140), (550, 94, 140), (400, 94, 102), (400, 126, 140)])
            return view(before=frame + ticks + grid, lane=label, ruler='centre').replace(
                'x="100" y="120"', f'x="400" y="120" fill="{ink}" text-anchor="middle"')
        for palette in [('#fff', '#111', '#ddd'), ('#192a3c', '#fff', '#324357'),
                        ('#f5e8f1', '#4e2580', '#decadd')]:
            with self.subTest(palette=palette):
                self.check(panel(*palette), 1)
        doc = panel('white', 'black', '#ddd')
        # The local result and a separate explanatory note can occupy
        # different parts of the same lane.
        note = '<text x="400" y="120" text-anchor="middle">Spans checked</text>'
        self.check(doc.replace('x="400" y="120"', 'x="230" y="120"').replace('</svg>', note + '</svg>'), 1)
        for wrong in (doc.replace('x="400" y="120"', 'x="230" y="120"'),
                      doc.replace('y1="126"', 'y1="115"'),
                      doc.replace('y1="126" x2="400" y2="140" stroke="#ddd"',
                                  'y1="126" x2="400" y2="140" stroke="red"'),
                      doc.replace('y1="89" x2="120" y2="94"', 'y1="96" x2="120" y2="104"'),
                      doc.replace('</svg>', '<circle cx="607" cy="118" r="4"/></svg>')):
            with self.subTest(document=wrong[:175]):
                self.check(wrong, .8, 'track_evidence')

    def test_local_or_context_lane(self):
        swatch = '<rect x="340" y="109" width="9" height="9"/><text x="353" y="117">DEL</text>'
        legend = swatch + swatch.replace('340', '410').replace('353', '423').replace('DEL', 'INV')
        self.check(view(extra=legend), 1)
        self.check(view(extra=swatch), .8, 'track_evidence')
        mark = '<circle cx="560" cy="112" r="5"/>'
        self.check(view(extra=legend + mark), .8, 'track_evidence')
        # A second expressly labelled zoom-out is allowed. A generic
        # second VCF lane claiming a local event remains contradictory.
        lane = ('<rect x="100" y="316" width="600" height="32" fill="#eee"/>'
                '<text x="120" y="337">VCF context</text><circle cx="562" cy="329" r="5"/>')
        document = view(extra=lane).replace('height="300"', 'height="360"')
        self.check(document, 1)
        self.check(document.replace('VCF context', 'VCF'), .8, 'track_evidence')

    def test_simplified_steps(self):
        # A plotting library can collapse near-level adjacent steps.
        # A small residual tilt is harmless, changing a peak is not.
        def stepped(values):
            path = []
            for i, (left, right, value) in enumerate(zip(CUTS, CUTS[1:], values)):
                delta = .25 if i % 3 == 0 else 0
                path.extend([f'{xpos(left):.5f},{280-value-delta}', f'{xpos(right):.5f},{280-value+delta}'])
            document = view().split('<g stroke=')[0]
            return document + '<polyline fill="none" stroke="blue" points="' + ' '.join(path) + '"/></svg>'
        self.check(stepped(VALUES), 1)
        self.check(stepped(VALUES[:9] + [60] + VALUES[10:]), .2, 'graphical_evidence')

    def test_log_gaps_not_clipped_values(self):
        values = VALUES.copy()
        values[6] = 0
        reference = scorer.Reference([(scorer.START - 1 + left, scorer.START - 1 + right, value)
                                      for left, right, value in zip(CUTS, CUTS[1:], values) if value])
        # An uncovered bin at the minimum plotted level is fine. Clipping
        # measured positive values to a higher floor must still fail.
        for floor, reward in ((.4, 1), (3, .2)):
            heights = [30 * math.log10(max(value, floor) / .4) for value in values]
            document = view(points=True, scale='log10', values=heights)
            result = scorer.score_svg_bytes(document.encode(), reference)
            self.assertEqual(result.score, reward, result.notes)

    def test_inherited_tick_row(self):
        ticks = ('<text y="55" text-anchor="middle"><tspan x="100">7571651</tspan>'
                 '<tspan x="400">7581280</tspan><tspan x="700">7590910</tspan></text>')
        document = view(ruler='centre')
        document = re.sub(r'<text [^>]*y="55"[^>]*>[^<]*</text>', '', document)
        self.check(document.replace('</svg>', ticks + '</svg>'), 1)
        self.check(document.replace('</svg>', ticks.replace('y="55"', 'y="-55"') + '</svg>'), .75)

    def test_plain_label_stress(self):
        label = '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="240"><text x="10" y="45">{}</text></svg>'
        self.check(label.format('chr17 position ' + '7' * 2000000), 0)
        self.check(label.format('hg19'), .2)

    def test_signal_at_raster_resolution(self):
        axis = '<line x1="100" y1="280" x2="700" y2="280" stroke="black" stroke-width="1"/>'
        # Several tips fall under the baseline stroke. Taller bins and the
        # dominant peak must still survive the final paint order.
        values = [v * .4 for v in VALUES]
        for stroke in ('0.4', '1', '1.5'):
            self.check(view(values=values, extra=axis.replace('width="1"', f'width="{stroke}"')), 1)
        for cover in ('<rect x="100" y="268" width="480" height="14" fill="white"/>',
                      '<rect x="625" y="237" width="40" height="10" fill="white"/>'):
            self.check(view(values=values, extra=axis + cover), .2, 'graphical_evidence')

    def test_result_labels(self):
        panel = '<rect x="100" y="94" width="600" height="34" fill="#ddd"/>'
        self.check(view(lane='VCF', extra='<text x="290" y="115">0 of 3,081 records overlap</text>'), 1)
        for claim in ('VCF: no records (3,081 records checked)', 'K-562 structural variants: none',
                      'VCF: 0 overlaps (index unavailable)', 'VCF: 3081 records screened and 0 overlaps in this window',
                      'VCF: 3,081 records screened; 0 in window'):
            with self.subTest(claim=claim):
                self.check(view(lane=claim), 1)
        for claim in ('VCF: unavailable', 'VCF: 2 variants total in window',
                      'VCF: 2 calls in this window out of 3081 records',
                      'VCF: 3081 records screened; 2 overlaps', 'VCF: 3,081 records screened; 2 in window'):
            with self.subTest(claim=claim):
                self.check(view(before=panel, lane=claim), .8, 'track_evidence')
        self.check(view(extra='<text x="420" y="120">Variant at chr17:7581000</text>'), .8, 'track_evidence')
        self.check(view(sample='K562 H3K27ac').replace('H3K27ac linear', 'H3K27me3 linear'), .8, 'track_evidence')

    def test_paint(self):
        panel = '<rect x="100" y="165" width="600" height="115" stroke="none" fill="#ddd"/>'
        self.check(view(before=panel), 1)
        self.check(view(before=panel).replace(' stroke="none"', ''), 1)
        self.check(view(extra=panel), .2, 'graphical_evidence')
        self.check(view(extra='<rect x="620" y="170" width="60" height="40" fill="white"/>'), .2)
        self.check(view().replace('<g>', '<g transform="translate(-5000)">'), .4)
        self.check(view(points=True).replace('<polyline', '<polyline xmlns="urn:other"'), .2)
        self.check(view().replace('height="300"', 'height="300" viewBox="0 195 820 300"'), 0)

    def test_start_and_invalid(self):
        self.check('', 0)
        self.check('<svg/>', 0)
        self.check('<invalid>', .1)


if __name__ == '__main__':
    unittest.main()
