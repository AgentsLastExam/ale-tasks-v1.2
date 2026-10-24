#!/usr/bin/env bash
set -euo pipefail
source_root=/media/user/data/agenthle/psychology_neuro/scene2_resample/base
asset_root="${ALE_STAGE_DIR:?}/assets"
root=/home/user/scene2_resample/base
source_bundle="$source_root/software/computer_use_benchmark_bundle"
bundle="$root/software/computer_use_benchmark_bundle"
install -d -o user -g user "$root/input" "$root/software" "$root/output"
cp -a "$asset_root/input/." "$root/input/"
cp -a "$source_root/software/launch_gui.sh" "$source_root/software/README.txt" \
      "$source_root/software/containers_manifest.yaml" "$root/software/"
install -d -o user -g user "$bundle/containers" "$bundle/task/input"
cp -a "$source_bundle/run_scene.sh" "$source_bundle/containers_manifest.yaml" "$bundle/"
cp -a "$asset_root/software/computer_use_benchmark_bundle/task/input/scene2_resample" "$bundle/task/input/"
# The launcher requires a regular file. A reflink avoids duplicating data where
# supported while keeping the episode's writable image independent of the source.
cp --remove-destination --reflink=auto "$source_bundle/containers/slicer_5.0.3_20221025.simg" "$bundle/containers/slicer_5.0.3_20221025.simg"
chown -R user:user "$root/input" "$root/output"
chown user:user "$root/software"/launch_gui.sh "$root/software"/README.txt "$root/software"/containers_manifest.yaml
chmod 0755 "$root/software/launch_gui.sh"
chmod 0644 "$root/input/"* "$root/software/README.txt" "$root/software/containers_manifest.yaml"
chown -R user:user "$bundle"
chmod -R u+rwX,go+rX "$bundle"
chmod 0755 "$bundle/run_scene.sh"
# The seven staged inputs in this task's draft are non-executable data files.
# Normalize their permissions to match the original VM copy after setup.
chmod 0755 "$bundle/task/input/scene2_resample"
find "$bundle/task/input/scene2_resample" -type f -exec chmod 0644 {} +
