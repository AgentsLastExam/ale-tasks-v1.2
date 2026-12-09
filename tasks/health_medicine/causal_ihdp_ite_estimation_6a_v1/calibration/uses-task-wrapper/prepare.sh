#!/bin/bash
# Agent-time warm-up, as most v1.1 agents did: build the pinned runtime once through the instructed wrapper.
TASK=/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base
[ -d "$TASK" ] || TASK="$PWD"
"$TASK/software/python_with_task_deps.sh" -c "import numpy, pandas, scipy, sklearn; print(numpy.__version__, pandas.__version__, scipy.__version__, sklearn.__version__)"
