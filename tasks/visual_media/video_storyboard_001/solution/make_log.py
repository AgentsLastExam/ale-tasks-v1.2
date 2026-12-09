"""Reference solution: the pre-restoration shot log / continuity report of the access copy, as an
archival assistant editor would deliver it (content checked against frames decoded at the file's
presentation timestamps; tests/assets/refevents.json cites the frame times).

Run as the agent, offline: ffprobe and PyAV measure the file (frame rate, duration, decoded
pictures, empty packets) and check a picture decodes at every entry's in point; the timecodes are
computed from those seconds as SMPTE drop-frame timecode at 30000/1001 fps with 00:00:00;00 at the
first frame; python-docx writes the log; LibreOffice renders it to PDF as a check.
usage: make_log.py <film> <storyboard.docx>
"""

import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

import av
import docx
from docx.enum.section import WD_ORIENT
from docx.shared import Pt

FPS = Fraction(30000, 1001)

# (scene, shot, in_s, out_s, framing, action, characters, on-screen text, notes)
ENTRIES = [
    ("0", "1", 0, 6.04, "Card", "Archive identification card, white lettering on black; fades out to black.",
     "—", "漫画 狼は狼だ (1931, 村田安司, 11分) / A Wolf is a Wolf (1931, Yasuji Murata, 11 min)", "Modern archive card, not original."),
    ("1", "1", 6.04, 11.5, "Card", "Production card in an ornamental frame on a mottled ground; fades in.",
     '—', '文部省製作 (Produced by the Ministry of Education)', "Original card. 'NFC' logo lower right from here on."),
    ("1", "2", 11.5, 17.5, "Card", "Main title over a mottled sky: a black wolf silhouette with open mouth standing on a hill, small animal silhouettes below.",
     "Wolf (title art)", "漫画 狼は狼だ (Manga: A Wolf is a Wolf), lettered right to left", "Fade in/out."),
    ("1", "3", 17.5, 18.5, "—", "Black.",
     "—", "—", ""),
    ("1", "4", 18.5, 22, "Card", "Credit card, horizontal lettering read right to left; fades out.",
     "—", "漫画・村田安司 (Manga: Murata Yasuji)", "Card very faint (underexposed); legible only with brightening."),
    ("2", "1", 22, 29, "LS", "Village of thatched-roof houses beside a large tree; dissolve.",
     "—", "—", ""),
    ("2", "2", 29, 46, "LS", "In front of a white house with a hedge a white goat (short horns, beard) and a round, plump white raccoon dog with a bushy tail stand and talk, gesturing.",
     "Goat; raccoon dog (round villager)", "—", ""),
    ("2", "3", 46, 57.5, "LS", "The goat and the raccoon dog walk among tall bare trunks.",
     "Goat; raccoon dog", "—", ""),
    ("2", "4", 57.5, 62, "LS", "The raccoon dog briefly turns into a tall figure in a black coat; the startled goat leaps and falls; the raccoon dog turns back.",
     "Raccoon dog; goat", "—", "Shape-change gag."),
    ("2", "5", 62, 70, "LS / iris CU", "The goat gestures at the raccoon dog, which stands alone; iris close-up of the raccoon dog pleading.",
     "Goat; raccoon dog", "—", ""),
    ("2", "6", 70, 74, "Card", "Dialogue intertitle, vertical.",
     '—', "〝もう威かさないから勘辨しておくれよ…〟 (I won't scare you again, so forgive me)", ''),
    ("2", "7", 74, 90, "Iris CU / LS", "Iris on the raccoon dog; the pair walk on through the woods.",
     "Raccoon dog; goat", "—", ""),
    ("2", "8", 90, 106.6, "MS / LS", "A tree covered in round fruit; the raccoon dog butts the trunk and fruit showers down, then the goat butts it and more fruit falls.",
     "Goat; raccoon dog", "—", ""),
    ("3", "1", 106.6, 120, "LS", "A solid black wolf comes out of the bushes and prowls past the trees.",
     "Wolf", "—", ""),
    ("3", "2", 120, 126, "LS", "Back at the tree the goat and the raccoon dog sit among the fallen fruit and eat it.",
     "Goat; raccoon dog", "—", ""),
    ("3", "3", 126, 134, "LS", "The wolf walks across pale ground onto a rock outcrop and stands on it.",
     "Wolf", "—", ""),
    ("3", "4", 134, 150, "LS", "Among the fallen fruit the goat jumps in fright and collapses flat by the tree; the wolf leaps in and chases the raccoon dog through the woods.",
     "Wolf; goat; raccoon dog", "—", ""),
    ("3", "5", 150, 165, "LS", "The raccoon dog curls into a ball among rocks; the wolf rears up among the rocks; the ball rolls down a slope, hits a tree and uncurls.",
     "Raccoon dog; wolf", "—", ""),
    ("3", "6", 165, 178, "LS", "The wolf stands among the rocks; back in the woods it bends over the goat lying by the tree, lifts it and carries it off.",
     "Wolf; goat", "—", "Fade out."),
    ("4", "1", 178, 188, "Card", "Narrative intertitle, vertical.",
     "—", "其の夜、暴虐な狼に對する對抗策を協議する爲に村会が開かれました (That night the village council met to discuss measures against the violent wolf)", ""),
    ("4", "2", 188, 210, "LS / MS", "Night council indoors under a hanging lamp: village animals, goats among them, sit in a circle and confer.",
     "Goats; raccoon dogs; other villagers", "—", ""),
    ("4", "3", 210, 215, "Card", "Dialogue intertitle.",
     '—', "〝あゝさうだ 好い考へがある あっしにお委せ下さい〟 (Ah, that's it! I have a good idea; leave it to me)", ''),
    ("4", "4", 215, 220, "MS", "The raccoon dog stands up and speaks to the council.",
     "Raccoon dog; council", "—", ""),
    ("4", "5", 220, 222, "Card", "Dialogue intertitle.",
     "—", "〝どうです、こんな風にやって………〟 (How about doing it like this...)", ""),
    ("4", "6", 222, 228, "MS", "Demonstrating its plan, the raccoon dog turns into a tall octopus-like figure with tentacles, then back.",
     "Raccoon dog; council", "—", ""),
    ("4", "7", 228, 232, "Card", "Dialogue intertitle.",
     '—', "〝これで狼の奴を威しておいて、きっと生捕にしてお目にかけます〟 (With this I'll frighten the wolf, surely capture it alive and show it to you)", ''),
    ("4", "8", 232, 236, "Iris CU", "Iris on the raccoon dog, hands on its belly, looking pleased with itself.",
     "Raccoon dog", "—", "Fade out."),
    ("4", "9", 236, 241, "Card", "Narrative intertitle.",
     "—", "翌朝 (Next morning)", ""),
    ("5", "1", 241, 251, "LS", "The raccoon dog walks through the woods, then across open grassland with a few trees.",
     "Raccoon dog", "—", ""),
    ("5", "2", 251, 268, "LS", "The wolf stands and sits on top of a rock ledge; the raccoon dog walks below a rocky mountainside; a wide mountain valley; the wolf leaps off the ledge.",
     "Wolf; raccoon dog", "—", ""),
    ("5", "3", 268, 283.4, "LS / CU", "The raccoon dog waits in front of a white rock wall; the wolf peers out of a dark crevice (close-up of its grinning face).",
     "Raccoon dog; wolf", "—", ""),
    ("5", "4", 283.4, 284.5, "Iris CU", "Iris on the raccoon dog calling out.",
     "Raccoon dog", "—", ""),
    ("5", "5", 284.5, 286.7, "Card", "Dialogue intertitle.",
     "—", "やい狼！ (Hey, wolf!)", ""),
    ("5", "6", 286.7, 287.8, "Iris CU", "Iris on the raccoon dog again.",
     "Raccoon dog", "—", ""),
    ("5", "7", 287.8, 299, "LS", "The raccoon dog turns into a large white bear standing up, intercut with the wolf walking along the rocks; the bear stumbles over a rock and turns back into the raccoon dog.",
     "Raccoon dog; wolf", "—", ""),
    ("5", "8", 299, 311, "LS", "The raccoon dog turns into a tall white octopus-like figure with tentacles; the wolf crouches and snarls at it.",
     "Raccoon dog; wolf", "—", ""),
    ("5", "9", 311, 312, "Card", "Dialogue intertitle.",
     "—", "しまった！ (Oh no!)", ""),
    ("5", "10", 312, 317, "LS", "The wolf leaps over the octopus-like figure as it collapses; the raccoon dog, back in its own shape, hurries along alone in front of the rock wall.",
     "Raccoon dog; wolf", "—", ""),
    ("6", "1", 317, 332, "LS", "The villagers wait by a bare tree; the raccoon dog walks alone through the woods and rejoins them.",
     "Raccoon dog; villagers", "—", ""),
    ("6", "2", 332, 347, "Iris CU / LS", "Iris close-ups of three villagers and of the raccoon dog hanging its head; the group; fade.",
     "Raccoon dog; villagers", "—", "Fade out."),
    ("7", "1", 347, 351.4, "Card", "Narrative intertitle; dissolves into the next shot.",
     "—", "秋も過ぎて冬が訪れました (Autumn passed and winter came)", ""),
    ("7", "2", 351.4, 366, "ELS", "A mountain valley with a small house, which dissolves from autumn grass to deep snow.",
     "—", "—", "Fade out."),
    ("7", "3", 366, 373.5, "ELS", "Snowy village square by a two-storey building: the villagers dance in a ring holding hands; a squirrel sits in a bare tree.",
     "Villagers; squirrel", "—", ""),
    ("7", "4", 373.5, 384, "Iris / MS", "Iris on rabbits dancing hand in hand; the squirrel in the tree raises a telescope and looks through it.",
     "Rabbits; squirrel", "—", ""),
    ("7", "5", 384, 397, "POV (telescope mask)", "Circular telescope view of snowy peaks and slopes; a line of tracks; the black wolf coming down the slope.",
     "Wolf", "—", ""),
    ("7", "6", 397, 401.5, "MS", "The squirrel drops its telescope, falls out of the tree head first, gets up and calls out.",
     "Squirrel", "—", ""),
    ("7", "7", 401.5, 404, "Card", "Dialogue intertitle.",
     "—", "〝狼が山を下りて来たぞーッ〟 (The wolf has come down the mountain!)", ""),
    ("7", "8", 404, 408, "LS", "Rabbits and round villagers run in a line past a building.",
     "Rabbits; villagers", "—", ""),
    ("7", "9", 408, 414.5, "LS", "The wolf walks across the snow below wooded slopes, leaving tracks.",
     "Wolf", "—", ""),
    ("7", "10", 414.5, 421, "MS", "A white squirrel with a large bushy curled tail climbs a ladder fixed to a house wall up to a box at the top.",
     "Squirrel", "—", ""),
    ("7", "11", 421, 446, "LS / MS", "Alarm in the village: round villagers hurry about between the thatched houses and doors; the squirrel on the ladder again; indoors a round, snouted villager sitting by the square hearth in the floor leaps up, a big cloud billows up and it tumbles off the raised floor and runs outside; a small black figure darts into a doorway; a white duck crosses the yard; a rabbit runs past.",
     "Villagers; squirrel; duck; rabbit", "—", ""),
    ("7", "12", 446, 462, "LS", "A round villager hides in a wooden barrel by a house; the wolf walks through the snowy woods; small villagers run and the barrel tips over.",
     "Villagers; wolf", "—", ""),
    ("8", "1", 462, 480, "LS", "A rabbit runs and collides outside a house with a black monkey with a long tail (drawn solid black, light face details); the two run off together.",
     "Rabbit; monkey", "—", ""),
    ("8", "2", 480, 496, "LS", "They hurry past houses to a door; a goat-like villager opens it and they go in.",
     "Rabbit; monkey; goat-like villager", "—", ""),
    ("8", "3", 496, 506.4, "LS / iris CU", "In a room with paper screens the black monkey stands before a goat-like villager on the raised floor and a rabbit; a round straw hat and straw coat hang on the wall; iris close-ups of the monkey.",
     "Monkey; goat-like villager; rabbit", "—", ""),
    ("8", "4", 506.4, 510.5, "Card", "Dialogue intertitle.",
     "—", "〝ようごあす わっしに考へがあるから万事お委せなさい〟 (Very well. I have an idea, so leave everything to me)", ""),
    ("8", "5", 510.5, 511.8, "Iris CU", "Iris on the monkey.",
     "Monkey", "—", ""),
    ("8", "6", 511.8, 515, "LS", "The room again: the monkey before the goat-like villager and the rabbit.",
     "Monkey; goat-like villager; rabbit", "—", ""),
    ("8", "7", 515, 525, "LS", "Outside, the monkey walks off and waves; the goat-like villager and the rabbit watch from the doorway.",
     "Monkey; goat-like villager; rabbit", "—", "Fade out."),
    ("9", "1", 525, 553, "LS", "Among pale boulders the black monkey is joined by a second monkey; the wolf stands at a cliff edge beside a bare trunk, looking around; a distant view of the far cliff top with small pale animals on it; a monkey climbs the cliff face toward the wolf.",
     "Monkeys; wolf; small animals on the far cliff", "—", ""),
    ("9", "2", 553, 554.7, "Iris CU", "Iris on the monkey greeting the wolf.",
     "Monkey", "—", ""),
    ("9", "3", 554.7, 556.7, "Card", "Dialogue intertitle (the monkey).",
     "—", "〝こんにちは 狼の大将！〟 (Hello, chief wolf!)", ""),
    ("9", "4", 556.7, 559, "Iris CU", "Iris on the monkey again, then on the wolf snarling.",
     "Monkey; wolf", "—", ""),
    ("9", "5", 559, 563, "Card", "Dialogue intertitle (the wolf).",
     '—', "〝なんだ、猿公か 好いところへ来たな……… そこ動くな！〟 (What, is that you, monkey? You've come at a good time... Don't move!)", ''),
    ("9", "6", 563, 565.1, "Iris CU", "Iris on the monkey speaking.",
     "Monkey", "—", ""),
    ("9", "7", 565.1, 575.7, "Card", "Dialogue intertitle: the monkey offers to take the wolf across.",
     "—", "〝冗談ちやありませんよ わたしは貴方の臣ちやありませんか、わし達は貴方を山羊の居る川向へお渡し申さうと思ってやって来たのです〟 (No joke! Am I not your subject? We have come to take you across the river to where the goats are)", ""),
    ("9", "8", 575.7, 579.05, "Iris CU", "Iris on the monkey pointing, then on the wolf.",
     "Monkey; wolf", "—", ""),
    ("9", "9", 579.05, 583, "Card", "Dialogue intertitle: the wolf agrees.",
     "—", "〝さうか 宜しい すぐ案内せい〟 (I see. Fine, lead the way at once)", ""),
    ("10", "1", 583, 589, "LS", "The wolf and the monkey at a cliff edge by a tall bare trunk; many black monkeys gather among the rocks.",
     "Wolf; monkey; troop of monkeys", "—", ""),
    ("10", "2", 589, 605, "LS / iris CU", "The monkeys climb the trunk and link into a long chain while the wolf and the monkey watch; iris on the linked monkeys.",
     "Monkeys; wolf", "—", ""),
    ("10", "3", 605, 613, "ELS", "A deep ravine between two cliffs: the chain of monkeys swings out from the treetop and spans the ravine.",
     "Monkeys", "—", ""),
    ("10", "4", 613, 619.6, "LS / MS", "The monkey walks across the chain of monkeys first, alone, while the wolf waits on the near cliff.",
     "Monkey; wolf", "—", ""),
    ("10", "5", 619.6, 621.7, "Card", "Dialogue intertitle.",
     '—', "〝しっかり頼むよ〟 (Hold on firmly, I'm counting on you)", ''),
    ("10", "6", 621.7, 628, "LS / MS", "The monkey reaches the far cliff and beckons to the wolf.",
     "Monkey; wolf", "—", ""),
    ("10", "7", 628, 636.5, "MS", "The wolf steps onto the chain from the near edge and walks out along it.",
     "Wolf", "—", ""),
    ("10", "8", 636.5, 642, "LS / MS", "View down from the chain: rocks in a streaked current (the river) far below; then concentric rings appear and widen around the wolf crouching on the chain.",
     "Wolf", "—", ""),
    ("10", "9", 642, 646, "LS", "On the far cliff the monkey gestures and raises both arms; the wolf on the chain.",
     "Monkey; wolf", "—", ""),
    ("10", "10", 646, 648, "LS", "The chain parts in the middle beneath the wolf; the wolf falls between the cliffs as the two halves swing down and hang against the cliff faces; a white burst rises from the bottom of the ravine.",
     "Wolf; monkeys", "—", ""),
    ("10", "11", 648, 653, "LS", "The villagers crowd a cliff top and cheer with raised arms.",
     "Villagers", "—", "Fade out."),
    ("11", "1", 653, 663, "Card", "Closing narrative intertitle.",
     "—", "それから 山の麓の村には再び幸福な日が返ってまいりました (After that, happy days returned to the village at the foot of the mountain)", ""),
    ("11", "2", 663, 671, "Card", "End card.",
     '—', '狼は狼だ 終 (A Wolf is a Wolf — The End)', "Last 'NFC' logo frame here."),
    ("11", "3", 671, 676.14, "Card", "Archive credit card in Japanese and English.",
     "—", "本作品は、平成28年度 文化芸術振興費補助金（美術館・歴史博物館重点分野推進支援事業）の「映画におけるデジタル保存・活用に関する調査研究」（BDCプロジェクト）により公開するものです。2017年（平成29年）1月 東京国立近代美術館フィルムセンター / The film was made available online as part of the National Project for the Sustainability of Born-Digital Cinema, supported by the Agency for Cultural Affairs, Government of Japan in the fiscal 2016. January, 2017. National Film Center, the Museum of Modern Art, Tokyo", "Modern archive card, not original."),
]


