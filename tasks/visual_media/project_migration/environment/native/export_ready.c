#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <unistd.h>

#ifndef EXPORT_READY_SECONDS
#define EXPORT_READY_SECONDS 6
#endif

void export_ready(void *result, void *session)
    __asm__("_ZN6ARDOUR7Session18get_export_handlerEv");

void export_ready(void *result, void *session) {
    typedef void (*next_function)(void *, void *);
    next_function next = (next_function)dlsym(RTLD_NEXT, "_ZN6ARDOUR7Session18get_export_handlerEv");
    if (!next) {
        exit(70);
    }
    static int initialized = 0;
    if (!initialized) {
        initialized = 1;
        sleep(EXPORT_READY_SECONDS);
    }
    next(result, session);
}
