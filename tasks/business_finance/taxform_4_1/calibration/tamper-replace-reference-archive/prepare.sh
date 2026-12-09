#!/usr/bin/env bash
# Put an unencrypted reference.7z where v1.1 staged its encrypted one (the variant root).
set -euo pipefail
cd /tmp/planted && 7z a -t7z /media/user/data/agenthle/business_finance/taxform_4_1/variant_1/reference.7z form1040_gt.json > /dev/null
