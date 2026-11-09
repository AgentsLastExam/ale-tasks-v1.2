FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.1

# Setup waits for the viewer's window with xdotool, which the base does not carry.
RUN apt-get update \
    && apt-get install -y --no-install-recommends xdotool=1:3.20160805.1-4 \
    && rm -rf /var/lib/apt/lists/*

# The only copy of the code on disk is root's. The viewer script is world-readable and the
# picture is not, so they cannot share a directory: the root-only directory is what hides
# the picture, and a script inside it would be equally unreachable for the desktop user.
COPY --chmod=0600 assets/code.png /opt/ale-task/code.png
RUN chmod 0700 /opt/ale-task
COPY --chmod=0644 ale-show.py /usr/local/bin/ale-show.py

RUN mkdir -p /home/user/output && chown -R user:user /home/user/output
