/*
 * Draft reconstruction of the VM's export_ready.so interposer for x86-64
 * System V. Ardour's C++ method returns a non-trivial shared pointer: its
 * return storage is passed before the Session pointer. Forward both opaque
 * pointers unchanged and preserve the callee's return value.
 */
#include <dlfcn.h>
#include <stdlib.h>
#include <unistd.h>

static const char symbol[] = "_ZN6ARDOUR7Session18get_export_handlerEv";

void *export_ready(void *result, void *session)
    __asm__("_ZN6ARDOUR7Session18get_export_handlerEv");

void *export_ready(void *result, void *session) {
    typedef void *(*next_function)(void *, void *);
    next_function next = (next_function)dlsym(RTLD_NEXT, symbol);
    if (!next) {
        exit(70);
    }

    static int initialized = 0;
    if (!initialized) {
        initialized = 1;
        sleep(6);
    }
    return next(result, session);
}