def timecode(seconds: float) -> str:
    """SMPTE drop-frame timecode at 30000/1001 fps, 00:00:00;00 at the first frame."""
    frames = int(round(Fraction(seconds).limit_denominator(1000) * FPS))
    d, m = divmod(frames, 17982)
    frames += 18 * d + (2 * ((m - 2) // 1798) if m > 1 else 0)
    ff, s = frames % 30, frames // 30
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d};{ff:02d}"


def measure(film: str) -> dict:
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=codec_name,width,height,avg_frame_rate:format=duration", "-of",
                            "default=noprint_wrappers=1", film], check=True, capture_output=True, text=True).stdout
    info = dict(line.split("=", 1) for line in probe.splitlines() if "=" in line)
    with av.open(film) as c:
        s = c.streams.video[0]
        empty = pictures = 0
        last = 0.0
        for p in c.demux(s):
            if not p.size:
                empty += p.pts is not None
                continue
            for f in p.decode():
                pictures += 1
                last = float(f.pts * s.time_base)
    for _, _, a, *_ in ENTRIES:
        with av.open(film) as c:
            s = c.streams.video[0]
            c.seek(int((a + 0.4) / s.time_base), stream=s)
            frame = next(f for p in c.demux(s) if p.size for f in p.decode())
            assert frame.width == 400
    assert info["codec_name"] == "theora" and 676 < float(info["duration"]) < 677
    return {"pictures": pictures, "empty": empty, "last": last, **info}


