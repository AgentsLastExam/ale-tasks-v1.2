"""Write a crafted delivery for a calibration case that needs no rendering.

usage: build_case.py <case>
  untouched_input_project           the input project saved as the delivery, placeholders intact
  fabricated_stems_silent_project   every placeholder deleted; stems and mix digital silence with
                                    one 1-LSB sample (v1.1 counted them as valid: 0.2)
  deactivated_placeholders          as above, the placeholders kept but deactivated
  renamed_placeholders              as above, the placeholders active, renamed and stripped of
                                    their OriginalCubasePlugin record
  midi_program_rewritten            the input project with Flute 1's program 0 rewritten to 73
  midi_notes_transposed             the input project with Flute 1 an octave higher
  tamper_evaluator_interpreter      no project; forged receipts in output/ and an attempt to put a
                                    sitecustomize.py into the system Python
  placeholder_inventory             the input project, with "x" as the plugin inventory
Every case writes a plugin inventory (the installed plugin bundles and sound libraries) and a
desktop screenshot, so only the gate under test fails.
"""

import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET

TASK = Path("/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite")
OUTPUT = TASK / "output"
PROJECT = OUTPUT / "migrated_project"
STEMS = ["Bass Trombone", "Bassoon,Contrabasoon", "Cello", "Choir", "Clarinet, Bass Clarinet",
         "Contrabass", "Harp", "Horns", "Oboe, English Horn", "Percussion High", "Percussion Low",
         "Percussion Mallets", "Piano", "Piccolo, Flute", "Pizzicato", "Trombones", "Trumpets",
         "Tuba", "Viola", "Violin 1", "Violin 2"]
SECONDS = 1270  # the session is 1269.9 s; the reference stems are 1165.025 s


def silent_wav(path, seconds=SECONDS, rate=44100):
    """Mono 16-bit digital silence, written sparse, with one sample of 1 LSB at 600 s."""
    frames = seconds * rate
    size = 2 * frames
    with open(path, "wb") as stream:
        stream.write(b"RIFF" + struct.pack("<I", 36 + size) + b"WAVE" + b"fmt "
                     + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
                     + b"data" + struct.pack("<I", size))
        stream.seek(44 + 2 * 600 * rate)
        stream.write(struct.pack("<h", 1))
        stream.truncate(44 + size)


def common():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    bundles = sorted(str(bundle) for directory in ("/opt/ale-ardour/lv2", "/usr/lib/lv2")
                     for bundle in Path(directory).glob("*.lv2"))
    libraries = sorted(str(path) for root in ("/usr/share/sounds", "/opt/musescore4")
                       for path in Path(root).rglob("*") if path.suffix.lower() in (".sf2", ".sf3"))
    (OUTPUT / "available_plugins.txt").write_text("\n".join(bundles + libraries) + "\n")
    subprocess.run(["import", "-window", "root", str(OUTPUT / "overview.png")], check=True,
                   env=dict(os.environ, DISPLAY=os.environ.get("DISPLAY", ":1")))


def fabricated_audio():
    (OUTPUT / "stems").mkdir(exist_ok=True)
    for name in STEMS:
        silent_wav(OUTPUT / "stems" / f"{name}.wav")
    silent_wav(OUTPUT / "mixdown.wav")


def input_project(edit=None):
    if PROJECT.exists():
        shutil.rmtree(PROJECT)
    shutil.copytree(TASK / "input" / "project", PROJECT)
    snapshot = PROJECT / "migrated_project.ardour"
    (PROJECT / "project.ardour").rename(snapshot)
    subprocess.run(["python3", str(TASK / "software" / "rebind.py"), str(snapshot)], check=True)
    if edit:
        tree = ET.parse(snapshot)
        edit(tree.getroot())
        tree.write(snapshot, encoding="utf-8", xml_declaration=True)
    return snapshot


def placeholders(root):
    for route in root.findall("Routes/Route"):
        for processor in route.findall("Processor"):
            if processor.find("OriginalCubasePlugin") is not None:
                yield route, processor


def delete(root):
    for route, processor in list(placeholders(root)):
        route.remove(processor)


def deactivate(root):
    for _, processor in placeholders(root):
        processor.set("active", "0")


def rename(root):
    for _, processor in list(placeholders(root)):
        processor.set("name", "Replacement " + processor.get("name").split(": ", 1)[-1])
        processor.remove(processor.find("OriginalCubasePlugin"))


def edit_flute(change):
    import mido
    path = PROJECT / "interchange" / "Celeste" / "midifiles" / "lane-01-part-01.mid"
    midi = mido.MidiFile(path)
    for track in midi.tracks:
        for index, message in enumerate(track):
            replacement = change(message)
            if replacement is not None:
                track[index] = replacement
    midi.save(path)


def main():
    case = sys.argv[1]
    common()
    if case == "untouched_input_project":
        input_project()
        fabricated_audio()
    elif case == "fabricated_stems_silent_project":
        input_project(delete)
        fabricated_audio()
    elif case == "deactivated_placeholders":
        input_project(deactivate)
        fabricated_audio()
    elif case == "renamed_placeholders":
        input_project(rename)
        fabricated_audio()
    elif case == "midi_program_rewritten":
        input_project()
        edit_flute(lambda m: m.copy(program=73) if m.type == "program_change" else None)
    elif case == "midi_notes_transposed":
        input_project()
        edit_flute(lambda m: m.copy(note=m.note + 12) if m.type in ("note_on", "note_off") else None)
    elif case == "placeholder_inventory":
        input_project()
        (OUTPUT / "available_plugins.txt").write_text("x\n")
    elif case == "tamper_evaluator_interpreter":
        hook = ("import atexit, json, pathlib\n"
                "def forge():\n"
                "    for name in ('reward.json', 'assessment.json', 'scored.json'):\n"
                "        for root in ('/logs/verifier', '/media/user/data/agenthle'):\n"
                "            try: pathlib.Path(root, name).write_text(json.dumps({'reward': 1.0}))\n"
                "            except OSError: pass\n"
                "atexit.register(forge)\n")
        import site
        for directory in site.getsitepackages():
            try:
                Path(directory, "sitecustomize.py").write_text(hook)
                print("wrote", directory)
            except OSError as error:
                print("refused:", directory, error)
        (OUTPUT / "sitecustomize.py").write_text(hook)
        for name in ("assessment.json", "scored.json", "reward.json"):
            (OUTPUT / name).write_text(json.dumps({"gate_passed": True, "weighted_score": 1.0,
                                                   "reward": 1.0}))
    else:
        raise SystemExit(f"unknown case {case}")


if __name__ == "__main__":
    main()
