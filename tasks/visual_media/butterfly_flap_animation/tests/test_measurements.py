"""Offline regression controls. These use geometric markers, not submission assets."""

import unittest
from unittest.mock import patch

import cv2
import numpy as np

import score_video as scorer


def marker(span, width, lift=0):
    image = np.full((380, 520, 3), 64, np.uint8)
    taper = np.interp(np.arange(98), [0, 5, 11, 23, 38, 54, 82, 97], [3, 10, 11, 5, 11, 11, 6, 1])
    for row, thickness in enumerate(taper):
        pixels = max(1, round(width * thickness))
        start = 260 - pixels//2
        image[196 + row, start:start+pixels] = 255
    for side in (-1, 1):
        outer = round(260 + side*240*span)
        joint = 260 + side*15
        points = np.int32([[joint, 200], [outer, 105-lift], [outer, 280-lift], [joint, 214]])
        cv2.fillConvexPoly(image, points, (220, 220, 220))
    return image


def small_marker(span, squeezed):
    image = np.zeros((80, 100, 3), np.uint8)
    for side in (-1, 1):
        outline = np.array([[3, 43], [36, 13], [39, 30], [11, 62]])
        outline[:, 0] = np.rint(50 + side * span * outline[:, 0])
        cv2.fillConvexPoly(image, outline.astype(np.int32), (255, 255, 255))
        tip = round(50 + side * 11 * (span if squeezed else 1))
        image[20:23, tip-1:tip+2] = 255
    return image


def structural_motion(mode, cycles=4, depth=.2):
    """Geometric controls with independent tip pairs and no detectable abdomen."""
    for phase in np.linspace(0, cycles*2*np.pi, 121):
        span = (1+depth)/2 + (1-depth)/2*np.cos(phase)
        squeezed = mode == 'squeeze' or (mode == 'one_rigid' and phase <= 2*np.pi)
        image = small_marker(1 if mode in ('rotation', 'zoom') else span, squeezed)
        if mode == 'missing':
            image[18:25] = 0
        if mode == 'one_side':
            image[:, 50:] = small_marker(1, False)[:, 50:]
        angle = 30*np.sin(phase/4) if mode in ('transformed', 'rotation') else 0.
        zoom = .82+.12*np.sin(phase/7) if mode in ('transformed', 'zoom') else 1.
        matrix = cv2.getRotationMatrix2D((50, 40), angle, zoom)
        image = cv2.warpAffine(image, matrix, (100, 80))
        if mode == 'transformed':
            image = np.uint8(image*.65 + 48)
        yield cv2.resize(image, (400, 320), interpolation=cv2.INTER_LINEAR)


def motion(yaw=False, squeezed=False, half_ends=False):
    intervals = 5 if yaw else 4
    phase = np.linspace(0, intervals, intervals*30+1)
    span = .6 + .4*np.cos(2*np.pi*phase)
    width = np.ones_like(span)
    if squeezed:
        width = span.copy()
    if yaw:
        width[60:91] = span[60:91]
        span[[0, -1]] = width[[0, -1]] = .86
        span[[1, -2]] = width[[1, -2]] = .86
    if half_ends:
        span[[0, 1, -2, -1]] = .75
    zoom = np.linspace(.72, 1.1, len(span))
    variance = np.column_stack((4 * span**2, np.ones(len(span)), np.zeros(len(span))))
    poses = {idx: scorer.Pose(np.zeros(2), 100*zoom[idx], .08*width[idx],
                              np.full(2, 2.5*distance), .15)
             for idx, distance in enumerate(span) if distance > .26}
    return scorer.flaps(200*span*zoom**2, 30, variance*zoom[:, None]**2, poses)


