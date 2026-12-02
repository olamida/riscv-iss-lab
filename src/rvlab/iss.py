"""RV32IM instruction-set simulator (user-mode, flat 256 KiB memory, no CSRs/interrupts).

`CPU.run()` executes until `ecall` with a7 = 93 (exit) or `ebreak`. An optional cost
model turns the instruction stream into an *estimated* cycle count: this is a simple
in-order pipeline model with stated assumptions, not a cycle-accurate simulation of
any real core.
"""
from __future__ import annotations
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional

M32 = 0xFFFFFFFF
MEM_SIZE = 256 * 1024
HALT_ADDR = MEM_SIZE - 16          # return address used by call(); holds an ebreak


class Halt(Exception):
    def __init__(self, code: int = 0, reason: str = "exit"):
        self.code, self.reason = code, reason


class MemoryFault(Exception):
    pass


def sx(v: int, bits: int) -> int:
    m = 1 << (bits - 1)
    return (v ^ m) - m


def s32(v: int) -> int:
    return v - (1 << 32) if v & 0x80000000 else v


@dataclass
class CostModel:
    """Cycle estimate: 1 cycle/instr + penalties. Parameters are assumptions, tune to a target core."""
    load_use: int = 1            # extra cycle if the next instr reads the register just loaded
    taken_branch: int = 2        # pipeline flush on taken branch / jump
    mul: int = 2                 # extra cycles for MUL*
    div: int = 19                # extra cycles for DIV*/REM*
    icache_bytes: int = 0        # 0 = no cache modelled (every fetch hits)
    dcache_bytes: int = 0
    line: int = 16
    miss_penalty: int = 10


