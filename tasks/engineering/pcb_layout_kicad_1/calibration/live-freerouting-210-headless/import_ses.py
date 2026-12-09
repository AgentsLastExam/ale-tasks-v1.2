"""pcbnew: import a Specctra session into a board, refill its zones and save it.
usage: import_ses.py <board> <in.ses>"""
import sys, pcbnew as p
b = p.LoadBoard(sys.argv[1])
assert p.ImportSpecctraSES(b, sys.argv[2])
p.ZONE_FILLER(b).Fill(b.Zones())
p.SaveBoard(sys.argv[1], b)
print("tracks", len(b.GetTracks()))
