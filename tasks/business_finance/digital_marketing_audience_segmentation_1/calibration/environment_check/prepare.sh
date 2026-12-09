#!/usr/bin/env bash
set -euo pipefail
# ~/.cua-driver is the ALE Cua Driver's runtime state, created by the framework when the
# sandbox starts; it is not part of the image, whose /home/user the build leaves to user alone.
out=/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/output
fail() { echo "environment check failed: $*" >&2; rm -f "$out"/*; exit 0; }
[ "$(id -un)" = user ] || fail "not running as the agent user"
[ "$(readlink -f "$(command -v python3)")" = "$(readlink -f /opt/python/bin/python3)" ] || fail "python3 is not /opt/python"
versions=$(python3 -c 'import sys, pandas, pyarrow, yaml; assert sys.version_info[:2] == (3, 12); pandas.read_parquet(sys.argv[1]); print("Python", sys.version.split()[0], "pandas", pandas.__version__, "pyarrow", pyarrow.__version__, "PyYAML", yaml.__version__)' /media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/input/unified_profiles.parquet) || fail "libraries"
foreign=$( { find /home/user -path /home/user/.cua-driver -prune -o ! -user user -printf '%u %p\n' 2>/dev/null || true; } | head -5)
[ -z "$foreign" ] || fail "files under /home/user not owned by user: $foreign"
if command -v uv >/dev/null; then fail "uv is installed"; fi
if python3 -c 'import socket; socket.create_connection(("pypi.org", 443), timeout=5)' 2>/dev/null; then fail "the network is reachable"; fi
echo "environment ok: $versions; framework state: $(stat -c '%U %n' /home/user/.cua-driver 2>/dev/null || echo none)" >&2
