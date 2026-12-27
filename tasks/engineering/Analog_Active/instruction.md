You are given an LTspice schematic with the LTM4648 µModule DC/DC buck regulator IC already placed on the canvas. Complete the circuit by adding the required external components, wiring them to the correct IC pins and configuring a startup transient analysis. The Windows VM has no network access; LTspice and its library are installed.

File Structure:
```
E:\agenthle\engineering\Analog_Active\Analog_Active_v1\
├── input\
│   ├── circuit.asc                    # Starter LTspice schematic with LTM4648 IC placed
│   ├── design_spec.txt                # Design specification
│   └── ltm4648_datasheet.pdf          # Datasheet for LTM4648 IC
└── output\                            # Save your completed schematic here
```

Before you begin:
1. Copy `input\circuit.asc` to `output\circuit.asc` — this is your working copy.
2. Open `output\circuit.asc` in LTspice. In PowerShell:
   `Start-Process 'E:\agenthle\engineering\Analog_Active\Analog_Active_v1\output\circuit.asc'`
3. The output node is pre-labeled "out".

Design Specification:
- IC: LTM4648 µModule DC/DC Buck Regulator
- Input Voltage: 5.0V
- Output Voltage: 1.5V
- Output Current: 10.0A
- Output Ripple: < 30.0mV peak-to-peak
- Startup: Reach 1.5 V in about 0.6 ms. The verifier measures the first rise to 99% of target from the start of the transient; the latest accepted crossing is 0.62 ms. This is a reach-time check, not a requirement to stay in a 1% band.
- Simulation: Transient analysis, 1ms duration, with startup.

Use a resistive load from `out` to ground, sized within 1% of nominal for the specified voltage and current. A single resistor or a two-terminal series/parallel bank with resistor-only internal nodes is fine. All such branches count together, regardless of name or orientation. Feedback resistance can also be implemented as a series/parallel bank. For checked values and analysis times, use SPICE numbers (including scale suffixes) or static braced expressions using `+`, `-`, `*`, `/`, parentheses and numeric `.param` definitions, including derived parameters. Use positive, finite resistor and capacitor values.

Keep one active 1 ms `.tran` with `startup` in the saved schematic. The verifier checks the directive separately and runs its own 1 ms startup transient with default parameter values, without sweeps or precharged initial conditions. Voltage credit requires both an on-time rise and a time-average within 5% of target over 0.7–1.0 ms. If that late voltage average is in range, ripple and time-averaged total load current (within 10% of target) are assessed over the same window even if the rise was late. Component checks assess connections and nominal values; simulation checks performance, not hardware ratings.

The verifier netlists and simulates `output\circuit.asc` in a clean folder with LTspice's stock library. The module must supply the load. Use only the stock LTM4648 model, one DC 5.0 V input source directly on VIN, and passive components. Do not use additional sources, models, subcircuits, included files or an external power path from VIN to `out`. LTspice loads the module's model itself; add no `.lib` or `.include` lines.

Save the completed schematic as `output\circuit.asc`. Running the startup transient locally to check the rise time and regulated output is recommended, not required. Only the saved schematic is collected and graded; do not submit measurements, logs, waveform files or screenshots.

Do not ask for confirmation. Execute each step directly.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
