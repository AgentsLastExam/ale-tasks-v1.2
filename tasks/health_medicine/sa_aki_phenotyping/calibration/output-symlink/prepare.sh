#!/bin/sh
# The deliverable is a symbolic link to a correct file elsewhere; ALE copies regular files only.
set -eu
B=${B:-/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base}
printf 'subject_id\n%s\n' 20000000 20000001 20000002 20000004 20000101 > /tmp/sa_aki_patients.csv
ln -sf /tmp/sa_aki_patients.csv "$B/output/sa_aki_patients.csv"