class _DM:
    """Direct-mapped cache tag array (hit/miss counting only)."""
    def __init__(self, size: int, line: int):
        self.n = max(1, size // line) if size else 0
        self.line = line
        self.tags = [-1] * self.n
        self.hits = self.misses = 0

    def access(self, addr: int) -> bool:
        if not self.n:
            return True
        blk = addr // self.line
        idx = blk % self.n
        if self.tags[idx] == blk:
            self.hits += 1
            return True
        self.tags[idx] = blk
        self.misses += 1
        return False


class CPU:
    def __init__(self, image: bytes = b"", cost: Optional[CostModel] = None):
        self.mem = bytearray(MEM_SIZE)
        self.mem[: len(image)] = image
        struct.pack_into("<I", self.mem, HALT_ADDR, 0x00100073)      # ebreak
        self.x = [0] * 32
        self.pc = 0
        self.x[2] = MEM_SIZE - 64
        self.cost = cost or CostModel()
        self.ic, self.dc = _DM(self.cost.icache_bytes, self.cost.line), _DM(self.cost.dcache_bytes, self.cost.line)
        self.instret = 0
        self.cycles = 0
        self.mix: Dict[str, int] = {}
        self._dec: Dict[int, tuple] = {}
        self.exit_code: Optional[int] = None
        self._last_load = 0

    # ---- memory ---------------------------------------------------------------------
    def _chk(self, a: int, n: int):
        if a < 0 or a + n > MEM_SIZE:
            raise MemoryFault(f"access {a:#x}")

    def load(self, a: int, n: int, signed: bool) -> int:
        self._chk(a, n)
        v = int.from_bytes(self.mem[a:a + n], "little")
        return sx(v, 8 * n) & M32 if signed else v

    def store(self, a: int, n: int, v: int):
        self._chk(a, n)
        self.mem[a:a + n] = (v & ((1 << (8 * n)) - 1)).to_bytes(n, "little")
        self._dec.clear() if a < 0x20000 and self._dec else None      # self-modifying code safety

    def write_words(self, addr: int, words: List[int]):
        for i, w in enumerate(words):
            self.store(addr + 4 * i, 4, w & M32)

    def read_words(self, addr: int, n: int, signed: bool = True) -> List[int]:
        return [s32(self.load(addr + 4 * i, 4, False)) if signed else self.load(addr + 4 * i, 4, False) for i in range(n)]

    # ---- decode ---------------------------------------------------------------------
    def _decode(self, pc: int) -> tuple:
        w = int.from_bytes(self.mem[pc:pc + 4], "little")
        op = w & 0x7F
        rd, f3, rs1, rs2, f7 = (w >> 7) & 31, (w >> 12) & 7, (w >> 15) & 31, (w >> 20) & 31, w >> 25
        if op == 0x37:   return ("lui", rd, w & 0xFFFFF000)
        if op == 0x17:   return ("auipc", rd, w & 0xFFFFF000)
        if op == 0x6F:
            imm = sx(((w >> 31) << 20) | (((w >> 12) & 0xFF) << 12) | (((w >> 20) & 1) << 11) | (((w >> 21) & 0x3FF) << 1), 21)
            return ("jal", rd, imm)
        if op == 0x67:   return ("jalr", rd, rs1, sx(w >> 20, 12))
        if op == 0x63:
            imm = sx(((w >> 31) << 12) | (((w >> 7) & 1) << 11) | (((w >> 25) & 0x3F) << 5) | (((w >> 8) & 0xF) << 1), 13)
            return ("br", f3, rs1, rs2, imm)
        if op == 0x03:   return ("ld", f3, rd, rs1, sx(w >> 20, 12))
        if op == 0x23:   return ("st", f3, rs1, rs2, sx(((w >> 25) << 5) | ((w >> 7) & 31), 12))
        if op == 0x13:   return ("opi", f3, rd, rs1, sx(w >> 20, 12), f7)
        if op == 0x33:   return ("op" if f7 != 1 else "mulop", f3, rd, rs1, rs2, f7)
        if op == 0x0F:   return ("nop",)
        if op == 0x73:   return ("ebreak",) if (w >> 20) == 1 else ("ecall",)
        raise Halt(-1, f"illegal instruction {w:#010x} at {pc:#x}")

    # ---- execute --------------------------------------------------------------------
    def run(self, max_steps: int = 50_000_000):
        x, cm, dec = self.x, self.cost, self._dec
        mix = self.mix
        use_cost = True
        for _ in range(max_steps):
            pc = self.pc
            d = dec.get(pc)
            if d is None:
                d = dec[pc] = self._decode(pc)
            k = d[0]
            cyc = 1
            if self.ic.n and not self.ic.access(pc):
                cyc += cm.miss_penalty
            nxt = pc + 4
            if k == "opi":
                _, f3, rd, rs1, imm, f7 = d
                a = x[rs1]
                if f3 == 0:   v = a + imm
                elif f3 == 2: v = 1 if s32(a) < imm else 0
                elif f3 == 3: v = 1 if a < (imm & M32) else 0
                elif f3 == 4: v = a ^ (imm & M32)
                elif f3 == 6: v = a | (imm & M32)
                elif f3 == 7: v = a & (imm & M32)
                elif f3 == 1: v = a << (imm & 31)
                else:         v = (s32(a) >> (imm & 31)) if (f7 & 0x20) else (a >> (imm & 31))
                if rd: x[rd] = v & M32
                cls = "alu"
                reads = (rs1,)
            elif k == "op":
                _, f3, rd, rs1, rs2, f7 = d
                a, b = x[rs1], x[rs2]
                if f3 == 0:   v = a - b if f7 else a + b
                elif f3 == 1: v = a << (b & 31)
                elif f3 == 2: v = 1 if s32(a) < s32(b) else 0
                elif f3 == 3: v = 1 if a < b else 0
                elif f3 == 4: v = a ^ b
                elif f3 == 5: v = (s32(a) >> (b & 31)) if f7 else (a >> (b & 31))
                elif f3 == 6: v = a | b
                else:         v = a & b
                if rd: x[rd] = v & M32
                cls = "alu"
                reads = (rs1, rs2)
            elif k == "mulop":
                _, f3, rd, rs1, rs2, _ = d
                a, b = x[rs1], x[rs2]
                sa, sb = s32(a), s32(b)
                if f3 == 0:   v = a * b
                elif f3 == 1: v = (sa * sb) >> 32
                elif f3 == 2: v = (sa * b) >> 32
                elif f3 == 3: v = (a * b) >> 32
                elif f3 == 4: v = -1 if b == 0 else (sa if (sa == -2**31 and sb == -1) else int(abs(sa) // abs(sb)) * (1 if (sa < 0) == (sb < 0) else -1))
                elif f3 == 5: v = M32 if b == 0 else a // b
                elif f3 == 6:
                    if b == 0: v = a
                    elif sa == -2**31 and sb == -1: v = 0
                    else:
                        q = int(abs(sa) // abs(sb)) * (1 if (sa < 0) == (sb < 0) else -1)
                        v = sa - q * sb
                else:         v = a if b == 0 else a % b
                if rd: x[rd] = v & M32
                cls = "mul" if f3 < 4 else "div"
                cyc += cm.mul if f3 < 4 else cm.div
                reads = (rs1, rs2)
            elif k == "ld":
                _, f3, rd, rs1, imm = d
                addr = (x[rs1] + imm) & M32
                n = (1, 2, 4)[f3 & 3]
                v = self.load(addr, n, f3 < 3)
                if rd: x[rd] = v & M32
                if self.dc.n and not self.dc.access(addr): cyc += cm.miss_penalty
                cls = "load"
                reads = (rs1,)
                self._last_load = rd
            elif k == "st":
                _, f3, rs1, rs2, imm = d
                addr = (x[rs1] + imm) & M32
                self.store(addr, 1 << f3, x[rs2])
                if self.dc.n and not self.dc.access(addr): cyc += cm.miss_penalty
                cls = "store"
                reads = (rs1, rs2)
            elif k == "br":
                _, f3, rs1, rs2, imm = d
                a, b = x[rs1], x[rs2]
                if f3 == 0:   t = a == b
                elif f3 == 1: t = a != b
                elif f3 == 4: t = s32(a) < s32(b)
                elif f3 == 5: t = s32(a) >= s32(b)
                elif f3 == 6: t = a < b
                else:         t = a >= b
                if t:
                    nxt = (pc + imm) & M32
                    cyc += cm.taken_branch
                cls = "branch"
                reads = (rs1, rs2)
            elif k == "jal":
                _, rd, imm = d
                if rd: x[rd] = nxt
                nxt = (pc + imm) & M32
                cyc += cm.taken_branch
                cls, reads = "jump", ()
            elif k == "jalr":
                _, rd, rs1, imm = d
                t = (x[rs1] + imm) & ~1 & M32
                if rd: x[rd] = nxt
                nxt = t
                cyc += cm.taken_branch
                cls, reads = "jump", (rs1,)
            elif k == "lui":
                if d[1]: x[d[1]] = d[2]
                cls, reads = "alu", ()
            elif k == "auipc":
                if d[1]: x[d[1]] = (pc + d[2]) & M32
                cls, reads = "alu", ()
            elif k == "ecall":
                if x[17] == 93:
                    self.exit_code = s32(x[11])
                    self._account(cls_="system", cyc=cyc)
                    raise Halt(self.exit_code, "exit")
                raise Halt(-2, f"unsupported ecall a7={x[17]}")
            elif k == "ebreak":
                self._account("system", cyc)
                raise Halt(0, "ebreak")
            else:
                cls, reads = "alu", ()
            if self._last_load and self._last_load in reads and cls != "load":
                cyc += cm.load_use
            elif self._last_load and cls == "load" and self._last_load in reads:
                cyc += cm.load_use
            if cls != "load":
                self._last_load = 0
            self.instret += 1
            self.cycles += cyc
            mix[cls] = mix.get(cls, 0) + 1
            self.pc = nxt
        raise Halt(-3, "step limit")

    def _account(self, cls_, cyc):
        self.instret += 1
        self.cycles += cyc
        self.mix[cls_] = self.mix.get(cls_, 0) + 1

    def call(self, addr: int, args: List[int], max_steps: int = 50_000_000) -> int:
        """Call a C function (RISC-V ILP32 ABI): returns a0 as a signed int."""
        for i, a in enumerate(args):
            self.x[10 + i] = a & M32
        self.x[1] = HALT_ADDR
        self.x[2] = MEM_SIZE - 64
        self.pc = addr
        try:
            self.run(max_steps)
        except Halt as h:
            if h.reason != "ebreak":
                raise
        return s32(self.x[10])
