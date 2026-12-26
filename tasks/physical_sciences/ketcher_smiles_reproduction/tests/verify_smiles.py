"""Validate SMILES identity and compare the native Ketcher canvas to the SMILES.

Adapted from v1.1's scripts/verify_smiles.py. The submission passes only when it is the
reference molecule itself (equal RDKit canonical SMILES): v1.1's Morgan radius-2 similarity of at
least 0.95 also passed a regioisomer with the triazinone N-substituents swapped (similarity 1.0),
extra fragments such as a salt or a stray atom, and isotope labels. Atom-map numbers, which are
annotations rather than structure, are cleared before the comparison. And the file is decoded by
its byte-order mark, so a UTF-16 file written by Windows PowerShell is read rather than rejected.
Similarity is diagnostic only. Reference and evaluator failures are not submission scores.
"""

import argparse
import json
import math
import sys
from pathlib import Path

from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import AllChem

RDLogger.DisableLog("rdApp.warning")


class InvalidEntry(ValueError):
    pass


def decode_text(raw: bytes) -> str:
    return raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")


def read_single_smiles(path: str) -> str:
    file_path = Path(path)
    if file_path.suffix.lower() != ".smi":
        raise InvalidEntry(f"Input must end with .smi: {path}")
    if file_path.is_dir():
        raise InvalidEntry(f"Expected a file at {path}")

    text = decode_text(file_path.read_bytes())
    smiles = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        smiles.append(line.split()[0])

    if len(smiles) != 1:
        raise InvalidEntry(f"Expected one headerless SMILES data line, found {len(smiles)}")
    return smiles[0]


def compute_similarity(agent_mol: Chem.Mol, ref_mol: Chem.Mol) -> float:
    agent_fp = AllChem.GetMorganFingerprintAsBitVect(agent_mol, radius=2, nBits=2048)
    ref_fp = AllChem.GetMorganFingerprintAsBitVect(ref_mol, radius=2, nBits=2048)
    return float(DataStructs.TanimotoSimilarity(agent_fp, ref_fp))


def same_molecule(agent_mol: Chem.Mol, ref_mol: Chem.Mol) -> bool:
    for mol in (agent_mol, ref_mol):
        for atom in mol.GetAtoms():
            atom.SetAtomMapNum(0)
    return Chem.MolToSmiles(agent_mol) == Chem.MolToSmiles(ref_mol)


