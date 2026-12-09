TCGA-LUAD at GDC Data Release 46.0 (2026-08-10), fetched from https://api.gdc.cancer.gov on 2026-11-21.

status.json             GET /status
files_star_counts.json  POST /files, filters cases.project.project_id = TCGA-LUAD,
                        data_type = Gene Expression Quantification, analysis.workflow_type = STAR - Counts;
                        fields file_id, file_name, file_size, md5sum, created_datetime, updated_datetime,
                        state, data_format, cases.submitter_id, cases.case_id, cases.samples.submitter_id,
                        cases.samples.sample_id, cases.samples.sample_type,
                        cases.samples.portions.analytes.aliquots.submitter_id,
                        cases.samples.portions.analytes.aliquots.aliquot_id, analysis.workflow_type,
                        analysis.workflow_version, analysis.analysis_id, analysis.updated_datetime;
                        size 2000 (601 files)
cases_clinical.json     POST /cases, filter project.project_id = TCGA-LUAD,
                        expand diagnoses, demographic, follow_ups, exposures; size 2000 (585 cases)
star_counts/<file_id>/<file_name>
                        GET /data/<file_id> for each of the 601 files, as gdc-client lays them out;
                        size and md5 as in files_star_counts.json
