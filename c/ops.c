/* Differential-test kernel: runs on the ISS and natively; results must be identical. */
#include <stdint.h>
void run_ops(const int32_t *in, int32_t *out, int n) {
    for (int i = 0; i + 1 < n; i += 2) {
        int32_t a = in[i], b = in[i + 1];
        uint32_t ua = (uint32_t)a, ub = (uint32_t)b;
        int k = 0;
        int32_t *o = out + (i / 2) * 20;
        o[k++] = a + b;
        o[k++] = a - b;
        o[k++] = a ^ b;
        o[k++] = a | b;
        o[k++] = a & b;
        o[k++] = (int32_t)(ua << (ub & 31));
        o[k++] = (int32_t)(ua >> (ub & 31));
        o[k++] = a >> (ub & 31);
        o[k++] = a < b;
        o[k++] = ua < ub;
        o[k++] = (int32_t)(ua * ub);
        o[k++] = (int32_t)(((int64_t)a * (int64_t)b) >> 32);
        o[k++] = (int32_t)(((uint64_t)ua * (uint64_t)ub) >> 32);
        o[k++] = (b != 0 && !(a == INT32_MIN && b == -1)) ? a / b : 0;
        o[k++] = (b != 0 && !(a == INT32_MIN && b == -1)) ? a % b : 0;
        o[k++] = ub != 0 ? (int32_t)(ua / ub) : 0;
        o[k++] = ub != 0 ? (int32_t)(ua % ub) : 0;
        o[k++] = (int32_t)(int8_t)a;
        o[k++] = (int32_t)(uint16_t)a;
        o[k++] = (a & 0x80) ? (a | b) : (a & b);
    }
}
