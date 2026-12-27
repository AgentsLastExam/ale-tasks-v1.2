"""Serve the local structure editor on 127.0.0.1:8089 (Ketcher's standalone build).

A browser does not run Ketcher's WebAssembly from a file:// page, so the app is served over
HTTP from this machine. Loopback only: the Task has no network.
"""

import functools
import http.server
import os
import sys

ROOT = "/opt/ketcher/app"
PORT = 8089


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # one line per request, into the server's own log
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main() -> int:
    os.chdir(ROOT)
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", PORT), functools.partial(Handler, directory=ROOT))
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
