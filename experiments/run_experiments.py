"""Instruction count / estimated cycles / code size across optimisation levels, and cache sensitivity."""
import csv, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from rvlab import CPU, CostModel, build_elf, load_image, symbols
ROOT = os.path.join(os.path.dirname(__file__), ".."); OUT = os.path.join(ROOT, "results"); os.makedirs(OUT, exist_ok=True)
NAMES = ["crc32", "matmul10", "fir16x256", "insertion-sort128", "sieve2000"]
rows = []
for opt in ("-O0", "-O1", "-O2", "-Os"):
    elf, b = build_elf([os.path.join(ROOT, "c", "bench.c")], opt)
    sy, img = symbols(elf), load_image(b)
    for k, name in enumerate(NAMES):
        cpu = CPU(img); t = time.time()
        chk = cpu.call(sy["bench"], [k, 1])
        rows.append(dict(opt=opt, kernel=name, checksum=chk, instret=cpu.instret, cycles=cpu.cycles, cpi=round(cpu.cycles / cpu.instret, 3),
                         image_bytes=len(img), **{f"mix_{m}": cpu.mix.get(m, 0) for m in ("alu", "load", "store", "branch", "jump", "mul", "div")}))
        print(rows[-1]["opt"], name, rows[-1]["instret"], round(time.time() - t, 2), "s", flush=True)
with open(f"{OUT}/opt_levels.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
# cache sensitivity at -O2
elf, b = build_elf([os.path.join(ROOT, "c", "bench.c")], "-O2"); sy, img = symbols(elf), load_image(b)
rows = []
for size in (0, 64, 256, 1024, 4096):
    for k, name in enumerate(NAMES):
        cpu = CPU(img, CostModel(icache_bytes=size, dcache_bytes=size)); cpu.call(sy["bench"], [k, 1])
        rows.append(dict(cache_bytes=size, kernel=name, cycles=cpu.cycles, instret=cpu.instret,
                         icache_miss=cpu.ic.misses, icache_hit=cpu.ic.hits, dcache_miss=cpu.dc.misses, dcache_hit=cpu.dc.hits))
with open(f"{OUT}/cache.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("done")
