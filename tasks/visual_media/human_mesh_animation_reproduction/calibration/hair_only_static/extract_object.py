"""Write one object of an OBJ file, its vertex indices renumbered, as frame_0001.obj .. frame_0060.obj.
usage: python extract_object.py <character.obj> <object name> <out dir>"""
import sys
from pathlib import Path

src, keep, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
lines, name, seen, first = [], None, 0, None
for line in Path(src).read_text().splitlines():
    if line.startswith("o "):
        name = line[2:].strip()
        if name == keep:
            lines.append(line)
        continue
    if line.startswith("v "):
        seen += 1
        if name == keep:
            first = seen if first is None else first
            lines.append(line)
    elif line.startswith("f ") and name == keep:
        lines.append("f " + " ".join(str(int(t.split("/")[0]) - first + 1) for t in line.split()[1:]))
text = "\n".join(lines) + "\n"
out.mkdir(parents=True, exist_ok=True)
for frame in range(1, 61):
    (out / f"frame_{frame:04d}.obj").write_text(text)
print("kept", keep, sum(l.startswith("v ") for l in lines), "vertices")
