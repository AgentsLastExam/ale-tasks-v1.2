#!/usr/bin/env bash
# Calibration case plugin_state_link_parent_is_file: oracle.py solution migrates the project, then a
# plugin state directory is added whose state names <sub/FluidR3_GM.sf2> while sub is a regular file.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/oracle.py" solution
state=/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/output/migrated_project/plugins/0/state0
mkdir -p "$state"
printf 'a regular file where the reference needs a directory\n' > "$state/sub"
printf '@prefix state: <http://lv2plug.in/ns/ext/state#> .\n\n<>\n\t<urn:private:r08:fluid-dynamic:sf2file> <sub/FluidR3_GM.sf2> .\n' > "$state/state.ttl"
