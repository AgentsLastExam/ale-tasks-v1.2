"""Check the task's public runtime contract inside the reconstructed image."""
import json
import os
import subprocess
import sys
from pathlib import Path

manifest = json.loads(Path(sys.argv[1]).read_text())
checks = [f'stopifnot(as.character(getRversion()) == {json.dumps(manifest["r_version"])})']
checks.append('cat("R La_library: ", La_library(), "\\n", sep="")')
checks += [
    f'stopifnot(utils::compareVersion(as.character(packageVersion({json.dumps(name)})), {json.dumps(version)}) == 0)'
    for name, version in manifest['package_versions'].items()
]
checks += [
    'stopifnot(digest::digest(paste(deparse('
    f'getFromNamespace({json.dumps(name)}, "lmtp"), width.cutoff=500L), '
    f'collapse="\\n"), algo="sha256", serialize=FALSE) == {json.dumps(fingerprint)})'
    for name, fingerprint in manifest['lmtp_function_fingerprints'].items()
]
checks.append('''local({
  p <- tempfile(fileext = ".csv.gz")
  on.exit(unlink(p))
  x <- data.table::data.table(id = c(1L, 2L), value = c(1.5, 2.5))
  data.table::fwrite(x, p, compress = "gzip")
  con <- gzfile(p, "rt")
  lines <- readLines(con)
  close(con)
  y <- data.table::fread(text = paste(lines, collapse = "\\n"))
  stopifnot(identical(as.data.frame(x), as.data.frame(y)))
})''')
env = {**os.environ, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'LC_ALL': 'C', 'TZ': 'UTC'}
subprocess.run(['/opt/R/4.3.2/bin/Rscript', '--vanilla', '-e', '\n'.join(checks)], env=env, check=True)
