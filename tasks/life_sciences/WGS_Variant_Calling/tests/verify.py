"""Score the WGS_Variant_Calling deliverables: v1.1's ten 0.1 checks, measured.

Weights and thresholds are v1.1's. Every check reads the collected output/ files (links are not
collected) and this verifier's own assets (assets/: the chr17 FASTA, the GIAB HG002 v4.2.1 chr17
truth and confident BED v1.1 scored with, and copies of the two input FASTQs).

0.1  QC reports: region_R1_fastqc.html and region_R2_fastqc.html are FastQC reports (title
     "<file> FastQC Report", any file name) with FastQC's own structure: a Basic Statistics table
     whose Filename is the title's file, with File type and Encoding rows and the values of the
     right mate's input (Total Sequences 139991, %GC as FastQC computes it: floor(100 x GC /
     ACGT bases), 48 for both; Sequence length 42-250 for mate 1 and 35-250 for mate 2, which is
     how a report is tied to its mate whatever the file was called), and the module summary with
     a PASS, WARNING or FAIL mark for each of FastQC's nine core modules. multiqc_report.html is a
     MultiQC report whose General Statistics table has a row for each mate with FastQC's Total
     Sequences and %GC agreeing with the input at display precision. A row belongs to a mate when
     its sample name, reduced to its last " | " part (multiqc -d) and stripped of .fastq.gz,
     .fq.gz, .fastq, .fq and _fastqc (multiqc -s), is region_R1/region_R2 or the name of the file
     that mate's FastQC report describes. v1.1 accepted any file of >= 100 bytes.
0.1  flagstat.txt, in any native samtools flagstat format (default text, -O tsv, -O json; other
     lines such as warnings are ignored), lists the same QC-passed and QC-failed counts as this
     verifier's `samtools flagstat` of the delivered BAM, for all 16 count categories, including
     both duplicate rows. QC-passed mapped / total >= 95 %, measured on the BAM.
0.1  duplication_metrics.txt is a Picard DuplicationMetrics table or samtools markdup stats
     (-s/-f text). Its duplicate reads D (UNPAIRED_READ_DUPLICATES + 2 x READ_PAIR_DUPLICATES,
     or DUPLICATE PAIR + DUPLICATE SINGLE) and examined reads E (UNPAIRED_READS_EXAMINED + 2 x
     READ_PAIRS_EXAMINED, or EXAMINED) must agree with the delivered BAM. With duplicates
     marked, D must be within max(10, 0.5 %) of either count of duplicate-flagged reads, the
     primary mapped ones (Picard's definition) or all primary ones (flagstat's "primary
     duplicates": samtools markdup also flags the unmapped mates of duplicate singletons), since
     Picard and samtools mark a handful of reads differently; E within max(10, 0.1 %) of its
     primary mapped reads. With duplicates removed (no flagged read), E - D must match its primary
     mapped reads the same way and the BAM must really lack at least D (less that tolerance) of
     the 2 x 139,991 input reads; dropping unmapped reads as well still passes. A Picard
     PERCENT_DUPLICATION must equal the library row's D / E within 0.0005 (a fraction; values
     rounded to three decimals pass). D / E <= 20 %, v1.1's bound. A Picard table needs all four
     count columns (UNPAIRED_READS_EXAMINED, READ_PAIRS_EXAMINED, UNPAIRED_READ_DUPLICATES,
     READ_PAIR_DUPLICATES); without them its read counts cannot be formed.
     The two checks above need a usable BAM: region.markdup.bam (<= 2 GiB) passes
     `samtools quickcheck`, is coordinate-sorted on chr17 (LN 83257441), its index
     (region.markdup.bam.bai, or Picard's region.markdup.bai) agrees with it (idxstats totals and
     a chr17 query equal the streamed record count), every read name is an input read name, and
     it holds primary records for at least 90 % of the 279,982 input reads, counted per mate (an
     alignment of mate 1 alone has half).
0.1  variants.filtered.vcf.gz is BGZF (every block's BC header, the EOF block), > 50 bytes and
     <= 10 MB, and has reference-compatible coordinates and REF throughout, including records
     ignored for accuracy; variants.filtered.vcf.gz.tbi is a tabix index whose chr17
     query returns the VCF's own chr17 record count (at least one); rtg_summary.csv has the
     exact header Type,Precision,Sensitivity,F_measure (after a UTF-8 byte-order mark) and SNP
     and INDEL rows with three finite numbers or NA per row. v1.1 checked 4 magic bytes of the index.
0.6  Six gates on the VCF against the truth (wgs_scoring.py): SNP F1, precision, recall >= 0.99;
     INDEL F1 >= 0.94, precision >= 0.97, recall >= 0.91. A VCF that cannot be scored fails
     these six with the reason and leaves the other checks standing (v1.1 raised, and the run
     got an evaluation error).

All htslib work (samtools, tabix) runs in a subprocess as nobody, with a time limit and memory
and file-size limits, on copies. Each copy is made by root in a fresh root-owned directory
(0755, not writable by nobody) created after the previous tool processes have exited, through
O_CREAT|O_EXCL|O_NOFOLLOW and fchmod on the descriptor. Deliveries are opened with O_NOFOLLOW
and must be regular files (a link, directory or FIFO in a deliverable's place is missing), and
their size is checked on the open descriptor before reading. A problem with a delivery is a
failed check with its reason; a problem with this verifier's assets raises.
"""

