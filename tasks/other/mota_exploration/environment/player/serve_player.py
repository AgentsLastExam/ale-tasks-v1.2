"""Serve the local Flash player page on 127.0.0.1:8095: Ruffle 0.2.0 (web, self-hosted) and the game.

A browser does not run Ruffle's WebAssembly from a file:// page, so the page is served over HTTP
from this machine. /opt/mota-player holds index.html, ruffle/ (the release unpacked) and input,
a link to the task's input directory, so the page loads input/mota-24.swf itself. Loopback only:
the Task has no network.
"""

import functools
import http.server
import sys

ROOT = "/opt/mota-player"
PORT = 8095


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".wasm": "application/wasm", ".swf": "application/x-shockwave-flash"}

    def log_message(self, fmt, *args):  # one line per request, into the server's own log
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main() -> int:
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", PORT), functools.partial(Handler, directory=ROOT))
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
