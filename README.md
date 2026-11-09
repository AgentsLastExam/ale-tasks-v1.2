# ALE Tasks: 152

The Agents' Last Exam Tasks for ALE, in ALE's `task.toml` format
(`schema_version = "1.4+ale.1"`): Harbor's Task layout and fields, with ALE's additions in the
Harbor tables they configure. Each folder below `tasks/` is one complete, independent Task.
[ale-tasks-base](https://github.com/AgentsLastExam/ale-tasks-base) has examples to start from.

The name is the count we are working towards: the previous framework had 152 tasks, and
they are being **rebuilt** here rather than adapted. Their data, prompts and scoring logic
are source material; the structure is new. A task arrives here only once it passes
`ale lint` and `ale validate` on its own merits.

Demo tasks first. The subject domains follow once the demo set proves the whole path.

## Folder layout

```text
tasks/<path>/
├── task.toml
├── instruction.md
├── environment/
│   ├── Dockerfile              # container or Linux VM image ([environment].vm); context
│   │                           # environment/ without setup/
│   └── setup/setup.sh          # optional per-episode initialization
├── tests/
│   ├── test.sh
│   ├── verify.py
│   └── Dockerfile              # optional separate verifier image
└── solution/
    └── solve.sh
```

Stable packages, services, permissions, and solver-visible state belong in the image.
`environment/setup/` performs only irreducibly episode-dynamic initialization. The format
contract is the engine's
[task-authoring.md](https://github.com/AgentsLastExam/ale/blob/main/docs/specs/task-authoring.md),
and what makes a Task acceptable is its
[task-quality-standard.md](https://github.com/AgentsLastExam/ale/blob/main/docs/specs/task-quality-standard.md).

## Assets

Large files live in `assets/` directories beside the files that read them:
`environment/assets/` (the image build, container or VM), `tests/assets/` and
`solution/assets/`. They are ignored by Git and synchronized with the gated Hugging Face
dataset [`agents-last-exam/ale-tasks-152`](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152),
which mirrors their paths. Request access on its page; once an administrator approves it,
asset commands authenticate with `ALE_HF_TOKEN` from the engine checkout's `.env`:

```bash
cd /absolute/path/to/ale
uv run ale assets status /absolute/path/to/ale-tasks-152
uv run ale assets pull /absolute/path/to/ale-tasks-152
uv run ale assets push /absolute/path/to/ale-tasks-152/tasks/my_task
```

Running a Task never downloads assets, and `task.toml` declares none. Stage code reads them
through ordinary relative paths, for example in `environment/Dockerfile`:

```dockerfile
COPY assets/instance.json /home/user/input/instance.json
```

A Task without an assets directory requires no Hugging Face configuration. The specification
is the engine's
[task-assets.md](https://github.com/AgentsLastExam/ale/blob/main/docs/specs/task-assets.md).

## Authoring commands

Run the engine CLI from the ALE checkout; this repository does not install `ale-run`:

```bash
cd /absolute/path/to/ale
uv run ale new-task /absolute/path/to/ale-tasks-152/tasks/my_task
uv run ale lint /absolute/path/to/ale-tasks-152
uv run ale validate /absolute/path/to/ale-tasks-152/tasks/my_task
uv run ale run /absolute/path/to/ale-tasks-152/tasks/my_task --agent oracle
```

With the engine checked out beside this repository as `../ale`, `just lint` and
`just validate` do the same for every Task. Pull requests run the shared static check; it
neither builds nor runs a Task.

## What the demo set covers, and what was dropped

The previous framework's `demo` domain had nine tasks. Six are here; three are not.

| Task | Checks |
|---|---|
| `hello` | the whole path works: setup, agent, verify, a scored result |
| `readfile_secret` | a tool result actually reached the model — the token is minted per episode and never appears in the prompt |
| `tool_smoke` | **what tools this agent has, and whether they work.** The agent enumerates its own surface and exercises each one. Built on ale-tasks-base's `demo/tool_smoke` |
| `toolcheck` | four fixed capabilities — read, edit in place, create, execute — scored from evidence on disk |
| `netprobe` | the isolation boundary, probed as the agent rather than described |
| `screen_code` | a desktop the agent has to look at to answer |

**`tool_smoke` and `toolcheck` are not alternatives.** They answer different questions and
both are needed:

- `tool_smoke` is *discovery*. Nobody maintaining the framework knows what tools a given
  harness exposes, and a task written against a fixed list is stale the moment a harness
  changes. Only the agent can enumerate its own surface, so only the agent can report it —
  the score is its own account, bought by a prompt that requires an observed return before
  anything may be marked passed. Run against Sonnet 5 it found 24 tools, of which several
  were ones nobody here would have thought to test.
- `toolcheck` is *measurement*. Four capabilities every agent must have regardless of what
  its tools are called, each verified from an effect on disk that only a working tool could
  have produced, over values minted per episode. It cannot tell you which tool was used —
  no task can — but it cannot be satisfied by a claim either.

**Dropped:**

- `seecheck` — `screen_code` covers it, and better: its answer is generated per episode,
  so it cannot be answered from memory of the image.
- `apply_patch_win`, `hello_win`, `seecheck_win`, `tool_smoke_win` — Windows variants.
  There is no Windows guest image yet; ALE's maintained VM base is Ubuntu 24.04. They will be
  rebuilt when there is something to run them on, not before.
