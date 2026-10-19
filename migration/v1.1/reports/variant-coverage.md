# v1.1 source-declared variant coverage

The migration covers only the first (index 0) variant ALE executes for each
task. Other variants declared in source are out of scope. The table records
multi-entry literal assignments with `VARIANT` in their name and multi-variant
task cards found in the frozen v1.1 source. It is an audit of those declarations,
not proof that dynamically generated variants have been found.

On 2026-10-18, the release Linux and Windows images and the corresponding
`gs://ale-data-public/v1.1/` task-data prefixes each exposed only the staged
variant listed below. The remaining declarations lack confirmed v1.1 input and
protected-reference assets in these sources and are out of scope. On 2026-10-18,
the frozen `c53bb8d57a8cb456db207377a9901bcefb364ec1` release's `TaskLoader`
was called with index 0 for each listed task. The returned metadata variant
matched the staged variant in every case. For checkpoint consolidation, `torch`
and `safetensors.torch` were stubbed solely to allow importing the scorer. For
music transcription, `mido`, `pretty_midi`, and the evaluation module were
stubbed solely to allow loading the task definition. The other 11 loaded without
stubs. These checks establish variant selection only; input, scorer and agent
parity still need separate verification.

| Task ID | Source declarations | Staged v1.1 variant |
| --- | ---: | --- |
| `business_finance/taxform_4_1` | 5 | `variant_1` |
| `computing_math/mp_checkpoint_consolidation_v2` | 2 | `base` |
| `engineering/Analog_Active` | 5 | `Analog_Active_v1` |
| `engineering/gcode` | 18 | `125162_319` |
| `health_medicine/crf_sdtm_mapping_1` | 3 | `base` |
| `health_medicine/obermeyer_bias_reproduction` | 2 | `base` |
| `health_medicine/wsi_tumor_localization_1` | 3 | `center_point` |
| `life_sciences/tp53_locus_variant_histone_browser_svg` | 5 | `base` |
| `psychology_neuro/celegans_neuron_tracking` | 4 | `137` |
| `visual_media/music_transcription` | 6 | `dorico_prelude` |
| `visual_media/project_migration` | 5 | `celeste_symphonic_suite` |
| `visual_media/skeletal_animation_reproduction` | 5 | `skeletal_animation_reproduction_singing_anime_character` |
| `visual_media/uv_reproduction` | 10 | `uv_reproduction_anime_singing_girl` |

## Other public bucket prefixes

An additional read-only audit on 2026-10-18 found older, unversioned variant
prefixes outside `v1.1/`. `crf_sdtm_mapping_1/vs` and `/ds`,
`mp_checkpoint_consolidation_v2/variant_2`, and three white-cyborg animation
variants expose only an individual contract or brief in those prefixes; the
necessary input and reference bundles were not found there. Three additional
`uv_reproduction` variants (stylized panda, MUJI paper bag and samurai) expose
multiple input and reference objects, but these other variants are out of scope
and are not verified v1.1 assets.

For the selected anime variant, the unversioned raw OBJ and two previews match
the v1.1 inputs byte-for-byte, but its input manifest and UV-layout preview do
not. Its evaluation configuration matches the v1.1 reference, but describes a
contract pending implementation and does not establish the provenance of the
other variants. Therefore the older variant directories cannot be assumed
equivalent to the frozen v1.1 image or evaluator without per-variant evidence. No additional
variant has yet been admitted or validated.

The deferred GPU task `visual_media/chroma_key_from_reference` declares six
variants and is excluded from current migration. Assets outside the two release
images and the public v1.1 prefix may exist; historical archives would need to
be checked against the frozen v1.1 task revisions before treating them as evidence.