def ket_molecule(document: dict, target: Chem.Mol) -> Chem.Mol:
    """Read the connected small-molecule graph, not labels or embedded SMILES metadata."""
    if not isinstance(document, dict) or not isinstance(document.get("root"), dict):
        raise InvalidEntry("Missing canvas")
    nodes = document["root"].get("nodes")
    if not isinstance(nodes, list) or document["root"].get("connections"):
        raise InvalidEntry("Invalid canvas")
    molecules = []
    for node in nodes:
        if not isinstance(node, dict):
            raise InvalidEntry("Invalid canvas node")
        if node.get("type") in ("text", "simpleObject") and "$ref" not in node:
            continue
        if not isinstance(node.get("$ref"), str):
            raise InvalidEntry("Expected a molecule reference")
        molecule = document.get(node["$ref"])
        if not isinstance(molecule, dict) or molecule.get("type") != "molecule":
            raise InvalidEntry("Invalid molecule reference")
        molecules.append(molecule)
    if len(molecules) != 1:
        raise InvalidEntry("Expected one canvas molecule")

    atoms = molecules[0].get("atoms")
    bonds = molecules[0].get("bonds")
    if not isinstance(atoms, list) or not atoms or not isinstance(bonds, list):
        raise InvalidEntry("Missing graph")
    elements = {atom.GetSymbol() for atom in target.GetAtoms()} | {"H"}
    graph = Chem.RWMol()
    locations = set()
    for data in atoms:
        if not isinstance(data, dict) or data.get("type", "atom") != "atom" or data.get("queryProperties"):
            raise InvalidEntry("Expected a concrete atom")
        label = data.get("label")
        if not isinstance(label, str) or label not in elements or data.get("radical"):
            raise InvalidEntry("Unexpected atom")
        location = data.get("location")
        if not isinstance(location, list) or len(location) not in (2, 3) or not all(
            type(value) in (float, int) and -math.inf < value < math.inf for value in location
        ):
            raise InvalidEntry("Expected atom coordinates")
        locations.add(tuple(location[:2]))
        atom = Chem.Atom(label)
        charge = data.get("charge", 0)
        isotope = data.get("isotope", 0)
        if type(charge) is not int or not -128 <= charge <= 127:
            raise InvalidEntry("Invalid charge")
        if type(isotope) is not int or not 0 <= isotope <= 65535:
            raise InvalidEntry("Invalid isotope")
        atom.SetFormalCharge(charge)
        atom.SetIsotope(isotope)
        if "implicitHCount" in data:
            count = data["implicitHCount"]
            if type(count) is not int or not 0 <= count <= 255:
                raise InvalidEntry("Invalid hydrogen count")
            atom.SetNumExplicitHs(count)
            atom.SetNoImplicit(True)
        graph.AddAtom(atom)
    if len(atoms) > 1 and len(locations) < 2:
        raise InvalidEntry("Missing canvas layout")

    orders = {1: Chem.BondType.SINGLE, 2: Chem.BondType.DOUBLE, 3: Chem.BondType.TRIPLE, 4: Chem.BondType.AROMATIC}
    for bond in bonds:
        if not isinstance(bond, dict) or type(bond.get("type")) is not int or bond["type"] not in orders:
            raise InvalidEntry("Invalid bond order")
        ends = bond.get("atoms")
        if not isinstance(ends, list) or len(ends) != 2 or not all(
            type(index) is int and 0 <= index < len(atoms) for index in ends
        ):
            raise InvalidEntry("Invalid bond endpoints")
        if ends[0] == ends[1] or graph.GetBondBetweenAtoms(*ends) is not None or bond.get("customQuery"):
            raise InvalidEntry("Invalid bond")
        graph.AddBond(*ends, orders[bond["type"]])
    if Chem.SanitizeMol(graph, catchErrors=True) != Chem.SanitizeFlags.SANITIZE_NONE:
        raise InvalidEntry("Invalid molecular graph")
    for atom, data in zip(graph.GetAtoms(), atoms):
        if data.get("explicitValence", -1) not in (-1, atom.GetTotalValence()):
            raise InvalidEntry("Inconsistent valence")
    return Chem.RemoveHs(graph)


def check_editor(path: Path, target: Chem.Mol) -> tuple[str, str]:
    if path.is_dir():
        return "invalid_ket", "Expected a file"
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return "missing_ket", ""
    try:
        document = json.loads(decode_text(raw))
    except (ValueError, RecursionError):
        return "invalid_ket", "Invalid KET JSON"
    try:
        native = ket_molecule(document, target)
    except InvalidEntry as exc:
        return "invalid_ket", str(exc)
    return ("matched" if same_molecule(native, target) else "different_molecule"), ""


def evaluate(agent_path: str, ref_path: str) -> dict:
    ref_mol = Chem.MolFromSmiles(read_single_smiles(ref_path))
    if ref_mol is None or len(Chem.GetMolFrags(ref_mol)) != 1:
        raise ValueError("Private reference must contain one valid connected molecule")

    payload = {
        "score": 0.0,
        "similarity": 0.0,
        "passed": False,
        "reason": "",
        "editor": "not_checked",
    }

    try:
        agent_smiles = read_single_smiles(agent_path)
    except FileNotFoundError:
        payload["reason"] = f"missing_file:{agent_path}"
        return payload
    except (InvalidEntry, UnicodeDecodeError) as exc:
        payload["reason"] = str(exc)
        return payload

    agent_mol = Chem.MolFromSmiles(agent_smiles)
    if agent_mol is None or agent_mol.GetNumAtoms() == 0:
        payload["reason"] = "invalid_smiles"
        return payload
    payload["similarity"] = compute_similarity(agent_mol, ref_mol)
    payload["passed"] = same_molecule(agent_mol, ref_mol)
    payload["score"] = float(payload["passed"])
    payload["reason"] = "ok" if payload["passed"] else "different_molecule"
    if payload["passed"]:
        payload["editor"], detail = check_editor(Path(agent_path).with_suffix(".ket"), agent_mol)
        if detail:
            payload["editor_detail"] = detail
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", required=True)
    parser.add_argument("--ref", required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.agent, args.ref), allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
