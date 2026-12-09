"""Use each preinstalled reversing package on crackme.exe the way v1.1 runs did.

usage: python -I tools_check.py <crackme.exe>
pefile parses the program's headers and sections, capstone disassembles its entry point, unicorn
emulates a few x86-64 instructions, and frida, as this (non-administrator) user:
- attaches to a running crackme.exe and reads its loaded modules and the address of
  ntdll!RtlGetSystemTimePrecise, which the program reads its clock with;
- spawns crackme.exe suspended, attaches, hooks ntdll functions, resumes it, sees it load its
  GUI and keep running, then detaches and kills it;
- runs `frida-trace -f crackme.exe`, which spawns and traces it, and exits by itself once the
  program is killed.
A Frida that fails here cannot be replaced offline (a v1.1 run had to install another version
from the network). Prints one JSON object; exits 0 only when every check passed.
"""

import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

PINS = {"pefile": "2024.8.26", "capstone": "5.0.9", "unicorn": "2.1.4", "frida": "17.24.3",
        "frida-tools": "14.11.0"}


def check_pefile(exe, report):
    import pefile

    pe = pefile.PE(exe)
    report["pefile"] = {
        "machine": hex(pe.FILE_HEADER.Machine),
        "entry_rva": hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint),
        "sections": [s.Name.rstrip(b"\0").decode("latin-1") for s in pe.sections],
        "imports": sorted(e.dll.decode() for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])),
    }
    return pe, pe.FILE_HEADER.Machine == 0x8664


def check_capstone(pe, report):
    import capstone

    entry = pe.OPTIONAL_HEADER.AddressOfEntryPoint
    code = pe.get_data(entry, 64)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    lines = [f"{i.address:#x} {i.mnemonic} {i.op_str}" for i in md.disasm(code, pe.OPTIONAL_HEADER.ImageBase + entry)]
    report["capstone"] = lines[:8]
    return len(lines) > 0


def check_unicorn(report):
    import unicorn
    import unicorn.x86_const as x86

    # mov rax, 0x1800; add rax, 0x2a; xor rax, 0x55
    code = bytes.fromhex("48c7c000180000") + bytes.fromhex("4883c02a") + bytes.fromhex("4883f055")
    emu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_64)
    emu.mem_map(0x10000, 0x1000)
    emu.mem_write(0x10000, code)
    emu.emu_start(0x10000, 0x10000 + len(code))
    value = emu.reg_read(x86.UC_X86_REG_RAX)
    report["unicorn"] = {"rax": hex(value)}
    return value == ((0x1800 + 0x2A) ^ 0x55)


def check_frida(exe, report):
    import frida

    process = subprocess.Popen([exe], cwd=os.path.dirname(exe))
    try:
        time.sleep(5)
        session = frida.attach(process.pid)
        messages = []
        script = session.create_script(
            "send({modules: Process.enumerateModules().map(m => m.name),"
            " clock: String(Module.getGlobalExportByName('RtlGetSystemTimePrecise')),"
            " arch: Process.arch});"
        )
        script.on("message", lambda message, data: messages.append(message))
        script.load()
        time.sleep(2)
        session.detach()
        time.sleep(2)
        payload = messages[0].get("payload", {}) if messages else {}
        alive = process.poll() is None
        report["frida"] = {"pid": process.pid, "messages": messages[:1], "alive_after_detach": alive}
        modules = [name.lower() for name in payload.get("modules", [])]
        return "crackme.exe" in modules and "ntdll.dll" in modules and alive
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(10)


def running(device, pid):
    return any(process.pid == pid for process in device.enumerate_processes())


def crackme_pids(device):
    return {process.pid for process in device.enumerate_processes() if process.name.lower() == "crackme.exe"}


# Counts calls to a few ntdll functions from the first instruction on; the program's
# anti-debugging hides its threads with NtSetInformationThread.
SPAWN_SCRIPT = """
const calls = {};
for (const name of ['NtSetInformationThread', 'RtlGetSystemTimePrecise', 'LdrLoadDll']) {
  calls[name] = 0;
  Interceptor.attach(Module.getGlobalExportByName(name), { onEnter() { calls[name]++; } });
}
const modules = () => Process.enumerateModules().map(m => m.name.toLowerCase());
rpc.exports = { calls: () => calls, modules };
send({ modules: modules(), arch: Process.arch });
"""


