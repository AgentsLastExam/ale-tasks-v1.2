"""MuseScore conversions in the verifier (v1.1's render_score and native_export.py).

v1.1 ran them inside the agent's machine through programs the agent could replace; here they
run in the verifier's own image. Changes from v1.1:
- The independent render of a MusicXML score (MuseScore 3.2.3) and the PDF export of a native
  score (MuseScore Studio 4.7.5) use an A3 style that hides empty staves, and a smaller staff
  size whenever the full orchestra would still run off the page. v1.1's render used the
  default page, which cut off the lower staves of this 27-part score, so the document Judge
  saw the evaluator's own clipping.
- A native score whose manifest names a document missing from the archive is read as
  MuseScore reads it, from the first .mscx in the archive; v1.1 rejected it.
- MuseScore 4 runs with -f (--force), so that it exports a MuseScore 3 score it would refuse
  as corrupted, such as one with an overfull measure, which MuseScore 3 reads and exports.
- A failed conversion reports the command's exit status with the end of its output.
"""

import io
import os
import signal
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile, is_zipfile

import mido
import pymupdf

MUSESCORE3 = "/usr/bin/mscore3"
MUSESCORE4 = "/opt/musescore4/AppRun"
COMMAND_TIMEOUT = 300
# A3 portrait (inches), 10 mm margins; staff spaces (mm) tried in turn until the score fits.
STYLE = """<?xml version="1.0" encoding="UTF-8"?>
<museScore version="3.01">
  <Style>
    <pageWidth>11.6929</pageWidth>
    <pageHeight>16.5354</pageHeight>
    <pagePrintableWidth>10.9055</pagePrintableWidth>
    <pageEvenLeftMargin>0.3937</pageEvenLeftMargin>
    <pageOddLeftMargin>0.3937</pageOddLeftMargin>
    <pageEvenTopMargin>0.3937</pageEvenTopMargin>
    <pageEvenBottomMargin>0.3937</pageEvenBottomMargin>
    <pageOddTopMargin>0.3937</pageOddTopMargin>
    <pageOddBottomMargin>0.3937</pageOddBottomMargin>
    <pageTwosided>0</pageTwosided>
    <Spatium>{spatium}</Spatium>
    <hideEmptyStaves>1</hideEmptyStaves>
    <dontHideStavesInFirstSystem>0</dontHideStavesInFirstSystem>
    <staffDistance>4</staffDistance>
    <akkoladeDistance>4</akkoladeDistance>
    <minSystemDistance>6</minSystemDistance>
  </Style>
</museScore>
"""
SPATIUMS = ("1.0", "0.85", "0.7", "0.55")


class ConversionError(RuntimeError):
    """MuseScore could not read or export a submitted score."""


def _run(command, workdir, log):
    """Run MuseScore and return its exit status. MuseScore 4 always runs with -f (--force):
    without it, it refuses a MuseScore 3 score it finds corrupted, such as one with an overfull
    measure, with exit status 40, although MuseScore 3 reads and exports that score."""
    environment = dict(os.environ, HOME=str(workdir), XDG_RUNTIME_DIR=str(workdir), LANG="C.UTF-8")
    if command[0] == MUSESCORE3:
        environment["QT_QPA_PLATFORM"] = "offscreen"
    else:
        command = ["xvfb-run", "-a", "-s", "-screen 0 1920x1080x24", MUSESCORE4, "-f", *command[1:]]
    process = subprocess.Popen(command, cwd=workdir, env=environment, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        output, _ = process.communicate(timeout=COMMAND_TIMEOUT)
    except subprocess.TimeoutExpired as error:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise ConversionError(f"{' '.join(command[:4])} timed out") from error
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)  # Xvfb or helpers left behind
        except ProcessLookupError:
            pass
    log.append(output.decode(errors="replace")[-2000:])
    return process.returncode


def _failure(message, status, log):
    """The ConversionError for a failed command: its exit status (0 when it wrote no file) and
    the end of its output."""
    return ConversionError(f"{message} (exit status {status}): {log[-1][-500:]}")


def overflows(pdf):
    """Whether any drawing or text of the PDF runs past the bottom of its page (a page-sized
    background, which MuseScore 4 draws, is not content)."""
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        for page in document:
            width, height = page.rect.width, page.rect.height
            bottoms = [drawing["rect"].y1 for drawing in page.get_drawings()
                       if not (drawing["rect"].width >= .95 * width and drawing["rect"].height >= .95 * height)]
            bottoms += [block[3] for block in page.get_text("blocks")]
            if bottoms and max(bottoms) > height + .5:
                return True
    return False


