"""Enter a UID and a key in crackme.exe's dialog, press its verify button and report the answer.

usage: python -I gui_check.py <crackme.exe> <uid> <key>
Starts the program, sets its two edit fields (lock number, lock password) with WM_SETTEXT,
clicks its verify button, and reads the dialog the program opens. While that dialog shows, the
screen is captured. Prints one JSON object, the screenshot as base64 PNG; exits 0 only when the
program shows its success message ("恭喜，成功解锁。", "unlocked") holding the key.
"""

import base64
import ctypes
import ctypes.wintypes as w
import io
import json
import os
import subprocess
import sys
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
ENUMPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
user32.EnumWindows.argtypes = [ENUMPROC, w.LPARAM]
user32.EnumChildWindows.argtypes = [w.HWND, ENUMPROC, w.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
user32.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [w.HWND]
user32.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT,
                                       ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_size_t
user32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
WM_SETTEXT, WM_GETTEXT, WM_GETTEXTLENGTH, WM_CLOSE, BM_CLICK = 0x0C, 0x0D, 0x0E, 0x10, 0xF5
SMTO_ABORTIFHUNG = 0x2
MAIN_TITLE = "王五安全智锁"
SUCCESS = "恭喜，成功解锁。"


def send(hwnd, message, wparam, lparam):
    result = ctypes.c_size_t()
    if not user32.SendMessageTimeoutW(hwnd, message, wparam, lparam, SMTO_ABORTIFHUNG, 5000,
                                      ctypes.byref(result)):
        raise RuntimeError(f"window {hwnd:#x} did not answer message {message:#x}")
    return result.value


def class_of(hwnd):
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buffer, 256)
    return buffer.value


def text_of(hwnd):
    length = send(hwnd, WM_GETTEXTLENGTH, 0, 0)
    buffer = ctypes.create_unicode_buffer(length + 1)
    send(hwnd, WM_GETTEXT, length + 1, ctypes.addressof(buffer))
    return buffer.value


def top_windows():
    found = []

    @ENUMPROC
    def each(hwnd, _):
        pid = w.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if user32.IsWindowVisible(hwnd):
            found.append((hwnd, pid.value))
        return True

    user32.EnumWindows(each, 0)
    return found


def children(hwnd):
    found = []

    @ENUMPROC
    def each(child, _):
        found.append(child)
        return True

    user32.EnumChildWindows(hwnd, each, 0)
    return [(child, class_of(child), text_of(child)) for child in found]


def screenshot():
    from PIL import ImageGrab

    image = ImageGrab.grab(all_screens=True)
    data = io.BytesIO()
    image.save(data, format="PNG")
    return base64.b64encode(data.getvalue()).decode("ascii")


def main():
    exe, uid, key = sys.argv[1], sys.argv[2], sys.argv[3]
    report = {"exe": exe, "uid": uid, "key": key, "accepted": False}
    process = subprocess.Popen([exe], cwd=os.path.dirname(exe))
    report["pid"] = process.pid
    try:
        main_window = None
        deadline = time.time() + 90
        while main_window is None and time.time() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"crackme.exe exited with {process.returncode}")
            for hwnd, pid in top_windows():
                if pid == process.pid and class_of(hwnd) == "#32770" and MAIN_TITLE in text_of(hwnd):
                    main_window = hwnd
            time.sleep(0.5)
        if main_window is None:
            raise RuntimeError("crackme.exe opened no dialog within 90 s")
        report["main_title"] = text_of(main_window)
        controls = children(main_window)
        edits = [hwnd for hwnd, cls, _ in controls if cls == "Edit"]
        buttons = [hwnd for hwnd, cls, text in controls if cls == "Button" and text.replace(" ", "") == "验证"]
        report["controls"] = [[cls, text] for _, cls, text in controls]
        if len(edits) != 2 or len(buttons) != 1:
            raise RuntimeError("the dialog does not have two edit fields and one verify button")
        for hwnd, value in zip(edits, (uid, key)):
            buffer = ctypes.create_unicode_buffer(value)
            send(hwnd, WM_SETTEXT, 0, ctypes.addressof(buffer))
        report["typed"] = [text_of(hwnd) for hwnd in edits]
        before = {hwnd for hwnd, _ in top_windows()}
        user32.PostMessageW(buttons[0], BM_CLICK, 0, 0)
        answer = None
        deadline = time.time() + 30
        while answer is None and time.time() < deadline:
            time.sleep(0.5)
            for hwnd, pid in top_windows():
                if pid == process.pid and hwnd not in before and class_of(hwnd) == "#32770":
                    answer = hwnd
        if answer is None:
            raise RuntimeError("the program answered with no dialog within 30 s")
        time.sleep(1)
        texts = [text for _, cls, text in children(answer) if cls == "Static" and text]
        report["answer_title"] = text_of(answer)
        report["answer_text"] = texts
        message = "\n".join(texts)
        report["accepted"] = SUCCESS in message and key.lower() in message.lower()
        try:
            report["screenshot_png_base64"] = screenshot()
        except Exception as error:  # noqa: BLE001 - the answer is read either way
            report["screenshot_error"] = f"{type(error).__name__}: {error}"
        user32.PostMessageW(answer, WM_CLOSE, 0, 0)
        time.sleep(1)
        user32.PostMessageW(main_window, WM_CLOSE, 0, 0)
        time.sleep(2)
    except Exception as error:  # noqa: BLE001 - reported, and the exit code says it failed
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(10)
        report["exit_code"] = process.returncode
    print(json.dumps(report))
    sys.exit(0 if report["accepted"] else 1)


if __name__ == "__main__":
    main()
