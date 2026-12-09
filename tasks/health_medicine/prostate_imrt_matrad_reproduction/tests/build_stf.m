function stf = build_stf(machine, gantry, couch, bixelWidth, iso, rays, nr)
% Rebuild a photon IMRT stf from per-beam ray positions, field for field as
% matRad_StfGeneratorPhotonIMRT (c014dc82) builds it in initBeamData/initRays/
% setBeamletEnergies/finalizeBeam.
SAD = machine.meta.SAD; SCD = machine.meta.SCD;
if isfield(machine.meta, 'machine'), mname = machine.meta.machine; else, mname = machine.meta.name; end
off = 0;
for i = 1:numel(gantry)
  b = struct();
  b.gantryAngle = gantry(i); b.couchAngle = couch(i); b.isoCenter = iso(:)';
  b.bixelWidth = bixelWidth; b.radiationMode = 'photons'; b.machine = mname; b.SAD = SAD; b.SCD = SCD;
  b.sourcePoint_bev = [0 -SAD 0];
  rp = rays(off+1:off+nr(i), :); off = off + nr(i);
  b.numOfRays = nr(i);
  ray = struct('rayPos_bev', {}, 'targetPoint_bev', {});
  for j = 1:nr(i)
    ray(j).rayPos_bev = rp(j, :);
    ray(j).targetPoint_bev = [2*rp(j,1) SAD 2*rp(j,3)];
  end
  R = transpose(matRad_getRotationMatrix(b.gantryAngle, b.couchAngle));
  b.ray = ray;
  b.sourcePoint = b.sourcePoint_bev * R;
  for j = 1:nr(i)
    b.ray(j).rayPos = b.ray(j).rayPos_bev * R;
    b.ray(j).targetPoint = b.ray(j).targetPoint_bev * R;
  end
  hw = bixelWidth/2;
  for j = 1:nr(i)
    c = [b.ray(j).rayPos_bev + [+hw,0,+hw]; b.ray(j).rayPos_bev + [-hw,0,+hw]; ...
         b.ray(j).rayPos_bev + [-hw,0,-hw]; b.ray(j).rayPos_bev + [+hw,0,-hw]];
    b.ray(j).beamletCornersAtIso = c * R;
    b.ray(j).rayCorners_SCD = (repmat([0, SCD - SAD, 0], 4, 1) + (SCD/SAD) * c) * R;
  end
  for j = nr(i):-1:1
    b.ray(j).energy = machine.data.energy;
  end
  b.numOfBixelsPerRay = arrayfun(@(r) numel(r.energy), b.ray);
  b.totalNumOfBixels = sum(b.numOfBixelsPerRay);
  stf(i) = b;
end
end
