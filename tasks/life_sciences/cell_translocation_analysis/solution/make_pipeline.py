"""Write a CellProfiler 4.2.8 nuclei/cells/cytoplasm pipeline built with CellProfiler's own API.

Run with CellProfiler's Python: /opt/cellprofiler-4.2.8/bin/python make_pipeline.py OUT [JSON]
JSON overrides the settings below. The defaults are this reference solution's own choices, not the
CellProfiler tutorial's (which used 3-class Otsu, 10-40 px, border objects discarded, intensity
declumping, 10 px cells and a shrunken nucleus): nuclei by 2-class minimum cross-entropy, 8-60 px,
border objects kept, shape declumping; cells 6 px beyond the nucleus; cytoplasm = cell - nucleus.
"""

import json
import sys

import cellprofiler_core.preferences as prefs

prefs.set_headless()

from cellprofiler.modules.calculatemath import CalculateMath  # noqa: E402
from cellprofiler.modules.exporttospreadsheet import ExportToSpreadsheet  # noqa: E402
from cellprofiler.modules.identifyprimaryobjects import IdentifyPrimaryObjects  # noqa: E402
from cellprofiler.modules.identifysecondaryobjects import IdentifySecondaryObjects  # noqa: E402
from cellprofiler.modules.identifytertiaryobjects import IdentifyTertiaryObjects  # noqa: E402
from cellprofiler.modules.measurecolocalization import MeasureColocalization  # noqa: E402
from cellprofiler.modules.measureobjectintensity import MeasureObjectIntensity  # noqa: E402
from cellprofiler_core.modules.groups import Groups  # noqa: E402
from cellprofiler_core.modules.images import Images  # noqa: E402
from cellprofiler_core.modules.metadata import Metadata  # noqa: E402
from cellprofiler_core.modules.namesandtypes import NamesAndTypes  # noqa: E402
from cellprofiler_core.pipeline import Pipeline  # noqa: E402

S = {
    "threshold": "Minimum Cross-Entropy", "classes": "Two classes", "middle": "Foreground",
    "diameter": [8, 60], "discard_border": False, "declump": "Shape", "dividing": "Shape",
    "cells": "Distance - N", "expand": 6, "regularization": 0.05, "shrink": False,
}
S.update(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})

pipeline = Pipeline()


def add(module):
    module.set_module_num(len(pipeline.modules()) + 1)
    pipeline.add_module(module)
    return module


add(Images())
md = add(Metadata())
md.wants_metadata.value = False
nt = add(NamesAndTypes())
nt.assignment_method.value = "Images matching rules"
nt.matching_choice.value = "Order"
while len(nt.assignments) < 2:
    nt.add_assignment()
for group, channel, name in zip(nt.assignments, ("w1", "w2"), ("GFP", "DNA")):
    group.rule_filter.value = f'and (file does contain "_{channel}")'
    group.image_name.value = name
    group.load_as_choice.value = "Grayscale image"
add(Groups())

ipo = add(IdentifyPrimaryObjects())
ipo.x_name.value = "DNA"
ipo.y_name.value = "Nuclei"
ipo.size_range.value = tuple(S["diameter"])
ipo.exclude_size.value = True
ipo.exclude_border_objects.value = S["discard_border"]
ipo.unclump_method.value = S["declump"]
ipo.watershed_method.value = S["dividing"]
ipo.use_advanced.value = True
ipo.threshold.threshold_scope.value = "Global"
ipo.threshold.global_operation.value = S["threshold"]
ipo.threshold.two_class_otsu.value = S["classes"]
ipo.threshold.assign_middle_to_foreground.value = S["middle"]

iso = add(IdentifySecondaryObjects())
iso.x_name.value = "Nuclei"
iso.y_name.value = "Cells"
iso.method.value = S["cells"]
iso.image_name.value = "GFP"
iso.distance_to_dilate.value = S["expand"]
iso.regularization_factor.value = S["regularization"]

ito = add(IdentifyTertiaryObjects())
ito.secondary_objects_name.value = "Cells"
ito.primary_objects_name.value = "Nuclei"
ito.subregion_objects_name.value = "Cytoplasm"
ito.shrink_primary.value = S["shrink"]

moi = add(MeasureObjectIntensity())
moi.images_list.value = "GFP"
moi.objects_list.value = "Nuclei, Cytoplasm"

mc = add(MeasureColocalization())
mc.images_list.value = "DNA, GFP"
mc.images_or_objects.value = "Within objects"
mc.objects_list.value = "Nuclei, Cytoplasm"
mc.do_all.value = False
mc.do_corr_and_slope.value = True
for flag in (mc.do_manders, mc.do_rwc, mc.do_overlap, mc.do_costes):
    flag.value = False

cm = add(CalculateMath())
cm.output_feature_name.value = "IntensityRatio"
cm.operation.value = "Divide"
for operand, objects in zip(cm.operands, ("Nuclei", "Cytoplasm")):
    operand.operand_choice.value = "Object"
    operand.operand_objects.value = objects
    operand.operand_measurement.value = "Intensity_MeanIntensity_GFP"

ex = add(ExportToSpreadsheet())
ex.wants_prefix.value = False
ex.wants_overwrite_without_warning.value = True
ex.wants_everything.value = True

with open(sys.argv[1], "w") as f:
    pipeline.dump(f)
print("wrote", sys.argv[1], json.dumps(S))
