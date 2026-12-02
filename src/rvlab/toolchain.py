"""Compile C for RV32IM with clang + lld (no libc), return a flat binary and symbols."""
from __future__ import annotations
import os, re, subprocess, tempfile
from typing import Dict, List, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


class ToolchainError(RuntimeError):
    pass


def build_elf(c_files: List[str], opt: str = "-O2", march: str = "rv32im", out_dir: str | None = None,
              extra: List[str] | None = None) -> Tuple[str, str]:
    """Returns (elf_path, bin_path). Memory map: code at 0, stack top set by crt0 (see c/crt0.S)."""
    out_dir = out_dir or tempfile.mkdtemp(prefix="rvlab_")
    elf = os.path.join(out_dir, "prog.elf")
    binp = os.path.join(out_dir, "prog.bin")
    # lld defaults to an image base of 0x10000 on some hosts (Windows PE and
    # recent ELF lld releases), which conflicts with the code-at-0 layout.
    # Pin it to zero on every host so the same command works in CI and locally.
    image_base = ["-Wl,--image-base=0"]
    cmd = ["clang", "--target=riscv32", f"-march={march}", "-mabi=ilp32", opt, "-ffreestanding", "-fno-builtin",
           "-nostdlib", "-fuse-ld=lld", "-Wl,-Ttext=0,--no-relax,-e,_start", "-Wl,-z,norelro", *image_base,
           os.path.join(ROOT, "c", "crt0.S"), *c_files, *(extra or []), "-o", elf]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise ToolchainError(r.stderr)
    r = subprocess.run(["llvm-objcopy", "-O", "binary", elf, binp], capture_output=True, text=True)
    if r.returncode:
        raise ToolchainError(r.stderr)
    return elf, binp


def symbols(elf: str) -> Dict[str, int]:
    out = subprocess.run(["llvm-nm", elf], capture_output=True, text=True, check=True).stdout
    return {m.group(2): int(m.group(1), 16) for m in re.finditer(r"^([0-9a-f]+) \w (\S+)$", out, re.M)}


def load_image(binp: str) -> bytes:
    return open(binp, "rb").read()
