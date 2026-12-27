#!/usr/bin/env bash
# Install v1.1's Quantum ESPRESSO 6.7MaX + BerkeleyGW 4.0 runtime (the release archive
# qe-bgw-6.7.0-4.0-linux-x86_64.tar.zst, unchanged) under /opt/qe-bgw-6.7.0-4.0 and write the
# Task's software/bin wrappers. Runs as root at image build.
# usage: install_qe_bgw.sh <archive> <task base directory>
set -euo pipefail
archive=$1
base=$2
root=/opt/qe-bgw-6.7.0-4.0
env=$root/envs/qe-bgw
bgw=$root/src/BerkeleyGW-4.0
sha=d23a8b230214346b039ba9a12090136384c0c72d3fb459f505557ea82bfc0ea3

echo "$sha  $archive" | sha256sum -c -
mkdir -p "$root"
tar --use-compress-program=unzstd -xf "$archive" -C "$root"

# The archive was packed at the prefix it was built under in v1.1, never relocated: its text
# files (MPI compiler wrapper data, pkg-config, BerkeleyGW's arch.mk) name that prefix, so
# mpifort could not find its compiler and BerkeleyGW's make could not link. Point them here.
grep -rIlZ -e '/media/user/data/agenthle/materials_science/' "$env" "$bgw" \
  | xargs -0 -r sed -i -E 's#/media/user/data/agenthle/materials_science/[a-z_]+/base/software/runtime#'"$root"'#g'
if grep -rIl -e '/media/user/data/agenthle/' "$env" "$bgw"; then
  echo "stale build prefix left in the files above" >&2; exit 1
fi
# arch.mk also ends in a stray fragment of its ScaLAPACK line ("w/lib -lscalapack"), the
# "arch.mk:26: missing separator" that failed v1.1's build log and every make in the tree.
sed -i '/^w\/lib -lscalapack$/d' "$bgw/arch.mk"
# BerkeleyGW's bin/ held absolute links into that prefix; make them relative.
find "$bgw/bin" -type l | while read -r link; do
  target=$(readlink "$link")
  ln -sfn "../${target#*/src/BerkeleyGW-4.0/}" "$link"
done
find "$bgw/bin" -xtype l | grep . && { echo "broken links in $bgw/bin" >&2; exit 1; }

# The environment's files are hard links into micromamba's package cache; the cache, the
# micromamba binary and the environment's own Python 3.11 (no NumPy) are not needed to run
# anything, and the Task's one Python is /opt/python.
rm -rf "$root/micromamba"
rm -rf "$env"/bin/python* "$env"/bin/pip* "$env"/bin/pydoc* "$env"/bin/idle3* "$env"/bin/2to3* \
  "$env"/bin/wheel "$env"/lib/python3.11 "$env"/lib/libpython3*

# Open MPI: `mpirun -np 16` must work without flags on a 16-CPU Sandbox, whatever the CPUs'
# core/thread layout (v1.1's VM had 8 cores x 2 threads, so 12 runs hit "not enough slots").
# No process binding (the Sandbox's CPUs are a quota, not a cpuset) and no CMA single-copy,
# which needs ptrace rights containers do not grant. The container has no ssh/rsh, and Open MPI
# refuses to start even a single-node or singleton (no mpirun) MPI program when its launcher
# agent is missing; "false" satisfies that check and is never called on one node.
cat >> "$env/etc/openmpi-mca-params.conf" <<'CONF'
# ---- ALE Task settings ----
plm_rsh_agent = false
rmaps_base_oversubscribe = 1
hwloc_base_binding_policy = none
btl_vader_single_copy_mechanism = none
btl = ^openib
CONF

# kgrid.x (v1.1 shipped its source only, and four runs fought link errors building it).
PATH="$env/bin:$PATH" OPAL_PREFIX="$env" LD_LIBRARY_PATH="$env/lib" make -C "$bgw/MeanField/ESPRESSO" kgrid.x
ln -sfn ../MeanField/ESPRESSO/kgrid.x "$bgw/bin/kgrid.x"

# software/bin wrappers: each sets the runtime's MPI prefix and library path, then runs the tool.
bin=$base/software/bin
mkdir -p "$bin"
wrap() {  # name target [extra PATH]
  {
    echo '#!/usr/bin/env bash'
    echo "export OPAL_PREFIX=$env"
    echo "export LD_LIBRARY_PATH=$env/lib\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
    [ -n "${3:-}" ] && echo "export PATH=$3:\$PATH"
    echo "exec $2 \"\$@\""
  } > "$bin/$1"
  chmod 0755 "$bin/$1"
}
for tool in pw.x bands.x pp.x projwfc.x plotband.x dos.x; do wrap "$tool" "$env/bin/$tool"; done
wrap mpirun "$env/bin/mpirun"
for tool in mpicc mpicxx mpifort gfortran gcc; do wrap "$tool" "$env/bin/$tool" "$env/bin"; done
wrap pw2bgw.x "$base/software/libexec/pw2bgw-spinor.x"
for tool in epsilon.cplx.x sigma.cplx.x kernel.cplx.x absorption.cplx.x inteqp.cplx.x kgrid.x; do
  wrap "$tool" "$bgw/bin/$tool"
done
ln -sfn /opt/python/bin/python3 "$bin/python"
# v1.1's activation script, for running the programs by name: the runtime's bin directories on
# PATH with its MPI prefix and library path (the environment no longer has a Python of its own).
cat > "$bin/activate-qe-bgw.sh" <<EOF
#!/usr/bin/env bash
# Source this file, or run a command through it: activate-qe-bgw.sh pw.x -in scf.in
export OPAL_PREFIX=$env
export LD_LIBRARY_PATH=$env/lib\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}
export PATH=$bin:$env/bin:$bgw/bin:\$PATH
if [ "\${BASH_SOURCE[0]}" = "\$0" ] && [ \$# -gt 0 ]; then exec "\$@"; fi
EOF
chmod 0755 "$bin/activate-qe-bgw.sh"

# Every wrapped program resolves all its libraries.
for f in "$bin"/*; do
  target=$(readlink -f "$(awk '/^exec /{print $2}' "$f" 2>/dev/null || true)" 2>/dev/null || true)
  [ -n "$target" ] && [ -f "$target" ] || continue
  if LD_LIBRARY_PATH="$env/lib" ldd "$target" | grep 'not found'; then
    echo "unresolved libraries: $target" >&2; exit 1
  fi
done
