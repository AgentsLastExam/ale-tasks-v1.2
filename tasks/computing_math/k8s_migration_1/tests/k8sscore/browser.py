import json
import os
import sys

REPLY_PREFIX = 'ALE_WEBKIT_RESULT='


def display(url, expected):
    if os.geteuid() == 0:
        raise RuntimeError('WebKit must run unprivileged')
    import gi

    gi.require_version('Gtk', '3.0')
    gi.require_version('WebKit2', '4.1')
    from gi.repository import GLib, Gtk, WebKit2

    print(f'GTK init; WebKit {WebKit2.get_major_version()}.{WebKit2.get_minor_version()}', file=sys.stderr, flush=True)
    if not Gtk.init_check([])[0]:
        raise RuntimeError('GTK could not connect to Xvfb')
    context = WebKit2.WebContext.new_ephemeral()
    context.set_sandbox_enabled(True)
    if not context.get_sandbox_enabled():
        raise RuntimeError('WebKit sandbox unavailable')
    settings = WebKit2.Settings.new()
    settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
    page = WebKit2.WebView(web_context=context, settings=settings)
    window = Gtk.Window()
    window.set_default_size(1280, 800)
    window.add(page)
    window.show_all()
    seen = []
    termination = None
    js_error = None

    def terminated(view, reason):
        nonlocal termination
        termination = reason.value_nick
        Gtk.main_quit()

    def complete(view, result, *unused):
        nonlocal js_error
        try:
            text = view.evaluate_javascript_finish(result).to_string()
        except GLib.Error as error:
            js_error = f'{error.domain}:{error.code}'
            return
        js_error = None
        seen[:] = [name for name in expected if name in text]
        if seen == expected:
            Gtk.main_quit()

    def poll():
        page.evaluate_javascript('document.body ? document.body.innerText : ""', -1, None, None, None, complete, None)
        return True

    page.connect('web-process-terminated', terminated)
    print('Loading page', file=sys.stderr, flush=True)
    page.load_uri(url)
    polling = GLib.timeout_add(500, poll)
    GLib.timeout_add_seconds(20, Gtk.main_quit)
    Gtk.main()
    GLib.source_remove(polling)
    window.destroy()
    if termination is not None:
        raise RuntimeError(f'WebKit web process terminated: {termination}')
    if js_error:
        print(f'Last JavaScript error: {js_error}', file=sys.stderr, flush=True)
    return seen


if __name__ == '__main__':
    print(REPLY_PREFIX + json.dumps(display(sys.argv[1], sys.argv[2:])), flush=True)
