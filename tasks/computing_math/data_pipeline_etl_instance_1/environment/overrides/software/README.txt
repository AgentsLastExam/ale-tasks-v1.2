Optional helper entry point for this Linux ETL task:

- `python_etl_env.sh`

That wrapper runs a command with the machine's Python 3.12, which already has
the packages locked in `input/runtime_env/` (pandas 2.2.3, numpy 2.4.4,
python-dateutil, pytz, six, tzdata). Calling `python` or `python3` directly
uses the same interpreter; nothing is downloaded or created under `output/`.

Typical usage:

```bash
./software/python_etl_env.sh python your_script.py
```
