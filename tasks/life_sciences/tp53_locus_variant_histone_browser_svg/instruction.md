The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network access.

You are a bioinformatics analyst working on a K562 regulatory genomics visualization task.

Task directory:
- `/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base`

Goal:
- Create a genome-browser SVG view for the hg19 TP53 locus: `chr17:7571651-7590910`.
- The view must include both the provided K562 structural variant VCF track and the K562 H3K27ac BigWig signal track at the same time.

Input files:
- Variant calls: `/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/input/ENCFF960SSF.vcf.gz`
- H3K27ac signal: `/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/input/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig`
- Machine-readable task config: `/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/input/task_config.json`

Available software:
- Read both supplied inputs. Available readers include pyBigWig (in `python`), the UCSC Kent BigWig tools `bigWigToBedGraph`, `bigWigInfo` and `bigWigSummary`, and `bcftools`/`tabix`. The VCF is ordinary gzip, not an indexed BGZF file.

Output:
- Save exactly one SVG file to `/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/output/output.svg`, as a regular file (symbolic links are not collected).
- The SVG must be valid XML with an `<svg>` root.
- The SVG should visibly show the locus label `chr17:7,571,651-7,590,910`, the genome build (hg19 or GRCh37) or the genome browser the view follows (UCSC, IGV or WashU) in a label, a coordinate ruler with at least three labelled hg19 chr17 positions inside the locus, the VCF/variant track, and the K562 H3K27ac signal track. Write these labels as SVG `<text>` elements, not converted to path outlines.
- Do not save the final answer under any other filename.
- The locus and VCF positions are 1-based inclusive. Count a record if its local span (POS through END, or the reference span when END is absent) intersects the window or a breakend mate falls in it. Show the result on a labelled lane registered to the ruler. For an empty result, a clearly empty labelled lane or an explicit visible statement such as “VCF: 0 overlapping records” suffices. Neither track names alone nor a data-unavailable message shows a result. Distinguish any file-wide counts from window counts. File totals and method descriptions may accompany, but cannot replace, the window result. Optional call annotations must also agree with the file. K562 can be labelled once for the view.
- Keep the required text, both tracks and the entire signal legible in the static view, including after all panels and annotations are painted. For ruler abbreviations, show the unit, multiplier or additive offset. Check that the plotted window aligns with the labelled positions.

Signal track serialization:
- Encode the actual full-window H3K27ac signal as one x-monotone `<polyline>` or straight-segment `<path>` (M/L/H/V commands, absolute or relative, with optional final Z), a filled `<polygon>` following that contour and closing to a horizontal baseline, or aligned `<rect>` bars sharing a horizontal baseline and the same explicit `stroke` value (`none` is suitable). Bar fill colors may vary. Do not split one signal contour across disconnected paths. The signal's x-extent is exactly the locus `chr17:7,571,651-7,590,910`: draw no flanking data beyond its ends, and run any padding past them along the zero line.
- Choose sampling resolution and plotting scale that preserve the input signal: at least 12 contour samples or 12 bars, spanning at least 400 units horizontally and 30 vertically, with at least 8 signal heights distinguishable at 0.1-unit precision. Each contour sample or bar is the mean or maximum of the bases in its bin, not one base's value; do not smooth across bins. Keep the signal's coordinates at 0.1-unit precision or finer; do not round them to whole units. These are SVG user units after element/group transforms, not genomic coordinates. Do not invent or alter signal values to meet these presentation requirements.
- Use one consistent bin summary. Means may omit uncovered bases or count them as zero; show empty bins as gaps or at the baseline. Equal-width and adaptive bins are both valid. Make boundaries recoverable from bar or step edges, or use bin centres or starts for point samples. For irregularly spaced points, you may supply `data-bin-edges` on the root: space-separated integer offsets in bases from the window start, increasing from 0 to the window length, one more edge than samples. This does not replace plotted geometry.
- Heights are checked numerically, not just by rank. The reader recognizes linear, square root, log1p, log10 and asinh scales. Use one scale throughout, make any reversed axis clear, and preferably name nonlinear scales. For a custom power or scaled log1p/asinh, you can specify `data-scale="power:exponent"`, `data-scale="log1p:factor"` or `data-scale="asinh:factor"` on the root, replacing the parameter with a positive number (the factor multiplies the input). Equivalent parameterizations, such as square root and power 0.5, denote the same scale. The declaration, caption and displayed axis must agree with the data.
- Any other polyline, path, polygon or group of aligned bars that meets these sampling minima is read as this signal too, so keep insets, smoothed overlays and context curves below those minima or leave them out.
- Store finite, unitless numeric geometry directly in `points`, `d`, or rect `x`/`y`/`width`/`height` attributes under the root `<svg>` or nested `<g>` elements. Numeric SVG `transform` attributes are allowed if the resulting contour remains x-monotone and bars remain axis-aligned. Bake nested SVG viewport mappings into the signal coordinates; a root `viewBox` is allowed.
- Make the signal self-contained and visible using presentation attributes or literal inline `style` declarations on the shapes or their groups. Convert signal encodings that depend on Bezier/arc commands (C/S/Q/T/A), `<use>`/`<symbol>`/`<defs>`, raster images, CSS stylesheets/classes/variables, scripts, filters, masks, clipping, or occlusion into the actual geometry described above. Do not rely on those features to construct or hide part of the signal contour.
- These serialization restrictions apply only to the H3K27ac signal and its presentation, not to unrelated text, fonts, labels, or other SVG content. Browser/tool choice and GUI workflow remain unrestricted; you may post-process an export to serialize the signal without changing its scientific content.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
