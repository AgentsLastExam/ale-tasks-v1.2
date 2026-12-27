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

# The Task brings its own runtime in place of the standard Python packages: every package of
# v1.1's input/runtime_env/uv.lock at its locked version for Python 3.12, installed into
# /opt/python, where v1.1 had uv download them at first use. opencv-python-headless replaces
# opencv-python at the same version: the full build bundles Qt plugins that stop PyQt5 from
# loading its xcb platform plugin. SimpleITK and pycpd (with future) are added because v1.1
# runs installed them for registration; scikit-learn 1.7.2, which v1.1's VM had and runs here reached for.
RUN python -m pip install --no-cache-dir \
        colorama==0.4.6 connected-components-3d==3.26.1 contourpy==1.3.3 cycler==0.12.1 \
        fonttools==4.62.1 h5py==3.16.0 imageio==2.37.3 kiwisolver==1.5.0 lazy-loader==0.5 \
        matplotlib==3.10.8 networkx==3.6.1 numpy==2.2.6 opencv-python-headless==4.13.0.92 \
        packaging==26.1 pillow==12.2.0 pyparsing==3.3.2 pyqt5==5.15.11 pyqt5-qt5==5.15.18 \
        pyqt5-sip==12.18.0 pyqtgraph==0.14.0 python-dateutil==2.9.0.post0 scikit-image==0.26.0 \
        scipy==1.17.1 six==1.17.0 tifffile==2026.4.11 tqdm==4.67.3 \
        SimpleITK==2.5.7 pycpd==2.0.0 future==1.0.0 \
        scikit-learn==1.7.2 joblib==1.5.3 threadpoolctl==3.6.0

# POINTS's optional "nn" dependencies (its pyproject.toml: torch, torchvision, albumentations),
# which its neural-network tracking methods (src/methods/neural_network_tools) import: CPU-only
# PyTorch 2.11.0, the version v1.1's VM had in its system Python (there a CUDA build), and
# albumentations 2.0.8 as v1.1 runs used it, with their dependencies at the versions pip resolves
# against the packages above.
RUN python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
        torch==2.11.0+cpu torchvision==0.26.0+cpu albumentations==2.0.8 albucore==0.0.24 \
        jinja2==3.1.6 markupsafe==3.0.4 pyyaml==6.0.3 annotated-types==0.8.0 filelock==4.2.12 \
        fsspec==2026.9.0 mpmath==1.3.0 pydantic==2.14.4 pydantic-core==2.50.5 setuptools==81.0.0 \
        simsimd==6.5.16 stringzilla==5.3.2 sympy==1.14.0 typing-inspection==0.4.5 \
        typing-extensions==4.16.0

# The xcb-util libraries that PyQt5's xcb platform plugin needs and the base lacks.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-xinerama0 \
    && rm -rf /var/lib/apt/lists/*

# The v1.1 task directory, owned by the agent: input/ holds the task file (repacked, so no
# deleted data remains in it) and variant_manifest.json without the selected neuron ids;
# software/ holds POINTS. The overrides replace the guide, the two wrappers (which now run the
# system Python and open the GUI from any directory) and POINTS's gui.py (an int timer interval).
ARG BASE=/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137
COPY --chown=user:user assets/137/ ${BASE}/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chmod 0755 ${BASE}/software/open_points_on_output.sh ${BASE}/software/python_with_task_deps.sh \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/psychology_neuro \
        /media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking

# Smoke test, as the agent: every package imports, POINTS's neural-network tools load, Qt's xcb plugin finds its libraries, and
# h5py reads the points and every frame of the task file.
USER user
RUN python -c "import colorama, cc3d, contourpy, cycler, fontTools, h5py, imageio, kiwisolver, \
lazy_loader, matplotlib.pyplot, networkx, numpy, cv2, packaging, PIL.Image, pyparsing, \
PyQt5.QtCore, PyQt5.QtGui, PyQt5.QtWidgets, PyQt5.sip, pyqtgraph, dateutil, skimage.feature, \
skimage.filters, skimage.measure, skimage.registration, skimage.segmentation, scipy.ndimage, \
scipy.optimize, scipy.spatial, six, tifffile, tqdm, SimpleITK, pycpd, future, torch, torchvision, \
albumentations, sklearn.linear_model, sklearn.cluster" \
    && (cd ${BASE}/software/POINTS && python -c "from src.methods.neural_network_tools import \
NNtools, Networks, Deformation") \
    && python -m pip check \
    && ldd /opt/python/lib/python3.12/site-packages/PyQt5/Qt5/plugins/platforms/libqxcb.so \
        > /tmp/qxcb.ldd \
    && ! grep 'not found' /tmp/qxcb.ldd \
    && rm /tmp/qxcb.ldd \
    && python -c "import h5py, numpy; f = h5py.File('${BASE}/input/137.h5', 'r'); \
p = f['points'][...]; assert p.shape == (1326, 31, 3) and numpy.isnan(p[:, 0]).all(); \
assert all(f[f'{t}/frame'][...].shape == (2, 320, 192, 20) for t in range(1326))"
USER root
