% Build-time matRad check, run through software/run_matrad.sh with DISPLAY set: a small photon
% IMRT plan on matRad's BOXPHANTOM with matRad's default GUI setting (the dose calculation opens
% a waitbar), SVDPB, IPOPT and Engel sequencing, then an Octave figure printed to PNG.
matRad_rc;
cfg = MatRad_Config.instance(); cfg.logLevel = 1;
assert(~cfg.disableGUI, 'the waitbar path must be exercised');
load('BOXPHANTOM.mat');
pln = struct('radiationMode', 'photons', 'machine', 'Generic', 'numOfFractions', 30, 'bioModel', 'none', 'multScen', 'nomScen');
pln.propStf = struct('gantryAngles', [0 120 240], 'couchAngles', [0 0 0], 'bixelWidth', 10, 'numOfBeams', 3);
pln.propStf.isoCenter = matRad_getIsoCenter(cst, ct, 0);
pln.propDoseCalc = struct('engine', 'SVDPB', 'randomSeed', 42);
pln.propDoseCalc.doseGrid.resolution = struct('x', 6, 'y', 6, 'z', 6);
pln.propOpt = struct('quantityOpt', 'physicalDose', 'runDAO', 0);
pln.propOpt.optimizer = struct('name', 'IPOPT', 'options', struct('max_iter', 30));
pln.propSeq = struct('runSequencing', 1, 'sequencer', 'engel', 'sequencingLevel', 7);
stf = matRad_generateStf(ct, cst, pln);
dij = matRad_calcDoseInfluence(ct, cst, stf, pln);
res = matRad_fluenceOptimization(dij, cst, pln);
res = matRad_sequencing(res, stf, dij, pln);
d = res.physicalDose;
assert(max(d(:)) > 0 && res.apertureInfo.totalNumOfShapes > 0);
h = figure('visible', 'off'); imagesc(squeeze(d(:, :, round(end/2)))); colorbar; title('smoke');
print(h, 'smoke.png', '-dpng', '-r100'); print(h, 'smoke.pdf', '-dpdf'); close(h);
info = dir('smoke.png'); assert(info.bytes > 1000); info = dir('smoke.pdf'); assert(info.bytes > 1000);
fprintf('MATRAD_SMOKE_OK %s | bixels %d | shapes %d | max dose %.3f Gy\n', cfg.matRad_version, ...
  dij.totalNumOfBixels, res.apertureInfo.totalNumOfShapes, max(d(:)));
