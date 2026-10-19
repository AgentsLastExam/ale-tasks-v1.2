You are working on a Linux VM to build a cleaned SQLite warehouse from messy retail source files.

Visible task files:
- `/home/user/data_pipeline_etl_instance_1/base/input/task_prompt.md`
- `/home/user/data_pipeline_etl_instance_1/base/input/target_schema_spec.json`
- `/home/user/data_pipeline_etl_instance_1/base/input/output_contract.json`
- `/home/user/data_pipeline_etl_instance_1/base/input/raw_transactions/`
- `/home/user/data_pipeline_etl_instance_1/base/input/raw_customers/customers.json`
- `/home/user/data_pipeline_etl_instance_1/base/input/raw_products/product_catalog.tsv`
- `/home/user/data_pipeline_etl_instance_1/base/input/runtime_env/`
- `/home/user/data_pipeline_etl_instance_1/base/software/README.txt`
- `/home/user/data_pipeline_etl_instance_1/base/software/python_etl_env.sh`

What you must do:
1. Read the staged task prompt, schema spec, and output contract.
2. Build the final SQLite warehouse and truthful JSON sidecars from the staged raw inputs.
3. Write these three deliverables at the output-directory root:
   - `/home/user/data_pipeline_etl_instance_1/base/output/warehouse.db`
   - `/home/user/data_pipeline_etl_instance_1/base/output/data_quality_report.json`
   - `/home/user/data_pipeline_etl_instance_1/base/output/warehouse_summary.json`
4. If you use the staged helper wrapper, its runtime scratch may live under `/home/user/data_pipeline_etl_instance_1/base/output/_runtime`.

Rules:
- Do not modify files under `input/`.
- Keep the final deliverables at the output-directory root.
- Write valid SQLite / JSON outputs only.
