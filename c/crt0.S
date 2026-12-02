/* Minimal startup: stack at top of the 256 KiB memory, call main, exit via ecall(93). */
    .section .text.init,"ax"
    .weak main
    .globl _start
_start:
    lui   sp, 0x40          /* sp = 0x40000 = 256 KiB */
    call  main
    mv    a1, a0            /* exit code */
    li    a7, 93
    ecall
1:  j 1b
