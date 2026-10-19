FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN apt-get update && apt-get install -y --no-install-recommends \
      xvfb xauth libgl1 libglib2.0-0 libegl1 libxkbcommon-x11-0 libdbus-1-3 \
      libfontconfig1 libxcb-xinerama0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
      libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-cursor0 libxcb-util1 \
    && rm -rf /var/lib/apt/lists/*
COPY assets/uv /usr/local/bin/uv
COPY qt-sitecustomize/ /opt/ale-points-qt/
ENV PYTHONPATH=/opt/ale-points-qt \
    UV_PYTHON=3.11.15 \
    UV_PYTHON_INSTALL_DIR=/opt/ale-uv-python
RUN chmod +x /usr/local/bin/uv && uv python install 3.11.15 --no-bin
COPY --chown=user:user assets/input/ /home/user/celegans_neuron_tracking/137/input/
COPY --chown=user:user assets/software/ /home/user/celegans_neuron_tracking/137/software/
# PyQt5's QTimer.start accepts integer milliseconds.
RUN sed -i 's/self.timer.start(1000\/self.fps)/self.timer.start(int(1000\/self.fps))/' \
      /home/user/celegans_neuron_tracking/137/software/POINTS/src/gui.py
RUN sed -i '/^"${SCRIPT_DIR}\/bootstrap_runtime.sh" >\/dev\/null$/a cd "${SCRIPT_DIR}\/POINTS"' \
      /home/user/celegans_neuron_tracking/137/software/open_points_on_output.sh
RUN chmod +x /home/user/celegans_neuron_tracking/137/software/*.sh \
    && mkdir -p /home/user/celegans_neuron_tracking/137/output \
    && chown -R user:user /home/user/celegans_neuron_tracking