from __future__ import annotations

import csv
import gzip
import html
import io
import json
import math
import os
import re
import resource
import shutil
import stat
import struct
import subprocess
import tempfile
import threading
import zlib
from pathlib import Path

import wgs_scoring as S

OUT = Path("/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base/output")
ASSETS = Path("assets")
INPUT_PAIRS = 139_991
CONTIG, CONTIG_LENGTH = "chr17", 83_257_441
MIN_MAPPING_RATE, MAX_DUPLICATION_RATE = 95.0, 20.0
GATES = [("snp", "f1", 0.99), ("snp", "precision", 0.99), ("snp", "recall", 0.99),
         ("indel", "f1", 0.94), ("indel", "precision", 0.97), ("indel", "recall", 0.91)]
SMALL = 1_000_000          # flagstat, duplication metrics, CSV, TBI
HTML = 64_000_000
BAM = 2 * 1024**3
BAI = 64_000_000
NOBODY = 65534


class Failed(Exception):
    """A delivery problem: the check fails with this reason."""


# ---------------------------------------------------------------- reading deliveries

def path_of(name: str) -> Path:
    path = OUT / name
    if path.is_symlink():
        raise Failed(f"{name} is a symbolic link")
    if not path.is_file():
        raise Failed(f"{name} is missing")
    return path


def open_regular(path: Path, limit: int) -> int:
    """A read descriptor on a regular file of at most limit bytes; never follows a link."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise Failed(f"{path.name} is missing or not a regular file ({exc.strerror})") from exc
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode):
        os.close(fd)
        raise Failed(f"{path.name} is not a regular file")
    if info.st_size > limit:
        os.close(fd)
        raise Failed(f"{path.name} has {info.st_size} bytes, more than {limit}")
    return fd


def read(name: str, limit: int) -> bytes:
    fd = open_regular(path_of(name), limit)
    with os.fdopen(fd, "rb") as handle:
        return handle.read(limit + 1)


def text(data: bytes) -> str:
    return data.decode("utf-8-sig", errors="replace")


# ---------------------------------------------------------------- sandboxed tools

def _limits(seconds: int):
    def apply():
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
        resource.setrlimit(resource.RLIMIT_AS, (3 * 1024**3, 3 * 1024**3))
        resource.setrlimit(resource.RLIMIT_FSIZE, (256 * 1024**2, 256 * 1024**2))
        if os.geteuid() == 0:
            os.setgroups([])
            os.setgid(NOBODY)
            os.setuid(NOBODY)
    return apply


def tool(argv: list[str], scratch: Path, seconds: int = 300, check: bool = True) -> str:
    try:
        done = subprocess.run(argv, cwd=scratch, capture_output=True, timeout=seconds,
                              preexec_fn=_limits(seconds), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as exc:
        raise Failed(f"{argv[0]} {argv[1]} timed out after {seconds} s") from exc
    if check and done.returncode != 0:
        err = done.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
        raise Failed(f"{' '.join(argv[:2])} failed ({done.returncode}): {err[0][:200]}")
    return done.stdout.decode("utf-8", "replace")


def count(argv: list[str], scratch: Path) -> int:
    out = tool(argv, scratch).strip()
    if not out.isdigit():
        raise Failed(f"{' '.join(argv[:3])} printed {out[:60]!r}, not a count")
    return int(out)


def primary_reads(scratch: Path, seconds: int = 600):
    """(name, flag) of the BAM's primary records, streamed (records carry sequences)."""
    proc = subprocess.Popen(["samtools", "view", "-F", "0x900", "a.bam"], cwd=scratch,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, preexec_fn=_limits(seconds))
    timer = threading.Timer(seconds, proc.kill)
    timer.start()
    try:
        for raw in proc.stdout:
            fields = raw.split(b"\t", 2)
            name = fields[0].decode("utf-8", "replace")
            flag = int(fields[1]) if len(fields) > 1 and fields[1].isdigit() else 0
            yield (name[:-2] if name[-2:] in ("/1", "/2") else name), flag
    finally:
        timer.cancel()
        proc.stdout.close()
        code = proc.wait()
    if code != 0:
        raise Failed(f"samtools view of region.markdup.bam failed ({code})")


