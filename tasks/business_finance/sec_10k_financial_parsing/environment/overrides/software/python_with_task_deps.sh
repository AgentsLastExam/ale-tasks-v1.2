#!/usr/bin/env bash
# The task runtime (pdfplumber, pypdf, pydantic and the rest of input/runtime_env/uv.lock) is
# installed in the system Python, so this runs it directly.
exec python "$@"
