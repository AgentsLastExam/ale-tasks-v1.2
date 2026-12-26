You are working on a Linux machine to build a cleaned SQLite warehouse from messy retail source files. The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network access. Python 3.12 (`python`, `python3`) has the packages of the staged `runtime_env` lock (pandas 2.2.3, NumPy 2.4.4), and the `sqlite3` command-line tool is installed.

Visible task files:
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/input/task_prompt.md`
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/input/target_schema_spec.json`
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/input/output_contract.json`
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/input/raw_transactions/`
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/input/raw_corrections/transaction_corrections.csv`
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/input/raw_customers/customers.json`
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/input/raw_products/product_catalog.tsv`
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/input/runtime_env/`
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/software/README.txt`
- `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/software/python_etl_env.sh`

What you must do:
1. Read the staged task prompt, schema spec, and output contract.
2. Build the final SQLite warehouse and truthful JSON sidecars from the staged raw inputs.
3. Write these three deliverables at the output-directory root:
   - `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/output/warehouse.db`
   - `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/output/data_quality_report.json`
   - `/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/output/warehouse_summary.json`

Rules:
- Do not modify files under `input/`.
- Submit all three files as regular files (no links). The size limits are 256 MiB for the database and 8 MiB per JSON file. Commit all changes to `warehouse.db` itself; separate journal files are not collected.
- The warehouse earns up to five sixths of the score independently of the reports. The remaining sixth requires both valid JSON reports, checked against the inputs and your warehouse.
- Write valid SQLite / JSON outputs only.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
