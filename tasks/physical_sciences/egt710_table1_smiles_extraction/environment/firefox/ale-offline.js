// Default preferences (not locked) for this Task's Firefox; see the Task's Dockerfile.
// The content-process fork server cannot start tabs under the container's seccomp profile
// (every tab crashed), so content processes are started directly.
pref("dom.ipc.forkserver.enable", false);
