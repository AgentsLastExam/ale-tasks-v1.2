Use separate verification with the clean task image (no verifier Dockerfile).
It supplies the original images, masks, training labels, pinned libraries and
`/opt/radiomic_model.py`. Only the three declared data files are transferred.
The trusted fitter receives no held-out labels or solver-provided design matrix.
