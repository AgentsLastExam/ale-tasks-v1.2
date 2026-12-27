#!/usr/bin/env bash
# Reference solution, run as the agent user without network: the reference notation (assets/)
# delivered as MusicXML with its metronome mark kept once (music21 wrote it into all 29 parts,
# which MuseScore engraves as 29 stacked marks) and staff labels on every system, MuseScore 3's
# PDF on A3 with empty staves hidden and its MIDI export, and a screenshot of MuseScore 3
# showing the score. It shows that
# the verifier can award full credit and that the image produces every deliverable offline;
# transcribing the recording is what only an agent run shows.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/visual_media/music_transcription/dorico_prelude/output
work=$(mktemp -d)
export DISPLAY=${DISPLAY:-:1}

python - "$here/assets/reference.musicxml" "$out/transcription.musicxml" <<'PY'
import sys
from xml.etree import ElementTree

tree = ElementTree.parse(sys.argv[1])
# Staff labels on every system: parts without an abbreviation get their name as one.
for definition in tree.getroot().findall("part-list/score-part"):
    abbreviation = definition.find("part-abbreviation")
    if abbreviation is None:
        abbreviation = ElementTree.Element("part-abbreviation")
        anchor = definition.find("part-name-display")
        if anchor is None:
            anchor = definition.find("part-name")
        definition.insert(list(definition).index(anchor) + 1, abbreviation)
    if not (abbreviation.text or "").strip():
        abbreviation.text = definition.findtext("part-name")
for part in tree.getroot().findall("part")[1:]:
    for measure in part.findall("measure"):
        for direction in measure.findall("direction"):
            if direction.find("direction-type/metronome") is not None or direction.find("sound[@tempo]") is not None:
                measure.remove(direction)
tree.write(sys.argv[2], encoding="UTF-8", xml_declaration=True)
PY

cat > "$work/a3.mss" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<museScore version="3.01">
  <Style>
    <pageWidth>11.69</pageWidth>
    <pageHeight>16.54</pageHeight>
    <pagePrintableWidth>10.9</pagePrintableWidth>
    <pageEvenTopMargin>0.4</pageEvenTopMargin>
    <pageEvenBottomMargin>0.4</pageEvenBottomMargin>
    <pageOddTopMargin>0.4</pageOddTopMargin>
    <pageOddBottomMargin>0.4</pageOddBottomMargin>
    <staffDistance>5</staffDistance>
    <akkoladeDistance>5</akkoladeDistance>
    <minSystemDistance>6</minSystemDistance>
    <hideEmptyStaves>1</hideEmptyStaves>
    <Spatium>0.85</Spatium>
  </Style>
</museScore>
XML

cd "$work"
musescore3 -S a3.mss -o transcription.mscz "$out/transcription.musicxml" > convert.log 2>&1
musescore3 -o "$out/transcription.pdf" transcription.mscz >> convert.log 2>&1
musescore3 -o "$out/transcription.mid" transcription.mscz >> convert.log 2>&1

# The screenshot: MuseScore 3 with the score open, maximised and scrolled to its last page.
musescore3 transcription.mscz > gui.log 2>&1 &
title="MuseScore 3: transcription"
for _ in $(seq 1 90); do
  if xdotool search --name "$title" > /dev/null 2>&1; then break; fi
  sleep 2
done
sleep 10
wmctrl -r "$title" -b add,maximized_vert,maximized_horz || true
window=$(xdotool search --name "$title" | head -n 1)
xdotool windowactivate --sync "$window" || true
xdotool key --window "$window" ctrl+End || true
sleep 5
import -window root "$out/overview.png"
pkill -x musescore3 || true
