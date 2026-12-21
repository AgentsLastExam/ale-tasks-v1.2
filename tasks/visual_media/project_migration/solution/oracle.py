"""Reference migration of the Celeste project, done the way an agent would: inventory, Lua-driven
plugin replacement in Ardour, stems with the public native_audio helper, the mix with
ardour6-export, and a screenshot of Ardour's mixer on the desktop.

usage: oracle.py <variant>
  solution          Private Fluid Synth Dynamic + FluidR3 GM per route behind a Lua adapter that
                    maps the library's bank/program and CC1 onto General MIDI; ACE effects in
                    place of every active original effect (Horns' EQ set to the original's two
                    bands); flat EQs dropped.
  alt               FluidR3 copied into the project as a regular file; the master's
                    Compressor and C6 folded into one ACE Compressor; stems delivered as 44.1 kHz
                    16-bit mono at half gain, the mix as 44.1 kHz 24-bit.
  sf3               MuseScore 4's "MS Basic.sf3" in place of FluidR3, linked from the installed
                    library; the inventory written from the plugin and library directories.
  lazy              ACE Reasonable Synth on every instrument route, no adapter, with the effects.
  mixcopy           The solution's project and mix; every stem is a copy of the mix.
  nobus             The solution's instruments with no effects on the group and master buses.
  noop              The solution, with a unity-gain ACE Amplifier or a flat ACE EQ in place of the
                    reverbs and compressors of the group and master buses.
  lostsf            The solution, with FluidR3 copied to ~/soundfonts/Custom-Orchestra.sf2, outside
                    the project, and loaded from there; the delivery renders audibly here.
  hang              The solution, after its renders given a pass-through Lua DSP on the master
                    that stops returning once it has processed 300 s of audio.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

TASK = Path("/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite")
OUTPUT = TASK / "output"
PROJECT = OUTPUT / "migrated_project"
SOFTWARE = TASK / "software"
WORK = Path(tempfile.mkdtemp(prefix="oracle-", dir="/tmp"))
FLUIDR3 = "/usr/share/sounds/sf2/FluidR3_GM.sf2"
MS_BASIC = "/opt/musescore4/squashfs-root/share/mscore4portable-4.7/sound/MS Basic.sf3"
LIBRARY_ROOTS = ("/usr/share/sounds", "/opt/musescore4")
LV2_DIRS = ("/opt/ale-ardour/lv2", "/usr/local/lib/lv2", "/usr/lib/lv2")
DYNAMIC = "urn:private:r08:fluid-dynamic"
REASONABLE = "https://community.ardour.org/node/7596"
REVERB, COMPRESSOR, EQ = "urn:ardour:a-reverb", "urn:ardour:a-comp#stereo", "urn:ardour:a-eq"
AMPLIFIER = "ACE Amplifier"  # a Lua DSP that ships with Ardour; unity gain by default
STEMS = ["Bass Trombone", "Bassoon,Contrabasoon", "Cello", "Choir", "Clarinet, Bass Clarinet",
         "Contrabass", "Harp", "Horns", "Oboe, English Horn", "Percussion High", "Percussion Low",
         "Percussion Mallets", "Piano", "Piccolo, Flute", "Pizzicato", "Trombones", "Trumpets",
         "Tuba", "Viola", "Violin 1", "Violin 2"]
# General MIDI (bank, program) per instrument bus; the high percussion plays the drum kit.
GM = {"Violin 1": 40, "Violin 2": 40, "Viola": 41, "Cello": 42, "Contrabass": 43, "Pizzicato": 45,
      "Piccolo, Flute": 73, "Oboe, English Horn": 68, "Clarinet, Bass Clarinet": 71,
      "Bassoon,Contrabasoon": 70, "Trumpets": 56, "Horns": 60, "Trombones": 57,
      "Bass Trombone": 57, "Tuba": 58, "Percussion Mallets": 12, "Percussion High": (128, 0),
      "Percussion Low": 47, "Choir": 52, "Harp": 46, "Piano": 0}
# The active original effects: route -> replacements, in the original order. Horns' EQ has two
# active bells (429.5 Hz -6.3 dB Q 0.5, 2020 Hz +2.6 dB Q 1): ACE EQ's sections 1 and 2
# (parameters 2-7: frequency, gain, bandwidth in octaves).
HORNS_EQ = {2: 429.5, 3: -6.3, 4: 2.54, 5: 2020, 6: 2.6, 7: 1.39}
INSERT_EFFECTS = {"Horns": [(EQ, HORNS_EQ)], "Choir": [COMPRESSOR, REVERB], "Harp": [REVERB],
                  "Piano": [REVERB]}
BUS_EFFECTS = {"STRINGS": [REVERB], "WOODWINDS": [COMPRESSOR, REVERB],
               "BRASS": [COMPRESSOR, REVERB], "PERCUSSION": [], "Stereo Out": [COMPRESSOR, COMPRESSOR]}
# noop: plugins that leave the sound as it is, of the wrong kind for the originals.
NOOP_BUS_EFFECTS = {"STRINGS": [AMPLIFIER], "WOODWINDS": [EQ], "BRASS": [EQ, AMPLIFIER],
                    "PERCUSSION": [], "Stereo Out": [EQ, AMPLIFIER]}

HANG = r'''ardour {
	["type"]    = "dsp",
	name        = "Tail Guard",
	category    = "Utility",
	license     = "MIT",
	author      = "migration",
	description = [[Passes audio through; a defect makes it stop returning after 300 s of audio.]]
}

function dsp_ioconfig ()
	return { { audio_in = -1, audio_out = -1 }, }
end

local processed, limit = 0, 0

function dsp_init (rate)
	limit = 300 * rate
end

function dsp_run (ins, outs, n_samples)
	processed = processed + n_samples
	while processed > limit do end
	for c = 1, #outs do
		if ins[c] ~= outs[c] then
			ARDOUR.DSP.copy_vector (outs[c], ins[c], n_samples)
		end
	end
end
'''

ADAPTER = r'''ardour {
	["type"]    = "dsp",
	name        = "GM Program Adapter",
	category    = "Utility",
	license     = "MIT",
	author      = "migration",
	description = [[Plays the original library's MIDI on a General MIDI soundfont: the original bank/program messages are replaced by the chosen GM bank and program, and CC1 (the library's dynamics) is sent as CC11 (expression). The original events stay unchanged in the regions.]]
}

function dsp_ioconfig ()
	return { { midi_in = 1, midi_out = 1, audio_in = 0, audio_out = 0 }, }
end

function dsp_params ()
	return {
		{ ["type"] = "input", name = "Bank", min = 0, max = 16383, default = 0, integer = true },
		{ ["type"] = "input", name = "Program", min = 0, max = 127, default = 0, integer = true },
		{ ["type"] = "input", name = "CC1 as CC11", min = 0, max = 1, default = 1, toggled = true },
	}
end

local selected = {}

function dsp_init (rate)
	selected = {}
end

function dsp_run (_, _, n_samples)
	local ctrl = CtrlPorts:array ()
	local bank = math.floor (ctrl[1])
	local program = math.floor (ctrl[2])
	local cnt = 1
	local function tx (time, data)
		midiout[cnt] = {}
		midiout[cnt]["time"] = time
		midiout[cnt]["data"] = data
		cnt = cnt + 1
	end
	local function select (time, ch)
		if not selected[ch] then
			tx (time, { 0xb0 + ch, 0, bank >> 7 })
			tx (time, { 0xb0 + ch, 32, bank & 127 })
			tx (time, { 0xc0 + ch, program })
			selected[ch] = true
		end
	end
	for _, b in pairs (midiin) do
		local t = b["time"]
		local d = b["data"]
		if #d > 0 then
			local status = d[1] & 0xf0
			local ch = d[1] & 0x0f
			if status == 0xc0 or (status == 0xb0 and (d[2] == 0 or d[2] == 32)) then
				select (t, ch)
			elseif status == 0x90 or status == 0x80 then
				select (t, ch)
				tx (t, d)
			elseif status == 0xb0 and d[2] == 1 and ctrl[3] > 0 then
				tx (t, { d[1], 11, d[3] })
			else
				tx (t, d)
			end
		end
	end
end
'''

MIGRATE = r'''-- usage: luasession migrate.lua <session-dir> <snapshot> <plan.lua> <new-snapshot>
local plan = dofile(arg[3])
assert(load_session(arg[1], arg[2]), "load_session failed")
local function unknown_processors(route)
  local found, i = {}, 0
  while true do
    local p = route:nth_processor(i)
    if p:isnil() then break end
    if not p:to_unknownprocessor():isnil() then table.insert(found, p) end
    i = i + 1
  end
  return found
end
for route in Session:get_routes():iter() do
  local steps = plan[route:name()]
  if steps then
    for _, p in ipairs(unknown_processors(route)) do
      assert(route:remove_processor(p, nil, true) == 0, "remove " .. p:name())
    end
    for index, step in ipairs(steps) do
      local p
      if step.lua then
        p = ARDOUR.LuaAPI.new_luaproc(Session, step.lua)
      else
        p = ARDOUR.LuaAPI.new_plugin(Session, step.uri, ARDOUR.PluginType.LV2, "")
      end
      assert(not p:isnil(), "cannot create " .. (step.uri or step.lua))
      assert(route:add_processor_by_index(p, index - 1, nil, true) == 0, "add to " .. route:name())
      for param, value in pairs(step.params or {}) do
        ARDOUR.LuaAPI.set_processor_param(p, param, value)
      end
      if step.preset then
        local plugin = p:to_insert():plugin(0)
        local preset = plugin:preset_by_label(step.preset)
        assert(preset, "missing preset " .. step.preset)
        assert(plugin:load_preset(preset), "load preset " .. step.preset)
      end
    end
  end
end
-- let the instruments load their soundfonts before the state is saved (21 instruments take
-- 10-30 s to load an SF3 soundfont; saving while they load can crash Ardour)
ARDOUR.LuaAPI.usleep(60000000)
assert(Session:save_state(arg[4], false, false, false) == 0, "save failed")
Session:close()
print("MIGRATION_SAVED")
'''

LIST = r'''assert(load_session(arg[1], arg[2]))
local out = assert(io.open(arg[3], "w"))
for p in ARDOUR.LuaAPI.list_plugins():iter() do
  out:write(string.format("%s\t%s\t%s\n", p.name, p.unique_id, p.category))
end
out:close()
Session:close()
'''


def run(command, **kwargs):
    print("+", " ".join(map(str, command)), flush=True)
    subprocess.run(command, check=True, **kwargs)


def lua(script_text, *args, env=None):
    script = WORK / f"script-{time.monotonic_ns()}.lua"
    script.write_text(script_text)
    with (WORK / "luasession.log").open("ab") as log:
        run(["xvfb-run", "-a", "luasession", str(script), *map(str, args)], stdout=log,
            stderr=log, env=env)


def preset_bundle(uri, soundfont):
    """An LV2 preset that loads `soundfont` into the synth `uri`."""
    bundle = WORK / "presets" / "migration.lv2"
    bundle.mkdir(parents=True, exist_ok=True)
    head = ("@prefix lv2: <http://lv2plug.in/ns/lv2core#> .\n"
            "@prefix pset: <http://lv2plug.in/ns/ext/presets#> .\n"
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
            "@prefix state: <http://lv2plug.in/ns/ext/state#> .\n\n")
    (bundle / "manifest.ttl").write_text(
        head + f"<urn:migration:soundfont>\n\ta pset:Preset ;\n\tlv2:appliesTo <{uri}> ;\n"
        "\trdfs:seeAlso <preset.ttl> .\n")
    (bundle / "preset.ttl").write_text(
        head + f"<urn:migration:soundfont>\n\ta pset:Preset ;\n\tlv2:appliesTo <{uri}> ;\n"
        '\trdfs:label "Migration soundfont" ;\n'
        f"\tstate:state [\n\t\t<{uri}:sf2file> <{Path(soundfont).as_uri()}>\n\t] .\n")
    return bundle.parent


def lua_table(plan):
    def step(entry):
        parts = []
        for key, value in entry.items():
            if key == "params":
                parts.append("params = { " + ", ".join(f"[{k}] = {v}" for k, v in value.items()) + " }")
            else:
                parts.append(f"{key} = {json.dumps(value)}")
        return "{ " + ", ".join(parts) + " }"
    lines = [f"  [{json.dumps(route)}] = {{ " + ", ".join(step(s) for s in steps) + " },"
             for route, steps in plan.items()]
    return "return {\n" + "\n".join(lines) + "\n}\n"


def plan_for(variant):
    synth = DYNAMIC
    plan = {}
    for route, program in GM.items():
        bank, program = program if isinstance(program, tuple) else (0, program)
        if variant == "lazy":
            steps = [{"uri": REASONABLE}]
        else:
            steps = [{"lua": "GM Program Adapter", "params": {0: bank, 1: program}},
                     {"uri": synth, "preset": "Migration soundfont"}]
        steps += [effect_step(effect) for effect in INSERT_EFFECTS.get(route, [])]
        plan[route] = steps
    for bus, effects in BUS_EFFECTS.items():
        if variant == "nobus":
            effects = []
        elif variant == "noop":
            effects = NOOP_BUS_EFFECTS[bus]
        elif variant == "alt" and bus == "Stereo Out":
            effects = [COMPRESSOR]
        plan[bus] = [effect_step(effect) for effect in effects]
        if bus == "Stereo Out" and COMPRESSOR in effects:
            plan[bus][0]["params"] = {3: 2.0, 4: -15.0}
    return plan


def effect_step(effect):
    if isinstance(effect, tuple):
        uri, params = effect
        return {"uri": uri, "params": params}
    if effect == AMPLIFIER:
        return {"lua": AMPLIFIER}
    if effect == COMPRESSOR:
        return {"uri": effect, "params": {3: 2.0, 4: -20.0}}
    return {"uri": effect}


def inventory_from_directories():
    """The inventory as a directory listing: every LV2 bundle and every sound library file."""
    lines = ["# LV2 plugin bundles"]
    for directory in LV2_DIRS:
        lines += [str(bundle) for bundle in sorted(Path(directory).glob("*.lv2"))]
    lines.append("# LADSPA and VST: none installed")
    lines.append("# Sound libraries")
    lines += sorted(str(path) for root in LIBRARY_ROOTS for path in Path(root).rglob("*")
                    if path.suffix.lower() in (".sf2", ".sf3"))
    (OUTPUT / "available_plugins.txt").write_text("\n".join(lines) + "\n")


def inventory():
    copy = WORK / "inventory-project"
    shutil.copytree(TASK / "input" / "project", copy)
    listing = WORK / "plugins.tsv"
    lua(LIST, copy, "project", listing)
    libraries = sorted(str(path) for root in LIBRARY_ROOTS
                       for path in Path(root).rglob("*") if path.suffix.lower() in (".sf2", ".sf3"))
    (OUTPUT / "available_plugins.txt").write_text(
        "# Plugins Ardour 6.9 can load (name, URI or id, category)\n" + listing.read_text()
        + "\n# Sound libraries\n" + "\n".join(libraries) + "\n")


def migrate(variant):
    if PROJECT.exists():
        shutil.rmtree(PROJECT)
    shutil.copytree(TASK / "input" / "project", PROJECT)
    run(["python3", str(SOFTWARE / "rebind.py"), str(PROJECT / "project.ardour")])
    scripts = Path.home() / ".config" / "ardour6" / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "gm_program_adapter.lua").write_text(ADAPTER)
    synth, soundfont = DYNAMIC, FLUIDR3
    if variant == "alt":  # a self-contained copy of the library inside the project
        (PROJECT / "soundfonts").mkdir()
        soundfont = shutil.copy2(soundfont, PROJECT / "soundfonts" / Path(soundfont).name)
    elif variant == "sf3":
        soundfont = MS_BASIC
    elif variant == "lostsf":  # a custom library kept outside the project
        custom = Path.home() / "soundfonts" / "Custom-Orchestra.sf2"
        custom.parent.mkdir(parents=True, exist_ok=True)
        soundfont = shutil.copy2(soundfont, custom)
    presets = preset_bundle(synth, soundfont)
    plan = WORK / "plan.lua"
    plan.write_text(lua_table(plan_for(variant)))
    env = dict(os.environ, LV2_PATH=f"{presets}:{os.environ['LV2_PATH']}")
    lua(MIGRATE, PROJECT, "project", plan, "migrated_project", env=env)
    (PROJECT / "project.ardour").unlink()
    for leftover in PROJECT.glob("project.*"):
        leftover.unlink()


def render_stems(variant):
    copy = WORK / "render"
    shutil.copytree(PROJECT, copy, symlinks=True)
    # a relocated copy must point its MIDI search path at its own files, or headless Ardour
    # finds every MIDI file twice and loads none
    run(["python3", str(SOFTWARE / "rebind.py"), str(copy / "migrated_project.ardour")])
    evidence = WORK / "render-evidence"
    sys.path.insert(0, str(SOFTWARE))
    os.environ["ARDOUR_BATCH_SIZE"] = str(len(STEMS))
    from native_audio import render_native_stems
    delivery = {"stems": [{"reference": f"{name}.wav", "valid": True,
                           "reference_audio": {"audible": True}, "passages": []} for name in STEMS]}
    receipts = render_native_stems(copy / "migrated_project.ardour", delivery, evidence, full=True)
    (OUTPUT / "stems").mkdir(exist_ok=True)
    for receipt in receipts:
        target = OUTPUT / "stems" / f"{receipt['route']}.wav"
        if variant == "alt":
            convert(Path(receipt["render"]), target, 44100, "PCM_16", mono=True, gain=0.5)
            Path(receipt["render"]).unlink()
        else:
            shutil.move(receipt["render"], target)
            unclipped(target)
    shutil.rmtree(copy)
    shutil.rmtree(evidence)


def convert(source, target, rate, subtype, mono=False, gain=1.0):
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly
    audio, source_rate = sf.read(source, dtype="float32", always_2d=True)
    if mono:
        audio = audio.mean(axis=1, keepdims=True)
    if source_rate != rate:
        audio = resample_poly(audio, 147, 160, axis=0).astype("float32") if (source_rate, rate) == (48000, 44100) \
            else resample_poly(audio, rate, source_rate, axis=0).astype("float32")
    audio *= gain
    peak = float(np.abs(audio).max())
    if peak >= 1:
        audio *= 0.99 / peak
    sf.write(target, audio, rate, subtype=subtype)


def unclipped(path, ceiling=0.98):
    """Deliver an unclipped WAV: a float render that peaks at or above `ceiling` is scaled
    down by one constant gain (the instruction allows constant gain differences)."""
    import numpy as np
    import soundfile as sf
    with sf.SoundFile(path) as stream:
        peak = max((float(np.abs(block).max()) for block in
                    stream.blocks(blocksize=stream.samplerate * 60, dtype="float32")), default=0.0)
    if peak >= ceiling:
        audio, rate = sf.read(path, dtype="float32", always_2d=True)
        sf.write(path, audio * (ceiling / peak), rate, subtype="FLOAT")


def add_hang():
    """Give the saved project's master a Lua DSP that hangs after 300 s of audio."""
    scripts = Path.home() / ".config" / "ardour6" / "scripts"
    (scripts / "tail_guard.lua").write_text(HANG)
    plan = WORK / "hang-plan.lua"
    plan.write_text(lua_table({"Stereo Out": [{"lua": "Tail Guard"}]}))  # first on the master
    lua(MIGRATE, PROJECT, "migrated_project", plan, "migrated_project")


