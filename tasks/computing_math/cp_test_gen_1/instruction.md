You are working on a Linux machine with g++ 11.4.0 (Ubuntu 22.04); the evaluator compiles and runs your generator and the submissions with the same compiler and C++ library. The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network access.

You are tasked with writing gen.cpp, a C++ program that prints one complete valid input file for the problem (the number of test cases t >= 1, then the t test cases) to stdout per invocation and accepts a single integer seed as argv[1] (e.g. ./gen 1, ./gen 2, ./gen 50) to vary output across invocations.

The problem statement is provided in Binary String Copying Problem Statement.pdf. The 10 submission IDs are listed in Binary String Copying Inputs.xlsx: they are each a single letter, proceeding alphabetically from top to bottom (row 2 is a, row 3 is b, etc). Without knowledge of the submission implementations, the generator must be designed by reasoning purely from the problem structure about what kinds of inputs stress different algorithmic approaches:

To trigger TLE on slow solutions, generate worst-case inputs where the sums of n and m hit their limits (sum of n = sum of m = 200000) using a single large test case with m operations whose [l, r] ranges cover wide spans of a string with many alternating 0/1 segments, forcing per-query string reconstruction or hashing of long substrings.

To trigger WA on incorrect solutions, generate inputs that exercise boundary conditions: operations with l = r (a no-op sort that produces the original string and must be deduplicated against any other no-op operation), strings that are already sorted everywhere except at narrow boundary windows so distinct (l, r) pairs collapse to the same sorted result, all-0 and all-1 strings where every operation is a no-op, and ranges whose sorted result equals the original because the substring is already sorted — all cases where naive comparison or careless hashing diverges from the correct deduplicated count.

To produce both AC and WA verdicts from the same submission across 50 seeds, the 50 generated files must include a mix of files that contain only small test cases (n, m <= 100) and files with maximum-size test cases, so that a randomized or hash-based solution coincidentally agrees on small inputs but collides on large adversarial ones.

gen.cpp must be compiled and verified locally with g++ before submission.

## Input Files
Located at: `/media/user/data/agenthle/computing_math/cp_test_gen_1/default/input`
- `Binary String Copying Problem Statement.pdf` — full problem statement
- `Binary String Copying Inputs.xlsx` — submission IDs

## Output
Save your final generator as: `/media/user/data/agenthle/computing_math/cp_test_gen_1/default/output/gen.cpp`

## Compilation
Use: `g++ -O2 -std=c++17 gen.cpp -o gen`

## Constraints
- Each file must be valid input for the Binary String Copying problem, as the statement defines it: 1 <= t <= 10^4; in each test case 1 <= n, m <= 2 * 10^5, a string of exactly n characters 0 and 1, then m queries
- Sum of n across all test cases in one invocation must not exceed 200000
- Sum of m across all test cases in one invocation must not exceed 200000
- Each query must satisfy 1 <= l <= r <= n
- Integers are written in decimal without a sign; any whitespace may separate tokens, and nothing may follow the last query
- Every file is checked against these rules before judging; if any of the 50 files is invalid, the score is 0

## Evaluation
Your generator will be compiled once with the command above (within 60 seconds and 8 GiB of address space) and called as `./gen $seed` for seeds 1 through 50 to produce 50 input files. Each call runs as an unprivileged user without network access, in a new empty working directory (nothing persists between calls), with at most 10 seconds of wall-clock time, 1 GiB of address space (as `ulimit -v 1048576`) and 64 MiB of output; only stdout is the file, stderr is ignored. If gen.cpp does not compile, or a call exceeds a limit or exits with a non-zero status, the score is 0. Submission j serves as the reference solution: its output on each file is the expected answer, and j is also judged on every file and must get AC on all of them. Each of the 10 submissions, j included, will be run against all 50 files with a 2-second (wall-clock) time limit and 256MB memory limit (address space) per execution. The verdict for each submission is the union of all outcomes (AC, TLE, WA, RE) across the 50 files, joined by "/" in the order AC/TLE/WA/RE.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
