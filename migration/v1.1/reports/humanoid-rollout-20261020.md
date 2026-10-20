# Humanoid rollout evidence, 2026-10-20

The first six videos were generated in the task's Docker image with the
release policy and motion inputs and each case's `video_command`, using CPU
playback and EGL on a two-CPU, 6-GiB hosted runner
([run 39487418809](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39487418809)).
The runner verified the seven solver-visible input hashes from private asset
draft #88; no protected verifier files were present in the solver. Cases 7 and
8 and the historical report were recovered from the VM logs by their pinned
GCS object generations and SHA-256 hashes.

The original `_visual_demo_errors` function, extracted unchanged from the
release scorer and run locally with OpenCV 4.11.0.86, returned no errors for
the eight videos and historical report. This check covers file uniqueness,
video decoding, frame count, dimensions, duration and first-to-last-frame
change. It is not a complete ALE validation and does not judge the report's
observations against the recordings.

Sampled frames of the newly generated case 5 show the robot falling by around
4.7 seconds and still down around 6 seconds. The historical report instead
describes it remaining upright and classifies the case as successful. This
recording and the historical report must not be combined as an evidentially
valid positive oracle. The cause of the discrepancy and its implications for
Docker versus VM equivalence remain unverified. Other cases have not received
a complete observation-by-observation comparison.

The hosted playback log reports `Environment seed | None` for each case. The
release mjlab environment configuration defaults its seed to `None`, and the
play command does not specify a seed. Three additional unseeded case 5
playbacks completed ([run 39492305051](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39492305051)).
In sampled frames, runs 1 and 3 remain upright, whereas run 2 falls. Together
with the first falling recording, this demonstrates variation within the
same Docker setup; it does not establish the distribution or prove that Docker
and the VM produce equivalent trajectories. The three additional recordings
have SHA-256 values `ac4c275369b03fc22cb9002458b7aa6f2955ee12a3bb2c400a7c4be2a776baae`,
`8ff24ca53013ab1da675ce39800aed8f819d60c1dae22a098f30cf3f88cc10c5` and
`6a83f82940ecc55a08894fce7091682e49b0d8faebae8bf3cef2e7234c07eb15`, in run order.

Additional sampled frames show that the newly generated case 3 also differs
in timing from the historical report: the robot falls off the chair and lies
on the floor around 3.8 seconds. A positive fixture needs observations grounded
in its selected recordings and must be checked through the actual Judge.

The video hashes below identify the actual inputs to the gate check; the six
hosted recordings were saved as a temporary Actions artifact, not published
as task assets.

| Case | Frames | SHA-256 |
| --- | ---: | --- |
| 01 | 317 | `744577484b812c1f52b82ed3eab3ba4641b4fdc19fc51358e50448e652e963c1` |
| 02 | 270 | `9fa55c2386cf1caef74dd09f91cc4565384abdd85fabf5b6b84ec65eb2cca08d` |
| 03 | 317 | `658eb633aef6c2d28e19b5d455f6df65ec445d66d32b2f8a7a9f38398a290516` |
| 04 | 319 | `a984ad552861583830dbcb81bca8bbdf0e07316ed7734aa744e9dcefa0e6ccd8` |
| 05 | 317 | `a0b372c850ec3d4a2a001c7a5b7cc793d605190137f74996914b6750ac684759` |
| 06 | 317 | `4c2ed73292c9e9b2bad0bf31218f52a3d933cf65e956bc65bfdf3a8d3d615226` |
| 07 | 317 | `85571bd9508f341f1fcd150c5df8789e473c285c353c3da0bcb9b74c8d1b74ef` |
| 08 | 8400 | `7826205a876eb10bb365a1e14f1d8c573744a4b9328913ac317033bf52048407` |
