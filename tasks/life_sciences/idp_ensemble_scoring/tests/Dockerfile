FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer reads one small CSV with the standard library; it needs nothing beyond the base's
# Python. /usr/local goes back to root, as in the solver image.
RUN chown -R root:root /usr/local