def render_musicxml(score_path):
    """The independent PDF of a MusicXML score and how it was made: MuseScore 3 imports it with the
    review style and renders it."""
    log = []
    with tempfile.TemporaryDirectory(prefix="music-render-") as directory:
        workdir = Path(directory)
        content = Path(score_path).read_bytes()
        # MuseScore picks its reader by extension; compressed MusicXML is .mxl.
        source = workdir / ("transcription.mxl" if is_zipfile(io.BytesIO(content)) else "transcription.musicxml")
        source.write_bytes(content)
        musescore = MUSESCORE3
        pdf = None
        for spatium in SPATIUMS:
            (workdir / "review.mss").write_text(STYLE.format(spatium=spatium))
            for name in ("score.mscz", "score.pdf"):
                (workdir / name).unlink(missing_ok=True)
            if musescore == MUSESCORE3:
                if (_run([MUSESCORE3, "-S", "review.mss", "-o", "score.mscz", source.name], workdir, log)
                        or _run([MUSESCORE3, "-o", "score.pdf", "score.mscz"], workdir, log)
                        or not (workdir / "score.pdf").is_file()):
                    # MuseScore 3 crashes on some valid MusicXML (v1.1 runs saw it on tuplets);
                    # MuseScore 4 renders it instead (v1.1 stopped with an error).
                    musescore = MUSESCORE4
            if musescore == MUSESCORE4:
                status = _run([MUSESCORE4, "-S", "review.mss", "-o", "score.pdf", source.name], workdir, log)
                if status or not (workdir / "score.pdf").is_file():
                    raise _failure("Neither MuseScore 3 nor 4 could render the MusicXML score", status, log)
            pdf = (workdir / "score.pdf").read_bytes()
            if not overflows(pdf):
                break
        return pdf, f"{Path(musescore).name} {spatium}"


def native_document(content):
    """The score document of a native file, read as MuseScore reads it; ValueError if unreadable."""
    if len(content) > 32 * 1024 * 1024:
        raise ValueError("Native score exceeds 32 MiB")
    if is_zipfile(io.BytesIO(content)):
        with ZipFile(io.BytesIO(content)) as archive:
            names = archive.namelist()
            container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
            roots = [node.get("full-path") for node in container.iter() if node.tag.rsplit("}", 1)[-1] == "rootfile"]
            if not any(roots):
                raise ValueError("The native score's manifest names no score document")
            # The manifest's first score document, as v1.1 read it; when the archive lacks it,
            # the first .mscx in the archive, as MuseScore 3 and 4 then read it.
            path = next((root for root in roots if root and root.endswith(".mscx") and root in names), None)
            path = path or next((name for name in names if name.endswith(".mscx")), None)
            if path is None:
                raise ValueError("The native score archive holds no score document")
            if archive.getinfo(path).file_size > 32 * 1024 * 1024:
                raise ValueError("Native score document exceeds 32 MiB")
            try:
                content = archive.read(path)
            except RuntimeError as error:  # an encrypted member
                raise ValueError(f"Unreadable native score: {error}") from error
    document = ElementTree.fromstring(content)
    if document.tag != "museScore" or document.find("Score/Staff/Measure") is None:
        raise ValueError("Expected a MuseScore score with measures")
    return document


def export_native(score_path):
    """MuseScore 4's exports of a native score: unrolled MusicXML, the review PDF (with how it was
    made) and the playback tempo map from its MIDI, as v1.1's export_native_score."""
    content = Path(score_path).read_bytes()
    native_document(content)
    log = []
    with tempfile.TemporaryDirectory(prefix="music-native-") as directory:
        workdir = Path(directory)
        source = workdir / Path(score_path).name
        source.write_bytes(content)
        for command in (["--unroll-repeats", "-o", "expanded.musicxml", source.name], ["-o", "playback.mid", source.name]):
            status = _run([MUSESCORE4, *command], workdir, log)
            if status or not (workdir / command[-2]).is_file():
                raise _failure("MuseScore 4 could not export the native score", status, log)
        pdf = None
        for spatium in SPATIUMS:
            (workdir / "review.mss").write_text(STYLE.format(spatium=spatium))
            (workdir / "original.pdf").unlink(missing_ok=True)
            status = _run([MUSESCORE4, "-S", "review.mss", "-o", "original.pdf", source.name], workdir, log)
            if status or not (workdir / "original.pdf").is_file():
                raise _failure("MuseScore 4 could not render the native score", status, log)
            pdf = (workdir / "original.pdf").read_bytes()
            if not overflows(pdf):
                break
        rendered = pdf, f"MuseScore 4 {spatium}"
        try:
            playback = mido.MidiFile(file=io.BytesIO((workdir / "playback.mid").read_bytes()))
            ticks = 0
            tempos = {Fraction(0): 120.0}
            for message in mido.merge_tracks(playback.tracks):
                ticks += message.time
                if message.type == "set_tempo":
                    tempos[Fraction(ticks, playback.ticks_per_beat)] = mido.tempo2bpm(message.tempo)
        except (ValueError, OSError, EOFError, ZeroDivisionError) as error:
            raise ConversionError("MuseScore 4 produced invalid playback") from error
        return (workdir / "expanded.musicxml").read_bytes(), rendered, sorted(tempos.items())
