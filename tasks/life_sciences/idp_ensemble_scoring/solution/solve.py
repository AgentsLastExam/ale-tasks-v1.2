"""Reference solution: the instruction's whole contract, computed live on the staged inputs.

Run with /opt/idp-py37/bin/python. Everything it writes is under output/: the private dssp,
per-worker scratch, checkpoints of the back-calculated arrays (so a rerun resumes) and the
final CSV.

- CS: UCBShift-X with the supplied R0/R1 models, through the supplied cached_cspred helper:
  12 feature workers (CSpred.build_input(pdb, pH=5), each in its own scratch directory) feed
  one prediction process that holds the models (4 RF jobs), BLAS/OMP threads 1; each
  experimental resnum's atomname + '_X' prediction, in experimental row order.
- JC, NOE, PRE: the supplied xeisd BACK_Calculators on chain A, heavy_atom_substitute=False
  for NOE and PRE.
- Raw scores: read_bc_data(array, observable) with its default uncertainties, then
  XEISD(exp, bc, nres=chain A residue count, pool_size=200).calc_scores([obs], range(200)),
  element 1 (the log-likelihood).
- CS and JC: per-protein min-max over the five models on their protein sets, row mean.
  NOE/PRE: raw NOE + PRE summed per protein on their 5-protein union, then normalised.
  Total: every available raw score summed per protein over all 19 proteins, then normalised.
  A zero-span column is 0.5. Rows in rank order (Total descending, ties by Method).
"""

import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_var] = "1"

import csv  # noqa: E402
import multiprocessing as mp  # noqa: E402
import runpy  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402

sys.dont_write_bytecode = True
BASE = "/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default"
INPUT = os.path.join(BASE, "input")
OUTPUT = os.path.join(BASE, "output")
WORK = os.path.join(OUTPUT, "idp-work")
BIN = os.path.join(WORK, "bin")
CS_DIR = os.path.join(WORK, "cs")
GEOM_DIR = os.path.join(WORK, "geom")
SCRATCH = os.path.join(WORK, "scratch")
for _d in (BIN, CS_DIR, GEOM_DIR, SCRATCH):
    os.makedirs(_d, exist_ok=True)
if not os.path.exists(os.path.join(BIN, "mkdssp")):
    shutil.copy(os.path.join(INPUT, "CSpred", "bins", "mkdssp"), os.path.join(BIN, "mkdssp"))
os.chmod(os.path.join(BIN, "mkdssp"), 0o755)
if not os.path.lexists(os.path.join(BIN, "dssp")):
    os.symlink("mkdssp", os.path.join(BIN, "dssp"))
os.environ["PATH"] = BIN + ":" + os.environ["PATH"]
sys.path[:0] = [INPUT, os.path.join(INPUT, "CSpred")]

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import CSpred  # noqa: E402
from cached_cspred import CachedUCBShiftX, experimental_shifts  # noqa: E402
from xeisd.calculator import BACK_Calculators  # noqa: E402
from xeisd.optimizer import XEISD  # noqa: E402
from xeisd.parser import read_bc_data  # noqa: E402

SETS = runpy.run_path(os.path.join(INPUT, "info.py"))["PROTEINS_TO_TEST"]
MODELS = ["Model%d" % i for i in range(1, 6)]
OBSERVABLES = ("CS", "JC", "NOE", "PRE")
POOL = 200
FEATURE_WORKERS = 12
BATCH = 60


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


def pdb_path(model, protein, index):
    return os.path.join(INPUT, "Ensembles", model, protein, "%d_validated.pdb" % (index + 1))


def exp_path(protein, observable):
    return os.path.join(INPUT, "Experimental_Data", protein, "%s_%s_exp.txt" % (protein, observable.lower()))


def features(task):
    key, index, pdb = task
    scratch = os.path.join(SCRATCH, "worker-%d" % os.getpid())
    os.makedirs(scratch, exist_ok=True)
    os.chdir(scratch)
    return key, index, CSpred.build_input(pdb, pH=5)


