"""Rasterize a size-limited in-memory document without a base URI or browser."""

import sys

import gi

gi.require_version('Rsvg', '2.0')
from gi.repository import GLib, Rsvg


def main():
    width, height = map(int, sys.argv[1:])
    try:
        document = Rsvg.Handle.new_from_data(sys.stdin.buffer.read())
        if document.props.width != width or document.props.height != height:
            sys.exit(2)
        surface = document.get_pixbuf()
        if not surface:
            sys.exit(2)
    except GLib.Error:
        sys.exit(2)
    sys.stdout.buffer.write(surface.save_to_bufferv('png', [], [])[1])


if __name__ == '__main__':
    main()
