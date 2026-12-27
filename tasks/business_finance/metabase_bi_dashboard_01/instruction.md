You are a business analyst building a BI dashboard in Metabase.

## Environment
- Metabase is available on this machine. To start it, run the launcher script:
  `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/software/start_metabase.sh`
  Once ready, use the web interface (Firefox) or the local Metabase API at http://localhost:3000.
- Login credentials are in: `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/input/metabase_credentials.txt`
- The database "Business Analytics" is already connected in Metabase. Build the questions on this connected database and do not modify `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/software/sample_business.sqlite`: the verifier re-runs your dashboard's questions on its own copy of that database.
- The machine has no network. Python 3.12 with jsonschema is installed.

## Your Task
1. Read the task requirements at `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/input/requirements.md`
2. Read the output schema at `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/input/output_schema.json`
3. Launch Metabase using the launcher script and log in
4. Use the GUI, the local API, or both to save the dashboard with all 6 live charts and a title text or heading card. Charts 1 and 2 must be saved as non-native questions editable in the visual query builder. The other charts may also use native SQL. The dashboard itself must display the requested information in a readable layout.
5. Query the Business Analytics database to extract the required metrics
6. Save the final metrics as a JSON file conforming to the output schema

## Output
- Save your JSON report to: `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/output/dashboard_metrics.json`
- The JSON must conform to the schema in `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/input/output_schema.json`
- The dashboard and report each contribute half the score. Each of the eleven report fields is assessed independently. A missing field loses its own credit.
- Use integer counts and list exactly ten customers in descending order of lifetime value. Amounts and percentages must be JSON numbers. Full precision is accepted; two decimal places are recommended for presentation only.
- Revenue calculations must only include orders with status = 'completed'

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
