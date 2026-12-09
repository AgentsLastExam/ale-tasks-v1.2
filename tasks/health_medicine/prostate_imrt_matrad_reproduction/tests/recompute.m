function recompute(work, machineFile)
% The verifier's dose recomputation: matRad c014dc82's SVDPB dose of the replay's bixel weights,
% from this verifier's own CT import (recompute_in.mat, written by score.py), the RTPLAN
% isocenter and the replay's gantry angles and ray positions, on the 3 mm CT grid, with
% dose-influence sampling switched off (so the result is the dose a sampled dij scatters around).
% Dose is computed, and densities count, in the voxels of the submitted structures (the cst a
% plan made from RTSTRUCT_corrected.dcm computes in; matRad treats the rest as vacuum).
matRad_rc;
cfg = MatRad_Config.instance(); cfg.disableGUI = true; cfg.logLevel = 1;
mkdir(fullfile(work, 'userdata', 'machines'));
copyfile(machineFile, fullfile(work, 'userdata', 'machines', 'photons_Generic.mat'));
cfg.userfolders = {fullfile(work, 'userdata')};
in = load(fullfile(work, 'recompute_in.mat'));
ct = struct();
ct.cubeHU = {double(in.cubeHU)}; ct.cubeDim = size(in.cubeHU);
ct.resolution = struct('x', in.res(1), 'y', in.res(2), 'z', in.res(3));
ct.x = double(in.x); ct.y = double(in.y); ct.z = double(in.z); ct.numOfCtScen = 1;
ct = matRad_calcWaterEqD(ct, 'photons');
cst = {0, 'External', 'OAR', {double(in.body_idx(:))}, ...
       struct('TissueClass', 1, 'alphaX', 0.1, 'betaX', 0.05, 'Priority', 1, 'Visible', 1, 'visibleColor', [1 0 0]), {}};
gantry = double(in.gantry(:))'; couch = zeros(size(gantry));
pln = struct('radiationMode', 'photons', 'machine', 'Generic', 'numOfFractions', double(in.nfx), ...
             'bioModel', 'none', 'multScen', 'nomScen');
pln.propStf = struct('gantryAngles', gantry, 'couchAngles', couch, 'bixelWidth', double(in.bixelWidth), ...
                     'numOfBeams', numel(gantry), 'isoCenter', double(in.iso(:))');
pln.propDoseCalc.engine = 'SVDPB';
pln.propDoseCalc.enableDijSampling = false;
pln.propDoseCalc.doseGrid.resolution = struct('x', in.res(1), 'y', in.res(2), 'z', in.res(3));
machine = matRad_loadMachine(pln);
stf = build_stf(machine, gantry, couch, double(in.bixelWidth), double(in.iso(:))', double(in.rays), double(in.nr(:))');
res = matRad_calcDoseForward(ct, cst, stf, pln, double(in.w(:)));
dose = res.physicalDose * double(in.nfx);
save('-v7', fullfile(work, 'recompute_out.mat'), 'dose');
end
