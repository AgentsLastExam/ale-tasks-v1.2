"""Offline static-reader regressions. The fixtures are not runnable Amber jobs."""

import unittest

from workflow_checks import (
    BONDED, COMPLEX, LIGAND, RECEPTOR, STAGED_TRAJECTORY, STAGES, SYSTEM_BASENAME, _StageShell,
    _check_calls, _check_guards, _check_md, _check_tables, _gb_tables, _resolve_prebuilt_checks,
    cpptraj_effects,
)
from workflow_parser import BASE_DIR, SCRIPT_DIR, ContractError, Product, options, path


def stage(script, files=None, products=None, name=STAGES[0]):
    return _StageShell(script, files or {}, products or {}, (), cwd=BASE_DIR, name=name)


class StaticReaderTests(unittest.TestCase):
    def test_reload(self):
        products = {"/full": Product("tleap:topology", COMPLEX)}
        first = "parm full\nparmstrip :300-964\nparmwrite out rec\n"
        second = "parm full\nparmstrip :1-299\nparmwrite out lig"
        tagged = "parm full [next]\nparmstrip :1-299 parm [next]\nparmwrite out lig parm [next]"
        for tail, expected in [(second, frozenset()), ("clear all\n" + second, LIGAND), (tagged, LIGAND)]:
            with self.subTest(tail=tail):
                result = cpptraj_effects(first + tail, "/", products)
                self.assertEqual(result["/rec"].role, RECEPTOR)
                self.assertEqual(result["/lig"].role, expected)

    def test_tool_equivalents(self):
        for flag in ("-O", "--overwrite"):
            self.assertEqual(options(["MMPBSA.py", flag, "-i", "input"]), {"-O": "", "-i": "input"})
        with self.assertRaisesRegex(ContractError, "duplicate command option"):
            options(["MMPBSA.py", "-O", "--overwrite"])
        for tool in ("cpptraj", "ante-MMPBSA.py", "missing"):
            shell = stage(f'test -x "$AMBERHOME/bin/{tool}" && echo yes > marker')
            self.assertEqual(path("marker", BASE_DIR) in shell.files, tool != "missing")

    def test_ante_product(self):
        source = Product("tleap:topology", COMPLEX)
        for strip in ("", " --strip-mask :WAT"):
            shell = stage("ante-MMPBSA.py --prmtop full --complex-prmtop new "
                          "-r rec -l lig --ligand-mask :300-964" + strip,
                          products={path("full", BASE_DIR): source})
            self.assertIs(shell.products[path("full", BASE_DIR)], source)
            self.assertEqual(path("new", BASE_DIR) in shell.products, bool(strip))
            self.assertEqual(shell.products[path("rec", BASE_DIR)].role, RECEPTOR)

    def test_origins(self):
        source = path("input/prod.mdcrd", BASE_DIR)
        generated = Product("pmemd.cuda:trajectory")
        shell = stage('cd "$(dirname "$0")"\ncp ../input/prod.mdcrd saved\n'
                      'mv ../prod.mdcrd ../input/prod.mdcrd',
                      products={source: STAGED_TRAJECTORY, path("prod.mdcrd", BASE_DIR): generated})
        self.assertIs(shell.products[source], generated)
        self.assertIs(shell.products[path("saved", SCRIPT_DIR)], STAGED_TRAJECTORY)

    def test_production(self):
        restart = Product("pmemd.cuda:restart")
        products = {path("top", BASE_DIR): Product("tleap:topology", COMPLEX),
                    path("last", BASE_DIR): restart, path("old", BASE_DIR): Product(restart.kind)}
        call = "pmemd.cuda -i control.in -p top -c ready -r prod.rst -x prod.mdcrd -o prod.out"

        def check(source, controls, script=call):
            shell = stage(f"cp {source} ready\n" + script, controls, products, STAGES[1])
            _check_md(shell, STAGES[1], restart)
            return shell.measurements["scheduled_frames"]

        def interval(value):
            return {"control.in": f"&cntrl igb=8,nstlim=12,ntwx={value} /"}

        self.assertEqual(check("last", interval(12)), 1)
        moved = call.replace("prod.out", "temp.log") + " -ref ready\nmv temp.log prod.out"
        self.assertEqual(check("last", interval(12), moved), 1)
        with self.assertRaisesRegex(ContractError, "reference coordinates"):
            check("last", interval(12), call + " -ref absent")
        with self.assertRaisesRegex(ContractError, "overwritten production output"):
            check("last", interval(12), moved + "\necho stale > prod.out")
        with self.assertRaisesRegex(ContractError, "handoff"):
            check("old", interval(12))
        with self.assertRaisesRegex(ContractError, "missing MD control"):
            check("last", {})
        for value in (0, 13):
            with self.assertRaisesRegex(ContractError, "within the run"):
                check("last", interval(value))

    def test_analysis_artifacts(self):
        receptor = SYSTEM_BASENAME + "_A.prmtop"
        products = {path("full", BASE_DIR): Product("tleap:topology", COMPLEX),
                    path("lig", BASE_DIR): Product("cpptraj:topology", LIGAND)}
        script = (f"test -s {receptor} || exit 1\n"
                  f"MMPBSA.py -cp full -rp {receptor} -lp lig -o tmp -y absent\n"
                  "mv tmp FINAL_RESULTS_MMGBSA.dat\n")
        for tail, reason in [("", "unmodified staged input"),
                             ("echo partial > FINAL_RESULTS_MMGBSA.dat", "overwritten MMGBSA report")]:
            shell = stage(script + tail, products=products, name=STAGES[2])
            shell = _resolve_prebuilt_checks(shell, {}, script + tail, ({}, products, ()), BASE_DIR)
            errors = _check_calls({STAGES[2]: shell})
            self.assertEqual(shell.measurements["assumed_prebuilt"], ["-rp"])
            self.assertEqual(len(errors), 1)
            self.assertIn(reason, errors[0])

    def test_build_guard(self):
        controls = {"leap": "source leaprc.protein.ff14SB\nset default PBRadii mbondi3\n"
                            "unit = loadpdb renamed\nsaveamberparm unit top crd"}
        products = {path("input/complex_structure.pdb", BASE_DIR): Product("staged:pdb", COMPLEX)}

        def check(condition, directory="input"):
            script = (f"if {condition}; then\ncp {directory}/complex_structure.pdb renamed\n"
                      "tleap -f leap\nfi")
            shell = stage(script, controls, products, STAGES[2])
            _check_guards(script, (controls, products, set()), {STAGES[2]: shell}, BASE_DIR, STAGES[2])

        check("[ ! -s top ] || [ ! -s crd ]")
        for condition in ("[ ! -s top ]", "[ ! -s crd ]", "[ ! -s top ] && [ ! -s crd ]",
                          "[ ! -s top ] || [ ! -s crd ] || true"):
            with self.assertRaisesRegex(ContractError, "build guard"):
                check(condition)
        with self.assertRaisesRegex(ContractError, "staged structure"):
            check("[ ! -s top ]", "wrong")

    def test_report_tables(self):
        def table(name, value, verbose):
            delta = "DELTA " if name.startswith("Differences") else ""
            rows = dict.fromkeys(BONDED, 0) if verbose == 2 else {}
            rows.update({"VDWAALS": value, "EEL": 0, "EGB": 0, "ESURF": 0,
                         delta + "G gas": value, delta + "G solv": 0, delta + "TOTAL": value})
            return name + ":\n" + "".join(f"{label} {mean} 0 0\n" for label, mean in rows.items())

        for verbose in (1, 2):
            head = "GENERALIZED BORN:\n"
            diff = table("Differences (Complex - Receptor - Ligand)", 2, verbose)
            body = table("Receptor", 1, verbose) + table("Ligand", 3, verbose)
            full = head + table("Complex", 6, verbose) + body + diff
            _check_tables(_gb_tables(full, verbose))
            with self.assertRaisesRegex(ContractError, "missing GB Complex"):
                _gb_tables(head + diff, verbose)
            with self.assertRaisesRegex(ContractError, "inconsistent GB means: Differences"):
                _check_tables(_gb_tables(head + table("Complex", 7, verbose) + body + diff, verbose))
        with self.assertRaisesRegex(ContractError, "missing Complex row: BOND"):
            _gb_tables(full.replace("BOND 0 0 0\n", "", 1), 2)


if __name__ == "__main__":
    unittest.main()
