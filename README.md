# ale-tasks-152

The Agents' Last Exam task collection, rebuilt to the current ALE standard.

The name is the count we are working towards: the previous framework had 152 tasks, and
they are being **rebuilt** here rather than adapted. Their data, prompts and scoring logic
are source material; the structure is new. A task arrives here only once it passes
`ale lint` and `ale validate` on its own merits.

Demo tasks first. The subject domains follow once the demo set proves the whole path.

## Staying current with the template

```bash
git pull upstream main
```

This repository was cloned from `ale-tasks-base` and keeps it as `upstream`. Template
changes touch `.github/`, `Justfile` and `README.md`; authored work lives in independent
folders below `tasks/`.

Most rule changes do not even reach here: the rules live in the `ale` tool that CI
invokes, so tightening a lint is a version bump in `.github/workflows/ci.yml`, not a
merge.

## Layout

`tasks/<path>/` is one self-contained Task. There is no `domain.yaml`, repository Kit,
shared image, or implicit `files/` directory.

A Task has an explicit stable `name` in `task.yaml`; its folder may be reorganized
without changing that identity.

## The contract

The normative specifications live with the engine:

- task folder and manifest: `docs/specs/task-folder.md`
- vocabulary: `docs/specs/lexicon.md`
- decisions: `docs/adr/`

Two rules are worth repeating here because they are easy to get wrong:

1. **A Task explicitly declares its image kind.** An existing `image/Dockerfile` builds
   locally; without it, `image.ref` is required. Container and VM use the same shape.
2. **Gold answers go under `verify`.** What keeps them away from an agent is timing:
   stage-local `verify/assets/` is uploaded during scoring and absent while the agent works.

## What the demo set covers, and what was dropped

The previous framework's `demo` domain had nine tasks. Six are here; three are not.

| Task | Checks |
|---|---|
| `hello` | the whole path works: setup, agent, verify, a scored result |
| `readfile_secret` | a tool result actually reached the model — the token is minted per episode and never appears in the prompt |
| `tool_smoke` | **what tools this agent has, and whether they work.** The agent enumerates its own surface and exercises each one |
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
