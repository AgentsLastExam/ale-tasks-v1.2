// Build once as a stub library and once as its client to exercise the x86-64
// C++ hidden-return ABI and one-time delay of the preload interposer.
#include <chrono>
#include <cstdio>
#include <memory>

namespace ARDOUR {
struct ExportHandler {
    int value;
};
struct Session {
    int calls = 0;
    std::shared_ptr<ExportHandler> get_export_handler();
};
}

#ifdef BUILD_STUB
std::shared_ptr<ARDOUR::ExportHandler> ARDOUR::Session::get_export_handler() {
    return std::make_shared<ExportHandler>(ExportHandler{++calls});
}
#else
int main() {
    using Clock = std::chrono::steady_clock;
    ARDOUR::Session session;
    auto start = Clock::now();
    auto first = session.get_export_handler();
    auto middle = Clock::now();
    auto second = session.get_export_handler();
    auto end = Clock::now();
    double first_seconds = std::chrono::duration<double>(middle - start).count();
    double second_seconds = std::chrono::duration<double>(end - middle).count();
    if (!first || !second || first->value != 1 || second->value != 2 ||
        session.calls != 2 || first.use_count() != 1 || second.use_count() != 1 ||
        first_seconds < 5.5 || second_seconds > 3.0) {
        std::fprintf(stderr, "ABI/delay check failed: %.3f %.3f\n", first_seconds, second_seconds);
        return 1;
    }
    std::puts("First call delayed; second call immediate; both shared pointers valid");
}
#endif
