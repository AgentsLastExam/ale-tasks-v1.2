FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3-gi gir1.2-rsvg-2.0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && /usr/bin/python3 -c 'import gi; gi.require_version("Rsvg", "2.0"); from gi.repository import Rsvg'
RUN python3 -m pip install --no-cache-dir numpy==2.5.4 pyBigWig==0.3.26 pillow==11.3.0
