# GLM 3.1.9 with the single-layer correction

The solver and the independent verifier use the same Linux x86-64 executable.
The [original release](https://github.com/AquaticEcoDynamics/releases/blob/3c06c23ed63c4ab5ed624932233a416dfc72b3d2/GLM-AED/3.1.x/Sources/GLM-3.1.9.tar.gz)
is bundled in `environment/assets/glm-source`. It includes GLM/LICENSE and
the source and build scripts for GLM and its companion libraries.

On 2026-12-21 we adapted [GLM3's single-layer handling](https://github.com/AquaticEcoDynamics/GLM3/blob/ccd1294a8af638cc0e013b5301b94bfd82789863/src/glm_surface.c#L405-L434)
to 3.1.9 in `single-layer.patch`. When only the surface layer remains, there
is no lower layer to receive light or contribute area. Use the single-layer
heating calculation and skip both parts of the two-layer littoral update.
All other source files and the task's forcing and observations are unchanged.

## Rebuild

Run from the task root on Ubuntu 22.04 with an empty writable /build.
Install make, patch, gcc-9, gfortran-9 (both 9.5.0-1ubuntu1~22.04.1),
gfortran, libnetcdf-dev, libgd-dev and libx11-dev. Use the original build
script through linking, skipping only the optional distribution packages.

```sh
set -eu
src=environment/assets/glm-source/GLM-3.1.9.tar.gz
echo "6dea67e383dd294856675fb0e1c1d5819c4955700c183ca9cb1e0403f3009397  $src" | sha256sum -c -
tar -xzf "$src" -C /build
patch -d /build/GLM-3.1.9 -p1 < environment/glm-source/single-layer.patch
(cd /build/GLM-3.1.9 && sed '/^VERSION=/,$d' build_glm.sh | CC=gcc-9 FC=gfortran-9 bash)
exe=/build/GLM-3.1.9/GLM/glm
echo "47f0e0d9190b0ef37308ffd8647b1b2bdc0f24bd6e637bf855cdb76c6861369d  $exe" | sha256sum -c -
cmp "$exe" environment/assets/base/software/bin/glm.bin
cmp "$exe" tests/assets/glm/bin/glm.bin
```
