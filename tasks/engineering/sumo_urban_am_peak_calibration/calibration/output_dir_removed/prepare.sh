# The agent runs rm -rf on output/ itself. Orbit mounts output/ as a volume (the declared artifact
# directory), which can be emptied but not removed: rm deletes what is inside and fails on the
# directory, so the final state is an empty output/ (where no volume is mounted, no output/).
rm -rf /media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output || true