def stage_dir(scratch: Path, label: str) -> Path:
    """A fresh root-owned directory for one stage's copies, readable but not writable by nobody."""
    path = scratch / label
    os.mkdir(path, 0o755)
    os.chmod(path, 0o755)
    return path


def stage(directory: Path, source: Path, name: str, limit: int) -> None:
    """Copy a delivery into a stage directory: exclusive create, no link followed, fchmod."""
    src = open_regular(source, limit)
    try:
        dst = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            while chunk := os.read(src, 1 << 20):
                os.write(dst, chunk)
            os.fchmod(dst, 0o644)
        finally:
            os.close(dst)
    finally:
        os.close(src)


# ---------------------------------------------------------------- QC reports

FASTQC_CORE_MODULES = (
    "Basic Statistics", "Per base sequence quality", "Per sequence quality scores",
    "Per base sequence content", "Per sequence GC content", "Per base N content",
    "Sequence Length Distribution", "Sequence Duplication Levels", "Overrepresented sequences")
_INPUT_FACTS: dict = {}


def input_facts() -> dict:
    """Read names and, per mate, FastQC's Basic Statistics values, from the verifier's FASTQ copies."""
    if _INPUT_FACTS:
        return _INPUT_FACTS
    names: set[str] = set()
    for mate in ("R1", "R2"):
        gc = at = reads = 0
        shortest, longest = 1 << 30, 0
        with gzip.open(ASSETS / f"region_{mate}.fastq.gz", "rb") as handle:
            for number, line in enumerate(handle):
                if number % 4 == 0:
                    name = line[1:].split()[0].decode("ascii")
                    names.add(name[:-2] if name[-2:] in ("/1", "/2") else name)
                    reads += 1
                elif number % 4 == 1:
                    seq = line.rstrip(b"\r\n")
                    shortest, longest = min(shortest, len(seq)), max(longest, len(seq))
                    gc += seq.count(b"G") + seq.count(b"C")
                    at += seq.count(b"A") + seq.count(b"T")
        _INPUT_FACTS[mate] = {"total": reads, "length": f"{shortest}-{longest}", "gc": gc * 100 // (gc + at)}
    if len(names) != INPUT_PAIRS or any(_INPUT_FACTS[m]["total"] != INPUT_PAIRS for m in ("R1", "R2")):
        raise RuntimeError(f"verifier FASTQ copies hold {len(names)} names, not {INPUT_PAIRS}")
    _INPUT_FACTS["names"] = names
    return _INPUT_FACTS


def _strip_tags(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html)).strip()


SAMPLE_SUFFIXES = (".fastq.gz", ".fq.gz", ".fastq", ".fq", "_fastqc")


def sample_name(raw: str) -> str:
    """A MultiQC or FastQC sample name reduced as MultiQC's own naming options vary it."""
    name = html.unescape(raw).split(" | ")[-1].strip()
    stripped = True
    while stripped:
        stripped = False
        for suffix in SAMPLE_SUFFIXES:
            if name.endswith(suffix) and len(name) > len(suffix):
                name, stripped = name[: -len(suffix)], True
    return name


def fastqc(name: str, mate: str) -> str:
    """Check one FastQC report against its mate's input; return the sample name it describes."""
    want = input_facts()[mate]
    other = input_facts()["R2" if mate == "R1" else "R1"]
    page = text(read(name, HTML))
    title = re.search(r"<title>\s*([^<]*?)\s+FastQC Report\s*</title>", page)
    if not title:
        raise Failed(f"{name} is not a FastQC report")
    source = title.group(1).strip()
    basic = re.search(r">Basic Statistics</h2>\s*<table>(.*?)</table>", page, re.S)
    if not basic:
        raise Failed(f"{name} has no FastQC Basic Statistics table")
    rows = {_strip_tags(k): _strip_tags(v)
            for k, v in re.findall(r"<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>", basic.group(1), re.S)}
    expected = {"Filename": source, "Total Sequences": str(want["total"]),
                "Sequence length": want["length"], "%GC": str(want["gc"])}
    if rows.get("Sequence length") == other["length"] != want["length"]:
        raise Failed(f"{name} is the other mate's report (Sequence length {other['length']}; "
                     f"mate {mate[1]} reads are {want['length']})")
    wrong = [f"{key} {rows.get(key)!r} (input: {value!r})" for key, value in expected.items() if rows.get(key) != value]
    wrong += [f"no {key} row" for key in ("File type", "Encoding") if not rows.get(key)]
    if wrong:
        raise Failed(f"{name} Basic Statistics: " + "; ".join(wrong))
    marks = dict((module.strip(), mark) for mark, module in re.findall(
        r'alt="\[(PASS|WARNING|WARN|FAIL)\]"\s*/?>\s*<a href="#M\d+">([^<]+)</a>', page))
    missing = [module for module in FASTQC_CORE_MODULES if module not in marks]
    if missing:
        raise Failed(f"{name} module summary lacks {', '.join(missing)}")
    return sample_name(source)


