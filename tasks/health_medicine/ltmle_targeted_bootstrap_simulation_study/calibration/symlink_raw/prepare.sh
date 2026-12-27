#!/bin/bash
# output/raw_results.csv becomes a symbolic link to the real file beside output/.
cd /media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base
ln -sf "$PWD/raw_results_saved.csv" output/raw_results.csv
ls -l output/raw_results.csv
