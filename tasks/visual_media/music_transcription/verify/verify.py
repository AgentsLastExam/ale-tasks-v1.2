"""Run the released music scorer against captured ALE artifacts."""

import asyncio
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from ale_verify import judge as ale_judge, write
from document_judgment import decode_document_judgment


class EvaluationContext:
    def __init__(self, **kwargs):
        self.total_score = 0.0
        self.events = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    def log_evaluation(self, **entry):
        self.events.append(entry)

    def add_score(self, value):
        self.total_score += value

    def finalize(self, **kwargs):
        pass


evaluation = types.ModuleType("tasks.utils.evaluation")
evaluation.EvaluationContext = EvaluationContext
evaluation.build_vision_content = None
evaluation.llm_multimodal_json = None
utils = types.ModuleType("tasks.utils")
sys.modules.update({"tasks.utils": utils, "tasks.utils.evaluation": evaluation})
from tasks.visual_media.music_transcription import verification as original
from tasks.visual_media.music_transcription.track_extraction import _extract_tracks_full

OUTPUT = Path("/home/user/music_transcription/dorico_prelude/output")
REFERENCE = Path("assets/reference").resolve()
BRIEF = Path("assets/task_brief.json").resolve()


class LocalSession:
    @property
    def interface(self):
        return self

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def write_file(self, path, data):
        Path(path).write_text(data)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def run_command(self, command):
        result = await asyncio.create_subprocess_shell(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        stdout, stderr = await result.communicate()
        return {'stdout': stdout.decode(errors='replace'), 'stderr': stderr.decode(errors='replace'),
                'returncode': result.returncode}


async def main():
    verification = {}
    judged = False

    async def review_documents(pdf_content, rendered_content, screenshot, brief, notation_content):
        nonlocal judged

        async def judge_documents(*, prompt, image_bytes_list, max_tokens=16384):
            nonlocal judged
            rubric = {
                "REJECT": {
                    "score": 0.0,
                    "description": "Screenshot or any submitted PDF part fails the required consistency and completeness checks.",
                },
                "LAYOUT_0": {
                    "score": 0.25,
                    "description": "All document checks pass, but the submitted layout is unusable or unidentified.",
                },
                "LAYOUT_HALF": {
                    "score": 0.5,
                    "description": "All document checks pass and the submitted layout has specific readability defects.",
                },
                "LAYOUT_FULL": {
                    "score": 1.0,
                    "description": "All document checks pass and the submitted layout is readable and professional.",
                },
            }
            with tempfile.TemporaryDirectory(prefix="music-judge-") as temp:
                paths = []
                for i, content in enumerate(image_bytes_list):
                    path = Path(temp) / f"{i:03}.png"
                    path.write_bytes(content)
                    paths.append(str(path))
                adapted = (
                    prompt
                    + '\nReturn ALE\'s required choice and reasoning fields. Put the entire original document-review JSON inside the reasoning string, with no Markdown or prose. Use this compact form: {"notation_ui":true,"same_score":true,"complete_pdf":true,"layout_score":1,"reason":"brief explanation","part_coverage":[["part_id",true,1,2,"staff label","ending evidence"]]}. Include exactly one six-element array for every inventory part_id; use actual 1-based submitted pages and actual visible staff labels and specific ending evidence. For incomplete parts use false, null pages when absent, and explain the missing content in evidence. Keep the JSON under 1900 characters by using very short labels and evidence; do not omit any part. Choose REJECT if any of the three booleans or any part is false; otherwise select the layout rubric matching layout_score. The choice must agree with the JSON.'
                )
                assessment = ale_judge(
                    "llm",
                    "document_review",
                    prompt=adapted + "\n\nChoices: " + str(rubric),
                    files=paths,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "choice": {"enum": list(rubric)},
                            "reasoning": {"type": "string"},
                        },
                        "required": ["choice", "reasoning"],
                    },
                )
                score = rubric[assessment["choice"]]["score"]
                judged = True
                reasoning = assessment["reasoning"]
            return decode_document_judgment(score, reasoning)

        original.judge_documents = judge_documents
        return await released_review(
            pdf_content, rendered_content, screenshot, brief, notation_content
        )

    released_review = original.review_documents
    original.review_documents = review_documents
    task = types.SimpleNamespace(
        metadata={
            "task_brief_path": str(BRIEF),
            "reference_notation_path": str(REFERENCE / "reference.musicxml"),
            "reference_grouping_path": str(REFERENCE / "notation_reference.json"),
            "reference_midi_path": str(REFERENCE / "reference.mid"),
            "variant_name": "dorico_prelude",
            "remote_output_dir": str(OUTPUT),
        }
    )
    score = (await original.evaluate_delivery(task, LocalSession(), _extract_tracks_full))[0]
    if not judged:
        verification["document_review"] = {"score": 0.0}
    verification["v1_1_score"] = {"score": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    asyncio.run(main())