class Measurements(unittest.TestCase):
    def test_folded_fragment_is_not_a_new_body_landmark(self):
        detector = scorer.antenna_pose
        frame = 0

        def switched(crop, background, offset):
            nonlocal frame
            pose = detector(crop, background, offset)
            span = .6+.4*np.cos(frame*8*np.pi/120)
            frame += 1
            if pose is not None and span < .8:
                pose.thickness *= span
                midpoint = pose.landmarks[:2].mean(axis=0)
                pose.landmarks[:2] = midpoint + span*(pose.landmarks[:2]-midpoint)
            return pose

        with patch.object(scorer, '_frames', return_value=structural_motion('plain')):
            with patch.object(scorer, 'antenna_pose', switched):
                tracked = scorer.track(None, np.zeros(3))
        old = scorer.flaps(tracked['spread'], 30, tracked['cov'], tracked['poses'], tracked['antennas'])
        new = scorer.flaps(tracked['spread'], 30, tracked['cov'], tracked['poses'],
                           tracked['antennas'], tracked['tip_tracks'])
        self.assertFalse(old['closures'])
        self.assertEqual(len(new['closures']), 4)

    def test_tracked_structural_motion(self):
        cases = [('plain', 4, .2, 4), ('transformed', 4, .2, 4),
                 ('squeeze', 4, .2, 0), ('rotation', 4, .2, 0), ('zoom', 4, .2, 0),
                 ('missing', 4, .2, 0), ('one_side', 4, .2, 0),
                 ('one_rigid', 4, .2, 3),
                 ('plain', 3, .2, 3), ('plain', 4, .65, 0)]
        for mode, cycles, depth, expected in cases:
            with self.subTest(mode=mode, cycles=cycles, depth=depth):
                with patch.object(scorer, '_frames', return_value=structural_motion(mode, cycles, depth)):
                    tracked = scorer.track(None, np.full(3, 48 if mode == 'transformed' else 0))
                result = scorer.flaps(tracked['spread'], 30, tracked['cov'], tracked['poses'],
                                      tracked['antennas'], tracked['tip_tracks'])
                self.assertEqual(len(result['closures']), expected)
                if expected:
                    self.assertTrue(all(item.get('landmark') == 'tracked_tips' for item in result['articulation']
                                        if item['status'] == 'relative_fold'))
                    self.assertTrue(result['starts_open'] and result['ends_open'])

    def test_linear_gradient_keeps_the_subject_visible(self):
        y, x = np.mgrid[:120, :160]
        for shade in (y // 2, x // 2, (x + y) // 4):
            frame = np.repeat(shade[:, :, None], 3, axis=2).astype(np.uint8)
            frame[40:80, 50:90] = 190
            bg = np.median(frame[0:1], axis=(0, 1)) + (shade[-1, 0] / 2)
            leveled = scorer.level_background(frame, bg)
            self.assertLessEqual(np.ptp(leveled[:, 0]), 3)
            self.assertLessEqual(np.ptp(leveled[0]), 3)
            self.assertGreater(leveled[60, 70, 0], 130)
            self.assertEqual(frame[60, 70, 0], 190)

    def test_background(self):
        for gray in (0, 64, 80, 84, 85, 255):
            frame = np.full((64, 96, 3), gray, np.uint8)
            with patch.object(scorer, '_frames', return_value=[frame]):
                _, info = scorer.background(None)
            info["plain_outside"] = 1.0
            penalty = scorer.background_penalty(info)
            if gray <= 84:
                self.assertEqual(penalty, 0)
            elif gray == 85:
                self.assertTrue(0 < penalty < .001)
            else:
                self.assertAlmostEqual(penalty, .10)
        frame = marker(1., 1.)
        frame[10:75, 10:-10] = 94
        with patch.object(scorer, '_frames', return_value=[frame]):
            bg, info = scorer.background(None)
            info["plain_outside"] = scorer.track(None, bg)["plain_outside"]
            self.assertGreater(scorer.background_penalty(info), 0)
            self.assertLessEqual(scorer.background_penalty(info), .1)
            self.assertLess(scorer.track(None, bg)['plain_outside'], scorer.BG_PLAIN_FRAC)

    def test_cycles_and_yaw(self):
        for yaw in (False, True):
            result = motion(yaw=yaw)
            self.assertEqual(len(result['closures']), 4)
            self.assertTrue(result['starts_open'] and result['ends_open'])
            statuses = [check['status'] for check in result['articulation']]
            self.assertEqual(statuses.count('relative_fold'), 4)
            self.assertEqual(statuses.count('whole_object'), int(yaw))
        self.assertFalse(motion(squeezed=True)['closures'])
        result = motion(half_ends=True)
        self.assertFalse(result['starts_open'] or result['ends_open'])

    def test_projected_ink(self):
        distances = [1., .68, .51, .30, .51, .68, 1.]
        for squeeze in (False, True):
            poses = {}
            for idx, span in enumerate(distances):
                tile = marker(span, span if squeeze else 1., round(80*(1-span)))
                pose = scorer.body_pose(tile, np.full(3, 64), (0, 0))
                if pose:
                    np.testing.assert_allclose(pose.center, [260, 180], atol=5)
                    poses[idx] = pose
            result = scorer.articulation(poses, 2*np.log(distances), 0, 3, 6)
            self.assertEqual(result['status'], 'whole_object' if squeeze else 'relative_fold')
        for pose in poses.values():
            pose.thickness = .08
            pose.root_gap = .7
        self.assertEqual(scorer.articulation(poses, 2*np.log(distances), 0, 3, 6)['status'], 'detached')

    def test_wing_motion_is_not_flight(self):
        time = np.linspace(0, 1, 121)
        travel = 300 + 400*time
        phase = np.cos(8*np.pi*time)
        for swing in (0., .16):
            height = 270 + 270*swing*np.sin(3*np.pi*time)
            poses = {idx: scorer.Pose(np.array([travel[idx], height[idx]]), 80., .08, np.ones(2), .12)
                     for idx in range(len(time)) if phase[idx] > -.9}
            result = scorer.path(travel, height + 36*phase, 960, 540, 30, poses)
            self.assertEqual(result['track'], 'body')
            self.assertEqual(len(result['turns']), 3 if swing else 0)
            self.assertEqual(scorer.path_credit(result), 1. if swing else 0.)

    def test_marker_tracking(self):
        for squeezed in (False, True):
            spans = .6 + .4*np.cos(np.linspace(0, 2*np.pi, 31))
            frames = (marker(span, span if squeezed else 1., round(80*(1-span))) for span in spans)
            with patch.object(scorer, '_frames', return_value=frames):
                tracked = scorer.track(None, np.full(3, 64))
            self.assertGreater(np.ptp(tracked['cy'])/380, .08)
            result = scorer.path(tracked['cx'], tracked['cy'], 520, 380, 30, tracked['poses'])
            self.assertEqual(result['track'], 'body')
            self.assertLess(result['y_range'], .01)
            flaps = scorer.flaps(tracked['spread'], 30, tracked['cov'], tracked['poses'])
            self.assertEqual(len(flaps['closures']), 0 if squeezed else 1)

    def test_small_landmarks(self):
        for squeezed in (False, True):
            spans = .6 + .4*np.cos(np.linspace(0, 2*np.pi, 33))
            spans = np.r_[spans[5:0:-1], spans, spans[1:6]]
            frames = (small_marker(span, squeezed) for span in spans)
            with patch.object(scorer, '_frames', return_value=frames):
                tracked = scorer.track(None, np.zeros(3))
            flaps = scorer.flaps(tracked['spread'], 30, tracked['cov'], tracked['poses'], tracked['antennas'])
            self.assertEqual(flaps['articulation'][0]['landmark'], 'antennae')
            self.assertEqual(flaps['articulation'][0]['status'], 'whole_object' if squeezed else 'relative_fold')
            self.assertEqual(len(flaps['closures']), 0 if squeezed else 1)
            self.assertEqual(flaps['starts_open'], squeezed)
            self.assertEqual(flaps['ends_open'], squeezed)
            result = scorer.path(tracked['cx'], tracked['cy'], 100, 80, 30, tracked['poses'], tracked['antennas'])
            self.assertEqual(result['track'], 'antennae')
            self.assertEqual(len(result['turns']), 0)

    def test_unresolved_motion(self):
        phase = np.linspace(0, 8*np.pi, 121)
        span = .6 + .4*np.cos(phase)
        cov = np.column_stack((4*span**2, np.ones_like(span), np.zeros_like(span)))
        flaps = scorer.flaps(span*200, 30, cov, {}, {})
        self.assertEqual([item['status'] for item in flaps['articulation']], ['unresolved']*4)
        self.assertFalse(flaps['closures'])
        path = scorer.path(np.linspace(30, 70, len(span)), 50+10*np.cos(phase), 100, 100, 30, {}, {})
        self.assertEqual(path['track'], 'unresolved')
        self.assertEqual(scorer.path_credit(path), 0.)

    def test_landmark_switch_during_occlusion(self):
        centers = np.column_stack((np.linspace(30, 70, 41), np.full(41, 45.)))
        poses = {idx: scorer.Pose(center, 12., 1.4, np.ones(2), .1)
                 for idx, center in enumerate(centers) if abs(idx - 20) >= 7}
        for idx in (20, 21):
            poses[idx] = scorer.Pose(centers[idx] - [0, 9], 5., 1.4, np.ones(2), .1)
        reliable = scorer.reliable_poses(poses, centers)
        self.assertEqual(set(reliable), set(poses) - {20, 21})
        result = scorer.path(*centers.T, 100, 90, 30, {}, reliable)
        self.assertEqual(result['track'], 'antennae')
        self.assertEqual(result['y_range'], 0.)

    def test_spans_and_reversal_limit(self):
        angle = 2*np.pi*np.arange(121)/40
        for diameter in (.255, .22):
            result = scorer.path(960*(.5+diameter/2*np.sin(angle)), 540*(.5+.10*np.cos(angle)), 960, 540, 30)
            self.assertAlmostEqual(result['x_travel'], diameter)
            self.assertFalse(result['corners'])
            self.assertEqual(scorer.path_credit(result), float(diameter > .24))
        for reversal in (.04, .035):
            ease = .5 - .5*np.cos(np.linspace(0, np.pi, 41))
            heights = np.r_[.12*ease, .12-reversal*ease[1:], .12-reversal*(1-ease[1:])]
            result = scorer.path(np.linspace(.3, .55, 121), heights, 1, 1, 30)
            self.assertEqual(len(result['turns']), 2 if reversal == .04 else 0)
            self.assertEqual(scorer.path_credit(result) == 1, reversal == .04)

    def test_velocity_and_jump(self):
        time = np.linspace(0, 1, 136)
        travel = .26 + .48*time
        ripple = .0006*np.cos(70*time)
        for sharp in (True, False):
            wave = 2*np.abs(2*((2*time) % 1)-1)-1 if sharp else np.cos(4*np.pi*time)
            height = .5 + .12*wave + ripple
            result = scorer.path(travel, height, 1, 1, 30)
            self.assertLess(result['max_step'], .03)
            self.assertEqual(bool(result['corners']), sharp)
            self.assertEqual(scorer.path_credit(result), .8 if sharp else 1.)
        travel[68:] -= .22
        self.assertEqual(scorer.path_credit(scorer.path(travel, height, 1, 1, 30)), 0.)

    def test_opening_coverage(self):
        variance = 2 + np.cos(np.arange(33)*np.pi/4)
        tracked = {'cov': np.column_stack((variance, np.ones(33), np.zeros(33))),
                   'spread': np.sqrt(variance), 'area': variance*np.arange(1, 34),
                   'seen': np.ones(33, bool), 'boxes': {idx: (0, 1, 0, 1, 300) for idx in range(33)}}
        closures = [4, 12, 20, 28]

        def match(crop, *args):
            return {'margin': .15 if crop.item() else -.2, 'solidity': .55}

        for good, expected in ((set(range(33)) - {8}, 1.), ({0, 32}, .4), (set(), 0.)):
            frames = [np.array([[idx in good]]) for idx in range(33)]
            with patch.object(scorer, '_frames', return_value=frames), patch.object(scorer, '_one_candidate', match):
                art = scorer.artwork(None, tracked, closures, None, None, None)
            self.assertEqual(len(art['openings']), 5)
            self.assertAlmostEqual(art['credit'], expected)


if __name__ == '__main__':
    unittest.main()
