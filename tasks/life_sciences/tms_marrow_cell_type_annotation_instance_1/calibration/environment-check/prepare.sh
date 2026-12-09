#!/usr/bin/env bash
# The reference labels are in place (assets/files); check.sh deletes them if the image is not as
# decided, so this case earns 1 only on a correct image.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
bash "$here/check.sh"
