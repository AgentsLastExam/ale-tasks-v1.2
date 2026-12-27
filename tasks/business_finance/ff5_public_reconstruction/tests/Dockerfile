FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer's own interpreter: pandas and NumPy at the solver's versions, and curl_cffi for the
# return check against Yahoo Finance, which answers plain HTTP clients with 429.
RUN /opt/python/bin/python3 -m pip install --no-cache-dir \
        pandas==2.2.3 numpy==2.2.6 python-dateutil==4.0.0 pytz==2026.6 tzdata==2026.6 six==1.17.0 \
        curl_cffi==0.17.0 cffi==2.1.1 pycparser==3.12 certifi==2026.10.23 \
    && chown -R root:root /usr/local
