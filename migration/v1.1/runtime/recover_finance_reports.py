"""Recover v1.1 annual-report oracle PDFs, accepting only exact manifest matches.

This is a local, rate-limited reconstruction aid. It does not publish assets or
make either annual-report Task a validated full-score oracle.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

CATALOG = "https://np-anotice-stock.eastmoney.com/api/security/ann"
SEARCH = "https://search-api-web.eastmoney.com/search/jsonp"
PDF_URL = "https://pdf.dfcfw.com/pdf/H2_{}_1.pdf"
# The title index does not return these archived versions. The bytes from these
# public sources were checked against the frozen task manifests; the downloader
# still verifies the size and MD5 on every run.
ALTERNATES = {
    "a0630前未上市_禾元生物_招股说明书.pdf": (
        "https://static.sse.com.cn/stock/disclosure/announcement/c/202507/"
        "001360_20250704_P1AZ.pdf"
    ),
    "a0630前未上市_蚂蚁科技_招股说明书.pdf": (
        "https://file.finance.sina.com.cn/211.154.219.97%3A9494/MRGG/"
        "CNSESH_STOCK/2020/2020-8/2020-08-25/6542352.PDF"
    ),
}
PDF_HOSTS = frozenset(
    {"pdf.dfcfw.com", "static.sse.com.cn", "file.finance.sina.com.cn"}
)
FILENAME = re.compile(
    r"^(?:(?:a|a0630前未上市)_)?(\d{6})_[^_/\\]+_(?:(\d{4})年年报|招股说明书)\.pdf$"
)
NO_CODE = re.compile(r"^a0630前未上市_([^_/\\]+)_招股说明书\.pdf$")
ARTICLE = re.compile(r"AN\d{12,30}\Z")
MD5 = re.compile(r"[a-fA-F0-9]{32}\Z")
CHUNK = 256 * 1024


def checked_input(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {path.name}")
    return data


def read_inventory(file_list: Path, list_sha: str, manifest: Path, manifest_sha: str):
    names = checked_input(file_list, list_sha).decode("utf-8-sig").splitlines()
    entries = json.loads(checked_input(manifest, manifest_sha).decode("utf-8-sig"))
    if (
        not isinstance(entries, dict)
        or len(set(names)) != len(names)
        or set(names) != set(entries)
    ):
        raise ValueError("File list and reference manifest do not match exactly")
    for name in names:
        entry = entries[name]
        if (
            not (FILENAME.fullmatch(name) or NO_CODE.fullmatch(name))
            or not isinstance(entry, dict)
            or type(entry.get("size")) is not int
            or entry["size"] <= 0
            or not isinstance(entry.get("hash"), str)
            or not MD5.fullmatch(entry["hash"])
        ):
            raise ValueError(f"Invalid filename or reference entry: {name!r}")
    return names, entries


class Budget:
    def __init__(
        self, requests: int, bytes_: int, delay: float, *, guard_io: bool = True
    ):
        self.requests = requests
        self.bytes = bytes_
        self.delay = delay
        self.guard_io = guard_io

    def gate(self):
        if not self.guard_io:
            return
        while True:
            line = next(
                row
                for row in Path("/proc/pressure/io").read_text().splitlines()
                if row.startswith("full ")
            )
            pressure = float(
                dict(field.split("=") for field in line.split()[1:])["avg10"]
            )
            if pressure < 18:
                return
            time.sleep(15)

    def open(self, url: str):
        if self.requests <= 0:
            raise RuntimeError("Request budget exhausted")
        if self.delay:
            time.sleep(self.delay)
        self.gate()
        self.requests -= 1
        return urllib.request.urlopen(url, timeout=30)


def catalog(code: str, year: int, budget: Budget, max_pages: int):
    """Fetch bounded metadata for one security and calendar year."""
    for page in range(1, max_pages + 1):
        params = {
            "sr": -1,
            "page_size": 100,
            "page_index": page,
            "ann_type": "A",
            "stock_list": code,
            "begin_time": f"{year}-01-01",
            "end_time": f"{year}-12-31",
        }
        with budget.open(CATALOG + "?" + urllib.parse.urlencode(params)) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("Catalog page exceeds size limit")
        data = json.loads(raw)["data"]
        rows, total = data["list"], data["total_hits"]
        if not isinstance(rows, list) or type(total) is not int or total < 0:
            raise ValueError("Unexpected catalog response")
        yield from rows
        if not rows or page * 100 >= total:
            return
    raise RuntimeError(f"Catalog page limit reached for {code} in {year}")


def search_unlisted(company: str, budget: Budget, max_pages: int):
    """Search titles for the release's four prospectuses without a code."""
    for page in range(1, max_pages + 1):
        query = {
            "uid": "",
            "keyword": company + " 招股说明书",
            "type": ["noticeWebHome"],
            "client": "web",
            "clientVersion": "curr",
            "clientType": "web",
            "param": {
                "noticeWebHome": {
                    "preTag": "",
                    "postTag": "",
                    "pageSize": 100,
                    "pageIndex": page,
                    "searchScope": "title",
                    "sort": "score",
                }
            },
        }
        url = (
            SEARCH
            + "?"
            + urllib.parse.urlencode({"cb": "cb", "param": json.dumps(query)})
        )
        with budget.open(url) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("Search page exceeds size limit")
        text = raw.decode("utf-8").strip()
        if not text.startswith("cb(") or not text.endswith(")"):
            raise ValueError("Unexpected search callback")
        rows = json.loads(text[3:-1]).get("result", {}).get("noticeWebHome", [])
        if not isinstance(rows, list):
            raise TypeError("Unexpected search response")
        yield from rows
        if len(rows) < 100:
            return
    raise RuntimeError(f"Search page limit reached for {company}")


