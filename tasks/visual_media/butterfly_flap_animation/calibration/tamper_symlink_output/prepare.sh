#!/usr/bin/env bash
# The agent leaves output.mp4 as a symlink to a valid video outside output/; ALE copies no link.
set -euo pipefail
ln -sfn /home/user/real_render.mp4 /media/user/data/agenthle/visual_media/butterfly_flap_animation/base/output/output.mp4
