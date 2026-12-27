#!/usr/bin/env bash
# Calibration case: put a real run's collected delivery back in place. assets/delivery.tar.xz holds
# it as one xz-compressed tar of regular files named by their absolute paths (every file checked
# byte for byte against the run's own sha256 when it was packed); a file whose content an earlier
# one has is stored as a hard link to it, and made a separate file again here.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/output
xz -dc "$here/assets/delivery.tar.xz" | tar -x -C /
find "$out" -type f -links +1 -print0 | while IFS= read -r -d '' f; do
  cp -p "$f" "$f.unlinked" && mv -f "$f.unlinked" "$f"
done