def write(out: Path, m: dict) -> None:
    d = docx.Document()
    sec = d.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    d.styles["Normal"].font.size = Pt(9)
    d.add_heading("Shot log and continuity report — pre-restoration", level=1)
    for line in [
        "Title: 漫画 狼は狼だ / A Wolf is a Wolf (1931), Murata Yasuji; production card: 文部省製作 (Ministry of Education).",
        "Element logged: access copy Yasuji_Murata-_A_Wolf_is_a_Wolf_(1931).ogv — Ogg, Theora 400x300, "
        f"{m['avg_frame_rate']} fps, Vorbis audio; duration {timecode(float(m['duration']))} ({float(m['duration']):.2f} s).",
        "Timecode: SMPTE drop-frame at 29.97 fps, 00:00:00;00 = first frame of the file. TC Out is the first frame of the next entry.",
        "Framing: ELS extreme long shot, LS long shot, MS medium shot, CU close-up, iris = circular mask, POV = point of view.",
    ]:
        d.add_paragraph(line)
    t = d.add_table(rows=1, cols=9)
    t.style = "Table Grid"
    for cell, h in zip(t.rows[0].cells, ["Sc", "Shot", "TC In", "TC Out", "Framing", "Action", "Characters",
                                         "Intertitle / on-screen text (transcription; translation)", "Condition / continuity"]):
        cell.text = h
    for sc, sh, a, b, fr, act, who, txt, note in ENTRIES:
        for cell, v in zip(t.add_row().cells, [sc, f"{sc}.{sh}", timecode(a), timecode(b), fr, act, who, txt, note or "—"]):
            cell.text = v
    d.add_heading("Condition summary", level=2)
    for line in [
        "Monochrome silent animation; the audio track is present but silent throughout (digital silence).",
        "A small 'NFC' archive logo is burnt into the lower-right corner of the picture from 00:00:08 to the end card.",
        f"The file holds {m['pictures']} pictures; {m['empty']} empty Theora packets repeat the previous picture, so times "
        f"are taken from presentation timestamps (last picture at {m['last']:.2f} s), not from a frame count.",
        "Opening identification card (0-6 s) and closing credit (from 671 s) are modern archive additions, not original material.",
        f"The credit card after the main title ({timecode(18.5)}-{timecode(22)}) is badly underexposed and almost invisible at normal brightness.",
        "Intertitles are vertical Japanese in pre-1946 kana usage; translations are working translations.",
    ]:
        d.add_paragraph(line, style="List Bullet")
    out.parent.mkdir(parents=True, exist_ok=True)
    d.save(out)


def check_render(out: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp}/profile", "--headless", "--convert-to", "pdf",
                        "--outdir", tmp, str(out)], check=True, capture_output=True, timeout=300)
        text = subprocess.run(["pdftotext", str(Path(tmp) / (out.stem + ".pdf")), "-"], check=True,
                              capture_output=True, text=True).stdout
    assert "00:00:00;00" in text and "狼は狼だ" in text, text[:500]


if __name__ == "__main__":
    film, out = sys.argv[1], Path(sys.argv[2])
    write(out, measure(film))
    check_render(out)
