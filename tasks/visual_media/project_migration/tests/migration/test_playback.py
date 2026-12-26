"""Offline regression cases. Only synthetic tones and stand-ins for Ardour and the Judge."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
from scipy.signal import fftconvolve
import soundfile as sf

import agreement
import audio_delivery
import effects
import evaluate
import inventory
import native
import project_check


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_trimmed_pcm_and_cut_release(self):
        rate = 48000
        time = np.arange(rate * 5) / rate
        tone = 0.2 * np.sin(2 * np.pi * 440 * time)
        tone[time >= 2] *= 0.001
        tone[time >= 3.02] *= 0.01
        native_path = self.root / "native.wav"
        candidate = self.root / "candidate.wav"
        sf.write(native_path, np.column_stack((tone, tone)), rate, subtype="FLOAT")
        pcm = np.rint(tone * 16384).astype(np.int16)
        sf.write(candidate, pcm[:int(rate * 3.02)], rate)
        result = agreement.compare(candidate, native_path, 5)
        self.assertTrue(result["complete"])
        self.assertLess(result["distance_db"], 0.1)
        sf.write(candidate, pcm[:rate * 2], rate)
        result = agreement.compare(candidate, native_path, 5)
        self.assertLess(result["distance_db"], 2)
        self.assertFalse(result["complete"])
        self.assertGreater(result["missing_tail_s"], 0.9)
        window = self.root / "window.wav"
        audio_delivery.extract_passage(candidate, window, 4, 1)
        self.assertEqual(sf.info(window).frames, rate)
        self.assertFalse(sf.read(window)[0].any())

    def test_inner_dropout_not_hidden_by_song_mean(self):
        original = np.full(4000, 0.2)
        actual = original.copy()
        actual[200:240] = 0
        self.assertLess(agreement.distance(original, actual)[0], 2)
        self.assertFalse(agreement.playback_coverage(actual, original, "FLOAT")["complete"])
        levels = np.full(1000, 0.1)
        levels[200:230] = 0
        cover = audio_delivery.source_coverage(np.arange(1000), {"levels": levels})
        self.assertFalse(cover["complete"])
        self.assertEqual(cover["longest_missing_active_seconds"], 26)

    def test_inventory_coverage_deduplicates_aliases(self):
        listing = self.root / "inventory"
        libraries = {"alias.sf2": Path("one.sf2"), "one.sf2": Path("one.sf2"),
                     "other.sf3": Path("other.sf3")}
        plugins = [{"name": "Plugin", "id": "urn:plugin", "bundle": "bundle.lv2"}]
        with patch.object(native, "installed_libraries", return_value=libraries), \
                patch.object(inventory, "installed_plugins", return_value=plugins):
            listing.write_text("bundle.lv2 alias.sf2")
            result = inventory.check(listing)
            self.assertEqual(result["score"], 0.75)
            self.assertEqual(result["unlisted_libraries"], ["other.sf3"])
            listing.write_text("alias.sf2")
            self.assertEqual(inventory.check(listing)["score"], 0.25)
            listing.write_text("urn:plugin alias.sf2 other.sf3")
            self.assertEqual(inventory.check(listing)["score"], 1)
            libraries["alias.sf3"] = libraries["other.sf3"]
            listing.write_text("urn:plugin alias.sf2")
            self.assertEqual(inventory.check(listing)["score"], 0.75)

    def test_function_not_label_or_any_change(self):
        rate = 44100
        source = self.root / "source.wav"
        sf.write(source, np.random.default_rng(5).uniform(-0.4, 0.4, rate), rate)
        dry = effects.stimulus([source], rate, 0)
        roles = ["equalizer", "reverb", "dynamics"]
        for audio in [dry, np.roll(dry * 0.4, 128, axis=0), np.clip(dry, -0.8, 0.8)]:
            self.assertFalse(any(effects.response(audio, rate, roles)["roles"].values()))
        shaped = dry - 0.6 * np.roll(dry, 1, axis=0)
        self.assertEqual(effects.response(shaped, rate, roles)["roles"],
                         {"equalizer": True, "reverb": False, "dynamics": False})
        limited = np.clip(dry, -0.22, 0.22)
        self.assertTrue(effects.response(limited, rate, ["dynamics"])["passed"])
        kernel = np.random.default_rng(9).normal(0, 0.001, rate) * np.exp(-np.arange(rate) / 6000)
        kernel[0] = 1
        for signal, active in [(limited, True), (dry, False)]:
            wet = fftconvolve(signal, kernel[:, None], axes=0)[:len(signal)]
            measured = effects.response(wet, rate, ["reverb", "dynamics"])
            self.assertEqual(measured["roles"], {"reverb": True, "dynamics": active})

    def test_instrument_dynamics_uses_unprocessed_input(self):
        snapshot = self.root / "snapshot.ardour"
        snapshot.write_text('''<Session sample-rate="44100" id-counter="10"><Sources/><Playlists/>
            <Routes><Route name="Master"><PresentationInfo flags="MasterOut"/></Route>
            <Route name="Choir"><Processor id="1" type="lv2" unique-id="synth"/>
            <Processor id="2" type="luaproc" unique-id="limiter"/>
            <Processor id="3" type="amp"/></Route></Routes></Session>''')
        structure = {"probes": {"Choir": ["dynamics"]}, "routes": {"Choir": {"effects": ["2"]}}}
        rate = 44100
        dry = self.root / "dry.wav"
        wet = self.root / "wet.wav"
        ceiling = 0.2

        def render(project, prepared, jobs, name, *args):
            tree = ET.parse(prepared)
            loaded = [node.get("unique-id") for node in tree.findall('.//Processor[@unique-id]')]
            if name == "EvaluatorDry":
                self.assertEqual(loaded, ["synth"])
                return {"dry": dry}, None
            self.assertEqual(loaded, ["limiter"])
            input_path = tree.find('Sources/Source').get('name')
            audio, _ = sf.read(input_path)
            sf.write(wet, np.clip(audio, -ceiling, ceiling), rate, subtype="FLOAT")
            return {jobs[0][0]: wet, jobs[-1][0]: input_path}, None

        with patch.object(native, "give"), patch.object(native, "export", side_effect=render):
            for amplitude in (0.5, 0.01, 0):
                sf.write(dry, amplitude * np.sin(np.arange(rate) * 0.1), rate, subtype="FLOAT")
                measured = effects.verify(snapshot, self.root, self.root, structure,
                                          {}, {}, {}, {}, 1, lambda: 300)
                self.assertEqual(measured["Choir"]["passed"], amplitude > ceiling)
                self.assertAlmostEqual(measured["Choir"]["passage_peak"], amplitude, places=4)

    def test_dynamics_not_confused_with_stereo_balance(self):
        source = self.root / "source.wav"
        bus = self.root / "bus.wav"
        samples = np.random.default_rng(1).uniform(-0.4, 0.4, (48000, 2))
        sf.write(source, samples, 48000, subtype="FLOAT")
        for balance in (np.array([0.25, 0.75]), np.array([[0.4, 0.2], [0.6, 0.3]])):
            dry = samples @ balance
            sf.write(bus, dry, 48000, subtype="FLOAT")
            self.assertFalse(audio_delivery.bus_response([source], bus)["changed"])
            sf.write(bus, dry / (1 + np.abs(dry)), 48000, subtype="FLOAT")
            self.assertTrue(audio_delivery.bus_response([source], bus)["changed"])

    def test_scoring_with_native_boundary_stubbed(self):
        output = self.root / "output"
        assets = self.root / "assets"
        project = output / "migrated_project/migrated_project.ardour"
        baseline = assets / "baseline/project.ardour"
        for directory in [project.parent, baseline.parent, assets / "references", output / "stems"]:
            directory.mkdir(parents=True)
        rate = 44100
        names = [f"Part {index:02d}" for index in range(20)] + ["Choir"]
        routes = [{"name": name, "instrument": name in names, "muted": False, "gain": 0.6,
                   "destination": "Group" if name in names[:-1] else
                                  "Master" if name != "Master" else None}
                  for name in [*names, "Group", "Master"]]
        manifest = {"session_end_samples": 3 * rate, "sample_rate": rate, "audio_routes": routes,
                    "source_ppq": 480, "ardour_ppq": 1920,
                    "midi_lanes": [{"name": "Voice", "destination": "Choir"}],
                    "original_tempos": [{"PPQ": 0, "BPM": 60}],
                    "parts": [{"lane": "Voice", "position": 0, "regions": [
                        {"muted": False, "expected_notes": [[1920]]}]}]}
        baseline.with_name("conversion-manifest.json").write_text(json.dumps(manifest))
        Image.new("RGB", (240, 160)).save(output / "overview.png")
        (output / "available_plugins.txt").write_text("test inventory")
        tone = (6000 * np.sin(np.arange(rate * 2) * 0.05)).astype(np.int16)
        full = np.pad(tone, (0, rate))
        for name in names:
            if name != "Choir":
                sf.write(assets / "references" / f"{name}.flac", full, rate)
            sf.write(output / "stems" / f"{name}.wav", tone, rate)
        sf.write(output / "mixdown.wav", tone, rate)
        signal, group, quiet = [self.root / f"{name}.wav" for name in ("signal", "group", "quiet")]
        sf.write(signal, full, rate)
        sf.write(group, full // 4 + np.roll(full, 1737) // 8, rate)
        sf.write(quiet, full * 0, rate)

        source = ET.Element("Session")
        migrated = ET.Element("Session", {"sample-rate": str(rate), "id-counter": "999"})
        for tag in ("Playlists", "Sources"):
            ET.SubElement(migrated, tag)
        original = ET.SubElement(source, "Routes")
        actual = ET.SubElement(migrated, "Routes")
        readback = {"plugins": set(), "processors": [], "notes": []}
        for route in routes:
            name = route["name"]
            before = ET.SubElement(original, "Route", name=name)
            after = ET.SubElement(actual, "Route", name=name)
            if name == "Master":
                ET.SubElement(after, "PresentationInfo", flags="MasterOut")
                uid, role = "urn:ardour:a-comp#stereo", "dynamics"
                values = {"rat": "2", "thr": "-12"}
            elif name == "Group":
                uid, role = "urn:ardour:a-reverb", "reverb"
                values = {"blend": "0.2"}
            else:
                uid, role, values = "test-synth", "instrument", {}
            originals = [key for key, value in project_check.ORIGINAL_ROLES.items() if value == role]
            for device in originals[:2] or ["test-original"]:
                processor = ET.SubElement(before, "Processor", active="1")
                node = ET.SubElement(processor, "OriginalCubasePlugin", {"device-id": device})
                ET.SubElement(node, "Device", deviceRole=role)
            processor = ET.SubElement(after, "Processor", {"active": "1", "type": "lv2", "unique-id": uid,
                                                          "id": str(len(actual))})
            controls = ET.SubElement(processor, "lv2")
            for symbol, value in values.items():
                ET.SubElement(controls, "Port", symbol=symbol, value=value)
            readback["plugins"].add((2, uid))
            readback["processors"].append({"route": name, "active": True, "kind": "insert",
                                           "type": "2", "unique_id": uid, "out_audio": 2,
                                           "in_midi": int(name in names), "in_audio": int(name not in names)})
        ET.ElementTree(source).write(baseline)
        ET.ElementTree(migrated).write(project)
        taps = {"Group": group}
        limiter_ceiling = 0.025

        def export(directory, snapshot, jobs, name, *args):
            if name == "EvaluatorEffects":
                tree = ET.parse(snapshot)
                outputs = {}
                for label, route in jobs:
                    track = tree.find(f'.//Route[@name="{route}"]')
                    playlist = tree.find(f'.//Playlist[@id="{track.get("audio-playlist")}"]')
                    source_id = playlist.find('Region').get('source-0')
                    path = Path(tree.find(f'.//Source[@id="{source_id}"]').get('name'))
                    if track.find('Processor[@unique-id]') is not None:
                        audio, rate = sf.read(path)
                        sf.write(path, np.clip(audio, -limiter_ceiling, limiter_ceiling), rate, subtype="FLOAT")
                    outputs[label] = path
                return outputs, None
            return {label: taps.get(route, signal) for label, route in jobs}, None

        def reopen(directory, snapshot, home, evidence, label, save_as):
            if save_as != "read-only":
                ET.ElementTree(migrated).write(directory / f"{save_as}.ardour")
            return readback, 0

        make_temp = tempfile.mkdtemp
        def local_temp(**kwargs):
            if kwargs.get("dir") == "/var/tmp":
                kwargs["dir"] = self.root
            return make_temp(**kwargs)

        with patch.object(tempfile, "mkdtemp", side_effect=local_temp), \
                patch.object(inventory, "check", return_value={"passed": True, "score": 1}), \
                patch.multiple(native, give=lambda *args: None, render_can_read=lambda *args: False,
                               restore_dropped_links=lambda *args: [], readback=reopen, export=export):
            def score(answer="YES"):
                result = evaluate.evaluate(output, assets, lambda *args: {"answer": answer})
                json.dumps(result, allow_nan=False)
                return result

            good = score()
            self.assertEqual((good["reward"], good["agreeing_stems"], good["timbre_score"]), (1, 21, 1))
            self.assertIsNone(good["stems"]["Choir.wav"]["timbre"])
            self.assertAlmostEqual(score("NO")["reward"], 0.95)
            (output / "overview.png").write_text("invalid")
            listing = output / "available_plugins.txt"
            listing.rename(output / "inventory")
            self.assertAlmostEqual(score(None)["reward"], 0.9)
            (output / "inventory").rename(listing)
            Image.new("RGB", (240, 160)).save(output / "overview.png")
            master = migrated.find('.//Route[@name="Master"]/Processor')
            original_id = master.get("unique-id")
            master.set("unique-id", "custom-effect")
            master.set("type", "luaproc")
            readback["processors"][-1].update(unique_id="custom-effect", type="6")
            ET.ElementTree(migrated).write(project)
            self.assertEqual(score()["reward"], 1)
            limiter_ceiling = 0.99
            idle = score()
            self.assertTrue(idle["bus_processing"]["Master"]["passed"])
            self.assertFalse(idle["effect_response"]["Master"]["passed"])
            self.assertEqual(idle["reward"], 0)
            master.set("unique-id", original_id)
            master.set("type", "lv2")
            readback["processors"][-1].update(unique_id=original_id, type="2")
            ET.ElementTree(migrated).write(project)
            self.assertEqual(score()["reward"], 0)
            limiter_ceiling = 0.025
            taps["Group"] = quiet
            lost = score()
            self.assertFalse(lost["groups"]["Group"]["passed"])
            self.assertEqual(lost["reward"], 0)
            taps["Group"] = signal
            dry = score()
            self.assertTrue(dry["groups"]["Group"]["passed"])
            self.assertFalse(dry["bus_processing"]["Group"]["changed"])
            self.assertEqual(dry["reward"], 0)
            taps["Group"] = group
            dry_master = self.root / "dry-master.wav"
            sf.write(dry_master, sf.read(group)[0] + sf.read(signal)[0], rate, subtype="FLOAT")
            taps["Master"] = dry_master
            shutil.copyfile(dry_master, output / "mixdown.wav")
            dry = score()
            self.assertTrue(dry["mix_agreement"]["agrees"])
            self.assertFalse(dry["bus_processing"]["Master"]["passed"])
            self.assertEqual(dry["reward"], 0)
            taps.pop("Master")
            sf.write(output / "mixdown.wav", tone, rate)
            for key, neutral in [("blend", "0"), ("rat", "1")]:
                port = migrated.find(f'.//Port[@symbol="{key}"]')
                original_value = port.get("value")
                port.set("value", neutral)
                failed = score()
                self.assertFalse(failed["native"]["structure"]["passed"])
                self.assertEqual(failed["reward"], 0)
                port.set("value", original_value)
            taps["Choir"] = quiet
            silent = score()
            self.assertFalse(silent["stems"]["Choir.wav"]["native_audible"])
            taps.pop("Choir")
            choir = output / "stems/Choir.wav"
            choir.unlink()
            missing = score()
            self.assertTrue(missing["stems"]["Choir.wav"]["native_audible"])
            shutil.copyfile(quiet, choir)
            for result in (silent, missing, score()):
                self.assertEqual(result["delivery_score"], 20 / 21)
                self.assertEqual(result["timbre_score"], 1)
                self.assertAlmostEqual(result["reward"], 1 - 0.2 / 21)
            sf.write(choir, tone, rate)
            sf.write(output / "stems/Part 00.wav", tone[:rate], rate)
            cut = score()
            self.assertEqual(cut["delivery_score"], 20 / 21)
            self.assertEqual(cut["timbre_score"], 19 / 20)
            sf.write(output / "mixdown.wav", tone[:rate], rate)
            self.assertEqual(score()["reward"], 0)


if __name__ == "__main__":
    unittest.main()
