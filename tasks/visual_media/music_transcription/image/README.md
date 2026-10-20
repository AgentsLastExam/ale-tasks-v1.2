# Music transcription assets

`materialize_assets.py` reconstructs the released audio and task brief, the
isolated scoring references, and a reference-derived oracle fixture. The
fixture checks the scorer; it is not an independent transcription.

The verifier Dockerfile downloads the public MuseScore 4.7.5 AppImage during
build, checks its SHA-256 and removes the archive in the extraction layer. The
asset checkout therefore does not need a separate 194 MB AppImage copy. Building
the verifier requires access to the pinned upstream release.

The runtime comparison and offline native exports were validated on a hosted
runner. A complete scoring run with the visual judge and a fresh same-agent
comparison with the VM baseline remain necessary for this revision.
