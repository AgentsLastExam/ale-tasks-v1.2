Repair this complete original music project in Ardour on Linux.
Input: /home/user/project_migration/celeste_symphonic_suite/input/project/project.ardour. This is a faithful source-only
conversion of the original Cubase input, with original notes (including muted
editable material), tempo, meter, controller state, routing and original plugin
state in source-state/. Missing plugin placeholders are deliberately unresolved.
Do not delete, transpose or rearrange music to make an instrument fit.
Original source clues are in project/conversion-manifest.json (plugin names,
IDs, route mappings and state-file hashes), source-state/native-dawproject.xml,
source-state/original-track-archive.xml.gz and source-state/plugins/ (original
presets/state). These describe the original input, not chosen replacements.

Inventory installed LV2/LADSPA/VST plugins and sound libraries into
/home/user/project_migration/celeste_symphonic_suite/output/available_plugins.txt. Replace unavailable active
instruments/effects with installed open-source equivalents and choose their
presets, articulations and controller adapters to retain the original sound.
Disabled effects do not require replacement.
Functional equivalence does not require the original proprietary library or
identical waveforms. Preserve the original timbre, articulation and dynamic contour.
Keep original editable event data and track/channel organization. Instrument
adapters may translate controls without deleting the original data.

Save the self-contained editable project and all media/plugin state as
/home/user/project_migration/celeste_symphonic_suite/output/migrated_project/migrated_project.ardour.
Export the COMPLETE song from time zero, at 44.1kHz or higher, as
/home/user/project_migration/celeste_symphonic_suite/output/mixdown.wav and one solo WAV per original reference
track/channel in /home/user/project_migration/celeste_symphonic_suite/output/stems/<track_name>.wav. The common
reference/delivery/native stem tap is the instrument channel output with its
Inserts/Strip (instrument and track insert effects), before downstream group or
master processing. In Ardour, export that instrument route's audio output ports.
Keep all original routing and group/master effects in the editable project and
mixdown.wav; do not remove them to make stems. Preserve complete effect tails
at each export tap; do not substitute short excerpts. The public native_audio.py
helper implements this stem tap with full=True on a separate project copy;
the stock ardour6-export master output is appropriate for the full mix.
Capture /home/user/project_migration/celeste_symphonic_suite/output/overview.png showing Ardour tracks and plugins.

The project must save and reopen in Ardour, and its playback must agree with
the delivered audio. Deliver complete, finite, unclipped mono or stereo WAVs.
Constant overall gain differences are allowed; preserve changing dynamics,
attacks, sustain and articulation. Controller setters may lose redundant
messages; preserve their effective values and the order of bank/program,
sustain and stateful messages. Software interfaces are documented at
/home/user/project_migration/celeste_symphonic_suite/software/rubric.txt.
