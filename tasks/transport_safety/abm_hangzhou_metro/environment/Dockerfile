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

# The Task's runtime lock in the system Python 3.12: the 18 packages input/runtime_env/uv.lock
# resolves for Python 3.12 on Linux, at their locked versions. NetworkX 3.6.1 is the release the
# contract names for its route tie order (the lock resolves 3.4.2 below Python 3.11). v1.1's
# software/ helpers built this environment with uv over the network on first use. Console
# scripts the packages install (f2py, numpy-config, fonttools, pyftmerge, pyftsubset, ttx,
# pyproj) are linked onto the agent's PATH.
RUN python -m pip install --no-cache-dir \
        networkx==3.6.1 numpy==2.4.4 pandas==3.0.2 matplotlib==3.10.8 geopandas==1.1.3 \
        shapely==2.1.2 pyproj==3.7.2 pyogrio==0.12.1 certifi==2026.2.25 contourpy==1.3.3 \
        cycler==0.12.1 fonttools==4.62.1 kiwisolver==1.5.0 packaging==26.1 pillow==12.2.0 \
        pyparsing==3.3.2 python-dateutil==2.9.0.post0 six==1.17.0 \
    && python -m pip check \
    && for tool in f2py numpy-config fonttools pyftmerge pyftsubset ttx pyproj; do \
        test -x /opt/python/bin/$tool || exit 1; ln -s /opt/python/bin/$tool /usr/local/bin/$tool; done

# The v1.1 task directory: input/ from the v1.1 data release (assets/) unchanged except
# task_prompt.md, output_contract.json and the admission and routing text in simulation_contract.md, plus
# the congested scenario's network_config/operation_parameters_congested.json, the two software/
# helpers rewritten to use the installed Python (overrides/), and an empty output/. v1.1's
# reference.7z is left out. Owned by the agent; directories and the helpers 0755, files 0644;
# every path carries one modification time (v1.1's snapshot date), so no rewritten or added
# input stands out by its mtime.
ARG BASE=/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN printf '%s\n' \
        "0bd6f5a3caaca5d79add8413466d6bd0d543bdb37b85d6b5c480b008910c4c1a  ${BASE}/input/data/afc_hangzhou.csv" \
        "a01e815c425b4c0f226a6783251a48e3ee0eb0b88307f1ae07fe2280638b5700  ${BASE}/input/gis/hangzhou_lines.json" \
        "d0458d22b7dd8c0804291b65dd48bc93df88cd7cca6409210d2e4444466c5d35  ${BASE}/input/gis/hangzhou_stations.json" \
        "c3e4e6333d02edd4a98459efe49c16a454660ba707e98f8aa8002c699334b256  ${BASE}/input/network_config/station_sequence.csv" \
        "65247d4a86a8fdfec184260286c33e61986a9b411fec3d0b4c6771e9c63a21cc  ${BASE}/input/network_config/operation_parameters.json" \
        "c05a1a956c07b7f9a3b48bbd5022f9557aa01d80ecec8a93d7db710081877477  ${BASE}/input/network_config/operation_parameters_congested.json" \
        "1cb6cf14d1c38925a97b6c5bc9aca423ba17418e3878e04e45892c1a33caaac2  ${BASE}/input/simulation_contract.md" \
        "0f8f84a7803572ffcf18584c4a2fb481be8a0391f954391466f00ea8dcac4a57  ${BASE}/input/runtime_env/pyproject.toml" \
        "829c9820c17cd788aa593ab9a9f98ce0232ba2408c694ae41b5e4c7e590b5566  ${BASE}/input/runtime_env/uv.lock" \
        | sha256sum -c - \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/transport_safety \
        /media/user/data/agenthle/transport_safety/abm_hangzhou_metro ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/transport_safety /media/user/data/agenthle/transport_safety/abm_hangzhou_metro \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/bootstrap_uv_env.sh ${BASE}/software/python_with_task_deps.sh \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

# Build check, as the agent with a scratch HOME: the packages import at their locked versions
# through python3 and both helpers, GeoPandas reads the GIS files, NetworkX enumerates the
# contract's routes on its graph, Matplotlib renders a PNG, and the task directory is as staged,
# every path with the one staged modification time.
COPY smoke_test.sh smoke_test.py /tmp/smoke/
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" MPLCONFIGDIR="$smoke/mpl" bash /tmp/smoke/smoke_test.sh ${BASE} \
    && rm -rf "$smoke" /tmp/smoke \
    && find ${BASE} -name __pycache__ -prune -exec rm -rf {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000 \
    && test -z "$(find /home/user ! -user user)"
