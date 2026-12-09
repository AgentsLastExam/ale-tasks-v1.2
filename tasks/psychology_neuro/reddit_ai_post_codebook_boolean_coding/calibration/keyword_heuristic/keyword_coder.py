"""Cheap keyword coder: reads only the input workbook, applies codebook keywords, writes the output.
No reading of posts by a human/LLM; about 15 minutes of work. Usage: keyword_coder.py <input.xlsx> <output.xlsx>"""
import re, sys
from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string as CI
wb = load_workbook(sys.argv[1]); s = wb.active
KW = {
 "J": r"all day|constantly|thinking about|can't stop thinking|obsess|hours", "K": r"rely|can't think|creativ|brain|lazy|critical thinking",
 "L": r"cope|coping|escape|forget|vent|process|emotional", "M": r"can't stop|cannot stop|tried to stop|relapse|keep going back|compuls|quit.*but|again",
 "N": r"anxi|irritab|restless|withdraw|panic|upset", "O": r"school|work|job|grades|class|homework|productiv",
 "P": r"hobb|used to enjoy|lost interest|don't enjoy|boring", "Q": r"ashamed|shame|guilt|embarrass|stigma|pathetic",
 "R": r"environment|unethical|humanity|water|harm", "S": r"quit|stop using|cut back|reduce|delete|uninstall|less",
 "T": r"\d+\s*(hours|hrs|h)\b|screen ?time", "V": r"lonel|isolat|alone|no friends", "W": r"trauma|abuse|grief|died|breakup|divorce|stress",
 "X": r"depress|anxiety|adhd|autis|bipolar|ocd|ptsd|mental health", "AB": r"friend|companion|talk to|connection|relationship",
 "AC": r"escape|distract|avoid", "AD": r"information|research|learn|homework|code|study", "AE": r"fun|roleplay|role-play|story|game|entertain",
 "AF": r"therap|therapist|counsel", "AG": r"nsfw|sexual|sex|intimate|romantic|girlfriend|boyfriend|spicy", "AJ": r"real person|feels real|sentien|alive|love (him|her|it)",
 "AK": r"always (there|available)|24/7|instant|anytime|whenever", "AL": r"support|safe|understood|listens|comfort",
 "AO": r"am i addicted|is this addiction|addicted\?", "AP": r"how (do|can) i (quit|stop)|help me (quit|stop)|any tips|advice",
 "AQ": r"what helped me|my advice|tips for|here's how", "AR": r"rant|vent|frustrat|hate|sick of|ugh",
}
cols = [c for c in range(CI("F"), CI("AR") + 1)]
for r in range(2, 97):
    t = ((s.cell(r, 3).value or "") + " " + (s.cell(r, 4).value or "")).lower()
    v = {c: 0 for c in cols}
    if re.search(r"\bmy (son|daughter|wife|husband|partner|friend|kid|mom|dad|brother|sister|boyfriend|girlfriend)\b.*(addicted|using|obsessed)", t):
        v[CI("G")] = 1
    elif not re.search(r"\b(i|i'm|im|me|my)\b", t):
        v[CI("H")] = 1
    else:
        v[CI("F")] = 1
        for k, pat in KW.items():
            if re.search(pat, t): v[CI(k)] = 1
        # exactly one purpose
        if v[CI("AO")] or v[CI("AP")] or "?" in t: v[CI("AN")] = 1; v[CI("AQ")] = v[CI("AR")] = 0
        elif v[CI("AQ")]: v[CI("AR")] = 0
        elif not v[CI("AR")]: v[CI("AR")] = 1
        for p, ch in (("I", "J K L M N O P Q R S T"), ("U", "V W X Y Z"), ("AA", "AB AC AD AE AF AG AH"), ("AI", "AJ AK AL"), ("AM", "AN AO AP AQ AR")):
            v[CI(p)] = int(any(v[CI(x)] for x in ch.split()))
    for c in cols: s.cell(r, c).value = v[c]
wb.save(sys.argv[2])
