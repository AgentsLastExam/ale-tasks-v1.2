Goal: Transcribe a recorded piece into musical notation, export both a PDF score and a MIDI file with correct instrument assignments. You may use any music notation software available on the system.

MuseScore 3 is installed on Linux; launch it with `musescore3`. You may use the
editor or scripts. Preserve the complete orchestration, rather than a melody
reduction. The PDF, MusicXML and MIDI must represent the same complete musical work.
MusicXML is the machine-readable export of your score, not a separate transcription.
Alternatively, save the complete MuseScore project as transcription.mscz or
transcription.mscx instead of MusicXML. The evaluator exports that score itself
with MuseScore Studio 4.7.5 (MusicXML with repeats unrolled), which is not installed here.
The evaluator uses .mscz, then .mscx, then MusicXML, in that order.

Read the task specification from task_brief.json at /media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/input/task_brief.json. It contains:
- title: the title of the piece
- composer: the composer of the piece
- tempo_bpm: the tempo of the song
- instruments: list of instruments to transcribe, each with name and GM program number

Input audio files are available in the input directory:
- /media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/input/reference_song.mp3 — MP3 recording of the target song

Steps:
1. Listen to the reference audio to identify all instrumental parts.
2. Open a music notation software and create a new project.
3. Fill in the Title and Composer from task_brief.json in the project info.
4. Add players/instruments matching those listed in task_brief.json.
5. Configure the time signature, key signature, and tempo marking based on what you hear.
6. Transcribe all notes, rhythms, dynamics, articulations, and expression markings for each part.
7. Format the score layout professionally (proper spacing, alignment, readable note density).
8. Configure playback: assign each instrument to the correct General MIDI (GM) program number as specified in task_brief.json.
9. Export outputs:
   - Export a PDF of the full score. Save it as /media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/output/transcription.pdf
   - Export MIDI: save as /media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/output/transcription.mid
   - Save the native MuseScore score as /media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/output/transcription.mscz (or .mscx),
     or export MusicXML (plain or compressed) as /media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/output/transcription.musicxml
10. Take ONE final screenshot of the desktop showing the notation software with the score visible (showing some instrument staves), for example with ImageMagick:
    `import -window root /media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/output/overview.png`

Output files (all saved to /media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/output):
- transcription.pdf: Exported PDF of the complete score with all parts.
- transcription.mid: Exported MIDI file. Use MIDI Program Change messages to set the sounding channels to the GM programs in task_brief.json. Program changes may be shared across tracks on the same port and channel. Use GM percussion for the unpitched player (null program).
- transcription.mscz or transcription.mscx, or transcription.musicxml: The same complete editable score.
- overview.png: Screenshot of the notation software showing the transcribed score with instrument staves visible.

The score starts at time 0 of the recording, so notate any opening silence as rests.
The instrument "Clash Cymbal [Track]" also plays the suspended cymbal and the bass drum.
The machine has no network.
Track order and names, equivalent MIDI encodings, correctly transposed notation,
and alternative readable page layouts are unrestricted.
Where the recording admits different spellings, bar divisions or slur groupings,
choose notation that conveys the same sounding pitches, timing and phrasing.
For example, a scoped legato direction can convey connected playing instead
of slurs. Exact engraving choices are not the target.
GM program numbers in the brief are zero-based; follow the explicit numbers.
Identify the written players by their instrument names or conventional abbreviations
in the score. Instruments that share a playback patch are still distinct players.
Use distinguishable voices or instrument assignments on a shared staff. The score
need not duplicate the MIDI patch numbers for clearly identified players.
Preserve the complete pitches, written rhythms, ornaments, playing techniques,
articulations, pedal spans and relative dynamics of every part in both notation
and playback. Equivalent standard words or symbols and complete written-out
ornaments are accepted, including alternative complete roll rates and grace
timing that preserve the local musical passage. A staccato note and a note of at
most three quarters of its value followed by a rest to its end are equivalent
written forms. Measured two-note tremolo may replace the same written-out
alternation with its rhythm and phrasing intact. Preserve held and detached
notes in playback; normal release margins are fine. Velocity, volume or
expression controllers may convey dynamics. Overall volume scaling is allowed.
For passages without written dynamic markings, retain their expressive loudness
in MIDI playback. Sustain controllers or equivalent extended note releases may
represent pedal regions. Instruments may span multiple staves or MIDI tracks,
and compatible lines may share a MIDI track.
Use readable professional notation with the correct title and composer and no
material collisions or clipping. Cover pages, valid condensed staves and
alternative spacing are accepted.
All four deliverables must be present, usable and related to the same score.
An absent or unusable export, unrelated music, or a screenshot that does not
show the score in a notation editor earns no credit. In an otherwise usable,
matching PDF, local omissions or clipping reduce credit in proportion to the
sounding music not shown across parts and measures. Check the bottom of each
page and the ending for cut-off music.
Missing or inaccurate lines in the transcription itself lose music credit.
Each player's part counts equally, including sparse parts. Correct timing and
duration marks retain most written rhythm credit when legato phrasing differs.
For D.C., D.S., coda and fine, submit your native MuseScore score with playback
navigation intact. Ordinary repeats, numbered endings and transposed instruments
are supported.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
