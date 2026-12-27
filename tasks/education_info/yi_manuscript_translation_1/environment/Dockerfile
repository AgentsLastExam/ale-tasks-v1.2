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

# Image analysis: Pillow 12.2.0, v1.1's version (25 v1.1 runs used it); OpenCV and scikit-image,
# which v1.1 runs reached for and did not have (cv2 in 4, skimage in 1), for segmenting the
# glyphs and matching the catalogue sign. fontTools (with matplotlib) reads the Yi font.
RUN python -m pip install --no-cache-dir \
        pillow==12.2.0 opencv-python-headless==4.13.0.92 scikit-image==0.26.0 \
        imageio==2.37.3 lazy-loader==0.5 networkx==3.6.1 tifffile==2026.4.11

# GIMP 2.10, v1.1's default image program, which shows the pixel under the pointer; the base's
# Image Viewer (eog) stays the default for images. Noto Sans Yi (fonts-noto-core), the local
# Yi font in place of v1.1's Microsoft Yi Baiti, and Noto CJK for the Chinese sources, which the
# base cannot display.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        gimp=2.10.30-1ubuntu0.1 fonts-noto-core=20201225-1build1 \
        fonts-noto-cjk=1:20220127+repack1-1 \
    && rm -rf /var/lib/apt/lists/* \
    && fc-list | grep -q 'NotoSansYi-Regular' \
    && fc-list :lang=zh family | grep -q .

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with this
# rebuild's brief, index and source 01 and the catalogue figure 08 (overrides/). inscription.png
# is JPEG data and is renamed inscription.jpg, its bytes unchanged. v1.1's software/ held only a
# Windows launcher for the default image viewer and is left out. Every entry of the task directory
# then gets one modification time (2026-10-27 00:00 UTC): COPY keeps each source file's, which
# marked the rewritten files, source 01 among them.
ARG BASE=/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN mv ${BASE}/input/inscription.png ${BASE}/input/inscription.jpg \
    && install -d -o user -g user ${BASE}/output \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/education_info \
        /media/user/data/agenthle/education_info/yi_manuscript_translation_1 \
    && find ${BASE} -exec touch -h -d @1793059200 {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000

# Smoke test, as the agent with a scratch HOME: the packages import and read both images, the
# Yi font renders U+A44C, GIMP runs a batch command, and eog is the handler for JPEG.
USER user
RUN set -eu; \
    home=$(mktemp -d); export HOME="$home"; \
    python -c "import numpy, scipy.ndimage, cv2, skimage.measure, fontTools.ttLib, PIL; \
import PIL.Image as Image, PIL.ImageFont as ImageFont, PIL.ImageDraw as ImageDraw; \
im = Image.open('${BASE}/input/inscription.jpg'); assert im.size == (1324, 250), im.size; \
cat = cv2.imread('${BASE}/input/reference_materials/08_阿余铁日_大公报2011配图_三星堆遗址出土陶器刻划符号图录.jpg'); \
assert cat.shape == (118, 500, 3), cat.shape; \
font = ImageFont.truetype('/usr/share/fonts/truetype/noto/NotoSansYi-Regular.ttf', 48); \
c = Image.new('L', (64, 64), 255); ImageDraw.Draw(c).text((4, 0), chr(0xA44C), font=font, fill=0); \
assert min(c.getdata()) < 128; print(PIL.__version__, numpy.__version__, cv2.__version__)"; \
    python -m pip check; \
    gimp --version | grep -q '2.10.30'; \
    gimp -i -d -f -b '(gimp-quit 0)' > /dev/null 2>&1; \
    test "$(xdg-mime query default image/jpeg)" = org.gnome.eog.desktop; \
    command -v eog gedit gnome-text-editor > /dev/null; \
    rm -rf "$home"
USER root
