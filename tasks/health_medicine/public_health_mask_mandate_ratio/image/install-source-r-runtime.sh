#!/bin/sh
set -eu

sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
       -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
       /etc/apt/sources.list
apt-get update -o Acquire::Check-Valid-Until=false
apt-get install -y --no-install-recommends curl ca-certificates \
    libblas3 liblapack3 libicu70 libgfortran5 libtirpc3 libdeflate0 libreadline8 libpcre2-8-0
curl -fsSL -o /tmp/r-base-core.deb https://cloud.r-project.org/bin/linux/ubuntu/jammy-cran40/r-base-core_4.5.3-1.2204.0_amd64.deb
echo '6f5326c445df9b19d81a626a3cff567ebf5c7b4253771e34a79ec3638a210e05  /tmp/r-base-core.deb' | sha256sum -c -
apt-get install -y --no-install-recommends /tmp/r-base-core.deb
rm -rf /var/lib/apt/lists/* /tmp/r-base-core.deb