def total_matches(display: str, expected: int, scale: int) -> bool:
    match = re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.([0-9]+))?", display)
    if not match:
        return False
    value = float(display.replace(",", ""))
    return value > 0 and value == round(expected / scale, len(match.group(1) or ""))


def multiqc(page: str, described: dict[str, str]) -> None:
    if not re.search(r"<title>[^<]*MultiQC[^<]*</title>", page):
        raise Failed("multiqc_report.html is not a MultiQC report")
    table = re.search(r'<table[^>]*id="general_stats_table"[^>]*>(.*?)</table>', page, re.S)
    if not table:
        raise Failed("multiqc_report.html has no General Statistics table")
    header = re.search(r'<th\b[^>]*mqc-generalstats-fastqc-total_sequences[^>]*>.*?</th>', table.group(1), re.S)
    units = header.group().lower() if header else ""
    scale = 1
    if "million" in units or "m seqs" in units:
        scale = 1_000_000
    elif "thousand" in units or "k seqs" in units:
        scale = 1_000
    rows = re.findall(r'<tr>\s*<th[^>]*data-original-sn="([^"]*)"[^>]*>(.*?)</tr>', table.group(1), re.S)
    for mate in ("R1", "R2"):
        names = {f"region_{mate}", described[mate]}
        problems = []
        for raw, body in rows:
            if sample_name(raw) not in names:
                continue
            cells = {cls: _strip_tags(cell) for cls, cell in re.findall(
                r'<td[^>]*class="[^"]*mqc-generalstats-fastqc-([a-z_]+)[^"]*"[^>]*>(.*?)</td>', body, re.S)}
            gc = re.match(r"(\d+(?:\.\d+)?)", cells.get("percent_gc", ""))
            if not total_matches(cells.get("total_sequences", ""), input_facts()[mate]["total"], scale):
                problems.append(f"{html.unescape(raw)!r} FastQC Total Sequences does not match the input")
            elif not gc or round(float(gc.group(1))) != input_facts()[mate]["gc"]:
                problems.append(f"{html.unescape(raw)!r} FastQC %GC {cells.get('percent_gc')!r}, input {input_facts()[mate]['gc']}")
            else:
                break
        else:
            raise Failed(f"multiqc_report.html General Statistics has no FastQC row for mate {mate[1]} "
                         f"({' or '.join(sorted(names))})" + (": " + "; ".join(problems) if problems else ""))


def qc_reports() -> str:
    described = {"R1": fastqc("region_R1_fastqc.html", "R1"), "R2": fastqc("region_R2_fastqc.html", "R2")}
    multiqc(text(read("multiqc_report.html", HTML)), described)
    return "FastQC reports of both mates match the inputs; MultiQC General Statistics has both with FastQC columns"


# ---------------------------------------------------------------- the BAM

FLAGSTAT_ROWS = {
    "in total": "total", "total": "total", "primary": "primary", "secondary": "secondary",
    "supplementary": "supplementary", "duplicates": "duplicates", "primary duplicates": "primary duplicates",
    "mapped": "mapped", "primary mapped": "primary mapped", "paired in sequencing": "paired in sequencing",
    "read1": "read1", "read2": "read2", "properly paired": "properly paired",
    "with itself and mate mapped": "with itself and mate mapped", "singletons": "singletons",
    "with mate mapped to a different chr": "with mate mapped to a different chr",
    "with mate mapped to a different chr (mapq>=5)": "with mate mapped to a different chr (mapQ>=5)",
}


def _row(label: str) -> str | None:
    label = re.sub(r"\s+", " ", label.strip().lower())
    label = label.replace("(mapq >= 5)", "(mapq>=5)")
    if label not in FLAGSTAT_ROWS:
        label = re.sub(r" \((?!mapq>=5\)).*\)$", "", label)   # "(99.93% : N/A)", "(QC-passed ...)"
    return FLAGSTAT_ROWS.get(label)


