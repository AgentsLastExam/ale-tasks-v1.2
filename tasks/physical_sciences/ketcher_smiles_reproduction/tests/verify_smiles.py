"""Validate a single-entry SMILES submission against a reference SMILES file.

v1.1's scripts/verify_smiles.py with two changes. The submission passes only when it is the
reference molecule itself (equal RDKit canonical SMILES): v1.1's Morgan radius-2 similarity of at
least 0.95 also passed a regioisomer with the triazinone N-substituents swapped (similarity 1.0),
extra fragments such as a salt or a stray atom, and isotope labels. Atom-map numbers, which are
annotations rather than structure, are cleared before the comparison. And the file is decoded by
its byte-order mark, so a UTF-16 file written by Windows PowerShell is read rather than rejected.
The similarity is still reported, for information only.
"""

import argparse
import json
import sys
from pathlib import Path

from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import AllChem

RDLogger.DisableLog("rdApp.warning")


def read_single_smiles(path: str) -> str:
    file_path = Path(path)
    if file_path.suffix.lower() != ".smi":
        raise ValueError(f"Input must end with .smi: {path}")
    if not file_path.exists():
        raise FileNotFoundError(path)

    raw = file_path.read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    smiles = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        smiles.append(line.split()[0])

    if len(smiles) != 1:
        raise ValueError(f"Expected exactly 1 SMILES in {path}, found {len(smiles)}")
    return smiles[0]


def compute_similarity(agent_smiles: str, ref_smiles: str) -> float:
    agent_mol = Chem.MolFromSmiles(agent_smiles)
    ref_mol = Chem.MolFromSmiles(ref_smiles)
    if agent_mol is None or ref_mol is None:
        raise ValueError("Invalid SMILES in agent or reference file")

    agent_fp = AllChem.GetMorganFingerprintAsBitVect(agent_mol, radius=2, nBits=2048)
    ref_fp = AllChem.GetMorganFingerprintAsBitVect(ref_mol, radius=2, nBits=2048)
    return float(DataStructs.TanimotoSimilarity(agent_fp, ref_fp))


def same_molecule(agent_smiles: str, ref_smiles: str) -> bool:
    agent_mol = Chem.MolFromSmiles(agent_smiles)
    ref_mol = Chem.MolFromSmiles(ref_smiles)
    if agent_mol is None or ref_mol is None:
        raise ValueError("Invalid SMILES in agent or reference file")
    for mol in (agent_mol, ref_mol):
        for atom in mol.GetAtoms():
            atom.SetAtomMapNum(0)
    return Chem.MolToSmiles(agent_mol) == Chem.MolToSmiles(ref_mol)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", required=True)
    parser.add_argument("--ref", required=True)
    args = parser.parse_args()

    payload = {
        "score": 0.0,
        "similarity": 0.0,
        "passed": False,
        "reason": "",
    }

    try:
        agent_smiles = read_single_smiles(args.agent)
        ref_smiles = read_single_smiles(args.ref)
        similarity = compute_similarity(agent_smiles, ref_smiles)
        payload["similarity"] = similarity
        payload["passed"] = same_molecule(agent_smiles, ref_smiles)
        payload["score"] = 1.0 if payload["passed"] else 0.0
        payload["reason"] = "ok" if payload["passed"] else "different_molecule"
    except FileNotFoundError as exc:
        payload["reason"] = f"missing_file:{exc}"
    except ValueError as exc:
        payload["reason"] = str(exc)
    except Exception as exc:  # pragma: no cover - defensive path
        payload["reason"] = f"unexpected_error:{type(exc).__name__}:{exc}"

    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
