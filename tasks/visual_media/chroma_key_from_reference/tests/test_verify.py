"""Offline checks on pixels, timestamps and track headers. No media files needed."""

import io
import json
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import verify


GREEN = (0, 255, 0)


def plate(pose=0, background=GREEN):
    image = np.full((80, 160, 3), background, np.uint8)
    left = 12 + 9 * (pose % 12)
    image[24:56, left:left + 32] = 230
    image[39, left + 32:left + 40] = 200
    return image


class Stream:
    def __init__(self, render, count=241, fps=24, times=None):
        self.index = -1
        self.render = render
        self.count = count
        self.fps = fps
        self.times = times or (lambda index: index * 1000 / 24)

    def isOpened(self):
        return True

    def get(self, prop):
        if prop == cv2.CAP_PROP_POS_MSEC:
            return self.times(self.index)
        return {cv2.CAP_PROP_FRAME_HEIGHT: 80, cv2.CAP_PROP_FRAME_WIDTH: 160,
                cv2.CAP_PROP_FPS: self.fps}[prop]

    def read(self):
        self.index += 1
        if self.index >= self.count:
            return False, None
        return True, self.render(self.index)


def exported(index):
    return plate(int(1.25 * index))


def compare(render=exported, **options):
    source = Stream(lambda index: plate(int(1.25 * index), (200, 100, 60)))
    with patch.multiple(verify, HEIGHT=80, WIDTH=160):
        return verify.compare(Stream(render, **options), source, Stream(plate, count=301))


def box(kind, data):
    return (8 + len(data)).to_bytes(4, 'big') + kind + data


def track(handler, enabled=True):
    header = box(b'tkhd', bytes([0, 0, 0, 2 | int(enabled)]))
    media = box(b'mdia', box(b'hdlr', bytes(8) + handler))
    return box(b'trak', header + media)


class PlaybackTests(unittest.TestCase):
    def test_default_picture_not_first_and_ancillary_tracks_untouched(self):
        tracks = track(b'soun') + track(b'vide', False) + track(b'tmcd') + track(b'vide')
        original = io.BytesIO(box(b'moov', tracks))
        with verify.PlaybackView(original) as view:
            self.assertEqual(view.selected, 1)
            offset, = view.hidden
            view.seek(offset + 1)
            self.assertEqual(view.read(2), b're')
            view.seek(0)
            self.assertEqual(view.read(), original.getvalue()[:offset] + b'free' + original.getvalue()[offset + 4:])
            self.assertEqual(original.getvalue()[offset:offset + 4], b'trak')
            self.assertEqual(len(verify.video_tracks(view)), 1)

    def test_primary_first_and_ties(self):
        for flags in ((True,), (True, False), (True, True), (False, False)):
            tracks = b''.join(track(b'vide', enabled) for enabled in flags)
            with verify.PlaybackView(io.BytesIO(box(b'moov', tracks))) as view:
                self.assertEqual(view.selected, 0)
                self.assertEqual(verify.video_tracks(view), [(12, flags[0])])

    def test_invalid_or_absent_video(self):
        for data in (box(b'moov', track(b'vide'))[:-1], box(b'moov', track(b'soun'))):
            with self.assertRaises(ValueError):
                verify.video_tracks(io.BytesIO(data))


class DeliveryTests(unittest.TestCase):
    def test_short_last_sample_and_encoder_delay(self):
        result = compare(fps=241 / (241 / 24 - .0052),
                         times=lambda index: round(index * 1000 / 24) if index else -166.67)
        self.assertEqual(result['reward'], 1)
        self.assertEqual(result['frames_scored'], 241)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False))['frames_zeroed'], 0)

    def test_invalid_cadence_and_count(self):
        for options in ({'fps': 30}, {'count': 240}, {'count': 242},
                        {'times': lambda index: index * 1001 / 24},
                        {'times': lambda index: index * 1000 / 24 + (17 if index == 7 else 0)}):
            with self.subTest(options=options):
                result = compare(**options)
                self.assertEqual(result['reward'], 0)
                self.assertIn('delivery', result['reason'])

    def test_mistimed_wings_between_checkpoints(self):
        result = compare(lambda index: plate(round(index * 1.25)))
        self.assertEqual(result['frames'][8]['score'], 1)
        self.assertLess(result['frames'][7]['score'], .5)
        self.assertLess(result['reward'], .8)

    def test_opening_continuity_without_free_preview_credit(self):
        bad_opening = compare(lambda index: exported(index) if index else np.full_like(plate(), GREEN))
        self.assertAlmostEqual(bad_opening['plate_score'], 240 / 241)
        self.assertEqual(compare(lambda index: plate())['reward'], 0)


