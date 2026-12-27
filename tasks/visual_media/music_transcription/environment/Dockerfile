FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
# One Python for the agent: python, python3 and pip are the base's /opt/python 3.12.
# /usr/local goes back to root: the base leaves it to the agent account, and root's PATH
# finds python3 there (AgentsLastExam/ale#135).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# ---- standard Python packages: identical wherever a Task brings no runtime of its own ----
RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
# ---- end of the standard Python packages ----

# MuseScore 3.2.3, the version v1.1 had (Ubuntu 22.04's musescore3, as `musescore3` and
# `mscore3`), with its General MIDI soundfont MuseScore_General.sf3; ffmpeg decodes and converts
# audio; ImageMagick's `import -window root` takes the instructed screenshot. FluidSynth's library
# and the FluidR3 General MIDI soundfont (/usr/share/sounds/sf2), which v1.1's VM had and v1.1 runs
# used through pyfluidsynth to render a transcription and compare it with the recording.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        musescore3=3.2.3+dfsg2-11 musescore3-common=3.2.3+dfsg2-11 \
        musescore-general-soundfont-small=0.2.1-1 ffmpeg imagemagick \
        libfluidsynth3=2.2.5-1 fluid-soundfont-gm=3.1-5.3 \
    && rm -rf /var/lib/apt/lists/*

# The audio and MIDI libraries v1.1 runs installed from the network. basic-pitch 0.4.0 is the
# transcription model several v1.1 runs used; its wheel carries the model, and onnxruntime runs
# it. Its metadata requires TensorFlow < 2.15.1, which has no Python 3.12 build, so it goes in
# without dependencies and its other dependencies are listed here.
RUN python -m pip install --no-cache-dir \
        librosa==1.0.1 numba==0.68.1 llvmlite==0.50.0 scikit-learn==1.9.1 soundfile==0.14.0 \
        audioread==3.1.0 mido==1.3.3 pretty_midi==0.2.11.post0 music21==10.5.2 pillow==13.0.0 \
        pymupdf==1.28.2 onnxruntime==1.32.0 resampy==0.4.2 mir_eval==0.8.2 pyfluidsynth==1.4.0 \
    && python -m pip install --no-cache-dir --no-deps basic-pitch==0.4.0

# CPU-only PyTorch 2.11.0, which v1.1's VM had in its system Python (its `pip list` shows
# torch 2.11.0+cpu) and v1.1 runs used in their own analysis; checked to import, as the agent.
RUN python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
        torch==2.11.0+cpu jinja2==3.1.6 markupsafe==3.0.4 filelock==4.2.12 fsspec==2026.9.0 \
        mpmath==1.3.0 networkx==3.7 setuptools==81.0.0 sympy==1.14.0 \
    && su user -s /bin/sh -c "python -c 'import torch, librosa, basic_pitch, music21, fluidsynth, pretty_midi; torch.zeros(1); m = pretty_midi.PrettyMIDI(); i = pretty_midi.Instrument(0); i.notes.append(pretty_midi.Note(velocity=90, pitch=60, start=0, end=0.5)); m.instruments.append(i); assert abs(m.fluidsynth(fs=22050, sf2_path=\"/usr/share/sounds/sf2/FluidR3_GM.sf2\")).max() > 0'"

# The packages' command-line tools (basic-pitch, f2py, torchrun, ...) live in /opt/python/bin,
# which is not on the agent's PATH; link each one that /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done \
    && su user -s /bin/sh -c "basic-pitch --help >/dev/null"

# MuseScore 3's first-start dialogs, as their own "don't show again" choices leave them: no
# startup wizard, start centre or tours. A session file records an unclean exit, after which
# MuseScore asks to restore the session; a directory in its place keeps that file from being
# written or read, so a killed MuseScore starts again without the question.
RUN install -d -o user -g user /home/user/.config /home/user/.config/MuseScore \
        /home/user/.local /home/user/.local/share /home/user/.local/share/MuseScore \
        /home/user/.local/share/MuseScore/MuseScore3 \
        /home/user/.local/share/MuseScore/MuseScore3/session \
    && printf '%s\n' '[application]' 'startup\firstStart=false' '' '[ui]' \
        'application\startup\showStartCenter=false' 'application\startup\showTours=false' \
        'application\startup\checkUpdate=false' \
        > /home/user/.config/MuseScore/MuseScore3.ini \
    && chown user:user /home/user/.config/MuseScore/MuseScore3.ini

# The task directory: v1.1's recording and brief, the brief without its clef field
# (overrides/), an empty output directory, owned by the agent.
ARG BASE=/media/user/data/agenthle/visual_media/music_transcription/dorico_prelude
COPY --chown=user:user assets/dorico_prelude/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/visual_media \
        /media/user/data/agenthle/visual_media/music_transcription
