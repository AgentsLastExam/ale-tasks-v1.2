"""Small, offline calibration pairs. Run with python3 -m unittest discover -s tests."""

import io
import unittest
from dataclasses import replace
from fractions import Fraction

import mido
from pretty_midi import ControlChange, Note as Attack

from music.evaluate import score_delivery, score_music
from music.midi_tracks import TrackInfo, extract_tracks
from music.notation import Mark, Note, Part, Score, parse_musicxml
from music.notation_scoring import compare_notation
from music.playback import compare_playback
from music.review import prompt_text, review_documents, schema
from music.roles import identify_players


def note(pitch, start=0, length=1, program=40, **kwargs):
    return Note(pitch, Fraction(start), Fraction(start + length), program, False, '1', '1', **kwargs)


def score(*parts):
    return Score(list(parts), [(Fraction(0), 60)], '', '')


def track(*attacks, controls=(), program=40):
    return TrackInfo('arbitrary', program, False, list(attacks), list(controls))


def mark(kind, value, position, number='1'):
    return Mark(kind, value, Fraction(position), '1', number)


class MusicTests(unittest.TestCase):
    def test_compatible_tracks(self):
        notation = score(Part('Violin 1', [note(60)]), Part('Violin 2', [note(67)]))

        def read(keys, combined):
            midi = mido.MidiFile()
            midi.tracks.append(mido.MidiTrack([mido.Message('program_change', program=40)]))
            for pitch in keys:
                midi.tracks.append(mido.MidiTrack([mido.Message('note_on', note=pitch),
                                                   mido.Message('note_off', note=pitch, time=960)]))
            if combined:
                midi.tracks = [mido.merge_tracks(midi.tracks)]
            buffer = io.BytesIO()
            midi.save(file=buffer)
            return extract_tracks(buffer.getvalue())

        full = compare_playback(notation, read([60, 67], False))
        self.assertEqual(full, compare_playback(notation, read([67, 60], True)))
        self.assertEqual((full['notation_coverage'], full['program_accuracy'], full['midi_precision']), (1, 1, 1))
        missing = read([60], True)
        self.assertEqual(compare_playback(notation, missing)['notation_coverage'], .5)
        unison = score(Part('Violin 1', [note(60)]), Part('Violin 2', [note(60)]))
        self.assertEqual(compare_playback(unison, missing)['notation_coverage'], .5)
        self.assertLess(compare_playback(notation, read([60, 67, 72], True))['midi_precision'], 1)

    def test_roles_and_condensation(self):
        flute = Part('Flute 1', [note(61, program=73)])
        clarinet = Part('Clarinet 1', [note(65, program=73)])
        trumpet = Part('Trumpet', [note(72, program=73)])
        target = score(flute, clarinet, trumpet)
        renamed = score(replace(trumpet, name='Tpt.'), replace(flute, name='Fl. II'), replace(clarinet, name='Cl. in Bb'))
        self.assertEqual(compare_notation(renamed, target)['instruments'], 1)
        swapped = score(flute, replace(trumpet, name='Clarinet'), replace(clarinet, name='Trumpet'))
        result = compare_notation(swapped, target)
        self.assertEqual(result['pitch'], 1)
        self.assertAlmostEqual(result['instruments'], 1 / 3)
        desk = Part('Flute 2', [note(74, program=73)])
        condensed = Part('Flutes', flute.notes + [replace(desk.notes[0], voice='2')])
        self.assertEqual(compare_notation(score(condensed), score(desk, flute))['instruments'], 1)

    def test_optional_score_patch(self):
        xml = b'''<score-partwise><part-list><score-part id="part"><part-name>Upper</part-name>
          <score-instrument id="wind"><instrument-name>Bb Clarinet</instrument-name></score-instrument>
          </score-part></part-list><part id="part"><measure number="1"><attributes><divisions>1</divisions>
          </attributes><note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration>
          </note></measure></part></score-partwise>'''
        notation = parse_musicxml(xml)
        identify_players(notation, {'instruments': [{'name': 'Clarinet 1', 'gm_program': 73}]})
        self.assertEqual(notation.parts[0].notes[0].role, 'clarinet')
        midi = track(Attack(75, 60, 0, .48), program=73)
        self.assertEqual(compare_playback(notation, [midi])['program_accuracy'], 1)
        self.assertEqual(compare_playback(notation, [replace(midi, program=71)])['program_accuracy'], 0)

    def test_measured_pair(self):
        paired = Part('Vc.', [note(52), note(55, 1)], [mark('tremolo', 'start', 0, '1:2'),
                      mark('tremolo', 'stop', 1, '1:2'), mark('slur', 'start', 0), mark('slur', 'stop', 1)])
        explicit = Part('Cello', [note(52 if index % 2 == 0 else 55, index / 4, .25) for index in range(8)],
                        [mark('slur', 'start', 0), mark('slur', 'stop', 1.75)])
        for actual, expected in [(paired, explicit), (explicit, paired)]:
            report = compare_notation(score(actual), score(expected))
            self.assertEqual((report['pitch'], report['rhythm']), (1, 1))
        unslurred = replace(paired, marks=paired.marks[:2])
        report = compare_notation(score(unslurred), score(explicit))
        self.assertAlmostEqual(report['rhythm'], .9)
        self.assertEqual(report['event_coverage']['rhythm_without_slurs'], 1)
        technique = [mark('words', 'harm.', .25)]
        actual = replace(paired, marks=paired.marks + technique)
        expected = replace(explicit, marks=explicit.marks + technique)
        self.assertEqual(compare_notation(score(actual), score(expected))['instruments'], 1)
        self.assertEqual(compare_notation(score(expected), score(actual))['instruments'], 1)
        self.assertLess(compare_notation(score(paired), score(expected))['instruments'], 1)
        incomplete = replace(explicit, notes=explicit.notes[:3] + explicit.notes[4:])
        self.assertLess(compare_notation(score(incomplete), score(paired))['rhythm'], 1)
        held = Part('Cello', [note(52, length=2), note(55, length=2)])
        self.assertLess(compare_notation(score(held), score(explicit))['pitch'], .5)
        midi = track(*(Attack(64, item.pitch, float(item.start), float(item.end)) for item in explicit.notes))
        self.assertEqual(compare_playback(score(paired), [midi])['notation_coverage'], 1)
        extra = track(Attack(64, 52, .6, .8), program=43)
        report = compare_playback(score(paired), [midi, extra])
        self.assertEqual(report['notation_coverage'], 1)
        self.assertLess(report['midi_precision'], 1)
        self.assertLess(compare_playback(score(paired), [replace(midi, notes=midi.notes[:4])])['notation_coverage'], 1)

    def test_playback_and_gate(self):
        part = Part('Violin', [note(60), note(62, 1), note(64, 2)],
                    [mark('dynamic', 'p', 0), mark('dynamic', 'f', 1), mark('dynamic', 'p', 2)])
        notation = score(part)

        def performance(levels, length=.95, controller=None):
            return track(*(Attack(100 if controller else level, 60 + index * 2, index, index + length)
                           for index, level in enumerate(levels)),
                         controls=[ControlChange(controller, level, index) for index, level in enumerate(levels)] if controller else [])

        good = performance([40, 80, 40])
        reference = dict(score=notation, tracks=[good], trill_timing=[], tremolo_timing=[], performance_parts=[],
                         brief={'instruments': [{'name': 'Violin', 'gm_program': 40}]})

        def result(midi, usable=True):
            review = dict(usable_pdf=usable, pdf_coverage=1, same_score=True, notation_ui=True, layout_score=1)
            return score_delivery(dict(review=review, **score_music(notation, [midi], reference)))

        for controller in (None, 7, 11):
            self.assertAlmostEqual(result(performance([30, 60, 30], controller=controller))['reward'], 1)
        for levels in ([70, 70, 70], [80, 40, 80]):
            self.assertAlmostEqual(result(performance(levels))['reward'], .8)
        short = performance([40, 80, 40], .05)
        self.assertEqual(result(short)['playback']['release_errors'], 3)
        self.assertEqual(result(performance([40, 80, 40], 2))['playback']['release_errors'], 3)
        self.assertLess(result(short)['reward'], result(good)['reward'])
        self.assertEqual(result(good, False)['reward'], result(short, False)['reward'])
        self.assertEqual(result(good, False)['reward'], 0)
        self.assertGreater(result(good, False)['music_before_document_gate'], result(short, False)['music_before_document_gate'])
        self.assertEqual(result(track(Attack(80, 55, 0, 1)))['reward'], 0)

    def test_phrasing_is_local(self):
        notes = [note(60 + index, index) for index in range(4)]
        part = Part('Violin', notes, [mark('slur', 'start', 0), mark('slur', 'stop', 2)])

        def rhythm(candidate):
            return compare_notation(score(candidate), score(part))['rhythm']

        words = [mark('words', 'legato', 0), mark('words', 'non legato', 3)]
        split = [mark('slur', 'start', 0), mark('slur', 'stop', 1), mark('slur', 'start', 1), mark('slur', 'stop', 2)]
        for marks in (words, split):
            self.assertEqual(rhythm(replace(part, marks=marks)), 1)
        self.assertAlmostEqual(rhythm(replace(part, marks=words[:1])), .975)
        self.assertAlmostEqual(rhythm(replace(part, marks=[])), .925)
        self.assertEqual(rhythm(replace(part, notes=[replace(item, end=item.start + .5) for item in notes])), 0)
        other_pitches = [replace(item, pitch=item.pitch + 12) for item in notes]
        self.assertAlmostEqual(rhythm(replace(part, notes=other_pitches, marks=[])), .925)

    def test_shared_staff_phrasing(self):
        xml = b'''<score-partwise><part-list><score-part id="p"><part-name>Flutes</part-name></score-part></part-list>
          <part id="p"><measure number="1"><attributes><divisions>1</divisions></attributes>
          <direction><direction-type><words>ord.</words></direction-type></direction>
          <note><pitch><step>C</step><octave>5</octave></pitch><duration>1</duration><voice>1</voice>
          <notations><slur type="start"/></notations></note>
          <note><pitch><step>D</step><octave>5</octave></pitch><duration>1</duration><voice>1</voice>
          <notations><slur type="stop"/></notations></note><backup><duration>2</duration></backup>
          <note><pitch><step>F</step><octave>4</octave></pitch><duration>2</duration><voice>2</voice></note>
          </measure></part></score-partwise>'''
        condensed = parse_musicxml(xml)
        first = Part('Flute 1', [note(72), note(74, 1)], [mark('words', 'legato', 0)])
        second = Part('Flute 2', [note(65, length=2)])
        target = replace(condensed, parts=[first, second])
        self.assertEqual(compare_notation(condensed, target)['rhythm'], 1)
        words = xml.replace(b'ord.</words></direction-type>', b'legato</words></direction-type><voice>1</voice>')
        words = words.replace(b'<slur type="start"/>', b'').replace(b'<slur type="stop"/>', b'')
        self.assertEqual(compare_notation(parse_musicxml(words), target)['rhythm'], 1)
        wrong_voice = words.replace(b'<voice>1</voice></direction>', b'<voice>2</voice></direction>')
        self.assertAlmostEqual(compare_notation(parse_musicxml(wrong_voice), target)['rhythm'], .9)

    def test_document_losses(self):
        inventory = [dict(part_id='upper', sounding_measures=['1', '3']),
                     dict(part_id='lower', sounding_measures=['1', '2', '3'])]
        evidence = dict(inventory=inventory, submitted_pages=1, rendered_pages=2, pixels=100, files=[],
                        prompt=prompt_text(1, 2, inventory, {}), schema=schema(inventory, 1))
        music = dict(musical_accuracy=1, notation=dict(pitch=1, rhythm=1, instruments=1, dynamics=1),
                     playback=dict(notation_coverage=1, midi_precision=1, program_accuracy=1))

        def grade(loss, **changes):
            parts = [dict(part_id=item['part_id'], first_page=1, last_page=1, staff=item['part_id'],
                          evidence='p. 1, ending in m. 3', missing_measures=amount)
                     for item, amount in zip(inventory, (0, loss))]
            response = dict(same_score=True, notation_ui=True, usable_pdf=True, layout_score=1,
                            part_coverage=parts, reason='Matching music')
            response.update(changes)
            review = review_documents(evidence, lambda *_: response)
            return score_delivery(dict(review=review, **music))

        for loss, expected in [(0, 1), (.5, .9), (1, .8), (3, .4)]:
            result = grade(loss)
            self.assertEqual(result['review']['complete_pdf'], loss == 0)
            self.assertAlmostEqual(result['reward'], expected)
            self.assertAlmostEqual(sum(result['components'].values()), expected)
            self.assertAlmostEqual(result['music_before_document_gate'], .9)
        self.assertAlmostEqual(grade(0, layout_score=0)['reward'], .9)
        for field in ('same_score', 'notation_ui', 'usable_pdf'):
            self.assertEqual(grade(.5, **{field: False})['reward'], 0)
        for loss in (-1, 4, None):
            with self.assertRaises(RuntimeError):
                grade(loss)
        with self.assertRaises(RuntimeError):
            grade(0, part_coverage=[])

    def test_swell_on_one_note(self):
        part = Part('Violin', [note(60)], [mark('dynamic', 'p', 0), mark('wedge', 'crescendo', 0),
                                           mark('wedge', 'stop', 1), mark('dynamic', 'f', 1)])
        notation = score(part)
        swell = track(Attack(85, 60, 0, 1), controls=[ControlChange(11, 40, 0), ControlChange(11, 70, .45),
                                                      ControlChange(11, 95, .85)])
        reference = dict(score=notation, tracks=[swell], performance_parts=[], trill_timing=[], tremolo_timing=[],
                         brief={'instruments': [{'name': 'Violin', 'gm_program': 40}]})
        self.assertEqual(score_music(notation, [swell], reference)['notation']['dynamics'], 1)
        self.assertEqual(score_music(notation, [replace(swell, control_changes=[])], reference)['notation']['dynamics'], 0)

    def test_sustain_and_detachment(self):
        detached = score(Part('Violin', [note(60, articulations=frozenset({'staccato'}))]))
        half = track(Attack(80, 60, 0, .5))
        full = track(Attack(80, 60, 0, 1))
        self.assertEqual(compare_playback(detached, [half])['notation_coverage'], 1)
        self.assertEqual(compare_playback(detached, [full])['notation_coverage'], 0)
        pedal = score(Part('Piano', [note(60)], [mark('pedal', 'start', 0), mark('pedal', 'stop', 2)]))
        sustained = replace(half, control_changes=[ControlChange(64, 127, 0), ControlChange(64, 0, 2)])
        for midi in [sustained, track(Attack(80, 60, 0, 2))]:
            self.assertEqual(compare_playback(pedal, [midi])['notation_coverage'], 1)
        symbols = score(Part('Piano', [note(60)], [mark('words', 'Ped.', 0), mark('words', '*', 2)]))
        self.assertEqual(compare_playback(symbols, [sustained])['notation_coverage'], 1)
        self.assertEqual(compare_notation(symbols, pedal)['rhythm'], 1)
        self.assertEqual(compare_playback(pedal, [half])['notation_coverage'], 0)

    def test_partial_orchestration(self):
        sparse = Part('Viola', [note(60, program=41)])
        dense = Part('Violin', [note(65, index) for index in range(8)] + [replace(note(60), staff='2')])
        target = score(sparse, dense)
        for part, coverage in [(sparse, .1), (dense, .9)]:
            report = compare_notation(score(part), target)
            self.assertEqual(report['pitch'], .5)
            self.assertEqual(report['event_coverage']['pitch'], coverage)
