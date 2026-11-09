# Task authoring surface.
#
# Run these recipes with a sibling ALE engine checkout.
ENGINE := "../ale"

_default:
    @just --list

# Scaffold a new task folder that already passes lint.
new-task path:
    @uv run --project {{ ENGINE }} ale new-task tasks/{{ path }}

# Structural checks: manifests, layout, references, visibility rules.
lint:
    @uv run --project {{ ENGINE }} ale lint .

# Build and run every Task twice: untouched must score 0 and the oracle 1.
validate:
    @uv run --project {{ ENGINE }} ale validate tasks

# Lint, then validate.
check: lint validate

# Run one task with a real agent, from this checkout.
run path *args:
    @uv run --project {{ ENGINE }} ale run tasks/{{ path }} {{ args }}
