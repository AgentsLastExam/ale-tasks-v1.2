# Reproduce the ALE v1.2 results

[Leaderboard](../README.md#leaderboard) · [Task manifest](tasks.csv) · [Run index](runs.csv) · [Task changes](../docs/task-changes.md)

## Recompute the tables

From the root of this repository, run the following with Python 3.11 or newer. No API key, model or asset download is required.

```bash
python3 results/leaderboard.py
python3 results/leaderboard.py --common
python3 results/leaderboard.py --check
```

The first command reproduces the README. The second restricts every row to the same intersection of tasks. The third compares the generated tables with the checked-in README. Use `--write` to refresh the tables after updating the snapshot.

## Which runs count?

The 26 December 2026 snapshot indexes **914 records** for seven agents, including earlier task versions. They represent **888 distinct archive hashes**. The leaderboard uses **817 scored attempts** on the release versions. All seven agents have scores on **103 shared tasks**.

The [task manifest](tasks.csv) lists the evaluated revision and two package digests. `digest` matches the original Orbit lock. `release_digest` identifies the source in this repository. They differ only for [ETL](../tasks/computing_math/data_pipeline_etl_instance_1/) and [video storyboarding](../tasks/visual_media/video_storyboard_001/), where we updated a model label in calibration comments. No executable code or grading criteria changed. Large files are versioned separately in the [asset snapshot](assets-revision.txt). Asset counts and bytes describe the published package. A task stored as a single archive can expand into many files and require substantially more disk space.

The [run index](runs.csv) includes published records from development as well as the release evaluation. An episode may appear twice if it was attached to a build and later recorded for comparison. The two archives then share a SHA-256 digest. The table uses only rows with `origin=beta` and a `revision` matching the manifest. Each included run has a verified reward and a matching task digest. The script rejects duplicate entries for the same agent and task rather than choosing the best score.

Each row measures a specific model and harness together. The public archives and index use release model names. We standardized model labels in the published copies of the locks and traces and recomputed archive hashes. Scores, task digests in the locks, usage and timings are unchanged. DeepSeek's two identifiers represent the original route and OpenRouter retries on tasks without a score. No task contributes twice. Differences between the two routes can affect the results.

The experiments used Orbit 0.2.1, high reasoning effort, no intermediate validation rounds and a five-hour agent budget. The [Gillespie task](../tasks/physical_sciences/gillespie_gene_regulatory_network/task.toml) declares a longer default, so specify `--set timeouts.agent=18000` when reproducing the experiment. Where a grader uses a language model, the evaluation used `gpt-6-astra`. Older locks may omit an explicit timeout override or record the Orbit commit as unknown. The Orbit checkout in the quickstart is a tested setup for new attempts.

## What the numbers mean

| Metric | Computation over the scored tasks in a row |
|:---|:---|
| Tasks | Number of tasks with a score divided by the size of the selected set. |
| Score | Arithmetic mean of the task rewards multiplied by 100. A reward of 0.6 contributes 60 points. |
| Pass rate | Percentage with reward greater than 0.999, following the v1.1 full-credit convention. A task's internal pass flag can use a different threshold. |
| Input | All reported model input tokens, including cached context. |
| Cached input | Input tokens read from the provider's prompt cache. Cache writes are excluded from this column. |
| Output | Reported model output tokens. Providers may account for reasoning tokens differently. |
| Time | Sum of agent execution seconds across all episode segments, converted to hours. It excludes provisioning, queueing and grading. Jobs can run in parallel. |
| Turns | Number of agent model calls recorded as forwarded by the Orbit gateway. A response may contain several tool calls. Tool results, refused requests, failed requests and grading calls do not add turns. |

Token counts are shown in millions in the README and as integers in the CSV. All resource totals use the same scored runs as the reward calculation. They exclude verifier model usage and the cost of unsuccessful attempts that produced no score. They do not measure the total cost of collecting the dataset.

If a time limit expires and the submitted work receives a grade, that reward counts. A verified zero counts. An attempt that never receives a grade has no score. Tokenizer behavior can differ across providers. Each agent contributes one attempt per scored task, so pass rates describe this sample.

## Inspect a run

The [run archive](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs) requires separate approval from the task assets. Find the task and model in [runs.csv](runs.csv). The `archive` column is a path in that dataset at the [recorded revision](runs-revision.txt). The optional `companion` URL points to a separate large artifact or the input files referenced by the record.

For example, download the [Codex and GPT-6.3 Astra pricing run](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs/blob/5528af77d2e7ad4b02db7b073ec7a2341da445e5/tasks/business_finance-american_option_pricing_ls/4bbc330c-46c8-4234-94b0-e3d0fd2c6925.tar.gz). From the repository root, pass its local path to the checker.

```bash
python3 results/check_run.py ~/Downloads/4bbc330c-46c8-4234-94b0-e3d0fd2c6925.tar.gz
```

The checker verifies the archive's SHA-256, compares the outcome with the verification record and reconstructs resource use from the run. It reads the archive without executing or extracting its contents. For this example, the reward is **1.0** and 13 model responses account for 213,773 input tokens, including 140,395 cached tokens, and 5,581 output tokens.

| File in a run | Question it answers |
|:---|:---|
| `lock.json` | Which task, agent, image, configuration and restrictions applied? |
| `result.json` | How did the episode end, how much agent time elapsed and what reward was recorded? |
| `verification.json` | What evidence did the grader use? |
| `trace.transport.jsonl` | Which calls went to the agent or judge, and how many tokens did they use? |
| `trajectory.json` and `trace.execution.jsonl` | What did the agent do, and what happened during setup and verification? |
| `artifacts/`, when present | What files did the agent deliver? |

Records can refer to omitted large blobs or separate companion files. The index covers published archives for the selected tasks. It is not an inventory of every infrastructure retry. Treat run contents as untrusted agent output.
