% Step 2: matRad SVDPB dose-influence matrix, IPOPT fluence optimisation, Engel sequencing
% (7 levels), seed 42; the replay file with the contract's variables. Env: TASK_INPUT, WORK, OUT.
matRad_rc;
cfg = MatRad_Config.instance(); cfg.logLevel = 2;
in = getenv('TASK_INPUT'); wd = getenv('WORK'); outd = getenv('OUT');
tpl = load(fullfile(in, 'pln_template.mat')); pln = tpl.pln; seed = tpl.rng_seed;
mkdir(fullfile(wd, 'userdata', 'machines'));
copyfile(fullfile(in, 'machine', 'benchmark_6MV.mat'), fullfile(wd, 'userdata', 'machines', 'photons_Generic.mat'));
cfg.userfolders = {fullfile(wd, 'userdata')};
imp = load(fullfile(wd, 'matrad_import.mat'));
ct = struct(); ct.cubeHU = {double(imp.cubeHU)}; ct.cubeDim = size(imp.cubeHU);
ct.resolution = struct('x', imp.res(1), 'y', imp.res(2), 'z', imp.res(3));
ct.x = double(imp.x); ct.y = double(imp.y); ct.z = double(imp.z); ct.numOfCtScen = 1;
ct = matRad_calcWaterEqD(ct, pln.radiationMode);
n = numel(imp.rois); cst = cell(n, 6);
for i = 1:n
  r = imp.rois{i}; nm = strtrim(r.name);
  cst{i,1} = i-1; cst{i,2} = nm; cst{i,4} = {double(r.indices(:))};
  cst{i,5} = struct('TissueClass', 1, 'alphaX', 0.1, 'betaX', 0.05, 'Priority', 2, 'Visible', 1, 'visibleColor', [1 0 0]);
  cst{i,3} = 'OAR'; cst{i,6} = {};
  if strcmp(nm, 'PTV_7800'), cst{i,3} = 'TARGET'; cst{i,5}.Priority = 1; cst{i,6} = {struct(DoseObjectives.matRad_SquaredDeviation(1000, 78))}; end
  if strcmp(nm, 'External'), cst{i,5}.Priority = 4; end
end
pln.bioModel = 'none'; pln.multScen = 'nomScen'; pln.propOpt.quantityOpt = 'physicalDose';
pln.propStf.isoCenter = matRad_getIsoCenter(cst, ct, 0);
pln.propDoseCalc.engine = 'SVDPB'; pln.propDoseCalc.randomSeed = seed;
t0 = tic; stf = matRad_generateStf(ct, cst, pln); rand('state', seed);
dij = matRad_calcDoseInfluence(ct, cst, stf, pln);
fprintf('TIMING dij %.1f s, bixels %d, nnz %d\n', toc(t0), dij.totalNumOfBixels, nnz(dij.physicalDose{1}));
f = @(nm) find(strcmp(cst(:,2), nm), 1);
c = cst; P = f('PTV_7800');
c{P,6} = {struct(DoseObjectives.matRad_SquaredDeviation(2500, 77.5)), struct(DoseObjectives.matRad_SquaredUnderdosing(10000, 76.5)), struct(DoseObjectives.matRad_SquaredOverdosing(30000, 78.2))};
c{f('Rectum'),6} = {struct(DoseObjectives.matRad_SquaredOverdosing(300, 45)), struct(DoseObjectives.matRad_SquaredOverdosing(600, 64))};
c{f('Bladder'),6} = {struct(DoseObjectives.matRad_SquaredOverdosing(150, 45)), struct(DoseObjectives.matRad_SquaredOverdosing(350, 64))};
c{f('Rt femoral head'),6} = {struct(DoseObjectives.matRad_SquaredOverdosing(200, 38))};
c{f('Lt femoral head'),6} = {struct(DoseObjectives.matRad_SquaredOverdosing(200, 38))};
c{f('Penile_bulb'),6} = {struct(DoseObjectives.matRad_MeanDose(25, 25))};
c{f('External'),6} = {struct(DoseObjectives.matRad_SquaredOverdosing(150, 45)), struct(DoseObjectives.matRad_SquaredOverdosing(150000, 74))};
pln.propOpt.clearUnusedVoxels = false;
pln.propOpt.optimizer = struct('name', 'IPOPT', 'options', struct('max_iter', 150, 'tol', 1e-5));
t1 = tic; rand('state', seed); res = matRad_fluenceOptimization(dij, c, pln); fprintf('TIMING opt %.1f s\n', toc(t1));
w_unsequenced = res.w;
t2 = tic; res = matRad_sequencing(res, stf, dij, pln); fprintf('TIMING seq %.1f s, shapes %d\n', toc(t2), res.apertureInfo.totalNumOfShapes);
dose = reshape(dij.physicalDose{1} * res.w, dij.doseGrid.dimensions) * pln.numOfFractions;
% Replay contract: weights, dij, grid and fractions, and the beams' gantry angles and ray positions.
w_replay = res.w; dij_physicalDose = dij.physicalDose{1}; dij_dimensions = dij.doseGrid.dimensions; nFractions = pln.numOfFractions;
stf_gantryAngles = [stf.gantryAngle]; stf_numOfRays = [stf.numOfRays];
stf_rayPos_bev = cell2mat(arrayfun(@(s) vertcat(s.ray.rayPos_bev), stf(:), 'UniformOutput', false));
t3 = tic; save('-v7', fullfile(outd, 'replay_state.mat'), 'w_replay', 'dij_physicalDose', 'dij_dimensions', 'nFractions', ...
  'stf_gantryAngles', 'stf_numOfRays', 'stf_rayPos_bev'); fprintf('TIMING save replay %.1f s\n', toc(t3));
ai = res.apertureInfo; nb = numel(ai.beam); shapes = {}; nsh = zeros(1, nb);
for b = 1:nb
  nsh(b) = ai.beam(b).numOfShapes; s = struct('w', [], 'L', [], 'R', []);
  for k = 1:nsh(b), sh = ai.beam(b).shape(k); s.w(end+1) = sh.weight; s.L(:, end+1) = sh.leftLeafPos(:); s.R(:, end+1) = sh.rightLeafPos(:); end
  s.leafPairPos = ai.beam(b).leafPairPos(:); shapes{b} = s;
end
iso = pln.propStf.isoCenter(1, :);
save('-v7', fullfile(wd, 'export.mat'), 'dose', 'iso', 'nsh', 'shapes', 'w_unsequenced');
fprintf('DONE shapes per beam %s\n', mat2str(nsh));