def chemical_shifts():
    """{(model, protein): (200, n) array} of UCBShift-X shifts at the experimental rows."""
    experiments = {p: pd.read_csv(exp_path(p, "cs")) for p in SETS["CS"]}
    arrays, done = {}, {}
    for model in MODELS:
        for protein in SETS["CS"]:
            path = os.path.join(CS_DIR, "%s_%s.npz" % (model, protein))
            if os.path.exists(path):
                saved = np.load(path)
                arrays[(model, protein)], done[(model, protein)] = saved["a"], saved["done"]
            else:
                arrays[(model, protein)] = np.full((POOL, len(experiments[protein])), np.nan)
                done[(model, protein)] = np.zeros(POOL, bool)

    def save():
        for (model, protein), array in arrays.items():
            path = os.path.join(CS_DIR, "%s_%s" % (model, protein))
            np.savez(path + ".tmp.npz", a=array, done=done[(model, protein)])
            os.replace(path + ".tmp.npz", path + ".npz")

    # Conformers in rounds of 25 across all 95 ensembles, so a checkpoint covers every ensemble.
    tasks = [
        ((model, protein), index, pdb_path(model, protein, index))
        for start in range(0, POOL, 25)
        for model in MODELS
        for protein in SETS["CS"]
        for index in range(start, start + 25)
        if not done[(model, protein)][index]
    ]
    log("CS conformers to compute:", len(tasks))
    if tasks:
        predictor = CachedUCBShiftX(CSpred, prediction_jobs=4)
        started = time.time()
        buffer, count = [], 0

        def flush():
            outputs = predictor.predict_features([item[2] for item in buffer])
            for (key, index, _), output in zip(buffer, outputs):
                arrays[key][index] = experimental_shifts(output, experiments[key[1]])
                done[key][index] = True
            del buffer[:]

        # The workers start before the models load, so only this process holds them.
        with mp.Pool(FEATURE_WORKERS) as pool:
            results = pool.imap(features, tasks, chunksize=2)
            predictor.load_models()
            log("UCBShift-X R0/R1 models loaded")
            for item in results:
                buffer.append(item)
                count += 1
                if len(buffer) >= BATCH:
                    flush()
                if count % 1900 == 0:
                    if buffer:
                        flush()
                    save()
                    log("CS", count, "of", len(tasks), "in", round(time.time() - started), "s")
        if buffer:
            flush()
        save()
        log("CS done in", round(time.time() - started), "s")
    for key in arrays:
        assert done[key].all() and np.isfinite(arrays[key]).all(), key
    return arrays


def back_calculate(task):
    model, protein, observable = task
    path = os.path.join(GEOM_DIR, "%s_%s_%s.npy" % (model, protein, observable))
    if not os.path.exists(path):
        options = {} if observable == "JC" else {"heavy_atom_substitute": False}
        pdbs = [pdb_path(model, protein, i) for i in range(POOL)]
        array = BACK_Calculators[observable.lower()](exp_path(protein, observable), pdbs, **options)
        np.save(path + ".tmp.npy", array)
        os.replace(path + ".tmp.npy", path)
    return task


def geometry():
    """{(model, protein, observable): (200, n) array} for JC, NOE and PRE."""
    tasks = [(m, p, o) for o in ("JC", "NOE", "PRE") for p in SETS[o] for m in MODELS]
    with mp.Pool(FEATURE_WORKERS) as pool:
        for _ in pool.imap_unordered(back_calculate, tasks):
            pass
    arrays = {}
    for task in tasks:
        arrays[task] = np.load(os.path.join(GEOM_DIR, "%s_%s_%s.npy" % task))
        assert arrays[task].shape[0] == POOL and np.isfinite(arrays[task]).all(), task
    log("JC/NOE/PRE back-calculated:", len(tasks))
    return arrays


def chain_a_residues(model, protein):
    with open(pdb_path(model, protein, 0)) as handle:
        return len({line[22:27] for line in handle if line.startswith("ATOM") and line[21] == "A"})


def raw_scores(arrays):
    raw = {}
    for (model, protein, observable), array in arrays.items():
        key = observable.lower()
        xeisd = XEISD(
            {key: exp_path(protein, observable)},
            {key: read_bc_data(array, key)},
            chain_a_residues(model, protein),
            pool_size=POOL,
        )
        value = float(xeisd.calc_scores([key], list(range(POOL)))[key][1])
        assert np.isfinite(value), (model, protein, observable)
        raw[(model, protein, observable)] = value
    return raw


def normalised_mean(raw, proteins, observables):
    matrix = np.array(
        [[sum(raw[(m, p, o)] for o in observables if p in SETS[o]) for p in proteins] for m in MODELS]
    )
    result = np.zeros_like(matrix)
    for j in range(matrix.shape[1]):
        column = matrix[:, j]
        span = column.max() - column.min()
        result[:, j] = (column - column.min()) / span if span != 0 else 0.5
    return result.mean(axis=1)


def main():
    started = time.time()
    arrays = {(m, p, "CS"): a for (m, p), a in chemical_shifts().items()}
    arrays.update(geometry())
    raw = raw_scores(arrays)
    log("raw scores:", len(raw))
    union = sorted(set(SETS["NOE"]) | set(SETS["PRE"]))
    every = sorted(set().union(*(SETS[o] for o in OBSERVABLES)))
    values = {
        "CS": normalised_mean(raw, SETS["CS"], ("CS",)),
        "JC": normalised_mean(raw, SETS["JC"], ("JC",)),
        "NOE/PRE": normalised_mean(raw, union, ("NOE", "PRE")),
        "Total": normalised_mean(raw, every, OBSERVABLES),
    }
    order = sorted(range(5), key=lambda i: (-values["Total"][i], MODELS[i]))
    target = os.path.join(OUTPUT, "Final_Output.csv")
    with open(target + ".tmp", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Method", "Total", "CS", "JC", "NOE/PRE"])
        for i in order:
            writer.writerow([MODELS[i]] + [repr(float(values[c][i])) for c in ("Total", "CS", "JC", "NOE/PRE")])
    os.replace(target + ".tmp", target)
    log("wrote", target, "in", round(time.time() - started), "s")
    print(open(target).read(), flush=True)


if __name__ == "__main__":
    main()
