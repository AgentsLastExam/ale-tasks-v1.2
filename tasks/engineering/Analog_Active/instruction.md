You are given an LTspice schematic with the LTM4648 µModule DC/DC buck regulator IC already placed on the canvas. Complete the circuit design by adding all required external components, wiring them to the correct IC pins, and running a transient simulation to verify the output.

File structure:

```text
C:\Users\User\Analog_Active\Analog_Active_v1\
├── input\
│   ├── circuit.asc            # Starter LTspice schematic with LTM4648 IC placed
│   ├── design_spec.txt        # Design specification
│   └── ltm4648_datasheet.pdf  # Datasheet for LTM4648 IC
└── output\                    # Save your completed schematic here
```

Before you begin:
1. Copy `input\circuit.asc` to `output\circuit.asc` as your working copy.
2. Open `output\circuit.asc` in LTspice. In PowerShell: `Start-Process 'C:\Users\User\Analog_Active\Analog_Active_v1\output\circuit.asc'`.
3. The output node is pre-labeled `out`.

Design specification:
- IC: LTM4648 µModule DC/DC Buck Regulator
- Input voltage: 5.0 V
- Output voltage: 1.5 V
- Output current: 10.0 A
- Output ripple: < 30.0 mV peak-to-peak
- Startup settling time: output must reach 1.5 V within about 0.6 ms
- Simulation: transient analysis, 1 ms duration, with startup

Use these exact component value formats in LTspice:
- Voltage source: `5.0` (plain number, no suffix)
- Resistors: plain numeric values (for example, `5700` rather than `5.7k`, `0.19` rather than `190m`)

Once the circuit is complete, save the schematic to `output\circuit.asc`, run the transient simulation, and save a screenshot of the completed schematic to `C:\Users\User\Analog_Active\Analog_Active_v1\output\schematic_screenshot.png`. Keep the generated `circuit.raw` in `output`.

Do not ask for confirmation. Execute each step directly.