def render_mix(variant):
    target = OUTPUT / "mixdown.wav"
    raw = WORK / "mixdown.wav"
    with (WORK / "export.log").open("ab") as log:
        run(["xvfb-run", "-a", "ardour6-export", "-b", "float", "-o", str(raw), str(PROJECT),
             "migrated_project"], stdout=log, stderr=log)
    if variant == "alt":
        convert(raw, target, 44100, "PCM_24")
        raw.unlink()
    else:
        shutil.move(raw, target)
        unclipped(target)


def screenshot():
    """Open the project in Ardour on the desktop, choose the None (Dummy) audio system, show the
    mixer scrolled to the instrument buses, and capture the screen."""
    env = dict(os.environ, DISPLAY=os.environ.get("DISPLAY", ":1"))

    def xdo(*args):
        return subprocess.run(["xdotool", *args], env=env, capture_output=True, text=True).stdout

    def window(name, timeout=180):
        deadline = time.time() + timeout
        while time.time() < deadline:
            found = xdo("search", "--name", name).split()
            if found:
                return found[-1]
            time.sleep(2)
        return None

    def geometry(window_id):
        which = ["-root"] if window_id == "root" else ["-id", window_id]
        info = subprocess.run(["xwininfo", *which], env=env, capture_output=True,
                              text=True).stdout
        values = {line.split(":")[0].strip(): line.split(":")[1].strip()
                  for line in info.splitlines() if ":" in line}
        return (int(values["Absolute upper-left X"]), int(values["Absolute upper-left Y"]),
                int(values["Width"]), int(values["Height"]))

    log = (WORK / "ardour-gui.log").open("wb")
    gui = subprocess.Popen(["ardour", str(PROJECT / "migrated_project.ardour")], env=env,
                           stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                           start_new_session=True)
    try:
        setup = window("Audio/MIDI Setup")
        if setup:
            x, y, width, _ = geometry(setup)
            xdo("windowactivate", "--sync", setup)
            # the Audio System menu sits left of centre, Start right of it, on the first row
            xdo("mousemove", str(x + width * 45 // 100), str(y + 50), "click", "1")
            time.sleep(1)
            xdo("key", "Down", "Down", "Return")  # ALSA, JACK, None (Dummy), Pulseaudio
            time.sleep(1)
            xdo("mousemove", str(x + width * 79 // 100), str(y + 50), "click", "1")
        main = window("migrated_project - Ardour", timeout=300)
        if not main:
            raise RuntimeError("Ardour did not open the project")
        time.sleep(10)
        subprocess.run(["wmctrl", "-r", "migrated_project - Ardour", "-b",
                        "add,maximized_vert,maximized_horz"], env=env)
        time.sleep(2)
        xdo("windowactivate", "--sync", main)
        # the Mix button, right end of the toolbar's second row, shows the mixer strips
        left, top, width, _ = geometry(main)
        xdo("mousemove", str(left + width - 38), str(top + 83), "click", "1")
        time.sleep(5)
        # scroll the strips right, to the instrument and group buses
        _, _, screen_width, screen_height = geometry("root")
        xdo("mousemove", str(screen_width * 3 // 5), str(screen_height // 2),
            "click", "--repeat", "60", "7")
        time.sleep(3)
        run(["import", "-window", "root", str(OUTPUT / "overview.png")], env=env)
    finally:
        os.killpg(gui.pid, 15)
        try:
            gui.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(gui.pid, 9)
        log.close()


def main():
    variant = sys.argv[1]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    started = time.time()
    if variant == "sf3":
        inventory_from_directories()
    else:
        inventory()
    migrate("solution" if variant in ("mixcopy", "hang") else variant)
    print("migrated", round(time.time() - started), flush=True)
    if variant != "nobus":
        render_mix(variant)
        print("mix", round(time.time() - started), flush=True)
    if variant == "mixcopy":
        (OUTPUT / "stems").mkdir(exist_ok=True)
        for name in STEMS:
            shutil.copy2(OUTPUT / "mixdown.wav", OUTPUT / "stems" / f"{name}.wav")
    elif variant != "nobus":
        render_stems(variant)
        print("stems", round(time.time() - started), flush=True)
    if variant == "hang":
        add_hang()
        print("hang added", round(time.time() - started), flush=True)
    screenshot()
    print("done", round(time.time() - started), flush=True)
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    main()
