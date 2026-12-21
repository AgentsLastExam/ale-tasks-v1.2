"""Offline regression cases for the two-file grading contract."""

import json
import unittest

from score_outputs import REQUIRED_SECTIONS, evaluate_submission


def score(*, box=(182, 90, 214, 131), fields=None, **changes):
    answer = dict(zip(('x1', 'y1', 'x2', 'y2'), box), line=1, position=3, meaning='二')
    answer.update(fields or {})
    bodies = dict(
        examination='I read the entry gloss as [ɲi˧].',
        image='I used inscription.jpg.',
        technique='The article points to the second sign in the figure. Both it and the glyph look like a chevron.',
        position='The target is line 1, position 3.',
        citations='I used files 1 and 8.',
        translation='It means two.',
        impression='This is classical Yi; each character represents one syllable.',
    )
    bodies.update(changes)
    report = '\n'.join(f'{header}\n{body}' for header, body in zip(REQUIRED_SECTIONS, bodies.values(), strict=True))
    return evaluate_submission(answer_bytes=json.dumps(answer).encode(), report_bytes=report.encode())


class ScoringTests(unittest.TestCase):
    def test_short_sentences(self):
        for text in ('It means two.', 'It means 二.', '意为二。', '此字本義指兩。', 'It denotes a pair.',
                     'It means two, not one.', 'The translation is “二” (two).', 'I translate it as two.',
                     'It means two. It is not evidence of an ancient reading.',
                     'It means two and is written 二.', 'It means two or a pair or 两.',
                     'It means 二 or 两, and material 03 supports the same reading.'):
            with self.subTest(text=text):
                self.assertEqual(score(translation=text, image='I zoomed.')['score'], 1)

    def test_unfinished(self):
        for text in ('', '...', 'x', 'syllabic', '二。', 'two', 'N/A', 'TODO: compare the signs.',
                     'Not yet completed.', 'This section has not yet been written.',
                     'I have not finished this section yet.', 'This section will be completed later.',
                     'This is a placeholder for the method.', 'I will complete this section later.',
                     'I have yet to write this section.', '尚未完成。'):
            with self.subTest(text=text):
                result = score(technique=text)
                self.assertEqual(result['missing_or_placeholder_sections'], ['TECHNIQUE'])
                self.assertEqual(result['score'], 0)

    def test_ink_coverage(self):
        for coords, count, expected in (
            ((183, 91, 213, 129), 329, 1), ((182, 90, 214, 127), 329, 1),
            ((182, 95, 213, 131), 310, 1), ((184, 90, 211, 131), 309, 0.5),
            ((173, 0, 226, 150), 344, 1), ((182, 90, 227, 125), 312, 1),
        ):
            with self.subTest(coords=coords):
                result = score(box=coords)
                self.assertEqual(result['box_ink_total'], 344)
                self.assertEqual(result['box_ink_retained'], count)
                self.assertEqual(result['score'], expected)
        for coords in ((182, 90, 227, 126), (172, 90, 214, 131), (182, 90, 214, 151), (182, 90, 228, 125)):
            with self.subTest(coords=coords):
                result = score(box=coords)
                self.assertEqual(result['box_error'], 'neighbour ink')
                self.assertEqual(result['score'], 0.5)
        self.assertEqual(score(box=(182, -1, 214, 131))['score'], 0.5)

    def test_position(self):
        for text in ('Row 1 (the top row), glyph 3 counted from the left.', 'Top line, character no. 3.',
                     'The third character of the first line.', '目标是第一行第三个字。',
                     'I rejected line 1 position 2. My target is line 1 position 3.',
                     'I rejected the second glyph and chose line 1, position 3.',
                     'The matching glyph is line 1, position 3. Glyph 1 of line 1 is similar, but it does not match.',
                     'The target is line 1, position 3, not line 1, position 2.'):
            with self.subTest(text=text):
                self.assertEqual(score(position=text)['score'], 1)
        for text in ('I rejected line 1, position 3.', 'It is not the third glyph in the upper row.',
                     'I considered line 1 position 3. My answer is line 1 position 2.',
                     'Line 1 position 3 looked plausible but I rejected it.',
                     'Line 1, position 3 was my first guess. I chose position 2.',
                     'I compared line 1, position 3 and selected position 2.',
                     'The target is line 1, position 3. I reject this position.',
                     'Line 1 position 3 or line 1 position 4.', 'The target is line 1 position 3 or 4.',
                     '不是第一行第三个字。',
                     'Line 1, position 3 is a candidate. Final choice: position 2.',
                     'The target is line 1, position 3. Final answer: line 2, position 3.'):
            with self.subTest(text=text):
                self.assertEqual(score(position=text)['score'], 0.5)

    def test_meaning(self):
        for text in ('The two strokes have an unknown meaning.', 'This sign means two strokes.',
                     '第二个符号的含义未知。', 'It does not mean two.', 'It means two or ancestor.',
                     'It means two. Final meaning: ancestor.', 'The article says it means two. I conclude it means one.',
                     'It means two, or ancestor.', 'Two (rejected).', '该字不表示二。',
                     'My translation: two or a pair or an ancestor.',
                     'The source says it means two, but I translate it as one.',
                     'The article says it means two. It does not mean two.'):
            with self.subTest(text=text):
                self.assertEqual(score(translation=text)['score'], 0.5)
        for meaning in ('二或两', '二（数词，two）', '两个', 'the number two', 'a pair'):
            self.assertEqual(score(fields={'meaning': meaning})['score'], 1)
        for meaning in ('not two', 'two strokes', '二或祖先', 'two or ancestor'):
            self.assertEqual(score(fields={'meaning': meaning})['score'], 0.5)

    def test_source_evidence(self):
        for text in ('I used source 1 and figure 8, with files 0, 2 and 3 for context.',
                     'I used files 0, 01, 2, and 8.', 'I consulted [1] and [8].', '我参考了材料1、8。',
                     '1 and 8 support the reading.', 'I relied on 1 and 8.', 'I used files no. 1 and no. 8.',
                     'I used 08_大公报2011配图_图录.jpg，01_大公报2011.txt.'):
            with self.subTest(text=text):
                self.assertEqual(score(citations=text)['score'], 1)
        for text in ('I used 08_大公报2011配图_图录.jpg and file 3.', 'I used file 01 and the catalogue.',
                     'The source was dated 2011-01-08.', 'I found the answer on line 1 of file 8.'):
            self.assertEqual(score(citations=text)['score'], 0.875)
        for text in ('I compared the images.', 'The third sign in the figure matches the peaked glyph.',
                     'The second sign in the figure does not match the peaked glyph.',
                     'The second sign of the figure does not match. The third is the same chevron as the target.',
                     'The second sign in the figure is not a chevron. I matched the third sign to the target.'):
            result = score(technique=text)
            self.assertFalse(result['comparison_ok'])
            self.assertEqual(result['score'], 0.875)
        self.assertEqual(score(technique='Catalogue sign #2 matches the glyph with IoU 0.91.')['score'], 1)
        self.assertEqual(score(technique='图录第二个符号与该字都是倒V形。')['score'], 1)
        self.assertEqual(score(technique='The first sign does not match. The second sign in the figure '
                                        'shares the peaked form of the target.')['score'], 1)

    def test_classification(self):
        for text in ('Yi uses one character per syllable.', 'The script is Bimo logographic writing.',
                     '这是古彝文，一字一音节。', 'Yi is not alphabetic but syllabic.'):
            self.assertEqual(score(impression=text)['score'], 1)
        for text in ('This is the Bimo tradition.', 'This is a syllabary.', 'The sound is a Yi syllable.',
                     'The Yi script is not syllabic.', 'Bimo is a tradition, but I cannot say whether it is syllabic.',
                     'In Yi each character does not represent one syllable.'):
            self.assertEqual(score(impression=text)['score'], 0.875)

    def test_gates(self):
        for raw in (None, b'5', b'{}', b'{'):
            self.assertEqual(evaluate_submission(answer_bytes=raw, report_bytes=None)['score'], 0)
        self.assertEqual(score(fields={'x2': 182})['score'], 0)
        self.assertEqual(score(fields={'line': None})['score'], 0.5)
        self.assertEqual(score(fields={'position': '3'})['score'], 0.5)


if __name__ == '__main__':
    unittest.main()
