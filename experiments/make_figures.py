import csv, collections, os
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
H = os.path.dirname(__file__)
o = list(csv.DictReader(open(f"{H}/../results/opt_levels.csv"))); c = list(csv.DictReader(open(f"{H}/../results/cache.csv")))
ks = list(dict.fromkeys(r["kernel"] for r in o)); opts = list(dict.fromkeys(r["opt"] for r in o))
fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.2))
w = 0.2
for i, op in enumerate(opts):
    ax[0].bar([j + (i - 1.5) * w for j in range(len(ks))], [int(next(r for r in o if r["opt"] == op and r["kernel"] == k)["instret"]) for k in ks], w, label=op)
ax[0].set_yscale("log"); ax[0].set_xticks(range(len(ks))); ax[0].set_xticklabels(ks, rotation=15, fontsize=8)
ax[0].set_ylabel("instructions retired (log)"); ax[0].legend(); ax[0].set_title("Optimisation level vs instruction count (RV32IM, clang)")
for k in ks:
    base = int(next(r for r in c if r["cache_bytes"] == "0" and r["kernel"] == k)["cycles"])
    sizes = sorted({int(r["cache_bytes"]) for r in c if r["cache_bytes"] != "0"})
    ax[1].plot(range(len(sizes)), [int(next(r for r in c if int(r["cache_bytes"]) == s and r["kernel"] == k)["cycles"]) / base for s in sizes], "o-", label=k)
ax[1].set_xticks(range(len(sizes))); ax[1].set_xticklabels([f"{s} B" for s in sizes]); ax[1].set_xlabel("I-cache = D-cache size (direct-mapped, 16 B lines)")
ax[1].set_ylabel("estimated cycles / cycles with ideal memory"); ax[1].legend(fontsize=7); ax[1].set_title("Cache sensitivity at -O2 (10-cycle miss penalty)")
plt.tight_layout(); os.makedirs(f"{H}/../figures", exist_ok=True); plt.savefig(f"{H}/../figures/fig_iss.png", dpi=160)