def parse_flagstat(raw: str) -> dict[str, tuple[int, int]]:
    rows: dict[str, tuple[int, int]] = {}
    stripped = raw.strip()
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
            passed, failed = data["QC-passed reads"], data["QC-failed reads"]
            for key, value in passed.items():
                row = _row(key)
                if row and type(value) is int and type(failed.get(key)) is int:
                    rows[row] = (value, failed[key])
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise Failed(f"flagstat.txt: unreadable JSON flagstat ({exc})") from exc
        return rows
    for line in raw.splitlines():
        match = re.fullmatch(r"\s*(\d+) \+ (\d+) (.+?)\s*", line) or re.fullmatch(r"(\d+)\t(\d+)\t(.+?)\s*", line)
        if match:
            row = _row(match.group(3))
            if row:
                counts = (int(match.group(1)), int(match.group(2)))
                if row in rows and rows[row] != counts:
                    raise Failed(f"flagstat.txt contains conflicting counts for {row}")
                rows[row] = counts
    return rows


def check_bam_header(header: str) -> None:
    rows = [line.split("\t") for line in header.splitlines()]
    if not any(row[0] == "@HD" and "SO:coordinate" in row for row in rows):
        raise Failed("region.markdup.bam is not coordinate-sorted (@HD SO:coordinate)")
    if not any(row[0] == "@SQ" and f"SN:{CONTIG}" in row and f"LN:{CONTIG_LENGTH}" in row for row in rows):
        raise Failed("region.markdup.bam is not aligned to the supplied chr17")


def bam_facts(scratch: Path) -> dict:
    bam = path_of("region.markdup.bam")
    index = None
    for name in ("region.markdup.bam.bai", "region.markdup.bai"):
        candidate = OUT / name
        if candidate.is_file() and not candidate.is_symlink():
            index = candidate
            break
    if index is None:
        raise Failed("region.markdup.bam.bai is missing")
    scratch = stage_dir(scratch, "bam")
    stage(scratch, bam, "a.bam", BAM)
    stage(scratch, index, "a.bam.bai", BAI)
    tool(["samtools", "quickcheck", "-v", "a.bam"], scratch, 60)
    check_bam_header(tool(["samtools", "view", "-H", "a.bam"], scratch, 60))
    streamed = count(["samtools", "view", "-c", "a.bam"], scratch)
    idxstats = tool(["samtools", "idxstats", "a.bam"], scratch, 60)
    indexed = on_contig = 0
    for line in idxstats.splitlines():
        fields = line.split("\t")
        if len(fields) == 4 and fields[2].isdigit() and fields[3].isdigit():
            indexed += int(fields[2]) + int(fields[3])
            if fields[0] == CONTIG:
                on_contig = int(fields[2]) + int(fields[3])
    queried = count(["samtools", "view", "-c", "a.bam", CONTIG], scratch)
    if indexed != streamed or queried != on_contig:
        raise Failed(f"{index.name} does not index region.markdup.bam "
                     f"(index: {indexed} records, {on_contig} on chr17; BAM: {streamed}, query {queried})")
    flagstat = parse_flagstat(tool(["samtools", "flagstat", "-O", "tsv", "a.bam"], scratch))
    if set(FLAGSTAT_ROWS.values()) != flagstat.keys():
        raise RuntimeError("verifier samtools flagstat did not return all count rows")
    primary_mapped_dup = count(["samtools", "view", "-c", "-F", "0x904", "-f", "0x400", "a.bam"], scratch)
    known = input_facts()["names"]
    mates: dict[str, set] = {}
    foreign = 0
    for name, flag in primary_reads(scratch):
        if name not in known:
            foreign += 1
            continue
        seen = mates.setdefault(name, set())
        mate = 1 if flag & 0x40 else 2 if flag & 0x80 else f"unpaired{len(seen)}"
        seen.add(mate)
    if foreign:
        raise Failed(f"region.markdup.bam has {foreign} primary records whose names are not input reads")
    reads = sum(min(2, len(seen)) for seen in mates.values())
    if reads < 0.9 * 2 * INPUT_PAIRS:
        raise Failed(f"region.markdup.bam holds {reads} of the {2 * INPUT_PAIRS} input reads (< 90 %)")
    return {"flagstat": flagstat, "primary_mapped": flagstat["primary mapped"][0],
            "primary_mapped_duplicates": primary_mapped_dup,
            "primary_duplicates": flagstat["primary duplicates"][0],
            "primary_records": sum(flagstat["primary"]), "reads": reads, "index": index.name}


