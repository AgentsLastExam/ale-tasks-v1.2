"""Score the three collected deliverables against v1.1's reference warehouse (assets/warehouse.db).

A separate verifier reads only the declared artifacts; score_outputs.py says what each of the
six checks compares.
"""

from pathlib import Path

from orbit_verify import write
from score_outputs import score_output_bundle

OUTPUT = Path("/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/output")

write(score_output_bundle(output_dir=OUTPUT, reference_db=Path("assets/warehouse.db")))
