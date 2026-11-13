# A shell cannot draw in Ketcher, so the oracle writes the reference SMILES where the agent
# saves its export. This proves the verifier can award full credit, not that the molecule
# can be drawn and exported through Ketcher; only a live agent run shows that.
$ErrorActionPreference = 'Stop'
$output = 'E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\output'
Copy-Item -LiteralPath .\assets\reference.smi -Destination (Join-Path $output 'submission.smi')
