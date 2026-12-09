"""Score the music transcription with v1.1's evaluator, patched (music/), in a separate verifier.

The reference notation, its MIDI and part grouping and the brief are in assets/; MuseScore 3.2.3
and MuseScore Studio 4.7.5 are in this verifier's image. The deliverables are read from private
copies. music/evaluate.py describes the scoring and each change from v1.1; the document Judge
(music/review.py) is called here.
"""

import shutil
import sys
import tempfile
from pathlib import Path

from orbit_verify import judge, write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from music.evaluate import NATIVE, OUTPUTS, evaluate, load_reference  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/output")


def document_judge(prompt, output_schema, files):
    return judge("llm", "document_review", prompt=prompt, output_schema=output_schema, files=files)


def verify() -> dict:
    reference = load_reference(HERE / "assets")
    with tempfile.TemporaryDirectory(prefix="music-verify-") as directory:
        local = Path(directory) / "output"
        local.mkdir()
        for name in OUTPUTS + NATIVE:
            if (OUTPUT / name).is_file():
                try:
                    shutil.copyfile(OUTPUT / name, local / name)
                except OSError:
                    pass  # an unreadable deliverable counts as missing
        work = Path(directory) / "work"
        work.mkdir()
        return evaluate(local, reference, document_judge, work)


write(verify())
