# EnergyPlus 22.1.0

EnergyPlus 22.1.0 is installed in `/opt/energyplus-22.1.0`; `energyplus`,
`ExpandObjects` and `ReadVarsESO` are on the PATH. `SFH.idf` declares
`Version, 9.6`; EnergyPlus 22.1.0 runs it with warnings and no severe errors.

Run with `-x` to invoke ExpandObjects automatically (the staged IDF uses
HVACTemplate objects), and `-r` to convert the results to CSV with ReadVarsESO.
Typical invocation:

    energyplus -x -r \
        -w ../input/Denver_current_TMY.epw \
        -d <out_dir> \
        ../input/SFH.idf
