# Butterfly Flap Animation Task

## Goal

Create an animation of the provided butterfly image flapping its wings while moving along a
smooth curved path in a 2.5D-style composition. You may use any software.

## Input Asset

- `input/butterfly.jpeg`: the source butterfly artwork. Reuse this visual texture in the
  final animation.

## Required Animation

1. Keep the central body distinct from the left and right wings. Keep enough detail visible through each fold to see the wings move relative to the body and to follow the body's flight. A fold or flight path that cannot be distinguished from changes in the silhouette alone earns no credit for that motion.
2. Both wings should stay attached and appear to pivot near the wing-body joints, without squeezing the body along with them.
3. Show repeated wing rotation about the body axis or equivalent perspective deformation. Only the visible result is required; separate layers, masks and a particular rig are optional.
4. Produce exactly 4 complete wing flap cycles: open -> closed -> open. Start and finish open. Closed means a deep, near edge-on fold of the wings relative to the body, not a shallow flutter; the tips need not touch. Turning the whole butterfly is not a flap.
5. Make the butterfly move along a smooth curved path through the frame; its horizontal travel
   spans at least a quarter of the frame width. Measure flight at the body, not the moving wings.
6. The trajectory should include at least 2 Y-axis turning points; each turn reverses by at least
   4% of the frame height, and the vertical swing spans at least 12% of the frame height.
7. Avoid abrupt jumps in position or velocity.
8. Keep the whole butterfly inside the frame for the whole clip.
9. Keep the source's internal pattern recognizable at each opening throughout the clip.
10. Use a uniform dark background with clear contrast, such as black or RGB (64, 64, 64). Target luma (0.299 R + 0.587 G + 0.114 B on a 0–255 scale) at most 80. Decoded background luma above 84, including the allowance for encoding drift, fails the background requirement and receives no credit for the submission.

## Export Requirements

- Export one H.264 MP4.
- Frame rate: 30 fps.
- Duration: 4.0 to 5.5 seconds.
- Output path: `output/output.mp4`.
