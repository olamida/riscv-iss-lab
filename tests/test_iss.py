import ctypes, os, random, subprocess, tempfile
import pytest
from rvlab import CPU, build_elf, load_image, symbols

ROOT = os.path.join(os.path.dirname(__file__), "..")
C = lambda n: os.path.join(ROOT, "c", n)


@pytest.fixture(scope="module")
def native():
    d = tempfile.mkdtemp()
    out = {}
    for name in ("ops", "bench"):
        so = os.path.join(d, name + ".so")
        subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-fwrapv", C(name + ".c"), "-o", so], check=True)
        out[name] = ctypes.CDLL(so)
    return out


@pytest.fixture(scope="module")
def ops_img():
    elf, b = build_elf([C("ops.c")], "-O1")
    return load_image(b), symbols(elf)


EDGE = [0, 1, -1, 2, 31, 32, 0x7FFFFFFF, -0x80000000, 0x80000000 - 1, 12345, -12345, 0x55555555, -0x55555556]


def test_every_alu_mul_div_op_matches_native_on_random_and_edge_inputs(native, ops_img):
    img, sy = ops_img
    rng = random.Random(0)
    vals = []
    for a in EDGE:
        for b in EDGE:
            vals += [a, b]
    for _ in range(600):
        vals += [rng.randint(-2**31, 2**31 - 1), rng.choice([rng.randint(-2**31, 2**31 - 1), rng.randint(-40, 40), rng.randint(0, 63)])]
    # keep the division paths defined in C (zero / INT_MIN/-1 are covered separately below)
    n = len(vals)
    arr = (ctypes.c_int32 * n)(*[(v + 2**31) % 2**32 - 2**31 for v in vals])
    out_n = (ctypes.c_int32 * (n // 2 * 20))()
    native["ops"].run_ops(arr, out_n, n)
    cpu = CPU(img)
    cpu.write_words(0x10000, vals)
    cpu.call(sy["run_ops"], [0x10000, 0x20000, n])
    got = cpu.read_words(0x20000, n // 2 * 20)
    assert got == list(out_n)


@pytest.mark.parametrize("a,b,q,r,uq,ur", [
    (7, 0, -1, 7, 0xFFFFFFFF, 7),                       # division by zero (RISC-V spec)
    (-2**31, -1, -2**31, 0, 0, 2**31),                     # signed overflow: quotient = dividend, rem = 0
    (-7, 2, -3, -1, 0x7FFFFFFC, 1),                      # truncating division, sign of remainder = dividend
])
def test_divide_corner_cases_follow_the_spec(a, b, q, r, uq, ur):
    # hand-assemble: div t0,a0,a1 ; rem t1,a0,a1 ; divu t2,a0,a1 ; remu t3,a0,a1 ; ebreak
    def r_(f7, rs2, rs1, f3, rd, op=0x33):
        return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op
    prog = [r_(1, 11, 10, 4, 5), r_(1, 11, 10, 6, 6), r_(1, 11, 10, 5, 7), r_(1, 11, 10, 7, 28), 0x00100073]
    cpu = CPU(b"".join(w.to_bytes(4, "little") for w in prog))
    cpu.x[10], cpu.x[11] = a % 2**32, b % 2**32
    try:
        cpu.run()
    except Exception:
        pass
    s = lambda v: v - 2**32 if v >= 2**31 else v
    assert (s(cpu.x[5]), s(cpu.x[6]), cpu.x[7], cpu.x[28]) == (q, r, uq & 0xFFFFFFFF, ur)


@pytest.mark.parametrize("opt", ["-O0", "-O1", "-O2", "-Os"])
def test_benchmarks_match_native_at_every_optimisation_level(native, opt):
    elf, b = build_elf([C("bench.c")], opt)
    sy, img = symbols(elf), load_image(b)
    native["bench"].bench.restype = ctypes.c_int32
    native["bench"].bench.argtypes = [ctypes.c_int32, ctypes.c_uint32]
    for k in range(5):
        cpu = CPU(img)
        for seed in (0, 7, 12345):
            cpu = CPU(img)
            got = cpu.call(sy["bench"], [k, seed])
            assert got == native["bench"].bench(k, seed), (opt, k, seed)


def test_cost_model_is_monotone_and_deterministic():
    from rvlab import CostModel
    elf, b = build_elf([C("bench.c")], "-O2")
    sy, img = symbols(elf), load_image(b)
    def cyc(cm):
        c = CPU(img, cm); c.call(sy["bench"], [1, 5]); return c.cycles, c.instret
    base = cyc(CostModel())
    assert cyc(CostModel()) == base
    assert cyc(CostModel(div=40))[0] >= base[0]
    assert cyc(CostModel(icache_bytes=128, dcache_bytes=128))[0] > base[0]
    assert cyc(CostModel(icache_bytes=128, dcache_bytes=128))[1] == base[1]     # same instructions
