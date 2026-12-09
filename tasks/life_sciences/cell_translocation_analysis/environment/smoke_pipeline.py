"""Build-time smoke pipeline: load every image in the input folder and measure its intensity.

Run with CellProfiler's Python: /opt/cellprofiler-4.2.8/bin/python smoke_pipeline.py OUT.cppipe
"""

import sys

import cellprofiler_core.preferences as prefs

prefs.set_headless()

from cellprofiler.modules.exporttospreadsheet import ExportToSpreadsheet  # noqa: E402
from cellprofiler.modules.measureimageintensity import MeasureImageIntensity  # noqa: E402
from cellprofiler_core.modules.groups import Groups  # noqa: E402
from cellprofiler_core.modules.images import Images  # noqa: E402
from cellprofiler_core.modules.metadata import Metadata  # noqa: E402
from cellprofiler_core.modules.namesandtypes import NamesAndTypes  # noqa: E402
from cellprofiler_core.pipeline import Pipeline  # noqa: E402

pipeline = Pipeline()
for module in (Images(), Metadata(), NamesAndTypes(), Groups(), MeasureImageIntensity(), ExportToSpreadsheet()):
    module.set_module_num(len(pipeline.modules()) + 1)
    pipeline.add_module(module)
modules = pipeline.modules()
modules[1].wants_metadata.value = False
modules[2].single_image_provider.value = "Smoke"
modules[4].images_list.value = "Smoke"
modules[5].wants_prefix.value = False
modules[5].wants_everything.value = True
with open(sys.argv[1], "w") as f:
    pipeline.dump(f)
