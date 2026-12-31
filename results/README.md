# Reproduce the ALE v1.2 results

[Leaderboard](../README.md#leaderboard) · [Task manifest](tasks.csv) · [Run index](runs.csv) · [Task changes](../docs/task-changes.md)

## Recompute the tables

From the root of this repository, run the following with Python 3.11 or newer. No API key, model or asset download is required.

```bash
python3 results/leaderboard.py
python3 results/leaderboard.py --common
python3 results/leaderboard.py --check
```

The first command reproduces the README. The second restricts every row to the same intersection of tasks. The third checks the tables against the README and the five-hour limit against every task definition and the manifest. Use `--write` to refresh the tables after updating the snapshot.

## Experiment configuration

The [run index](runs.csv) contains one archive per task and agent. When the agent reaches its time limit, the grader scores the work submitted so far. A verified zero counts.

The `status` column preserves the Orbit outcome. The `note` column explains four runs that ended with `agent_error`. Claude Opus 5.5 refused three tasks (`model_refusal`), each scored zero. On tumor localization, OpenRouter rejected a DeepSeek V4.1 Flash request that exceeded its 30 MB image limit (`image_size_limit`). We kept the log and left `reward` blank for that task. The raw zero in its archive is excluded from all leaderboard calculations.

The tables use display names. The index retains the model identifiers in the published logs. DeepSeek V4.1 Flash ran through two routes, `api-deepseek-4.1-flash` and `deepseek/deepseek-v4.1-flash`, on disjoint task sets.

Each agent had five hours (18,000 seconds) per task. MiniMax M4 used `max` reasoning effort. All other models used `high`. For the [32 tasks that use an LLM judge](../docs/llm-judges.md), use the [published judge settings](judge.toml).

The leaderboard reports each harness CLI version alongside its model. We used Orbit 0.2.1. Newer compatible versions are welcome. Record your Orbit version and commit when available, and flag any change that affects the agent’s working environment, permissions or grading.

## What the numbers mean

| Metric | Computation over the scored tasks in a row |
|:---|:---|
| Tasks | Number of tasks with a score divided by the size of the selected set. |
| Score | Arithmetic mean of the task rewards multiplied by 100. A reward of 0.6 contributes 60 points. |
| Pass rate | Percentage of scored tasks with a recorded reward of exactly 1. Partial credit contributes to the mean score only. |
| Input | All reported model input tokens, including cached context. |
| Cached input | Input tokens read from the provider's prompt cache. Cache writes are excluded from this column. |
| Output | Reported model output tokens. Tokenization and reasoning token accounting vary by provider. |
| Time | Sum of agent execution seconds across all episode segments, converted to hours. It excludes provisioning, queueing and grading. Jobs can run in parallel. |
| Turns | Number of agent model calls recorded as forwarded by the Orbit gateway. A response may contain several tool calls. Tool results, refused requests, failed requests and grading calls do not add turns. |

Token counts are shown in millions in the README and as integers in the CSV. All resource totals use the same scored runs as the reward calculation. They exclude verifier model usage and the cost of unsuccessful attempts that produced no score. They do not measure the total cost of collecting the dataset.

## Grading updates

The [previous release](https://github.com/AgentsLastExam/ale-tasks-v1.2/tree/d915860398f8dbdf34dc7821c066457025620176) preserves the earlier leaderboard, [assets](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2/tree/533b22e7576b6d88090272d631353d49ff3eee84) and [run archives](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs/tree/6b2d27f5d16d2f7793f8c3c1ab02bf2ddf5604c0).

We reran the original seven agents on [Gillespie](../tasks/physical_sciences/gillespie_gene_regulatory_network/) after aligning the instructions and runtime with the five-hour limit used across the suite. We also reran [Go reconstruction](../tasks/computing_math/go_game_reconstruction_1/) and [spatial transcriptomics](../tasks/life_sciences/spatial_transcriptomics_spatial_domain_identification/). Sabaki now records moves and saves directly. The spatial task requires code that the grader reruns against the original data.

For the SaaS landing page, employee assistant, 3D building model and humanoid controller, we regraded the same submissions and checked that the files matched byte for byte. The revised graders share repeated visual evidence or stop voting once the decision is final. Fresh judge votes can still vary. Two building model submissions each lost one of eight points on regrading.

For Gemini 4 Neon and MiniMax M4, we used fresh runs on Gillespie, Go reconstruction and spatial transcriptomics and regraded the original submissions for the four tasks above. For the SaaS grader we used a local copy of the pinned LibreOffice 25.2.7.2 build. Two Gemini 4 Neon records were available for glucose control. Both timed out and scored zero. We used the first submitted record for all metrics.

The original seven agents ran the [five-factor reconstruction](../tasks/business_finance/ff5_public_reconstruction/) again under its revised instructions. For [TP53](../tasks/life_sciences/tp53_locus_variant_histone_browser_svg/) and [Obermeyer](../tasks/health_medicine/obermeyer_bias_reproduction/), only grading changed. We regraded all seven agents’ original files and verified byte-for-byte agreement. The table uses fresh GPT-6.3 Astra attempts on both revised tasks and the regraded submissions for the other six original agents.

The [silicon absorption](../tasks/physical_sciences/silicon_bse_absorption/) grader gives screening and Sigma 12 minutes. The GPT-6 Astra submission timed out on its original worker. On a different worker with the same limits, two diagnostic checks and the recorded replay all finished in time with the same score. We used the recorded replay for this entry. Scores near a runtime limit can depend on worker performance.

Orbit 0.2.1 rounds these rewards to the nearest thousandth before storing them. For example, a raw reward of 0.999533 is recorded as 1.000 and counts as a pass. A reward of 0.999050 is recorded as 0.999 and earns partial credit.

## Inspect a run

Use this optional check to audit an individual score or token count against the original episode. To regenerate the leaderboard from the CSV files alone, [recompute the tables](#recompute-the-tables).

The [run archive](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs) requires separate approval from the task assets. Find the task and model in [runs.csv](runs.csv). The `archive` column gives the file path in that dataset at the [listed revision](runs-revision.txt). The `sha256` column identifies the exact file. The optional `companion` URL points to a separate large artifact or the input files referenced by the record.

For example, download the [Codex 0.146.0 and GPT-6.3 Astra pricing run](https://huggingface.co/datasets/agents-last-exam/ale-tasks-v1.2-runs/blob/b8ff65b9264007361af8dbe2e40d5781d03b55df/tasks/business_finance-american_option_pricing_ls/4bbc330c-46c8-4234-94b0-e3d0fd2c6925.tar.gz). From the repository root, pass its local path to the checker.

```bash
python3 results/check_run.py ~/Downloads/4bbc330c-46c8-4234-94b0-e3d0fd2c6925.tar.gz
```

For a regraded submission, the original episode remains at the root of its archive. The `regrade/` directory holds the replay, including the score used in the table and a manifest linking the original task, the scoring revision and the replay with its file restoration script. Agent time, turns and tokens always come from the original episode.

The checker reads the archive without extracting or executing its contents. It verifies the archive hash, task digest, agent configuration, reward and resource totals. For this example, the reward is **1.0** and 13 model responses account for 213,773 input tokens, including 140,395 cached tokens, and 5,581 output tokens.

| File in a run | Question it answers |
|:---|:---|
| `lock.json` | Which task, agent, image, configuration and restrictions applied? |
| `result.json` | How did the episode end, how much agent time elapsed and what reward was recorded? |
| `verification.json` | What evidence did the grader use? |
| `trace.transport.jsonl` | Which calls went to the agent or judge, and how many tokens did they use? |
| `trajectory.json` or `trajectory.jsonl`, and `trace.execution.jsonl` | What did the agent do, and what happened during setup and verification? |
| `artifacts/`, when present | What files did the agent deliver? |

In the [task manifest](tasks.csv), `digest` identifies the evaluated task source and `release_digest` identifies the published source. The checker accepts either source for a direct run and checks both identities for a regrade. The release also includes editorial changes and updates to calibration fixtures and reference solutions that do not affect agent inputs or grading. The [asset revision](assets-revision.txt) is separate.

Treat agent-generated files as untrusted data.