def flagstat_check(bam: dict) -> str:
    delivered = parse_flagstat(text(read("flagstat.txt", SMALL)))
    truth = bam["flagstat"]
    missing = sorted(truth.keys() - delivered.keys())
    if missing:
        raise Failed("flagstat.txt lacks count rows: " + ", ".join(missing))
    differ = [row for row in truth if delivered[row] != truth[row]]
    if differ:
        row = differ[0]
        raise Failed(f"flagstat.txt {row} {delivered[row]} differs from the BAM's {truth[row]}"
                     + (f" (and {len(differ) - 1} more)" if len(differ) > 1 else ""))
    rate = 100.0 * truth["mapped"][0] / truth["total"][0] if truth["total"][0] else 0.0
    if rate < MIN_MAPPING_RATE:
        raise Failed(f"mapping rate {rate:.2f} % < {MIN_MAPPING_RATE} %")
    return f"flagstat matches the BAM ({len(delivered)} rows); mapped {rate:.2f} %"


def _number(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise Failed(f"duplication_metrics.txt: {value[:30]!r} is not a number") from exc
    if not math.isfinite(number):
        raise Failed(f"duplication_metrics.txt: {value[:30]!r} is not a finite number")
    return number


def parse_duplication(raw: str) -> tuple[int, int]:
    """Check reported counts and fractions, then return duplicate and examined read totals."""
    lines = [line.rstrip("\r\n") for line in raw.splitlines()]
    for index, line in enumerate(lines):
        if line.startswith("LIBRARY") and "PERCENT_DUPLICATION" in line:
            split = (lambda s: s.split("\t")) if "\t" in line else (lambda s: s.split())
            header = split(line)
            needed = ["UNPAIRED_READS_EXAMINED", "READ_PAIRS_EXAMINED", "UNPAIRED_READ_DUPLICATES",
                      "READ_PAIR_DUPLICATES", "PERCENT_DUPLICATION"]
            if any(col not in header for col in needed):
                raise Failed("duplication_metrics.txt: Picard table lacks " + ", ".join(c for c in needed if c not in header))
            dup = exam = 0
            for row in lines[index + 1:]:
                if not row.strip() or row.startswith("#"):
                    break
                values = split(row)
                if len(values) < len(header):
                    values += [""] * (len(header) - len(values))
                get = {col: values[header.index(col)] for col in needed}
                counts = [_number(get[column]) for column in needed[:4]]
                if not all(value.is_integer() and value >= 0 for value in counts):
                    raise Failed("duplication_metrics.txt: Picard counts must be nonnegative integers")
                single, pairs, dup_single, dup_pairs = map(int, counts)
                row_exam = single + 2 * pairs
                row_dup = dup_single + 2 * dup_pairs
                if row_dup > row_exam:
                    raise Failed("duplication_metrics.txt: library duplicates exceed examined reads")
                fraction = row_dup / row_exam if row_exam else 0.0
                stated = _number(get["PERCENT_DUPLICATION"])
                if abs(stated - fraction) > 0.0005:
                    raise Failed(f"PERCENT_DUPLICATION {stated} disagrees with library counts ({fraction:.6f})")
                exam += row_exam
                dup += row_dup
            return dup, exam
    stats = {}
    for line in lines:
        match = re.fullmatch(r"([A-Z][A-Z _]+?):\s*(\d+)\s*", line)
        if match:
            stats.setdefault(match.group(1), int(match.group(2)))
    if {"EXAMINED", "DUPLICATE PAIR", "DUPLICATE SINGLE"} <= stats.keys():
        if "PAIRED" in stats and "SINGLE" in stats and stats["PAIRED"] + stats["SINGLE"] != stats["EXAMINED"]:
            raise Failed("duplication_metrics.txt: markdup PAIRED + SINGLE != EXAMINED")
        dup = stats["DUPLICATE PAIR"] + stats["DUPLICATE SINGLE"]
        if "DUPLICATE PRIMARY TOTAL" in stats and stats["DUPLICATE PRIMARY TOTAL"] != dup:
            raise Failed("duplication_metrics.txt: markdup DUPLICATE PRIMARY TOTAL != PAIR + SINGLE")
        return dup, stats["EXAMINED"]
    raise Failed("duplication_metrics.txt is neither a Picard DuplicationMetrics table nor samtools markdup stats")


def duplication_check(bam: dict) -> str:
    dup, exam = parse_duplication(text(read("duplication_metrics.txt", SMALL)))
    if exam <= 0 or dup < 0 or dup > exam:
        raise Failed(f"duplication_metrics.txt: {dup} duplicates of {exam} examined reads")
    mapped, flagged, flagged_all = bam["primary_mapped"], bam["primary_mapped_duplicates"], bam["primary_duplicates"]
    dup_tolerance = max(10, 0.005 * dup)
    if flagged:
        near = [count for count in (flagged, flagged_all) if abs(dup - count) <= max(10, 0.005 * count)]
        if not near or abs(exam - mapped) > max(10, 0.001 * mapped):
            raise Failed(f"metrics D={dup}, E={exam}; BAM: {flagged} primary mapped ({flagged_all} primary) "
                         f"duplicate-flagged reads of {mapped} primary mapped")
        how = "marked"
    else:
        absent = 2 * INPUT_PAIRS - bam["primary_records"]
        if dup == 0 or abs((exam - dup) - mapped) > max(10, 0.001 * mapped):
            raise Failed(f"metrics D={dup}, E={exam}; BAM has no duplicate flags and {mapped} primary mapped reads")
        if absent < dup - dup_tolerance:
            raise Failed(f"metrics report {dup} duplicates removed, but the BAM lacks only {absent} of the "
                         f"{2 * INPUT_PAIRS} input reads (no read is flagged or missing as a duplicate)")
        how = "removed"
    rate = 100.0 * dup / exam
    if rate > MAX_DUPLICATION_RATE:
        raise Failed(f"duplication rate {rate:.2f} % > {MAX_DUPLICATION_RATE} %")
    return f"duplicates {how}: {dup}/{exam} = {rate:.3f} %, matching the BAM"


# ---------------------------------------------------------------- VCF bundle

def bgzf_problem(data: bytes) -> str | None:
    offset = 0
    last = b""
    while offset < len(data):
        head = data[offset:offset + 18]
        if len(head) < 18 or head[:4] != b"\x1f\x8b\x08\x04":
            return f"not a BGZF block at byte {offset}"
        xlen = struct.unpack("<H", head[10:12])[0]
        extra = data[offset + 12:offset + 12 + xlen]
        bsize = None
        pos = 0
        while pos + 4 <= len(extra):
            si, slen = extra[pos:pos + 2], struct.unpack("<H", extra[pos + 2:pos + 4])[0]
            if si == b"BC" and slen == 2:
                bsize = struct.unpack("<H", extra[pos + 4:pos + 6])[0]
            pos += 4 + slen
        if bsize is None:
            return f"gzip member at byte {offset} has no BGZF BC field"
        last = data[offset:offset + bsize + 1]
        offset += bsize + 1
    if offset != len(data) or len(last) != 28:
        return "no BGZF end-of-file block"
    return None


def reference_check(vcf_text: str, truth: S.Truth) -> int:
    records = 0
    for line in vcf_text.splitlines():
        if not line or line.startswith("#"):
            continue
        records += 1
        fields = line.split("\t", 7)
        if len(fields) < 8:
            raise Failed(f"VCF record {records} has fewer than 8 fields")
        chrom, pos, _, ref = fields[:4]
        if chrom != truth.contig:
            raise Failed(f"VCF record {records} is not on {truth.contig}")
        try:
            start = int(pos) - 1
        except ValueError as exc:
            raise Failed(f"VCF record {records} has an invalid position") from exc
        end = start + len(ref)
        if not pos.isascii() or not pos.isdecimal() or not 0 <= start < end <= len(truth.reference):
            raise Failed(f"VCF record {records} has an invalid position or REF span")
        if ref.upper() != truth.reference[start:end]:
            raise Failed(f"VCF record {records} REF does not match the supplied reference")
    return records


def summary_check(raw: str) -> None:
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if not lines or lines[0] != "Type,Precision,Sensitivity,F_measure":
        raise Failed("rtg_summary.csv does not start with the exact header Type,Precision,Sensitivity,F_measure")
    seen = set()
    try:
        for row in csv.reader(lines[1:], skipinitialspace=True, strict=True):
            if len(row) != 4:
                raise Failed("rtg_summary.csv requires four fields per row")
            kind = row[0].strip().upper()
            if kind not in {"SNP", "INDEL"}:
                continue
            if kind in seen:
                raise Failed(f"rtg_summary.csv has multiple {kind} rows")
            seen.add(kind)
            for value in row[1:]:
                if value.strip().upper() != "NA" and not math.isfinite(float(value)):
                    raise Failed(f"rtg_summary.csv {kind} metrics must be finite numbers or NA")
    except (csv.Error, ValueError) as exc:
        raise Failed("rtg_summary.csv requires valid CSV with numeric or NA metrics") from exc
    if seen != {"SNP", "INDEL"}:
        raise Failed("rtg_summary.csv lacks a SNP or an INDEL row")


def bundle_check(vcf: bytes | None, vcf_problem: str | None, vcf_text: str | None,
                 scratch: Path, truth: S.Truth) -> str:
    if vcf is None:
        raise Failed(vcf_problem or "variants.filtered.vcf.gz is missing")
    if len(vcf) <= 50:
        raise Failed("variants.filtered.vcf.gz has 50 bytes or fewer")
    problem = bgzf_problem(vcf)
    if problem:
        raise Failed(f"variants.filtered.vcf.gz is not bgzipped: {problem}")
    if vcf_text is None or "\n#CHROM" not in "\n" + vcf_text:
        raise Failed(f"variants.filtered.vcf.gz is not a readable VCF: {vcf_problem or 'no #CHROM header'}")
    tbi = read("variants.filtered.vcf.gz.tbi", SMALL)
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(tbi)) as handle:   # the magic only: no full inflation
            magic = handle.read(4)
    except (OSError, EOFError, ValueError, zlib.error) as exc:
        raise Failed(f"variants.filtered.vcf.gz.tbi is not a tabix index ({exc})") from exc
    if magic != b"TBI\x01":
        raise Failed("variants.filtered.vcf.gz.tbi is not a tabix (TBI) index")
    own = reference_check(vcf_text, truth)
    scratch = stage_dir(scratch, "vcf")
    stage(scratch, OUT / "variants.filtered.vcf.gz", "v.vcf.gz", S.MAX_COMPRESSED_VCF_BYTES)
    stage(scratch, OUT / "variants.filtered.vcf.gz.tbi", "v.vcf.gz.tbi", SMALL)
    queried = sum(1 for line in tool(["tabix", "v.vcf.gz", CONTIG], scratch, 120).splitlines() if line)
    if own == 0 or queried != own:
        raise Failed(f"the index returns {queried} chr17 records, the VCF has {own}")
    summary_check(text(read("rtg_summary.csv", SMALL)))
    return f"Reference-compatible BGZF VCF, its tabix index returns all {own} chr17 records, summary CSV"


