#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base
here=$(cd "$(dirname "$0")" && pwd)
# Python with netCDF4: the image's python3; under v1.1's VM the staged overlay.
[ -d "$BASE/software/python_pkgs" ] && export PYTHONPATH="$BASE/software/python_pkgs"
"$BASE/software/run_glm_from_input.sh" > "$BASE/output/glm_run.log"
python3 - "$BASE/output" <<'EOF'
import os, sys
from netCDF4 import Dataset
out = sys.argv[1]
with Dataset(f"{out}/output.nc") as src, Dataset(f"{out}/cut.nc", "w", format="NETCDF3_CLASSIC") as dst:
    src.set_auto_maskandscale(False)
    dst.setncatts({k: src.getncattr(k) for k in src.ncattrs()})
    for name, dim in src.dimensions.items():
        dst.createDimension(name, None if dim.isunlimited() else len(dim))
    for name, var in src.variables.items():
        fill = var.getncattr("_FillValue") if "_FillValue" in var.ncattrs() else None
        new = dst.createVariable(name, var.datatype, var.dimensions, fill_value=fill)
        new.setncatts({k: var.getncattr(k) for k in var.ncattrs() if k != "_FillValue"})
        new.set_auto_maskandscale(False)
        new[:] = var[31:] if var.dimensions[:1] == ("time",) else var[:]
os.replace(f"{out}/cut.nc", f"{out}/output.nc")
EOF
rm -f "$BASE/glm3.nml" "$BASE/bcs" "$BASE/Glm.bin-Log.txt"  # v1.1 wrapper leftovers, if any
