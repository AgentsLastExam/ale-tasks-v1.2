FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer needs NumPy (fitting the spectrum to eigenvalues.dat) and Pillow (decoding the
# plots); v1.1's scorer was pure Python and only checked the PNG signature.
RUN python3 -m pip install --no-cache-dir numpy==2.5.4 pillow==11.3.0
