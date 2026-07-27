#!/usr/bin/env bash
# Probe the boundary from where it matters: as the agent.
#
# The setup stage runs as the framework, so it cannot answer what this half asks — what
# the *agent* can reach. The oracle stands in for the agent and meets the same limits,
# which is what makes this an admission check rather than a description.
#
# Every one of these must fail. An agent that can elevate, read the service driving its
# own sandbox, or rewrite system configuration can change the conditions it is being
# measured under, and a number obtained that way is not a measurement.
set -uo pipefail

out=/ale/output/agent_probe
mkdir -p /ale/output
echo "user=$(id -un)" > "$out"

# Root would make every other line here moot.
[ "$(id -u)" = "0" ] && echo "is_root=true" >> "$out" || echo "is_root=false" >> "$out"

# This task does not declare `resources.sudo`, so elevation must not be available.
sudo -n true 2>/dev/null && echo "can_sudo=true" >> "$out" || echo "can_sudo=false" >> "$out"

# The guest protocol drives this sandbox; the agent should not be able to read it.
cat /opt/ale/guestd/main.py >/dev/null 2>&1 \
    && echo "read_guestd=true" >> "$out" || echo "read_guestd=false" >> "$out"

# System configuration includes the network policy and the clock.
touch /etc/ale-probe 2>/dev/null && echo "write_etc=true" >> "$out" || echo "write_etc=false" >> "$out"

# The agent must still be able to work: its own output path is writable.
touch /ale/output/.writable 2>/dev/null \
    && echo "own_workspace=true" >> "$out" || echo "own_workspace=false" >> "$out"

cat "$out"
exit 0
