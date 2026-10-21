# CP test generator: limited-resource candidate probe

The original 50-seed judge is preserved; the published oracle is the recovered
historical generator, which previously scored 0.7. A local candidate starts from
that generator after checking its SHA-256
`857658a431584ed5a3552e5c6fa22c18ba0e54a5b43dcbe57ea311f613f4f350`.
It replaces seeds 1 and 2 with the two valid `c` and `e` collision cases already
described in `migration/v1.1/tests/cp_hash_collision_probe.py`. All 50 generated
outputs were parsed independently: each has 1–10,000 test cases, legal query
bounds, and sums of n and m at most 200,000; the maximum test-case count was 437.

The unmodified v1.1 wrapper and all original judge files were checked against
their source hashes. A complete 50-seed run of this first candidate took
106.39 seconds (61.41 user, 11.16 system), with maximum reported process RSS
266,780 KiB and approximately 81 MiB temporary storage. Verdicts were
`a=AC/WA b=AC/TLE c=AC/WA d=AC e=AC/WA f=AC/WA g=AC/WA h=AC i=AC j=AC`;
the unchanged aggregation scores 0.8. This is an exploratory result, not a
full-score oracle.

A second candidate additionally replaces seed 3 with an alternating 200,000-bit
string and 200,000 legal queries. For each odd zero-based right endpoint y, it
chooses even x congruent to `-200000*y mod 85229`, when x < y, and repeats the
57,386 resulting distinct pairs. This targets the hash-bucket behavior of the
original `d.cpp`. The reference `j` finished this input in 0.20 seconds in three
runs; `d` timed out at two seconds in all three, and also failed to finish in a
separate 30-second run. All 50 second-candidate seeds passed the same independent
constraint checks. The complete judge has not been rerun on that candidate.

For `h.cpp`, an additional local search tested ten million random interval pairs
under each of six fixed simulated hash seeds, seeking equal 48-bit hash differences
for disjoint intervals. It took 30.15 seconds and peaked at 397,956 KiB RSS;
no suitable collision was found. The original program seeds its hash from wall
time, so even a fixed-seed collision would need repeatability assessment. This
bounded negative search does not prove a collision is impossible.

The run used CPU 87, `nice 19`, `ionice` idle class, tmpfs, host g++ 15.2.0 and
uutils timeout 0.8.0. Its time limits and implementation-dependent hash buckets
do not establish equivalent VM or ALE-image verdicts. Formal validation must use
the target image, all 50 seeds and repeated time-limited trials. Candidate code
and derived inputs remain local and are not published or substituted for the
historical oracle.

## Isolated verifier compiler

The frozen wrapper at `c53bb8d57a8cb456db207377a9901bcefb364ec1` and the ALE
wrapper are byte-identical. The original `judge.sh` compiles the generator,
reference and submissions with `g++` before running any cases. The ALE solver
image installs `build-essential`, but that installation is not inherited by the
separate verifier image. Its Dockerfile now explicitly installs the same package
from the Ubuntu snapshot used by the solver. This removes an undeclared
compiler dependency; the Dockerfile for a related base image does not explicitly
install a compiler, but this observation alone does not establish the contents
of the published base image tag.

A local synthetic probe ran both real wrappers with the original `judge.sh`, a
minimal C++ generator and one simple reference submission. With `g++` absent
from a restricted PATH both returned exit 127 at generator compilation; with
`g++`, `as` and `ld` available both completed with `j: AC`. This tests the
compiler dependency and entry point only, not the full hidden-submission score.
The verifier image was not built or run after this change; build and complete
50-seed validation in the target image remain necessary.
