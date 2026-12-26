# Agents’ Last Exam v1.2

**119 tasks across 13 fields** · [Leaderboard](#leaderboard) · [Run a task](#run-a-task) · [All task changes](docs/task-changes.md) · [Paper](https://arxiv.org/abs/2606.05405)

Agents’ Last Exam (ALE) measures how well AI agents complete professional work on a computer. Can an agent [lay out a circuit board](tasks/engineering/pcb_layout_kicad_1/instruction.md) that fits the enclosure and passes electrical checks? Can it [reproduce a survival analysis](tasks/health_medicine/healthcare_tcga_luad_survival_kras/instruction.md) that runs again from clean inputs? Each task pairs a brief and a working environment with a grader that evaluates what the agent delivers.

In v1.2 we rebuilt the benchmark on [Orbit](https://github.com/AgentsLastExam/orbit), our open-source framework for running and evaluating agents. This repository brings together the tasks, the evidence behind each grade and the data needed to reproduce the leaderboard.

| Start here | What you’ll find |
|:---|:---|
| [Task catalog and changes](docs/task-changes.md) | Browse by field, read each brief and compare the grader with its v1.1 source. |
| [Task assets](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2) | Inputs, software, reference data and calibration files. Download only the tasks you need. |
| [Run archive](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs) | Orbit records with trajectories, submitted work and grading evidence. [Find one run](results/README.md#inspect-a-run). |
| [Results and methodology](results/README.md) | Per-run scores and resource use, release fingerprints and a script to reproduce the tables offline. |

Request access separately on each Hugging Face dataset page. You can inspect the task source and recompute the tables without downloading either dataset.

## Leaderboard

Snapshot of 26 December 2026 · [Run-level data](results/runs.csv) · [Recompute the tables](results/README.md#recompute-the-tables)

Each row pairs an **agent harness and model** at high reasoning effort. The experiments used a five-hour agent budget per task. Score is the mean reward on a 0–100 scale. Pass rate is the percentage of scored tasks that earned full credit. Token counts, agent time and turns are **totals** over the scored tasks in that row. Cached input is included in input. One turn is one answered agent model call.

<!-- results:start -->
**Complete coverage**

| Agent | Tasks | Score | Pass rate | Input (M) | Cached input (M) | Output (M) | Time (h) | Turns |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| Codex · ultima-alpha | 119/119 | 93.49 | 72.3% | 647.30 | 630.52 | 5.17 | 80.9 | 7,944 |
| Claude Code · claude-sonnet-5-5 | 119/119 | 88.72 | 58.8% | 714.50 | 682.09 | 5.59 | 71.4 | 6,156 |
| Kimi Code · kimi-k3.1-pro | 119/119 | 83.32 | 61.3% | 3,245.70 | 3,219.72 | 7.24 | 98.5 | 12,282 |
| ZCode · GLM-5.3 | 119/119 | 75.45 | 55.5% | 1,475.71 | 1,450.94 | 13.74 | 123.0 | 9,876 |

**Partial coverage**

| Agent | Tasks | Score | Pass rate | Input (M) | Cached input (M) | Output (M) | Time (h) | Turns |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| Codex · gpt-6.3-astra | 114/119 | 96.37 | 78.9% | 234.79 | 208.04 | 1.76 | 34.3 | 4,620 |
| Codex · eos-alpha | 97/119 | 96.31 | 76.3% | 273.45 | 246.84 | 1.64 | 37.1 | 4,861 |
| Claude Code · claude-opus-5-5 | 116/119 | 89.51 | 62.1% | 815.91 | 773.49 | 5.61 | 75.5 | 6,239 |
| Codex · DeepSeek V4.1 Flash | 111/119 | 78.61 | 55.0% | 2,938.26 | 2,871.91 | 24.94 | 142.6 | 25,219 |

DeepSeek V4.1 Flash includes 90 from `api-deepseek-4.1-flash` and 21 from `deepseek/deepseek-v4.1-flash`. The task sets do not overlap.
<!-- results:end -->

A missing score is excluded from the denominator. Partial rows cover different tasks, so their scores and resource totals are not directly comparable. Run `python3 results/leaderboard.py --common` to compare every agent on the same tasks. See the [measurement notes](results/README.md) for timeouts, cache accounting and the experiment snapshot.

## What changed

The [original ALE](https://github.com/rdi-berkeley/agents-last-exam/tree/v1) brought together 152 expert-designed tasks. [v1.1](https://github.com/rdi-berkeley/agents-last-exam/blob/main/docs/releases/v1.1.md) retained 122, revised instructions and graders, and moved several workflows to open-source tools. **v1.2 revisits 119 of those tasks.** See the [selection notes](docs/task-changes.md#selection) for the three tasks excluded from this release.

We used external reviews, calibration cases and real agent submissions to check both directions of grading error. Would a shortcut earn credit? Could a valid solution lose points because it used a different representation? Three examples show how the answers changed the benchmark.

* **[American option pricing](tasks/business_finance/american_option_pricing_ls/)**. An array with the right shape could pass the old boundary check. The grader now compares the curve itself and accepts both supported indexing conventions.
* **[Cloud cost optimization](tasks/computing_math/cost_optimization_1/)**. The grader reconciles prices, usage and savings in structured records. A judge reads the business rationale against those facts. An error on one instance can lose points without erasing unrelated work.
* **[Humanoid control](tasks/engineering/humanoid_wbc_policy_evaluation/)**. Each case is assessed from replay, measurements and video. A mistaken summary count is reported separately from the evidence for individual cases.

Changing the environment, the grader and the task set can all change scores. For a longitudinal comparison, run the same agents on both versions and report the task intersection.

## Why Orbit

A shared desktop can make an experiment depend on unrelated software upgrades. Orbit lets each task define its own image, inputs and resource requirements. The same task definition travels from a local container to a virtual machine or cluster worker. Orbit checks the host’s capabilities before execution and records what the agent actually received.

That gives us a more precise evaluation policy.

* **Access to data.** 118 tasks block direct network access during the agent’s work. The [Fama–French factor reconstruction task](tasks/business_finance/ff5_public_reconstruction/task.toml) allows a short list of public data hosts. The verifier has a separate network policy.
* **Access to the grade.** 118 tasks grade in a separate environment. [Odoo](tasks/business_finance/odoo/) checks the application state the agent changed. Reference materials and calibration cases have their own places in the task package.
* **Reproducible evaluation.** The release declares 6,372 calibration cases. Orbit can test a grader on known submissions, resume interrupted batches and regrade compatible retained outputs after a verifier repair. A changed brief or agent environment calls for a fresh attempt.

Read [Why Orbit](https://github.com/AgentsLastExam/orbit/blob/main/docs/why-orbit.md) for a worked experiment, including how the same protocol handles parallel runs, interrupted work and grading isolation.

## Run a task

Start with [American option pricing](tasks/business_finance/american_option_pricing_ls/instruction.md), a Linux CPU task with a small input bundle. The solver requests 4 CPUs and 15 GiB of memory. Other tasks may require a Windows VM, a GPU or access to a model for grading. Check the task’s `task.toml` before provisioning a machine.

On a [supported host](https://github.com/AgentsLastExam/orbit/blob/main/docs/guides/setup.md), install Git, [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/). Keep the checkouts side by side. The commands below use the Orbit commit we tested for source validation and asset retrieval.

```bash
git clone https://github.com/AgentsLastExam/ale-tasks-v1.2.git
git clone https://github.com/AgentsLastExam/orbit.git
cd orbit
git checkout 9ce9e7c23231cad6f532d3b3f5685d66675697da
just bootstrap
just doctor
suite=../ale-tasks-v1.2
task="$suite/tasks/business_finance/american_option_pricing_ls"
uv run orbit lint "$task"
```

Once your [asset access](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2) is approved, set `ORBIT_HF_TOKEN` in the Orbit checkout’s local `.env`. For the Codex example, configure `ORBIT_OPENAI_API_KEY` there too. Keep credentials outside the task checkout.

```bash
uv run orbit assets pull "$task" --revision "$(cat "$suite/results/assets-revision.txt")"
uv run orbit run "$task" --agent oracle
```

The oracle runs the supplied reference solution. To evaluate an agent, set `MODEL` to a model available through your provider that supports high reasoning effort.

```bash
uv run orbit run "$task" --agent codex-cli --model "${MODEL:?Set MODEL first}" \
  --auth api-key --set agent.settings.reasoning_effort=high --set timeouts.agent=18000
```

Open the episode’s `result.json` for the outcome, `verification.json` for the grade and `lock.json` for the resolved configuration. To test the grader itself, `uv run orbit calibrate "$task"` runs the reference and calibration cases and can take many episodes.

## Provenance and feedback

ALE was developed with domain experts and led by UC Berkeley RDI and the RDI Foundation. We thank the contributors and reviewers, including Mercor and Snorkel AI, who helped identify problems in earlier versions.

If you use these tasks, cite [Agents’ Last Exam](https://arxiv.org/abs/2606.05405) and report the v1.2 repository commit, asset revision, harness, model and budget. The [v1.1 source snapshot](https://github.com/rdi-berkeley/agents-last-exam/tree/2e91edd3cd26baa35a38127c90c8e5241dfbe62f) includes the upstream [software](https://github.com/rdi-berkeley/agents-last-exam/blob/2e91edd3cd26baa35a38127c90c8e5241dfbe62f/LICENSE) and [data](https://github.com/rdi-berkeley/agents-last-exam/blob/2e91edd3cd26baa35a38127c90c8e5241dfbe62f/LICENSE-DATA) terms. Check third-party software and data terms separately.

To [report a problem](https://github.com/AgentsLastExam/ale-tasks-v1.2/issues), include the task path, revision, observed outcome and expected behavior. A minimal example is especially helpful. Keep credentials, restricted inputs and private logs out of public issues.
