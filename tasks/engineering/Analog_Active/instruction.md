You are given an LTspice schematic with the LTM4648 µModule DC/DC buck regulator IC already         placed on the canvas. Your task is to complete the circuit design by adding all required external components,         wiring them to the correct IC pins, and running a transient simulation to verify the output.

        File Structure:
        C:\Users\User\Analog_Active\Analog_Active_v1\
        ├── input\
        │   ├── circuit.asc                    # Starter LTspice schematic with LTM4648 IC placed
        │   ├── design_spec.txt                # Design specification
        │   └── ltm4648_datasheet.pdf          # Datasheet for LTM4648 IC
        └── output\                            # Save your completed schematic here

        Before you begin:
        1. Copy `input\circuit.asc` to `output\circuit.asc` — this is your working copy.
        2. Open `output\circuit.asc` in LTspice. In PowerShell:
           `Start-Process 'C:\Users\User\Analog_Active\Analog_Active_v1\output\circuit.asc'`
        3. The output node is pre-labeled "out".

        Design Specification:
        - IC: LTM4648 µModule DC/DC Buck Regulator
        - Input Voltage: 5.0V
        - Output Voltage: 1.5V
        - Output Current: 10.0A
        - Output Ripple: < 30.0mV peak-to-peak
        - Startup Settling Time: Output must reach 1.5V within ~0.6ms
        - Simulation: Transient analysis, 1ms duration, with startup.

        Component Value Formats (use these exact formats in LTspice):
        - Voltage source: Set value to "5.0" (plain number, no suffix)
        - Resistors: Use plain numeric values (e.g., "5700" not "5.7k", "0.19" not "190m")

        Once the circuit is complete:
        1. Save the schematic (Ctrl+S) to ensure circuit.asc is updated
        2. Run the transient simulation to verify output behavior
        3. Save a screenshot of the completed schematic to "C:\Users\User\Analog_Active\Analog_Active_v1\output\schematic_screenshot.png"

        Do not ask for confirmation. Execute each step directly.
