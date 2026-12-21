The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network.

You are evaluating precomputed HIV protease dimer docking predictions.

## Input Files
- Native complex: `/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/input/1HVR.pdb`
- Chain A structure: `/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/input/1HVR_chainA.pdb`
- Chain B structure: `/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/input/1HVR_chainB.pdb`
- Docking-pose archive: `/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/input/top_preds.tar.gz`

## Your Task
1. Use `/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/input/1HVR.pdb` to derive native Chain A / Chain B interface residues.
   Throughout all interface and contact calculations, use protein `ATOM` records only and exclude
   `HETATM` records. An interface residue is any residue with at least one heavy atom within 5
   Angstrom of any heavy atom on the opposite chain.
2. Unpack `/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/input/top_preds.tar.gz` to obtain `complex.1.pdb` through `complex.10.pdb`.
3. For each docking pose, identify predicted interface residues using the same 5 Angstrom
   atom-distance cutoff.
4. Compute these metrics for every pose:
   - `Overlap Score` = |Predicted interface residues intersect Native interface residues| /
     |Native interface residues|.
   - `Fnat` = fraction of native heavy-atom contacts recovered, where a contact is any pair
     of heavy atoms within 5 Angstrom.
   - `IRMSD` = RMSD in Angstrom after superposing the predicted structure onto the native
     structure using backbone C-alpha atoms of the native interface residues, then measuring
     RMSD over those same C-alpha atoms.
   - `Final Score` = 0.5 * Fnat + 0.3 * Overlap Score - 0.2 * (IRMSD / 10).
5. Compute `Final Score` from the unrounded components and rank all 10 poses by the
   unrounded score, from 1 (highest) to 10 (lowest). Keep these distinct ranks even
   when two scores look equal after rounding.

## Required Output
Submit exactly one complete CSV as your result at:

```text
/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/output/zdock_interface_scores.csv
```

The CSV must contain exactly 10 rows, one for each ZDOCK pose rank 1 through 10, and these
columns with exact spelling:

- `Pose Rank (ZDOCK)`
- `Overlap Score`
- `Fnat`
- `IRMSD`
- `Final Score`
- `Final Rank`

Round `Overlap Score`, `Fnat`, `IRMSD` and `Final Score` only for reporting, to at least
two decimal places. Trailing zeros are optional. Only the named CSV is collected and
scored; working files cannot supply missing rows or columns. Credit requires all ten
ranks to be correct, all four metrics per pose to agree with the reference within
two-place rounding plus numerical slack, and each score to agree with its reported
components allowing for their individual rounding and that of the score.

Do not modify files under `/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/input`. Keep all generated files inside
`/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