# ---------------------------------------------------------------- main

def check(results: list, name: str, weight: float, run) -> None:
    try:
        detail, passed = run(), True
    except Failed as exc:
        detail, passed = str(exc), False
    results.append({"check": name, "weight": weight, "passed": passed, "detail": detail})


def accuracy_checks(accuracy: dict, score_error: str | None) -> list[dict]:
    checks = []
    for kind, metric, threshold in GATES:
        name = f"{kind}_{metric}"
        if score_error:
            checks.append({"check": name, "weight": 0.1, "passed": False, "detail": score_error})
            continue
        value = accuracy[kind][metric]
        margin = value - threshold
        checks.append({"check": name, "weight": 0.1, "passed": value >= threshold,
                       "detail": f"{value:.6f} (needs >= {threshold}; margin {margin:+.6f})",
                       "margin": margin})
    return checks


def main() -> None:
    from orbit_verify import write

    truth = S.load_truth(ASSETS)
    if not (ASSETS / "region_R1.fastq.gz").is_file():
        raise RuntimeError("verifier assets lack the input FASTQ copies")
    results: list = []
    scratch = Path(tempfile.mkdtemp(prefix="wgs-verify-"))   # root, 0700
    os.chmod(scratch, 0o711)                                  # nobody may only pass through
    try:
        check(results, "qc_reports", 0.1, qc_reports)

        bam: dict = {}
        bam_problem = None
        try:
            bam = bam_facts(scratch)
        except Failed as exc:
            bam_problem = str(exc)

        def needs_bam(run):
            def wrapped():
                if bam_problem:
                    raise Failed(bam_problem)
                return run(bam)
            return wrapped

        check(results, "flagstat", 0.1, needs_bam(flagstat_check))
        check(results, "duplication", 0.1, needs_bam(duplication_check))

        vcf = vcf_problem = vcf_text = None
        try:
            vcf = read("variants.filtered.vcf.gz", S.MAX_COMPRESSED_VCF_BYTES)
            vcf_text = S.decode_vcf(vcf)
        except Failed as exc:
            vcf_problem = str(exc)
        except S.DeliveryError as exc:
            vcf_problem = str(exc)
        check(results, "vcf_index_summary", 0.1, lambda: bundle_check(vcf, vcf_problem, vcf_text, scratch, truth))

        accuracy: dict = {}
        try:
            if vcf_text is None:
                raise Failed(vcf_problem or "variants.filtered.vcf.gz is missing")
            snp, indel, counts = S.score_vcf_text(vcf_text, truth)
            accuracy = {"snp": snp.__dict__, "indel": indel.__dict__, "counts": counts}
            score_error = None
        except (Failed, S.DeliveryError) as exc:
            score_error = str(exc)
        results.extend(accuracy_checks(accuracy, score_error))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    reward = round(min(1.0, max(0.0, sum(r["weight"] for r in results if r["passed"]))), 4)
    write({"reward": reward, "checks": results, "accuracy": accuracy})


if __name__ == "__main__":
    main()
