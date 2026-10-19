#!/usr/bin/env bash
set -euo pipefail
root=/home/user/openroad_sky130_ibex_pnr_signoff/base
install -d -o user -g user "$root" "$root/output"
cp -a assets/input assets/software "$root/"
chown -R user:user "$root"
python3 - "$root/input/starter_project" <<'PYSETUP'
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
spec = root / 'SPEC.md'
old = ('All physical targets above must remain satisfied with a different OpenROAD '
       'global-placement random seed (`GPL_RANDOM_SEED`, `YOSYS_SEED`, `OPENROAD_SEED`).')
new = ('All physical targets above must remain satisfied with a different tool random seed. '
       'The pinned OpenROAD-flow-scripts version exposes the routing seed as `OR_SEED`.')
text = spec.read_text()
if old in text:
    spec.write_text(text.replace(old, new))
elif new not in text:
    raise RuntimeError('OpenROAD seed contract not found in SPEC.md')
config = root / 'flow/designs/sky130hd/ibex/config.mk'
text = config.read_text()
text = re.sub(r'(?m)^# This file is the one artifact.*\n(?:#.*\n|\n)*?(?=export DESIGN_NICKNAME)', '', text)
text = re.sub(r'(?m)^# (?:NOTE: Starter values|STARTER \().*\n', '', text)
text = re.sub(r'(?m)[ \t]+# STARTER.*$', '', text)
config.write_text(text)
PYSETUP
chown user:user "$root/input/starter_project/SPEC.md" "$root/input/starter_project/flow/designs/sky130hd/ibex/config.mk"
