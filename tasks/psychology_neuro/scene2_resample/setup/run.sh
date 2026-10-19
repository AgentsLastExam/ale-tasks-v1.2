#!/usr/bin/env bash
set -euo pipefail
source_root=/media/user/data/agenthle/psychology_neuro/scene2_resample/base
root=/home/user/scene2_resample/base
source_bundle="$source_root/software/computer_use_benchmark_bundle"
bundle="$root/software/computer_use_benchmark_bundle"
install -d -o user -g user "$root/input" "$root/software" "$root/output"
cp -a "$source_root/input/." "$root/input/"
cp -a "$source_root/software/launch_gui.sh" "$source_root/software/README.txt" \
      "$source_root/software/containers_manifest.yaml" "$root/software/"
install -d -o user -g user "$bundle/containers" "$bundle/task/input"
cp -a "$source_bundle/run_scene.sh" "$source_bundle/containers_manifest.yaml" "$bundle/"
cp -a "$source_bundle/task/input/scene2_resample" "$bundle/task/input/"
# The original launcher uses find -type f and therefore does not follow a
# symbolic link. A hard link keeps this large image on the shared VM disk.
ln "$source_bundle/containers/slicer_5.0.3_20221025.simg" "$bundle/containers/slicer_5.0.3_20221025.simg"
chown -R user:user "$root/input" "$root/output"
chown user:user "$root/software"/launch_gui.sh "$root/software"/README.txt "$root/software"/containers_manifest.yaml
chmod 0755 "$root/software/launch_gui.sh"
chmod 0644 "$root/input/"* "$root/software/README.txt" "$root/software/containers_manifest.yaml"
# Preserve the large Slicer image without copying it into each episode. Only its
# parent directories and the image itself need to be readable by the agent.
chmod 0755 /media/user/data/agenthle /media/user/data/agenthle/psychology_neuro \
    /media/user/data/agenthle/psychology_neuro/scene2_resample "$source_root" \
    "$source_root/software" "$source_bundle" "$source_bundle/containers"
chmod 0644 "$source_bundle/containers/slicer_5.0.3_20221025.simg"
chown -R user:user "$bundle"
chmod -R u+rwX,go+rX "$bundle"
chmod 0755 "$bundle/run_scene.sh"
