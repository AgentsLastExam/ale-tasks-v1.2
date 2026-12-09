# ALE v1.2

Agents' Last Exam v1.2: 122 tasks across 13 domains, built as
[Orbit](https://github.com/AgentsLastExam/orbit) Tasks from the tasks of
[Agents' Last Exam v1.1](https://github.com/rdi-berkeley/agents-last-exam). Each folder
`tasks/<domain>/<task>/` is one complete, independent Task; its `task.toml` names the v1.1 task
and commit it comes from.

## What changed from v1.1

- The work is v1.1's: the same inputs, deliverables and scoring intent. `instruction.md` is v1.1's
  prompt, corrected only where it was wrong or contradicted the environment.
- Each Task has an image of its own with what the work needs, installed offline, in place of
  v1.1's shared desktop. The network is closed unless the task needs a service.
- Verification runs apart from the agent unless it must inspect the running machine, and
  reference data never enters the agent's image.
- Scoring is v1.1's code, repaired where it credited invalid work or rejected valid work. The
  calibration cases in `task.toml` pin each repair both ways.

## Layout

```text
tasks/<domain>/<task>/
├── task.toml        # configuration and calibration cases
├── instruction.md   # the prompt
├── environment/     # the agent's image
├── tests/           # the verifier
├── solution/        # the reference solution
└── calibration/     # further solutions, each scored against its expectation
```

## Assets

Large files live in `assets/` directories: `environment/assets/`, `tests/assets/`,
`solution/assets/` and `calibration/<case>/assets/`. Git ignores them; the gated Hugging Face
dataset [`agents-last-exam/ale-tasks-v1.2`](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2)
holds them under the same paths. Request access on its page, then pull them from an Orbit
checkout whose `.env` sets `ORBIT_HF_TOKEN`:

```bash
uv run orbit assets pull /path/to/ale-tasks-v1.2
```

## Commands

From an Orbit checkout:

```bash
uv run orbit lint /path/to/ale-tasks-v1.2
uv run orbit calibrate /path/to/ale-tasks-v1.2/tasks/<domain>/<task>
uv run orbit run /path/to/ale-tasks-v1.2/tasks/<domain>/<task> --agent <harness> --model <model>
```

With Orbit checked out beside this repository as `../orbit`, `just lint`, `just calibrate` and
`just run` do the same. Pull requests run `orbit lint` and a Python syntax check; they neither
build nor run a Task.
