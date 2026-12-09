You are a business analyst building a BI dashboard in Metabase.

## Environment
- Metabase is available on this machine. To start it, run the launcher script:
  `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/software/start_metabase.sh`
  Then wait for the server to become ready and open http://localhost:3000 in the browser (Firefox).
- Login credentials are in: `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/input/metabase_credentials.txt`
- The database "Business Analytics" is already connected in Metabase. Build the questions on this connected database and do not modify `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/software/sample_business.sqlite`: the verifier re-runs your dashboard's questions on its own copy of that database.
- The machine has no network. Python 3.12 with jsonschema is installed.

## Your Task
1. Read the task requirements at `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/input/requirements.md`
2. Read the output schema at `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/input/output_schema.json`
3. Launch Metabase using the launcher script and log in
4. Using the Metabase GUI, build the required dashboard with all 6 charts and a heading text card
5. Query the Business Analytics database to extract the required metrics
6. Save the final metrics as a JSON file conforming to the output schema

## Output
- Save your JSON report to: `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/output/dashboard_metrics.json`
- The JSON must conform to the schema in `/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/input/output_schema.json`
- All numerical values must be rounded to 2 decimal places
- Revenue calculations must only include orders with status = 'completed'

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
