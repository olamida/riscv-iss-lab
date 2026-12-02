"""Infographic + animation for riscv-iss-lab, drawn from results/opt_levels.csv and results/cache.csv."""
import os, sys, csv, collections
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from media_kit import *
FIG = os.path.join(HERE, "..", "figures"); RES = os.path.join(HERE, "..", "results")
opt = list(csv.DictReader(open(os.path.join(RES, "opt_levels.csv")))); cache = list(csv.DictReader(open(os.path.join(RES, "cache.csv"))))
OPTS = ["-O0", "-O1", "-O2", "-Os"]; KER = sorted(set(r["kernel"] for r in opt))
tot = {o: sum(int(r["instret"]) for r in opt if r["opt"] == o) for o in OPTS}
size = {o: int(next(r["image_bytes"] for r in opt if r["opt"] == o)) for o in OPTS}
mm = {int(r["cache_bytes"]): int(r["cycles"]) for r in cache if r["kernel"] == "matmul10"}


def info():
    infographic(os.path.join(FIG, "infographic.png"), kicker="riscv-iss-lab  |  computer architecture",
        title="Before you trust a simulator to judge your compiler, check that it computes the right answers",
        story="A flight simulator is only useful if the plane flies like a plane. This lab builds a small RISC-V processor simulator, then proves it right by running the same C programs natively and in the simulator and demanding identical results. "
              "Only then does it ask the fun questions: what do compiler flags and cache size do to cost?",
        steps=[("Build the simulator", "A Python RV32IM core executes real machine code produced by clang, with a simple cycle-cost model."),
               ("Prove it right", "Five test kernels must give the same checksums as native code, over many random inputs."),
               ("Then experiment", "Sweep optimisation level and cache size, and count instructions and cycles.")],
        stats=[(f"{tot['-O0']/tot['-O2']:.1f}x", f"fewer instructions at -O2 than -O0, summed over five kernels ({tot['-O0']:,} to {tot['-O2']:,})"),
               (f"{size['-Os']} B", f"program size at -Os, against {size['-O0']} B at -O0"),
               (f"{mm[64]/mm[0]:.1f}x", f"slower for matrix multiply with 64-byte caches than ideal memory ({mm[64]:,} vs {mm[0]:,} cycles)")],
        caveat="The cycle model is deliberately simple (stalls, branch penalties, direct-mapped caches) and uncalibrated against any real core. "
               "The simulator has not yet been cross-checked against Spike or a conformance suite, so treat cycle counts as relative, not absolute.", accent="indigo", repo="github.com/olamida/riscv-iss-lab")


def anim():
    fig, _, _ = stage(10.4, 5.6, "Same program, four compiler flags", "Animated from results/opt_levels.csv and results/cache.csv")
    a1 = fig.add_axes([0.07, 0.2, 0.42, 0.58]); a2 = fig.add_axes([0.60, 0.2, 0.36, 0.58])
    cols = [ACC["coral"], ACC["amber"], ACC["teal"], ACC["indigo"]]
    a1.set_xlim(0, 100); a1.set_ylim(-0.6, 3.6); a1.invert_yaxis(); a1.set_yticks(range(4)); a1.set_yticklabels(OPTS, fontsize=11)
    a1.set_xlabel("instructions executed, % of -O0"); a1.set_title("Compiler optimisation level", loc="left", fontsize=11)
    b1 = a1.barh(range(4), [0] * 4, color=cols, height=0.6); t1 = [a1.text(1, i, "", va="center", fontsize=10, fontweight="bold", color="white") for i in range(4)]
    cs = [64, 256, 1024, 4096]; a2.set_xlim(-0.6, 3.6); a2.set_ylim(0, mm[64] * 1.12 / 1000); a2.set_xticks(range(4)); a2.set_xticklabels([f"{c} B" if c < 1024 else f"{c//1024} KiB" for c in cs])
    a2.set_title("Cache size (matrix multiply)", loc="left", fontsize=11); a2.set_ylabel("cycles, thousands (dashed = ideal memory)"); a2.axhline(mm[0] / 1000, color=MUTED, ls="--", lw=1); None
    b2 = a2.bar(range(4), [0] * 4, color=ACC["violet"], width=0.6); t2 = [a2.text(i, 0, "", ha="center", fontsize=9.5, fontweight="bold") for i in range(4)]
    ct = caption(fig, ""); n = 70; ease = lambda u: 1 - (1 - u) ** 3
    def upd(i):
        u = ease(min(i / 40, 1)); v = ease(max(min((i - 30) / 36, 1), 0))
        for j, o in enumerate(OPTS):
            w = 100 * tot[o] / tot["-O0"] * u; b1[j].set_width(w); t1[j].set_position((max(w - 1, 2), j)); t1[j].set_ha("right"); t1[j].set_text(f"{tot[o]:,}" if u > 0.2 else "")
        for j, c in enumerate(cs):
            h = mm[c] / 1000 * v; b2[j].set_height(h); t2[j].set_position((j, h + 0.4)); t2[j].set_text(f"{mm[c]/1000:.1f}k" if v > 0.3 else "")
        ct.set_text("Optimising removes most of the work." if i < 30 else "Small caches make the same work wait on memory.")
    print("gif", render_gif(fig, upd, n, os.path.join(FIG, "anim_opt_cache.gif"), fps=14, colors=64, hold_last=16))
if __name__ == "__main__": info(); anim()
