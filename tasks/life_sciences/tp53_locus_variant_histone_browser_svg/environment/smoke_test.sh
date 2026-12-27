#!/usr/bin/env bash
# Build check (run as the agent with a scratch HOME): tool versions, then each reader on the
# staged inputs and each renderer on a small SVG, offline. usage: smoke_test.sh <task base> <scratch>
set -euo pipefail
base=$1; cd "$2"; in=$base/input
fail() { echo "smoke: $*" >&2; exit 1; }
has() {  # has <pattern> <command...>: the command's output (stdout and stderr) matches
    local pattern=$1 out; shift
    out=$("$@" 2>&1 || true)
    grep -Eq -- "$pattern" <<< "$out" || fail "'$*' does not print $pattern: $(head -3 <<< "$out")"
}
has '^bcftools 1\.13$' bcftools --version
has '\(htslib\) 1\.13' tabix --version
has '\(htslib\) 1\.13' bgzip --version
has '^rsvg-convert version 2\.52\.5' rsvg-convert --version
has 'ImageMagick 6\.9\.11-60' convert -version
has 'xmllint: using libxml version 2091' xmllint --version
has '^Google Chrome 158\.0\.8127\.88' google-chrome --version
has '^bigWigToBedGraph - Convert from bigWig to bedGraph' bigWigToBedGraph
has '^bigWigInfo - Print out information about bigWig file' bigWigInfo
has '^bigWigSummary - Extract summary information from a bigWig file' bigWigSummary
[ "$(nproc)" = 4 ] || fail "nproc is $(nproc), not 4"
[ "$(command -v python)" = /usr/local/bin/python ] || fail "python is $(command -v python)"
command -v cairosvg > /dev/null || fail "cairosvg is not on PATH"
python - <<'PY'
import sys, pyBigWig, pysam, lxml.etree, numpy, scipy, pandas, matplotlib, cairosvg
assert sys.version_info[:2] == (3, 12), sys.version
assert pyBigWig.numpy == 1, "pyBigWig without NumPy support"
versions = {"numpy": numpy.__version__, "matplotlib": matplotlib.__version__, "cairosvg": cairosvg.__version__,
            "pysam": pysam.__version__, "lxml": lxml.etree.__version__}
assert versions == {"numpy": "2.5.4", "matplotlib": "3.11.2", "cairosvg": "2.9.1", "pysam": "0.24.1", "lxml": "6.0.2"}, versions
PY

# The inputs: one timestamp, and the window read three ways (pyBigWig intervals, Kent
# bigWigToBedGraph, Kent bigWigSummary on its zoom levels) agree; the VCF parses.
[ "$(find "$base" -printf '%T@\n' | sort -u | wc -l)" = 1 ] || fail "the task directory holds more than one mtime"
[ "$(find "$base" ! -user user | wc -l)" = 0 ] || fail "the task directory has entries not owned by user"
bigWigInfo "$in/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig" | grep -q '^chromCount: ' || fail "bigWigInfo"
bigWigToBedGraph -chrom=chr17 -start=7571650 -end=7590910 "$in/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig" window.bedGraph
bigWigToBedGraph -range=chr17:7571651-7590910 "$in/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig" range.bedGraph
cmp -s window.bedGraph range.bedGraph || fail "bigWigToBedGraph -range differs from -chrom/-start/-end"
bigWigSummary "$in/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig" chr17 7571650 7590910 24 > summary.txt
python - "$in/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig" window.bedGraph summary.txt <<'PY'
import sys, pyBigWig
bw = pyBigWig.open(sys.argv[1])
# pyBigWig returns the 440 stored 25-bp items; bigWigToBedGraph joins equal neighbours (291 lines).
def per_base(records):
    out = {}
    for a, b, v in records:
        for pos in range(max(int(a), 7571650), min(int(b), 7590910)):
            out[pos] = round(float(v), 3)
    return out
iv = bw.intervals("chr17", 7571650, 7590910)
kent = [line.split("\t") for line in open(sys.argv[2])]
assert len(iv) == 440 and all(c == "chr17" for c, *_ in kent), (len(iv), len(kent))
assert per_base(iv) == per_base([r[1:] for r in kent]) and len(per_base(iv)) == 10985
summary = [float(v) for v in open(sys.argv[3]).read().split()]
assert len(summary) == 24 and max(summary) > 100 and summary.index(max(summary)) >= 20, summary
PY
[ "$(bcftools view -H "$in/ENCFF960SSF.vcf.gz" 2> /dev/null | wc -l)" = 3081 ] || fail "bcftools does not read the 3,081 VCF records"
[ "$(bcftools view -H "$in/ENCFF960SSF.vcf.gz" 2> /dev/null | awk '$1 == "chr17"' | wc -l)" = 90 ] || fail "bcftools: not 90 chr17 records"
gzip -dc "$in/ENCFF960SSF.vcf.gz" > plain.vcf
python - <<'PY'
import hashlib, re
rows, mates = [], []
with open('plain.vcf') as records:
    for line in records:
        if line.startswith('#'):
            continue
        chrom, pos, _, ref, alt, _, _, info = line.split('\t')[:8]
        mates.extend(re.findall(r'[\[\]]([^:\[\]]+):(\d+)[\[\]]', alt))
        if chrom == 'chr17':
            end = re.search(r'(?:^|;)END=(\d+)', info)
            kind = alt.strip('<>').split(':')[0] if alt.startswith('<') else 'BND'
            rows.append((int(pos), int(end[1]) if end else int(pos) + len(ref) - 1, kind))
inventory = ''.join(f'{pos}\t{end}\t{kind}\n' for pos, end, kind in sorted(rows))
overlaps = sum(chrom == 'chr17' and 7571651 <= int(pos) <= 7590910 for chrom, pos in mates)
inventory += f'{len(mates)}\t{overlaps}\n'
assert hashlib.sha256(inventory.encode()).hexdigest() == '8196ba557af0dc165cf35342358a37a261afccfb4ed06cb067f6277aa5bd1520'
PY
python -c 'import pysam, sys; assert sum(1 for _ in pysam.VariantFile(sys.argv[1])) == 3081' plain.vcf

# A small browser-style SVG (matplotlib with SVG text) rendered by every route v1.1 runs used.
python - <<'PY'
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams["svg.fonttype"] = "none"
fig, ax = plt.subplots(figsize=(6, 2))
ax.plot([0, 1, 2, 3], [1, 3, 2, 5]); ax.set_title("chr17 smoke")
fig.savefig("plot.svg")
assert "<text" in open("plot.svg").read()
PY
xmllint --noout plot.svg
rsvg-convert -o rsvg.png plot.svg
cairosvg plot.svg -o cairo.png
convert plot.svg magick.png
google-chrome --headless=new --user-data-dir="$PWD/profile" --screenshot="$PWD/chrome.png" \
    --window-size=800,300 "file://$PWD/plot.svg" > chrome.log 2>&1 || fail "Chrome: $(tail -5 chrome.log)"
for png in rsvg.png cairo.png magick.png chrome.png; do
    file "$png" | grep -q 'PNG image data' || fail "$png is not a PNG"
done
identify -format '%w %h' chrome.png | grep -qx '800 300' || fail "Chrome screenshot size"
echo "smoke test passed"
