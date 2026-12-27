#!/usr/bin/env bash
# Build-time smoke test, run as the agent with a scratch HOME (usage: smoke_test.sh <task base>).
# The tools TASK.md names print their versions through software/ and on PATH; firtool reproduces
# optimized.sv and, with optimizations off, the two wires equal to stateReg == 2'h2; a Yosys
# miter + sat -tempinduct proof of one of them succeeds and one of a wire that is not equal fails.
set -eu  # no pipefail: each check is a grep at the end of its pipe
BASE=$1
W=$BASE/input/workdir
S=$BASE/software
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
export HOME="$scratch" TMPDIR="$scratch"
cd "$scratch"

"$S/firtool" --version | grep -qx 'CIRCT firtool-1.138.0'
for t in firtool circt-opt circt-translate circt-verilog circt-synth circt-test circt-reduce \
        om-linker domaintool; do
    "$t" --version | grep -q 'LLVM version 22'
done
"$S/yosys" -V | grep -q '^Yosys 0.64+77 (git sha1 ed5d12217'
yosys -V | grep -q '^Yosys 0.64+77 (git sha1 ed5d12217'
yosys-abc -q version | grep -q "^UC Berkeley, ABC"
yosys-witness --help | grep -q "^Usage: yosys-witness"
vvp -V 2>&1 | grep -q "^Icarus Verilog runtime"
yosys-smtbmc --help | grep -q 'yosys-smtbmc'
sby --help | grep -q 'usage: sby'
eqy --help | grep -q 'usage: eqy'
iverilog -V 2>&1 | grep -q '^Icarus Verilog version'
verilator --version | grep -q '^Verilator'
"$S/python" --version | grep -q '^Python 3.12'
"$S/jq" --version | grep -qx 'jq-1.6'

# optimized.sv is firtool 1.138.0 under Chisel's default options: the body is identical (the
# header line names the CIRCT commit Chisel's own firtool reported).
fir=$W/generated/DoubleBufferFifo.fir
"$S/firtool" "$fir" --disable-all-randomization \
    --lowering-options=disallowLocalVariables,disallowPackedArrays,locationInfoStyle=wrapInAtSquareBracket \
    -o repro.sv
diff <(tail -n +2 repro.sv) <(tail -n +2 "$W/generated/optimized.sv")

# The unoptimized emission the reference rests on.
"$S/firtool" "$fir" --disable-opt --preserve-values=all -o unopt.sv
grep -qF "  wire       _GEN_6 = 2'h2 == stateReg;	// src/main/scala/Fifo.scala:26:27, :30:22, :46:20" unopt.sv
grep -qF "  wire       _io_deq_valid_T_1 = stateReg == 2'h2;	// src/main/scala/Fifo.scala:26:27, :46:20, :59:51" unopt.sv

# Yosys: miter of the module exposing stateReg == 2'h2 against the module exposing the wire.
sed -n '/^module DoubleBuffer(/,/^endmodule/p' unopt.sv > db.sv
copy() {  # copy <module name> <probe expression>
    sed -e "1s/^module DoubleBuffer(/module $1(/" \
        -e "s/^);/  , output __probe, output [1:0] __state\n);/" \
        -e "s/^endmodule/  assign __probe = $2;\n  assign __state = stateReg;\nendmodule/" db.sv
}
prove() {  # prove <wire>: prints the sat result line
    copy gold "stateReg == 2'h2" > gold.sv
    copy gate "$1" > gate.sv
    yosys -q -p "read_verilog -sv gold.sv gate.sv; proc; \
        delete -port gold/io_enq_ready gold/io_deq_valid gold/io_deq_bits \
                     gate/io_enq_ready gate/io_deq_valid gate/io_deq_bits; opt_clean; \
        miter -equiv -flatten -make_assert gold gate miter; hierarchy -top miter; \
        tee -o sat.log sat -tempinduct -prove-asserts -set-init-zero -seq 1 -maxsteps 8 miter" \
        > /dev/null || true
    grep -E 'Induction step proven: SUCCESS!|model found for base case: FAIL!' sat.log
}
prove _io_deq_valid_T_1 | grep -q 'SUCCESS'
prove _GEN_1 | grep -q 'FAIL'
echo "smoke test passed"
