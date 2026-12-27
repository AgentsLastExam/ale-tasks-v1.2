FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer's own interpreter (the base's /opt/python 3.12) with NumPy and OpenCV at the solver's
# versions, and ffprobe from Ubuntu's ffmpeg.
RUN /opt/python/bin/python3 -m pip install --no-cache-dir numpy==2.5.4 opencv-python-headless==5.0.0.93 \
    && apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && chown -R root:root /usr/local
