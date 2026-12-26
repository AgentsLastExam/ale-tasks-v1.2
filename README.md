# Agents’ Last Exam v1.2

[Official site](https://agents-last-exam.org/) · [Leaderboard](#leaderboard) · [119 task changes](docs/task-changes.md) · [Task assets](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2) · **[Agent trajectories on Hugging Face](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs)** · [Run a task](#run-a-task)

A score is useful only if it reflects the work the agent did. For ALE v1.2, we rebuilt **119 tasks across 13 fields** on [Orbit](https://github.com/AgentsLastExam/orbit), our new open-source evaluation framework. Here you can inspect each task’s environment and grader alongside the trajectories that produced its scores.

## Why we rebuilt the exam

The [first release](https://github.com/rdi-berkeley/agents-last-exam/tree/v1) contained 152 expert-designed tasks. In [v1.1](https://github.com/rdi-berkeley/agents-last-exam/blob/main/docs/releases/v1.1.md) we retained 122 and revised many of the instructions and graders. We worked with partner teams to investigate surprising scores across hundreds of agent runs. Some agents could look up answers or bypass a check with unrestricted network access. Other agents lost credit for valid work the grader didn’t recognize.

Revising individual graders could only take us so far. A shared image bundled dependencies for unrelated tasks, making it difficult to tell which tools each task actually needed. Even lightweight jobs often required a full VM. A change in the host, an unavailable download or a network interruption could affect the outcome. [Anthropic’s study of infrastructure noise](https://www.anthropic.com/research/infrastructure-noise) illustrates how much the execution environment can matter.

### What changed with Orbit

Each task is now a self-contained Orbit package.

* **Specify the environment per task.** Each task declares its image, inputs and resource requirements. A CPU job can run in a container, while tasks that need a Windows desktop or a GPU can request one. Orbit checks host capabilities before starting and can resume interrupted batches.
* **Make access explicit.** We staged dependencies and data ahead of time so 118 tasks can run with direct agent network access blocked. [One financial data task](tasks/business_finance/ff5_public_reconstruction/task.toml) allows a short list of public hosts. The verifier has its own network policy and runs separately on 118 tasks. [Odoo](tasks/business_finance/odoo/) needs the live application state.
* **Test what earns credit.** We repeatedly ran agents, inspected submissions with reviewers, revised graders and tested again. The suite now declares 6,372 calibration cases. For example, the [cloud cost grader](tasks/computing_math/cost_optimization_1/) reconciles prices and savings in structured records, then asks a judge to assess the business rationale. A mistake on one instance no longer wipes out unrelated work.

See [Why Orbit](https://github.com/AgentsLastExam/orbit/blob/main/docs/why-orbit.md) for the execution model and [the task-by-task changes](docs/task-changes.md) for the evidence behind individual revisions, including [which three tasks we left out](docs/task-changes.md#selection). To compare releases, run the same agents on the tasks they share and account for changes in environments and grading rules.

### Why release it now?

Agents improved faster than we expected. With the strongest systems already scoring above 90 on average, v1.2 is close to saturation at the frontier. We still want ALE v1.2 to serve as a reliable **first exam**. For teams developing smaller models or improving an agent harness, a trustworthy partial score and the trace behind it can show exactly where a workflow broke down.

## Explore the runs

**[Request access to agent trajectories](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs)** and **[request task assets](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2)** separately. Each application asks for your name, contact email, institution and intended use. We review requests individually.

Find a task and model in the [run index](results/runs.csv), then [inspect an episode](results/README.md#inspect-a-run) to follow the agent’s actions, examine its submission and check the grader’s decision. You can [reproduce the leaderboard](results/README.md#recompute-the-tables) offline without access to either dataset.

## Leaderboard

Snapshot of 26 December 2026 · [Run-level data](results/runs.csv) · [Recompute the tables](results/README.md#recompute-the-tables)

Each row pairs an **agent harness and model** at high reasoning effort. The experiments used a five-hour agent budget per task. Score is the mean reward on a 0–100 scale. Pass rate is the percentage of scored tasks that earned full credit. Token counts, agent time and turns are **totals** over the scored tasks in that row. Cached input is included in input. One turn is one answered agent model call.

<!-- results:start -->
**Complete coverage**

| Agent | Tasks | Score | Pass rate | Input (M) | Cached input (M) | Output (M) | Time (h) | Turns |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| Codex · gpt-6-Astra | 119/119 | 93.49 | 72.3% | 647.30 | 630.52 | 5.17 | 80.9 | 7,944 |
| Claude Code · claude-sonnet-5-5 | 119/119 | 88.72 | 58.8% | 714.50 | 682.09 | 5.59 | 71.4 | 6,156 |
| Kimi Code · kimi-k3.1-pro | 119/119 | 83.32 | 61.3% | 3,245.70 | 3,219.72 | 7.24 | 98.5 | 12,282 |
| ZCode · GLM-5.3 | 119/119 | 75.45 | 55.5% | 1,475.71 | 1,450.94 | 13.74 | 123.0 | 9,876 |

**Partial coverage**

| Agent | Tasks | Score | Pass rate | Input (M) | Cached input (M) | Output (M) | Time (h) | Turns |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| Codex · gpt-6.3-astra | 114/119 | 96.37 | 78.9% | 234.79 | 208.04 | 1.76 | 34.3 | 4,620 |
| Claude Code · claude-opus-5-5 | 116/119 | 89.51 | 62.1% | 815.91 | 773.49 | 5.61 | 75.5 | 6,239 |
| Codex · DeepSeek V4.1 Flash | 111/119 | 78.61 | 55.0% | 2,938.26 | 2,871.91 | 24.94 | 142.6 | 25,219 |

DeepSeek V4.1 Flash includes 90 from `api-deepseek-4.1-flash` and 21 from `deepseek/deepseek-v4.1-flash`. The task sets do not overlap.
<!-- results:end -->

A missing score is excluded from the denominator. Partial rows cover different tasks, so their scores and resource totals are not directly comparable. Run `python3 results/leaderboard.py --common` to compare every agent on the same tasks. See the [measurement notes](results/README.md) for timeouts, cache accounting and the experiment snapshot.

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

## What we’re taking forward

Working on v1.1 and v1.2 taught us where expert time matters most. Automated agents can probe graders with alternative solutions, reproduce failures and test repairs. Domain experts decide which constraints are essential and whether two different submissions deserve the same credit. We’re carrying that division of work into ALE v1.5 and v2, with task quality as our first priority.

ALE is a community effort led by UC Berkeley RDI and the RDI Foundation. Experts contributed the tasks, and community discussion continues to improve them. We thank Snorkel, Mercor, Kimi and Hunyuan for their analyses, supporting evidence and recommendations on v1.1. We also thank Allen Nie of the Gemini team for providing compute and sharing valuable feedback.

We welcome [feedback on any task](https://github.com/AgentsLastExam/ale-tasks-v1.2/issues). A task path, revision and short example of what you expected and what happened help us investigate and respond quickly. Please leave credentials, restricted inputs and private logs out of public issues.

## Citation and data terms

If you use these tasks, cite [Agents’ Last Exam](https://arxiv.org/abs/2606.05405) and report the v1.2 repository commit, asset revision, harness, model and budget. The [v1.1 source snapshot](https://github.com/rdi-berkeley/agents-last-exam/tree/2e91edd3cd26baa35a38127c90c8e5241dfbe62f) includes the upstream [software](https://github.com/rdi-berkeley/agents-last-exam/blob/2e91edd3cd26baa35a38127c90c8e5241dfbe62f/LICENSE) and [data](https://github.com/rdi-berkeley/agents-last-exam/blob/2e91edd3cd26baa35a38127c90c8e5241dfbe62f/LICENSE-DATA) terms. Check third-party software and data terms separately.
