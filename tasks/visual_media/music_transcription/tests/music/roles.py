"""Written player identities, independent of MIDI track names and shared patches."""

import re
import unicodedata
from functools import lru_cache


ALIASES = {
    "contrabassoon": r"contra\s*(?:bassoon|fagott[o]?|bsn)|cbsn|c bsn|kfg|cfg|double bassoon",
    "bass trombone": r"(?:bass|b)\s*(?:trombone|tbn|trb|posaune)|trombone bass[o]?",
    "flute": r"flutes?|fl|flauti?|flauto|flote",
    "oboe": r"oboes?|ob|hautbois",
    "clarinet": r"clarinets?|clarinett[ioe]|klarinette|cl|clar|clt",
    "bassoon": r"bassoons?|bsn|bn|fagott[oi]?|fg|fag",
    "horn": r"horns?|hn|corni?|corno|cor",
    "trumpet": r"trumpets?|trpt|tpt|trp|trompet[te]*|tromb[ae]",
    "trombone": r"trombones?|tromboni|tbn|trb|posaune",
    "tuba": r"tuba|tba",
    "timpani": r"timpani|timp|kettledrums?|pauken",
    "glockenspiel": r"glockenspiel|glock|g glock|gkl|glocken|bells",
    "percussion": r"percussion|perc|cymbals?|cym|bass drum|drums?|piatti|gran cassa",
    "harp": r"harp|harpe|harfe|arpa|hp|hrp",
    "keys": r"keys|keyboards?|piano|pianoforte|pno|kbd|klavier",
    "violin": r"violins?|violin[ioe]|vlns?|vl|vn|violons?",
    "viola": r"violas?|viole|vla|va|bratsche",
    "cello": r"(?:violon)?cell[io]|cellos|vc|vlc|vcl|violoncelle",
    "contrabass": r"contrabass(?:o|es)?|contrebasse|double bass(?:es)?|string bass|basses|cb|db|kontrabass",
}


@lru_cache(maxsize=512)
def player(label):
    label = unicodedata.normalize("NFKD", label or "").encode("ascii", "ignore").decode().lower()
    label = " ".join(re.findall(r"[a-z]+", label))
    return next((role for role, pattern in ALIASES.items() if re.search(rf"\b(?:{pattern})\b", label)), None)


def identify_players(score, brief):
    programs = {player(entry["name"]): entry["gm_program"] for entry in brief["instruments"]}
    if None in programs:
        raise ValueError("Unrecognized instrument in the task brief")
    for part in score.parts:
        for note in part.notes:
            note.role = "percussion" if note.percussion else note.role or player(part.name)
            if note.role in programs:
                note.program = programs[note.role]
