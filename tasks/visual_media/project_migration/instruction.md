Repair this complete original music project in Ardour on Linux.
Input: /media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/input/project/project.ardour. This is a faithful source-only
conversion of the original Cubase input, with original notes (including muted
editable material), tempo, meter, controller state, routing and original plugin
state in source-state/. Missing plugin placeholders are deliberately unresolved.
Do not delete, transpose or rearrange music to make an instrument fit.
Original source clues are in project/conversion-manifest.json (plugin names,
IDs, route mappings and state-file hashes), source-state/native-dawproject.xml,
source-state/original-track-archive.xml.gz and source-state/plugins/ (original
presets/state). These describe the original input, not chosen replacements.

Inventory installed LV2/LADSPA/VST plugins and sound libraries into
/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/output/available_plugins.txt. Replace unavailable active
instruments/effects with installed open-source equivalents and choose their
presets, articulations and controller adapters to retain the original sound.
Disabled effects and EQs with every band disabled do not require replacement.
Use active effects that perform the original functions (reverb, compression
or limiting, equalization). Installed plugins and embedded Lua audio effects
can qualify regardless of selector tags. One processor can cover several
originals on a route if the corresponding functions are effective. Set
controls for the source and working levels; bypassed, dry or neutral settings
or a limiter that never engages do not replace active processing. Keep every
original section audible.
Functional equivalence does not require the original proprietary library or
identical waveforms. Preserve the original timbre, articulation and dynamic contour.
Keep original editable event data and track/channel organization. Instrument
adapters may translate controls without deleting the original data.

Save the self-contained editable project and all media/plugin state as
/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/output/migrated_project/migrated_project.ardour.
Export the COMPLETE song from time zero, at 44.1kHz or higher, as
/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/output/mixdown.wav and one solo WAV per sounding instrument
channel in /media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/output/stems/<track_name>.wav.
Use all 21 channel names, including Choir, as listed in software/rubric.txt.
The common reference/delivery/native stem tap is the instrument channel output with its
Inserts/Strip (instrument and track insert effects), before downstream group or
master processing. In Ardour, export that instrument route's audio output ports.
Keep all original routing and group/master effects in the editable project and
mixdown.wav; do not remove them to make stems. Preserve complete effect tails
at each export tap; trailing silence may be trimmed independently, but keep
leading silence and the whole performance. The public native_audio.py
helper implements this stem tap with full=True on a separate project copy;
the stock ardour6-export master output is appropriate for the full mix.
Capture /media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/output/overview.png showing Ardour tracks and plugins.

The project must save and reopen in Ardour, and its playback must agree with
the delivered audio. Deliver complete, finite, unclipped mono or stereo WAVs.
Constant overall gain differences are allowed; preserve changing dynamics,
attacks, sustain and articulation. Controller setters may lose redundant
messages; preserve their effective values and the order of bank/program,
sustain and stateful messages. Software interfaces are documented at
/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/software/rubric.txt.

The preserved and working native project, effective processing, complete
agreeing mix and at least one valid stem are prerequisites for credit.
Of the audio score, 20% is for complete,
audible stems agreeing with playback (all 21); 80% is for timbre and dynamics
on the 20 channels with original recordings. Choir has no reference recording
but its playback and export are checked against the vocal parts and each other.
The inventory and readable Ardour overview are required deliverables. Each
can cost up to 5% of earned audio credit, not the entire score. Inventory
coverage counts all installed plugins in the named formats and all distinct
installed sound libraries, weighting those two lists equally.

Evaluation reopens a copy of output/migrated_project on a clean machine with the
same installed software, where only the installed plugins and sound libraries and
Lua embedded in the project are available. The copy holds the project's regular
files only: a file that a plugin's saved state reaches through a symbolic link is
found again by its file name, among the project's own files and then the
installed sound libraries. The audio is compared with stems of the original
proprietary instruments, so open-source replacements are not expected to reach
full similarity. The machine has no network and no sound device: Ardour's
window runs with its None (Dummy) audio system. ImageMagick's
`import -window root <file>` takes a screenshot of the desktop.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
