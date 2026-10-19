#!/usr/bin/env bash
set -euo pipefail
root=/home/user/cailian_road_highway_alignment_2/base
install -d -o user -g user "$root" "$root/output"
cp -a assets/input assets/software "$root/"
chown -R user:user "$root"
runuser -u user -- python3 "$root/software/prepare_runtime.py" "$root/software"
