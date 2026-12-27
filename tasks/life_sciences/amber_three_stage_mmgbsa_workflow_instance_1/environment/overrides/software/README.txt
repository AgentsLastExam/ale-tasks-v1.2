Stage 4 software handoff
========================

Benchmark-provided AmberTools 23 is available through:

- software/run_ambertools.sh <tool> [args...]

Supported tool names:
- tleap
- cpptraj
- MMPBSA.py
- ante-MMPBSA.py
- antechamber
- parmchk2

Important:
- pmemd.cuda, CUDA, and SLURM are reference-environment details for the authored
  scripts. They are not benchmark-provided on this CPU machine.
- The real AmberTools install lives under /opt/ambertools-23. The software/
  directory exposes only the stable task-local entry point.