class FrameTests(unittest.TestCase):
    def measure(self, image):
        return verify.frame_score(image, plate(), plate(background=(220, 150, 90)))

    def test_codec_variation_vs_mottling_and_flicker(self):
        tagged = plate(background=(7, 255, 19))
        tagged[::2, 80:] = (8, 253, 22)
        self.assertEqual(self.measure(tagged)['score'], 1)
        self.assertEqual(self.measure(plate(background=(23, 255, 20)))['score'], 1)
        tagged[::2, 80:] = (42, 214, 50)
        self.assertEqual(self.measure(tagged)['bg_clean'], 1)
        self.assertIn('background', self.measure(tagged)['gates'])
        self.assertIn('plate_color', self.measure(plate(background=(60, 200, 60)))['gates'])
        frames = [self.measure(plate(background=color)) for color in (GREEN, (5, 230, 7), GREEN)]
        self.assertEqual(verify.summarize(frames, {})['reward'], .5)
        self.assertIn('plate_drift', frames[1]['gates'])

    def test_partial_and_substantial_residue(self):
        for color in ((220, 150, 90), (30, 220, 50)):
            image = plate()
            image[:12, 80:92] = color
            result = self.measure(image)
            self.assertEqual(result['largest_residue_px'], 144)
            self.assertTrue(0 < result['score'] < .95)
            image[:22, 80:102] = color
            self.assertIn('background', self.measure(image)['gates'])

    def test_borders_are_residue_not_a_delivery_failure(self):
        target = np.full((544, 1280, 3), GREEN, np.uint8)
        target[100:440, 585:695] = 230
        squeezed = target.copy()
        squeezed[:, 6:-6] = cv2.resize(target, (1268, 544))
        clean = verify.frame_score(squeezed, target, target)
        squeezed[:, :6] = squeezed[:, -6:] = 0
        bars = verify.frame_score(squeezed, target, target)
        self.assertEqual(bars['largest_residue_px'], 6 * 544)
        self.assertLess(bars['score'], clean['score'])
        self.assertGreater(bars['score'], 0)

    def test_thin_detail_and_clipped_vs_repainted_interior(self):
        image = plate()
        image[39, 44:52] = 80
        self.assertGreater(self.measure(image)['edge_mae'], 0)
        self.assertEqual(self.measure(image)['subject_mae'], 0)
        image[:33] = GREEN
        clipped = self.measure(image)
        self.assertFalse(clipped['gates'])
        self.assertGreater(clipped['interior_missing'], .2)
        self.assertEqual(clipped['retained_mae'], 0)
        geometry = (clipped['region_iou'] + clipped['contour_f1']) / 2
        self.assertAlmostEqual(clipped['score'], geometry * (1 - clipped['interior_missing']), places=4)
        image[:38] = GREEN
        self.assertTrue(0 < self.measure(image)['score'] < clipped['score'] < geometry)
        image[38:56, 12:44] = 80
        self.assertEqual(self.measure(image)['score'], 0)
        image[24:56, 12:44] = 80
        painted = self.measure(image)
        self.assertIn('subject', painted['gates'])
        self.assertEqual(painted['interior_missing'], 0)
        self.assertGreater(painted['retained_mae'], 12)

    def test_retained_fidelity_boundary_and_empty_subject(self):
        image = plate()
        image[:32] = GREEN
        image[32:56, 12:44] = 218
        self.assertGreater(self.measure(image)['score'], 0)
        image[32:56, 12:44] = 217
        self.assertIn('subject', self.measure(image)['gates'])
        image[:] = GREEN
        missing = self.measure(image)
        self.assertEqual(missing['score'], 0)
        self.assertIsNone(missing['retained_mae'])
        self.assertEqual(missing['interior_missing'], 1)


if __name__ == '__main__':
    unittest.main()
