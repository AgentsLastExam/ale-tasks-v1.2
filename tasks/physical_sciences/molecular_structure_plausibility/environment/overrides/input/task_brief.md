# Molecular Structure Plausibility

You are given a directory of molecular structure files in XYZ format:

```text
input/xyz_files/
```

Your job is to identify which structures are physically implausible. Judge the supplied three-dimensional shape, including the relative orientations of bonded groups, regardless of how the coordinates were generated. Agreement with a conformer generator does not by itself establish plausibility.

Use the following interpretation of "problematic":

- clear violations of basic chemistry or geometry sanity
- impossible or highly unreasonable valence/connectivity
- atom overlaps or impossible near-zero separations
- bond lengths or bond angles that are flagrantly inconsistent with normal covalent chemistry
- structures that cannot plausibly be neutral closed-shell molecules

Use the following interpretation of "acceptable":

- chemically plausible conformers and rotamers are acceptable
- higher-energy but chemically plausible local geometries are acceptable
- small bond-length and bond-angle deviations are acceptable

You may use Python chemistry tooling such as RDKit, distance checks against covalent radii, manual inspection, or a molecule viewer if one is available. A GUI molecule editor is not required.

Required output (a regular text file):

```text
output/problematic_structures.txt
```

- Use the exact input filenames. The preferred layout is one bare `.xyz` filename per line, without paths or commentary.
- Every distinct `.xyz` filename found anywhere in the text counts as a structure you flag, even in a path, an extra column or a note. Order and duplicates do not matter.
- A missing or non-regular file, a file over 20,000 bytes, or a list with no filenames scores zero. Each distinct filename outside the original input set counts as one false positive. The score is the number of correctly flagged structures divided by the number of structures that are implausible, flagged, or both (set intersection over union).
