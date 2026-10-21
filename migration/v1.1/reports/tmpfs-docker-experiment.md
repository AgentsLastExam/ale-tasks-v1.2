# Temporary Docker storage experiment

On 2026-10-20, an isolated Docker 29.1.3 daemon and containerd were started
with data and their primary sockets in a dedicated tmpfs directory, with the
Docker bridge and firewall changes disabled. A `FROM scratch` image containing
local static BusyBox completed a `RUN` step and a separate `docker run` with
networking disabled. Docker reported AppArmor and the default seccomp profile
enabled. The dedicated service slice was limited to one CPU and 768 MiB; its
reported memory peak was approximately 80 MiB. The temporary data directory used
approximately 6.7 MiB. This was a legacy-builder smoke test, not a task build.

The installed buildx plugin also produced the expected output for a small
BuildKit bind-mount step. However, that experiment supplied the wrong cgroup
parent, so the build process's resource limits were not established. Containerd
shim logs also showed a temporary short socket in `/run/containerd/s/`, outside
the dedicated directory. The BuildKit experiment was stopped and does not
qualify this setup for task builds. Both experiments' dedicated services and
temporary directories were cleaned up.

Task images that use BuildKit mounts still need a build environment whose
resource and storage isolation can be verified. These tests establish neither
network access during a build nor task runtime or scorer equivalence.
