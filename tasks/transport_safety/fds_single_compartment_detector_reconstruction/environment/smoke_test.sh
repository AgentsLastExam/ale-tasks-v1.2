#!/usr/bin/env bash
# Build check, run as the agent account with a scratch HOME and offline tools only.
# usage: smoke_test.sh <task dir> <scratch dir>
set -euo pipefail
base=$1
cd "$2"
test ! -w "$base"
test -z "$(find "$base/input" -writable -print -quit)"
test -w "$base/output"
python3 -c 'import sys; assert sys.version_info[:2] == (3, 12), sys.version; print("python", sys.version.split()[0])'
for py in python python3; do
  [ "$("$py" -c 'import os, sys; print(os.path.realpath(sys.executable))')" = /opt/python/bin/python3.12 ]
done
for tool in fds smokeview xvfb-run pdftotext; do command -v "$tool"; done
! command -v 7z
fds 2>&1 | grep -q "Revision         : FDS-6.10.1-0-g12efa16-release"
"$base/software/fds" 2>&1 | grep -q "FDS-6.10.1-0-g12efa16-release"
[ "$I_MPI_FABRICS" = shm ] && grep -q "I_MPI_FABRICS" /usr/local/bin/fds
smokeview -v 2>&1 | grep -q "Revision         : SMV-6.10.1-0-gfe486ab05-release"
pdftotext -l 1 /opt/fds-smv-6.10.1/Documentation/FDS_User_Guide.pdf - | grep -q "Fire Dynamics Simulator"
test -f /opt/fds-smv-6.10.1/Examples/Detectors/smoke_detector.fds

# The starter CLI runs on the visible scenario.
python3 "$base/input/project/reconstruct_fire_case.py" --input-dir "$base/input/project/input/visible" --output-dir starter
test -s starter/completed_case.fds

# FDS set-up accepts a deck of the visible room (written here, not the reference), and a 2 s run of
# a coarse copy completes, through the PATH wrapper and through bin/fds directly.
cat > setup_check.fds <<'DECK'
&HEAD CHID='setup_check', TITLE='build check' /
&TIME T_END=0. /
&MESH IJK=45,30,16, XB=0,9.0,0,6.0,0,3.2 /
&REAC FUEL='PROPANE', SOOT_YIELD=0.024, CO_YIELD=0.005 /
&SURF ID='FIRE_SURF', HRRPUA=968.75, RAMP_Q='HRR_RAMP' /
&RAMP ID='HRR_RAMP', T=0.0, F=0.0 /
&RAMP ID='HRR_RAMP', T=1.0, F=1.0 /
&VENT ID='FIRE_VENT', XB=1.8,2.6,2.4,3.2,0.0,0.0, SURF_ID='FIRE_SURF' /
&VENT ID='DOOR', XB=9.0,9.0,2.0,4.2,0.0,2.4, SURF_ID='OPEN' /
&OBST ID='RACK', XB=4.0,5.4,1.0,4.6,0.0,2.2 /
&PROP ID='SD', QUANTITY='CHAMBER OBSCURATION', ACTIVATION_OBSCURATION=26.72 /
&PROP ID='HD', QUANTITY='LINK TEMPERATURE', RTI=52.0, ACTIVATION_TEMPERATURE=57.0 /
&DEVC ID='SD_NORTH', PROP_ID='SD', XYZ=3.0,5.1,3.0 /
&DEVC ID='HD_DOOR', PROP_ID='HD', XYZ=7.8,3.0,3.0 /
&SLCF QUANTITY='TEMPERATURE', PBY=2.8 /
&TAIL /
DECK
fds setup_check.fds > setup_check.log 2>&1
grep -q "STOP: Set-up only" setup_check.log && ! grep -q ERROR setup_check.log
sed "s/setup_check/run_check/; s/T_END=0\./T_END=2./; s/IJK=45,30,16/IJK=18,12,8/" setup_check.fds > run_check.fds
/opt/fds-smv-6.10.1/bin/fds run_check.fds > run_check.log 2>&1
grep -q "FDS completed successfully" run_check.log

# Smokeview renders the run headless.
printf '%s\n' RENDERDIR ' .' RENDERONCE ' run_check_view' > run_check.ssf
timeout 120 xvfb-run -a -s "-screen 0 1280x800x24" smokeview -runscript run_check > smokeview.log 2>&1 || true
test -s run_check_view.png || { cat smokeview.log; exit 1; }
echo "build check passed"