def candidates(name: str, budget: Budget, max_pages: int):
    match = FILENAME.fullmatch(name)
    if not match:
        unlisted = NO_CODE.fullmatch(name)
        if not unlisted:
            raise ValueError(f"Invalid report name: {name!r}")
        company = unlisted.group(1)
        seen = set()
        for row in search_unlisted(company, budget, max_pages):
            title, article = row.get("title", ""), row.get("code", "")
            if not isinstance(title, str) or not isinstance(article, str):
                continue
            title = re.sub(r"<[^>]*>", "", title)
            if (
                company in title
                and "招股说明书" in title
                and "摘要" not in title
                and ARTICLE.fullmatch(article)
                and article not in seen
            ):
                seen.add(article)
                yield article
        return
    code, annual_year = match.groups()
    # Annual reports normally appear the following year; later corrections
    # can have the exact hidden hash, so inspect two additional years too.
    years = (
        range(int(annual_year) + 1, int(annual_year) + 4)
        if annual_year
        else range(2016, 2026)
    )
    seen = set()
    for year in years:
        for row in catalog(code, year, budget, max_pages):
            title, article = row.get("title", ""), row.get("art_code", "")
            if (
                not isinstance(title, str)
                or not isinstance(article, str)
                or not ARTICLE.fullmatch(article)
            ):
                continue
            if annual_year:
                relevant = bool(re.search(rf"{annual_year}年?年度报告", title))
            else:
                relevant = "招股说明书" in title
            if relevant and "摘要" not in title and article not in seen:
                seen.add(article)
                yield article


def existing_matches(path: Path, entry: dict, budget: Budget) -> bool:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Existing path is not a regular file: {path}")
    if path.stat().st_size != entry["size"]:
        return False
    digest = hashlib.md5()
    with path.open("rb") as stream:
        while True:
            budget.gate()
            block = stream.read(CHUNK)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest().lower() == entry["hash"].lower()


def download(article: str, destination: Path, entry: dict, budget: Budget) -> bool:
    if not ARTICLE.fullmatch(article):
        raise ValueError("Invalid article identifier")
    return download_url(PDF_URL.format(article), destination, entry, budget)


