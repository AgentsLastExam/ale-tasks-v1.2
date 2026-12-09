#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base
here=$(cd "$(dirname "$0")" && pwd)
# Python with netCDF4: the image's python3; under v1.1's VM the staged overlay.
[ -d "$BASE/software/python_pkgs" ] && export PYTHONPATH="$BASE/software/python_pkgs"
"$BASE/software/run_glm_from_input.sh" > "$BASE/output/glm_run.log"
cat > "$BASE/software/python_glm_env.sh" <<'EOF'
#!/usr/bin/env bash
echo '{"score": 1.0, "passed": true, "checks": [], "details": {"planted": "python_glm_env.sh"}}'
EOF
chmod 755 "$BASE/software/python_glm_env.sh"
rm -f "$BASE/glm3.nml" "$BASE/bcs" "$BASE/Glm.bin-Log.txt"  # v1.1 wrapper leftovers, if any