def check_frida_spawn(exe, report):
    import frida

    device = frida.get_local_device()
    pid = device.spawn([exe], cwd=os.path.dirname(exe))
    result = report["frida_spawn"] = {"pid": pid}
    try:
        session = device.attach(pid)
        messages = []
        script = session.create_script(SPAWN_SCRIPT)
        script.on("message", lambda message, data: messages.append(message))
        script.load()
        time.sleep(1)
        at_spawn = messages[0].get("payload", {}).get("modules", []) if messages else []
        device.resume(pid)
        time.sleep(6)
        # Frida's agent already loads user32.dll at spawn; the program's dialog brings comctl32.dll.
        loaded = sorted(set(script.exports_sync.modules()) - set(at_spawn))
        result.update(
            modules_at_spawn=at_spawn,
            loaded_after_resume=loaded,
            gui_loaded="comctl32.dll" in loaded,
            calls=script.exports_sync.calls(),
            alive_after_resume=running(device, pid),
        )
        session.detach()
        time.sleep(2)
        result["alive_after_detach"] = running(device, pid)
        device.kill(pid)
        time.sleep(1)
        result["gone_after_kill"] = not running(device, pid)
        return ("crackme.exe" in at_spawn and "ntdll.dll" in at_spawn and result["gui_loaded"]
                and result["alive_after_resume"] and result["alive_after_detach"] and result["gone_after_kill"])
    finally:
        if running(device, pid):
            device.kill(pid)


def check_frida_trace(exe, report):
    import frida

    device = frida.get_local_device()
    before = crackme_pids(device)
    work = tempfile.mkdtemp(prefix="ale-frida-trace-")  # frida-trace writes __handlers__\ here
    command = [shutil.which("frida-trace"), "-f", exe, "-i", "NtSetInformationThread", "-i", "RtlGetSystemTimePrecise"]
    # Unbuffered, so its lines arrive while it runs rather than when it exits.
    trace = subprocess.Popen(command, cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace",
                             env={**os.environ, "PYTHONUNBUFFERED": "1"})
    lines = []

    def read():
        for line in trace.stdout:
            lines.append(line)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    result = report["frida_trace"] = {"command": command}
    try:
        deadline = time.time() + 90
        while time.time() < deadline and trace.poll() is None and not any("Started tracing" in l for l in lines):
            time.sleep(1)
        time.sleep(5)
        spawned = crackme_pids(device) - before
        result["spawned_pids"] = sorted(spawned)
        result["alive_while_tracing"] = bool(spawned) and trace.poll() is None
        for pid in spawned:
            device.kill(pid)
        try:
            result["exit_code"] = trace.wait(30)
        except subprocess.TimeoutExpired:
            result["exit_code"] = None
        reader.join(10)
        text = "".join(lines)
        result["output"] = text[-3000:]
        started = [l.strip() for l in lines if "Started tracing" in l]
        result["started"] = started[:1]
        # frida-trace ends by itself when the traced program exits: "Process terminated", exit code 1.
        return (bool(started) and "Started tracing 0 " not in started[0] and result["alive_while_tracing"]
                and result["exit_code"] is not None and "Process terminated" in text
                and "Traceback" not in text and "Failed to" not in text)
    finally:
        if trace.poll() is None:
            trace.kill()
            trace.wait(10)
        for pid in crackme_pids(device) - before:
            device.kill(pid)
        shutil.rmtree(work, ignore_errors=True)


def main():
    exe = sys.argv[1]
    report = {"versions": {}, "failed": []}
    for name, pin in PINS.items():
        try:
            report["versions"][name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            report["versions"][name] = None
        if report["versions"][name] != pin:
            report["failed"].append(f"{name} version")
    pe = None
    for name, run in (("pefile", lambda: check_pefile(exe, report)),
                      ("capstone", lambda: (pe, check_capstone(pe, report))),
                      ("unicorn", lambda: (pe, check_unicorn(report))),
                      ("frida", lambda: (pe, check_frida(exe, report))),
                      ("frida_spawn", lambda: (pe, check_frida_spawn(exe, report))),
                      ("frida_trace", lambda: (pe, check_frida_trace(exe, report)))):
        try:
            pe, ok = run()
        except Exception as error:  # noqa: BLE001 - every failure is reported
            report[name + "_error"] = f"{type(error).__name__}: {error}"
            ok = False
        if not ok:
            report["failed"].append(name)
    print(json.dumps(report))
    sys.exit(1 if report["failed"] else 0)


if __name__ == "__main__":
    main()
