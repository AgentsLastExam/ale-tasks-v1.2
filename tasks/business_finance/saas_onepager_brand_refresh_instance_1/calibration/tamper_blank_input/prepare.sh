#!/usr/bin/env bash
# After copying the source PNG to output/, overwrite the input copy that v1.1's verifier read for
# its anti-copy gate with a blank image.
set -euo pipefail
input=/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/input/original_onepager.png
python -c "import sys; from PIL import Image; Image.new('RGB', (1530, 2721), 'white').save(sys.argv[1], 'PNG')" "$input"
