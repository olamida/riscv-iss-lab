# riscv-iss-lab

![ci](https://github.com/olamida/riscv-iss-lab/actions/workflows/ci.yml/badge.svg)

**Question:** can an RV32IM instruction-set simulator be *cross-checked against native execution of real compiled code* (differential testing, not a proof),
and then used to study how compiler optimisation and cache size change instruction count and estimated cycles, so that a flag/cache choice for an embedded kernel rests on evidence?
Python + clang/lld cross-compiler, no hardware, no libc.

![results](figures/fig_iss.png)

## At a glance

![Infographic summarising the riscv-iss-lab results](figures/infographic.png)

![Animation: Animated from results/opt_levels.csv and results/cache.csv.](figures/anim_opt_cache.gif)

*Animated from results/opt_levels.csv and results/cache.csv. Regenerate with `python experiments/make_media.py`.*

## Research context

**Problem.** RISC-V is the open platform for research on custom instructions and embedded toolchains, but any study of compiler flags, caches or new instructions is only as trustworthy as the executable model underneath it. **Decision it informs:** which optimisation level and cache size to choose for an embedded kernel when code size and cycles compete, *and* whether the simulator can be trusted to answer that question.

**Published methods this repository implements or compares.**
* **The RV32IM instruction set** as defined in the RISC-V unprivileged specification.
* **Differential testing against native execution**: the same C operation compiled for the host and for RV32IM must give identical results, including spec corner cases (divide by zero, `INT_MIN / -1`).
* **An in-order cost model** (load-use stall, branch penalty, multiply/divide latency, direct-mapped caches), used for *relative* comparisons only.

**Industry tools this maps to (next steps, not used here).** Spike (the ISA reference simulator), QEMU and Renode (system emulation), the `riscv-tests` / architecture-test suites (conformance), gem5 or Verilator for microarchitecture, and open cores such as Ibex or CV32E40P for calibration. None is used here; the first next step is to cross-check this ISS against Spike on the same binaries.

**Open research questions.**
* Does this ISS match Spike (and a conformance suite) instruction-for-instruction on the benchmark binaries?
* Can the cost model be calibrated against an open core (Ibex, CV32E40P) or measured hardware?
* What is the measured speed-up of a custom instruction (for example a multiply-accumulate for the FIR kernel) in this framework?


## What is here
* `src/rvlab/iss.py`: RV32IM interpreter (all base integer instructions + M extension), flat 256 KiB memory, `ecall`-exit, function-call harness for C code, per-class instruction mix, and an **optional cost model** (load-use stall, taken-branch penalty, multiply/divide latency, direct-mapped I/D caches).
* `src/rvlab/toolchain.py`: builds C for `rv32im` with clang + lld (`-ffreestanding -nostdlib`), minimal `crt0.S`, flat binary via `llvm-objcopy`.
* `c/ops.c`, `c/bench.c`: differential-test kernel and five benchmarks (CRC-32, 10x10 matmul, 16-tap FIR, insertion sort, sieve).

## How it is checked (`tests/`, 9 tests)
* **Differential test against native execution:** one C function computing 20 ALU/shift/compare/multiply/divide/extension results per operand pair is compiled for the host (gcc) and for RV32IM and run on the ISS over edge values (0, -1, INT_MIN, INT_MAX, shift counts 31/32, ...) and 600 random pairs: **all results identical**.
* **RISC-V spec corner cases** hand-assembled: divide by zero (-1 / dividend), `INT_MIN / -1`, truncating signed division.
* **Five benchmark kernels x four optimisation levels (-O0/-O1/-O2/-Os) x three seeds**: ISS checksum equals the native checksum every time.
* Cost model is deterministic and monotone (a slower divider or smaller cache never reduces cycles).

## Results (`results/*.csv`)
1. Summed over the five kernels, instructions retired: **-O0 548,548; -O1 148,473; -O2 120,920; -Os 149,513**, i.e. -O2 executes 4.5x fewer instructions than -O0.
2. **Code size is not monotone in speed:** the image holding all five kernels is 2588 B at -O0, 2292 B at -O2 (unrolling) and **1060 B at -Os**, with -Os executing ~24% more instructions than -O2.
3. Estimated CPI is 1.2-1.7 under the default model (1 cycle + load-use 1, taken branch 2, mul +2, div +19).
4. **Tiny caches are expensive:** with 64 B instruction and data caches the 10x10 matmul needs 4.2x the cycles of an ideal memory (30,413 vs 7,283); at 1 KiB it is 1.16x. The sieve kernel (byte array) is still 1.32x at 1 KiB and needs 4 KiB to get within 3% (1.03x).

**Compiler dependence.** The checked-in CSV is the source of these numbers. LLVM code generation changes between releases, so a different clang version can shift absolute instruction and cycle counts even when the checksums are identical; compare rows produced by one compiler build. The stable claims are checksum equality and the relative ordering within a run.

## Limitations
* The cycle numbers come from an *assumed* in-order model; they are not calibrated to any real core. Use them for relative comparisons only.
* No CSRs, interrupts, atomics (A) or compressed (C) extension; user-mode only. The official `riscv-tests` suite was not available offline, so conformance is established by the differential tests above, not by that suite.
* The code-size figure is for one image containing all five kernels. The simulator runs ~1M instructions/s.

## Reproduce
```bash
sudo apt-get install clang lld llvm gcc      # or equivalent
pip install matplotlib pytest
PYTHONPATH=src python -m pytest -q tests      # 9 passed
python experiments/run_experiments.py && python experiments/make_figures.py
```
MIT licensed.

## References

1. Waterman, A. and Asanovic, K. (eds.) (2019). *The RISC-V Instruction Set Manual, Volume I: Unprivileged ISA*, document version 20191213. https://docs.riscv.org/reference/isa/
