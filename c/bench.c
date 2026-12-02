/* Five small self-checking kernels. bench(k) returns a checksum; identical on host and ISS. */
#include <stdint.h>

static uint32_t lcg_state;
static uint32_t lcg(void) { lcg_state = lcg_state * 1664525u + 1013904223u; return lcg_state; }

static int32_t k_crc32(uint32_t seed) {
    uint8_t buf[512];
    lcg_state = seed + 1;
    for (int i = 0; i < 512; i++) buf[i] = (uint8_t)(lcg() >> 24);
    uint32_t crc = 0xFFFFFFFFu;
    for (int i = 0; i < 512; i++) {
        crc ^= buf[i];
        for (int b = 0; b < 8; b++) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return (int32_t)~crc;
}

static int32_t k_matmul(uint32_t seed) {
    enum { N = 10 };
    int32_t a[N][N], b[N][N], c[N][N];
    lcg_state = seed + 2;
    for (int i = 0; i < N; i++) for (int j = 0; j < N; j++) { a[i][j] = (int32_t)(lcg() >> 20) - 2048; b[i][j] = (int32_t)(lcg() >> 20) - 2048; }
    int32_t sum = 0;
    for (int i = 0; i < N; i++) for (int j = 0; j < N; j++) {
        int32_t s = 0;
        for (int k = 0; k < N; k++) s += a[i][k] * b[k][j];
        c[i][j] = s; sum = sum * 31 + s;
    }
    return sum;
}

static int32_t k_fir(uint32_t seed) {
    enum { TAPS = 16, N = 256 };
    int16_t h[TAPS], x[N + TAPS];
    lcg_state = seed + 3;
    for (int i = 0; i < TAPS; i++) h[i] = (int16_t)((lcg() >> 20) & 0x7FF) - 1024;
    for (int i = 0; i < N + TAPS; i++) x[i] = (int16_t)((lcg() >> 16) & 0x3FFF) - 8192;
    int32_t chk = 0;
    for (int n = 0; n < N; n++) {
        int32_t acc = 0;
        for (int t = 0; t < TAPS; t++) acc += (int32_t)h[t] * x[n + TAPS - 1 - t];
        chk = chk * 17 + (acc >> 8);
    }
    return chk;
}

static int32_t k_sort(uint32_t seed) {
    int32_t v[128];
    lcg_state = seed + 4;
    for (int i = 0; i < 128; i++) v[i] = (int32_t)(lcg() >> 8);
    for (int i = 1; i < 128; i++) { int32_t key = v[i]; int j = i - 1; while (j >= 0 && v[j] > key) { v[j + 1] = v[j]; j--; } v[j + 1] = key; }
    int32_t chk = 0;
    for (int i = 0; i < 128; i++) chk = chk * 33 + v[i] / 3;
    return chk;
}

static int32_t k_sieve(uint32_t seed) {
    enum { N = 2000 };
    uint8_t comp[N + 1];
    for (int i = 0; i <= N; i++) comp[i] = 0;
    int32_t count = 0, sum = 0;
    for (int i = 2; i <= N; i++) {
        if (!comp[i]) { count++; sum += i % 97; for (int j = i * 2; j <= N; j += i) comp[j] = 1; }
    }
    return count * 1000 + sum;
}

int32_t bench(int32_t k, uint32_t seed) {
    switch (k) {
        case 0: return k_crc32(seed);
        case 1: return k_matmul(seed);
        case 2: return k_fir(seed);
        case 3: return k_sort(seed);
        default: return k_sieve(seed);
    }
}
