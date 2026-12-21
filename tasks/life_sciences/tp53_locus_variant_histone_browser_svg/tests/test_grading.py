"""Offline regression views; synthetic values, no solver or dataset needed."""

import math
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
