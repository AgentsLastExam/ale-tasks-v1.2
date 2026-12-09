"""Build-time smoke pipeline for CellProfiler 4.2.8, written with cellprofiler_core's API.

It loads 6-1.jpg as a colour image, combines it to grey and identifies bright objects with
CellProfiler's default automatic threshold, then exports their measurements: enough to exercise
the image loaders, the Java bridge, the modules and the spreadsheet export headless.
usage: /opt/cellprofiler-4.2.8/bin/python smoke_pipeline.py <out.cppipe>
"""
import sys

import cellprofiler_core.preferences as prefs

prefs.set_headless()
from cellprofiler_core.modules.groups import Groups
from cellprofiler_core.modules.images import Images
from cellprofiler_core.modules.metadata import Metadata
from cellprofiler_core.modules.namesandtypes import NamesAndTypes
from cellprofiler_core.pipeline import Pipeline
from cellprofiler.modules.colortogray import ColorToGray
from cellprofiler.modules.exporttospreadsheet import ExportToSpreadsheet
from cellprofiler.modules.identifyprimaryobjects import IdentifyPrimaryObjects

names = NamesAndTypes()
names.assignment_method.value = "Images matching rules"
names.assignments[0].rule_filter.value = 'and (file does contain "6-1")'
names.assignments[0].image_name.value = "Plate"
names.assignments[0].load_as_choice.value = "Color image"
gray = ColorToGray()
gray.image_name.value = "Plate"
gray.grayscale_name.value = "PlateGray"
objects = IdentifyPrimaryObjects()
objects.x_name.value = "PlateGray"
objects.y_name.value = "Spots"
export = ExportToSpreadsheet()
export.wants_prefix.value = False
pipeline = Pipeline()
for number, module in enumerate([Images(), Metadata(), names, Groups(), gray, objects, export], 1):
    module.set_module_num(number)
    pipeline.add_module(module)
with open(sys.argv[1], "w") as f:
    pipeline.dump(f, save_image_plane_details=False)
