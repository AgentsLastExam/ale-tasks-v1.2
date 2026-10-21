# Annual-report oracle recovery

## Recovery update

All 300 `ar_full_300` PDFs have now been recovered locally and independently
checked against the protected manifest: the exact filename set, PDF signatures,
file sizes and MD5 hashes match. Together they contain 1,668,716,754 bytes.
The reference-derived workbook scored 50/50 on the original data component
in a local Linux test using pandas 3.0.6 and openpyxl 3.1.5; a missing-workbook
control scored zero. The file criteria were reimplemented for this independent
check: the Windows PowerShell file scorer was not run.

`../runtime/package_ar_reports.py` streams the recovered files into a
deterministic UTF-8, uncompressed ZIP, validating the manifest and each PDF
before and after packaging. Two independent local builds produced identical
1,668,761,902-byte archives with SHA-256
`8903147ecf7e642c608efcff0120b6eda85ea36ead82d6ea3266646d1a6364eb`.
The candidate `ar_full_300` oracle extracts these PDFs and copies the
reference-derived workbook, but has not been tested on Windows or through ALE.
The ZIP and workbook are oracle-only assets and must not enter the solver image.
They and the three verifier assets were published in private
[draft #121](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/121)
at `ff50529a39c672f296e1951701ca028f0709ba1b`; a clean ALE pull matched all
five file hashes and executable bits. This supersedes partial draft #117 for the
300-report task but does not establish that its oracle passes on Windows.

Recovery of `ar_full_1500` is ongoing; a complete verified corpus has not yet
been established. The initial partial private drafts do not include PDFs.

The v1.1 annual-report Tasks require exact PDF downloads for their file score.
The release supplies lists and encrypted reference manifests, but not the
downloads. These two lists contain 300 and 1,500 distinct filenames, with no
overlap; the manifest sizes total 1,668,716,754 and 7,887,426,733 bytes.

The list and reference sources are `gs://ale-data-public/v1.1/business_finance/<task>/base/input/file_list.txt`
and `gs://ale-data-public/v1.1/business_finance/<task>/base/reference.7z`.
The staged `file_manifest.json` and `data_samples.json` for each Task were
compared byte-for-byte with its decrypted archive. The list names match the
manifest keys exactly.

| Task | List SHA-256 | Archive SHA-256 | Extracted file manifest SHA-256 |
| --- | --- | --- | --- |
| `ar_full_300` | `22211946ea800b26940bf5376930a4e0d472e5e78f60b65884161d3f5f55254a` | `58ee0716d388042df9c5f0394ce5ee4bdf8fd239c6f066648c8c797cebeab47e` | `a351e73c7d30922f01c5821689eafdc60584be47a20d4f96997a0bd25d6f1348` |
| `ar_full_1500` | `8c9daf5e534484df8c3ae9f3218e24a3cf5c4673078f76eadbfc4eba936c5c32` | `c73e9dfa4fb481abbe68faca8d918595235760d7b904fdd9568da31ef912daed` | `a4ab2e1ac9d66df8e2a4072b9e5db032cc833bf60eb332f0df17a596f6b38374` |

`../runtime/recover_finance_reports.py` accepts those two pinned local inputs,
an output directory and an optional single filename. It searches East Money's
security announcements, or its title search for the four unlisted prospectuses
without a stock code. For two versions missing from that search, it first tries
the checked [Shanghai Stock Exchange prospectus](https://static.sse.com.cn/stock/disclosure/announcement/c/202507/001360_20250704_P1AZ.pdf)
and the [Sina prospectus](https://file.finance.sina.com.cn/211.154.219.97%3A9494/MRGG/CNSESH_STOCK/2020/2020-8/2020-08-25/6542352.PDF).
It keeps a candidate only if its PDF signature, exact size and MD5 match the
hidden manifest. A nonmatching existing file is never replaced.
Requests and download bytes are bounded, and it waits while Linux I/O full
pressure is at least 18%. Run large batches through the local shared-workload
limiter as well. `--only` allows individual resumption without rehashing an
ever-growing prefix of previously recovered files. Both reference inputs and
recovered outputs must remain outside source control and the agent image.

In-memory bounded smoke tests recovered and checked the 2019 annual reports
for 688005 and 688001, the 688005 and 688729 prospectuses, and the unlisted
凯普林、西安新通、禾元生物 and 蚂蚁科技 prospectuses. The last two required the
alternate sources above. These eight files were discarded after verification. The
pilot did not prove that the remaining 1,792 PDFs were available. See the
recovery update above for later work; neither Task has completed positive
ALE/QEMU validation using a full verified fixture.
