"""Judge gate for resample_settings.png (scene2_resample).

The instruction requires a legible capture of 3D Slicer showing the resampling module's input
(roi_mask_1mm), reference (statmap_z_2mm) and nearest-neighbor interpolation. The Judge only
reports what the image shows; the pass rule below decides. Call check() only after the PNG
exists and decodes (verify_outputs.py gates that first).
"""
import re

PROMPT = """\
You are checking one deliverable of a neuroimaging task. The agent was asked to work in the
3D Slicer 5.0.3 desktop application: resample the 1 mm ROI mask roi_mask_1mm.nii.gz onto the
2 mm grid of statmap_z_2mm.nii.gz using nearest-neighbor interpolation, and export a
screenshot of the resample settings. The attached PNG is the screenshot the agent delivered.

Report only what is visibly shown in the image. Do not infer settings that you cannot read,
and do not trust captions or text that merely claim a setting.

- is_slicer_screenshot: true only if the image is a screen capture of the 3D Slicer
  application's own user interface: the whole screen, the Slicer window, or a cropped part of
  it such as the module panel. False for blank, tiny or illegible images; for text, tables or
  diagrams drawn or typed outside Slicer (for example plain text on a plain background, or a
  mock-up of a dialog); for terminals, editors, notebooks or other applications.
- module: the name of the Slicer module whose parameter panel is shown, as written in the
  image (for example "Resample Scalar/Vector/DWI Volume", "Resample Image (BRAINS)",
  "Volumes"); "" if none is visible.
- shows_resample_module: true if the visible parameter panel belongs to a module that
  resamples a volume onto the grid of a reference volume (for example Resample
  Scalar/Vector/DWI Volume or Resample Image (BRAINS)).
- input_volume: the volume selected as the input (the volume being resampled), copied exactly
  as displayed; "" if no input selection is legible.
- reference_volume: the volume selected as the reference (the volume that defines the output
  grid), copied exactly as displayed; "" if none is legible.
- interpolation: the interpolation option that is selected in the panel:
  "nearest_neighbor" (for example the radio button "nn" or the menu value "NearestNeighbor"),
  "linear", "windowed_sinc", "bspline", "other", or "not_visible" if no selected
  interpolation option can be read.
- readable: true if the settings in the image are legible to a person.
- notes: one or two sentences describing what the image shows."""

SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "is_slicer_screenshot",
        "module",
        "shows_resample_module",
        "input_volume",
        "reference_volume",
        "interpolation",
        "readable",
        "notes",
    ],
    "properties": {
        "is_slicer_screenshot": {"type": "boolean"},
        "module": {"type": "string"},
        "shows_resample_module": {"type": "boolean"},
        "input_volume": {"type": "string"},
        "reference_volume": {"type": "string"},
        "interpolation": {
            "type": "string",
            "enum": ["nearest_neighbor", "linear", "windowed_sinc", "bspline", "other", "not_visible"],
        },
        "readable": {"type": "boolean"},
        "notes": {"type": "string"},
    },
}


def _volume(name: str) -> str:
    """Node name as Slicer displays it: drop a file extension and Slicer's _<n> duplicate suffix."""
    name = name.strip().lower()
    name = re.sub(r"\.nii(\.gz)?$", "", name)
    return re.sub(r"_\d+$", "", name)


def passes(verdict: dict) -> bool:
    return (
        verdict["is_slicer_screenshot"] is True
        and verdict["shows_resample_module"] is True
        and verdict["readable"] is True
        and verdict["interpolation"] == "nearest_neighbor"
        and _volume(verdict["input_volume"]) == "roi_mask_1mm"
        and _volume(verdict["reference_volume"]) == "statmap_z_2mm"
    )


def check(png_path: str) -> tuple[bool, dict]:
    from orbit_verify import judge

    verdict = judge(
        "llm",
        "resample_settings_png",
        prompt=PROMPT,
        output_schema=SCHEMA,
        files=[png_path],
    )
    return passes(verdict), verdict
