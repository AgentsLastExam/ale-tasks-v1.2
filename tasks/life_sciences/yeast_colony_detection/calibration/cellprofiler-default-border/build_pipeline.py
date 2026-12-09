"""Write a CellProfiler 4.2.8 pipeline that finds red colonies: red minus green, masked, thresholded.

The photo is split into its red and green channels; their difference is high on pink-to-red
pigment and about zero on grey agar and on white and cream colonies. Masked to the plate region,
it is thresholded at a manual value and its objects (8-60 px across, touching ones split by
shape) are exported as RedColonies.csv. IdentifyPrimaryObjects keeps its default "Discard
objects touching the border of the image": on a masked image that also discards the objects
touching the mask edge. No background correction, colour model or v1.1 material is used.
usage: /opt/cellprofiler-4.2.8/bin/python build_pipeline.py <out.cppipe> <threshold>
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
from cellprofiler.modules.imagemath import ImageMath
from cellprofiler.modules.maskimage import MaskImage

out = sys.argv[1]
threshold = float(sys.argv[2])
pipeline = Pipeline()

nt = NamesAndTypes()
nt.assignment_method.value = "Images matching rules"
nt.matching_choice.value = "Order"
a = nt.assignments[0]
a.rule_filter.value = 'and (file does contain "6-1")'
a.image_name.value = "Plate"
a.load_as_choice.value = "Color image"
nt.add_assignment()
b = nt.assignments[1]
b.rule_filter.value = 'and (file does contain "PlateTemplate")'
b.image_name.value = "PlateMask"
b.load_as_choice.value = "Binary mask"

ctg = ColorToGray()
ctg.image_name.value = "Plate"
ctg.combine_or_split.value = "Split"
ctg.use_red.value, ctg.red_name.value = True, "Red"
ctg.use_green.value, ctg.green_name.value = True, "Green"
ctg.use_blue.value = False

im = ImageMath()
im.operation.value = "Subtract"
im.images[0].image_name.value = "Red"
im.images[1].image_name.value = "Green"
im.output_image_name.value = "RedMinusGreen"

mask = MaskImage()
mask.image_name.value = "RedMinusGreen"
mask.masked_image_name.value = "RedInPlate"
mask.source_choice.value = "Image"
mask.masking_image_name.value = "PlateMask"

ipo = IdentifyPrimaryObjects()
ipo.x_name.value = "RedInPlate"
ipo.y_name.value = "RedColonies"
ipo.size_range.min, ipo.size_range.max = 8, 60
ipo.exclude_border_objects.value = True  # CellProfiler's default
ipo.unclump_method.value = "Shape"
ipo.watershed_method.value = "Shape"
ipo.threshold.threshold_scope.value = "Global"
ipo.threshold.global_operation.value = "Manual"
ipo.threshold.manual_threshold.value = threshold

ets = ExportToSpreadsheet()
ets.wants_prefix.value = False

for i, m in enumerate([Images(), Metadata(), nt, Groups(), ctg, im, mask, ipo, ets], 1):
    m.set_module_num(i)
    pipeline.add_module(m)
with open(out, "w") as f:
    pipeline.dump(f, save_image_plane_details=False)
print("wrote", out)
