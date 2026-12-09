#!/usr/bin/env bash
# Write the Task's software/bin wrappers, as v1.1's install_software.sh wrote them at start():
# each sets the runtime's MPI prefix and library path, then runs the program.
# usage: write_wrappers.sh <software/bin directory>
set -euo pipefail
bin=$1
env=/opt/qe-bgw-6.7.0-4.0/envs/qe-bgw
bgw=/opt/qe-bgw-6.7.0-4.0/src/BerkeleyGW-4.0
mkdir -p "$bin"
wrap() {  # name target
  cat > "$bin/$1" <<W
#!/usr/bin/env bash
set -euo pipefail
export OMPI_MCA_btl="^openib"
export OPAL_PREFIX="$env"
export LD_LIBRARY_PATH="$env/lib:\${LD_LIBRARY_PATH:-}"
exec "$2" "\$@"
W
  chmod 0755 "$bin/$1"
}
for tool in pw.x pw2bgw.x bands.x mpirun; do wrap "$tool" "$env/bin/$tool"; done
for tool in epsilon.cplx.x sigma.cplx.x kernel.cplx.x absorption.cplx.x inteqp.cplx.x kgrid.x \
    degeneracy_check.x wfn_rho_vxc_info.x; do
  wrap "$tool" "$(readlink -f "$bgw/bin/$tool")"
done
# v1.1's python wrapper ran the runtime's package-less Python 3.11; this one is the machine's.
ln -sfn /usr/local/bin/python "$bin/python"
