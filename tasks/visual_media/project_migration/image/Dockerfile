FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
# The release VM used Ubuntu 22.04's Ardour 6.9 and these LV2/soundfont packages.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       ardour=1:6.9.0+ds0-1build1 ardour-data=1:6.9.0+ds0-1build1 \
       ardour-lv2-plugins=1:6.9.0+ds0-1build1 fluid-soundfont-gm=3.1-5.3 \
       ffmpeg xvfb libsndfile1 \
    && rm -rf /var/lib/apt/lists/* \
    && /opt/python/bin/python -m venv /opt/ale-ardour/venv \
    && /opt/ale-ardour/venv/bin/pip install --no-cache-dir \
       numpy==2.2.6 scipy==1.15.3 soundfile==0.14.0 mido==1.3.3
COPY assets/runtime/ /opt/ale-ardour/
RUN ln -s /opt/ale-ardour/bin/with-env /usr/local/bin/ale-migration-env \
    && printf '#!/bin/sh\nexec /opt/ale-ardour/bin/with-env /usr/bin/ardour "$@"\n' > /usr/local/bin/ardour \
    && printf '#!/bin/sh\nexec /opt/ale-ardour/bin/with-env /usr/bin/ardour6-export "$@"\n' > /usr/local/bin/ardour6-export \
    && printf '#!/bin/sh\nexec /opt/ale-ardour/bin/with-env /usr/lib/ardour6/luasession "$@"\n' > /usr/local/bin/luasession \
    && chmod +x /usr/local/bin/ardour /usr/local/bin/ardour6-export /usr/local/bin/luasession
COPY --chown=user:user assets/input/ /home/user/project_migration/celeste_symphonic_suite/input/
COPY --chown=user:user assets/software/ /home/user/project_migration/celeste_symphonic_suite/software/
RUN python3 /home/user/project_migration/celeste_symphonic_suite/software/rebind.py /home/user/project_migration/celeste_symphonic_suite/input/project/project.ardour \
    && mkdir -p /home/user/project_migration/celeste_symphonic_suite/output \
    && chown user:user /home/user/project_migration/celeste_symphonic_suite/output