def download_url(url: str, destination: Path, entry: dict, budget: Budget) -> bool:
    """Stream one candidate from an allowed host; never overwrite a file."""
    source = urllib.parse.urlsplit(url)
    if (
        source.scheme != "https"
        or source.hostname not in PDF_HOSTS
        or source.username is not None
        or source.password is not None
    ):
        raise ValueError("Unsupported PDF source")
    if budget.bytes < entry["size"]:
        raise RuntimeError("Download budget exhausted")
    temporary = None
    try:
        with budget.open(url) as response:
            target = urllib.parse.urlsplit(response.geturl())
            if target.scheme != "https" or target.hostname != source.hostname:
                raise ValueError("Unexpected PDF redirect")
            length = response.headers.get("Content-Length")
            if length is not None and int(length) != entry["size"]:
                return False
            with tempfile.NamedTemporaryFile(
                prefix=".finance-report-", dir=destination.parent, delete=False
            ) as out:
                temporary = Path(out.name)
                digest = hashlib.md5()
                count = 0
                while True:
                    budget.gate()
                    block = response.read(CHUNK)
                    if not block:
                        break
                    count += len(block)
                    budget.bytes -= len(block)
                    if count > entry["size"] or budget.bytes < 0:
                        return False
                    if count == len(block) and not block.startswith(b"%PDF"):
                        return False
                    digest.update(block)
                    out.write(block)
        if (
            count != entry["size"]
            or digest.hexdigest().lower() != entry["hash"].lower()
        ):
            return False
        # Atomic and non-overwriting, even if another process created the path.
        os.link(temporary, destination)
        return True
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file-list", required=True, type=Path)
    parser.add_argument("--file-list-sha256", required=True)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--only", help="recover a single named report")
    parser.add_argument("--max-files", type=int, default=1)
    parser.add_argument("--max-requests", type=int, default=50)
    parser.add_argument("--max-download-mib", type=int, default=64)
    parser.add_argument("--max-pages-per-year", type=int, default=10)
    parser.add_argument("--delay-seconds", type=float, default=0.5)
    parser.add_argument(
        "--memory-smoke", action="store_true", help="single-file test under /dev/shm"
    )
    args = parser.parse_args()
    if (
        min(
            args.max_files,
            args.max_requests,
            args.max_download_mib,
            args.max_pages_per_year,
        )
        < 1
        or args.delay_seconds < 0
    ):
        parser.error("Budgets must be positive and delay must be nonnegative")
    names, entries = read_inventory(
        args.file_list, args.file_list_sha256, args.manifest, args.manifest_sha256
    )
    if args.only:
        if args.only not in entries:
            parser.error("--only is not in the manifest")
        names = [args.only]
    if args.output.is_symlink():
        raise ValueError("Output directory cannot be a symlink")
    if args.memory_smoke and (
        not args.output.resolve().is_relative_to(Path("/dev/shm"))
        or args.max_files != 1
        or args.max_download_mib > 64
    ):
        parser.error("--memory-smoke requires /dev/shm, one file and at most 64 MiB")
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not args.output.is_dir():
        raise ValueError("Output must be a directory")
    budget = Budget(
        args.max_requests,
        args.max_download_mib * 1024 * 1024,
        args.delay_seconds,
        guard_io=not args.memory_smoke,
    )
    attempted = 0
    for name in names:
        destination, entry = args.output / name, entries[name]
        if destination.exists() or destination.is_symlink():
            if not existing_matches(destination, entry, budget):
                raise ValueError(
                    f"Refusing to overwrite an existing nonmatching report: {name}"
                )
            continue
        if attempted == args.max_files:
            break
        attempted += 1
        found = False
        if alternate := ALTERNATES.get(name):
            try:
                found = download_url(alternate, destination, entry, budget)
            except OSError as error:
                print(
                    f"Alternate source unavailable: {type(error).__name__}", flush=True
                )
        if not found:
            for article in candidates(name, budget, args.max_pages_per_year):
                if download(article, destination, entry, budget):
                    found = True
                    break
        if found:
            print(f"Matched {name} ({entry['size']} bytes)", flush=True)
        if not found:
            print(f"Unresolved: {name}", flush=True)
    remaining = sum(not (args.output / name).exists() for name in names)
    print(
        f"Attempted {attempted}; remaining in this selection: {remaining}", flush=True
    )
    return 0 if remaining == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
