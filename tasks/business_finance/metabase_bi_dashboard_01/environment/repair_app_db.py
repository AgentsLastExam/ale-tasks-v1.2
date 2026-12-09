"""Repair v1.1's seeded Metabase application database for this Linux image (build time).

  repair_app_db.py <metabase.jar> <metabase-app.mv.db> <Linux path of sample_business.sqlite>

Edits the H2 file in place with the H2 2.1.214 tools inside metabase.jar:
- every identity column restarts at MAX(id) + 1: v1.1's seed had stale counters (COLLECTION's
  next ID was 2 while 3 existed, PERMISSIONS 5 while 6 existed), so the first personal
  collection Metabase created on login failed with a primary-key violation;
- the "Business Analytics" connection (id 2) points at the Linux path of the SQLite file
  (v1.1's E:\\ path made the SQLite driver create an empty file, so every query failed), and
  the Sample Database at the plugins directory Metabase extracts it to;
- anonymous usage tracking is off.
Field metadata is left as seeded (every date column type/Text, no coercion).
"""

import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile

jar, mv_db, sqlite_path = sys.argv[1:4]
if not mv_db.endswith(".mv.db"):
    sys.exit("expected a .mv.db file")
url = f"jdbc:h2:file:{mv_db[: -len('.mv.db')]};IFEXISTS=TRUE"
work = tempfile.mkdtemp()


def sql(statements):
    script = os.path.join(work, "script.sql")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(statements)
    subprocess.run(["java", "-cp", jar, "org.h2.tools.RunScript", "-url", url, "-user", "", "-password", "",
                    "-script", script], check=True)


def query(select):
    out = os.path.join(work, "out.csv")
    sql(f"CALL CSVWRITE('{out}', '{select.replace(chr(39), chr(39) * 2)}');\n")
    with open(out, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


columns = query("SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
                "WHERE TABLE_SCHEMA = 'PUBLIC' AND IS_IDENTITY = 'YES' ORDER BY TABLE_NAME")
maxima = query(" UNION ALL ".join(
    f"SELECT '{c['TABLE_NAME']}' AS T, '{c['COLUMN_NAME']}' AS C, COALESCE(MAX(\"{c['COLUMN_NAME']}\"), 0) + 1 AS N "
    f"FROM \"PUBLIC\".\"{c['TABLE_NAME']}\"" for c in columns))
before = {(r["TABLE_NAME"], r["COLUMN_NAME"]): r for r in query(
    "SELECT TABLE_NAME, COLUMN_NAME, IDENTITY_BASE FROM INFORMATION_SCHEMA.COLUMNS "
    "WHERE TABLE_SCHEMA = 'PUBLIC' AND IS_IDENTITY = 'YES'")}
details = json.dumps({"db": sqlite_path})
sample = json.dumps({"db": f"file:{os.path.dirname(sqlite_path)}/plugins/sample-database.db;USER=GUEST;PASSWORD=guest"})
quote = lambda s: "'" + s.replace("'", "''") + "'"
statements = [f'ALTER TABLE "PUBLIC"."{m["T"]}" ALTER COLUMN "{m["C"]}" RESTART WITH {int(m["N"])};' for m in maxima]
statements += [
    f"UPDATE METABASE_DATABASE SET DETAILS = {quote(details)} WHERE ID = 2 AND NAME = 'Business Analytics';",
    f"UPDATE METABASE_DATABASE SET DETAILS = {quote(sample)} WHERE ID = 1 AND IS_SAMPLE;",
    "UPDATE SETTING SET \"VALUE\" = 'false' WHERE \"KEY\" = 'anon-tracking-enabled';",
]
sql("\n".join(statements) + "\n")
stale = [f"{m['T']}.{m['C']} {before[(m['T'], m['C'])]['IDENTITY_BASE']} -> {m['N']}" for m in maxima
         if int(before[(m["T"], m["C"])]["IDENTITY_BASE"]) < int(m["N"])]
print(f"{len(maxima)} identity columns restarted at MAX + 1; stale before: {', '.join(stale) or 'none'}")
check = query("SELECT ID, NAME, DETAILS FROM METABASE_DATABASE ORDER BY ID")
assert json.loads(check[1]["DETAILS"]) == {"db": sqlite_path}, check
print("databases:", [(r["ID"], r["NAME"], r["DETAILS"]) for r in check])
shutil.rmtree(work)
