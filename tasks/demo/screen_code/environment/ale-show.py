"""Show an image read from standard input, full screen, and keep showing it.

Reads bytes rather than a path on purpose: there is then no file for the viewer to watch
and none for the agent to open. The only copy on disk is root's, and this process is
handed the pixels through a pipe.
"""

import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, Gtk  # noqa: E402

loader = GdkPixbuf.PixbufLoader()
loader.write(sys.stdin.buffer.read())
loader.close()

window = Gtk.Window()
window.set_decorated(False)
window.fullscreen()
window.add(Gtk.Image.new_from_pixbuf(loader.get_pixbuf()))
window.connect("destroy", Gtk.main_quit)
window.show_all()
Gtk.main()
