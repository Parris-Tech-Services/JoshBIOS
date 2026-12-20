#include "sha256.h"

static const uint32_t round_constants[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u,
    0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u,
    0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu,
    0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u,
    0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u,
    0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u,
    0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u,
    0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u,
    0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u
};

static uint32_t rotate_right(uint32_t value, unsigned count) {
    return (value >> count) | (value << (32u - count));
}

static uint32_t load_be32(const uint8_t *bytes) {
    return ((uint32_t)bytes[0] << 24) | ((uint32_t)bytes[1] << 16) |
           ((uint32_t)bytes[2] << 8) | (uint32_t)bytes[3];
}

static void store_be32(uint8_t *bytes, uint32_t value) {
    bytes[0] = (uint8_t)(value >> 24);
    bytes[1] = (uint8_t)(value >> 16);
    bytes[2] = (uint8_t)(value >> 8);
    bytes[3] = (uint8_t)value;
}

static void transform(JoshSha256 *context, const uint8_t block[64]) {
    uint32_t words[64];
    for (unsigned i = 0; i < 16u; ++i)
        words[i] = load_be32(block + i * 4u);
    for (unsigned i = 16u; i < 64u; ++i) {
        uint32_t s0 = rotate_right(words[i - 15u], 7u) ^
                      rotate_right(words[i - 15u], 18u) ^
                      (words[i - 15u] >> 3u);
        uint32_t s1 = rotate_right(words[i - 2u], 17u) ^
                      rotate_right(words[i - 2u], 19u) ^
                      (words[i - 2u] >> 10u);
        words[i] = words[i - 16u] + s0 + words[i - 7u] + s1;
    }
    uint32_t a = context->state[0];
    uint32_t b = context->state[1];
    uint32_t c = context->state[2];
    uint32_t d = context->state[3];
    uint32_t e = context->state[4];
    uint32_t f = context->state[5];
    uint32_t g = context->state[6];
    uint32_t h = context->state[7];
    for (unsigned i = 0; i < 64u; ++i) {
        uint32_t S1 = rotate_right(e, 6u) ^ rotate_right(e, 11u) ^ rotate_right(e, 25u);
        uint32_t ch = (e & f) ^ (~e & g);
        uint32_t temp1 = h + S1 + ch + round_constants[i] + words[i];
        uint32_t S0 = rotate_right(a, 2u) ^ rotate_right(a, 13u) ^ rotate_right(a, 22u);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t temp2 = S0 + maj;
        h = g;
        g = f;
        f = e;
        e = d + temp1;
        d = c;
        c = b;
        b = a;
        a = temp1 + temp2;
    }
    context->state[0] += a;
    context->state[1] += b;
    context->state[2] += c;
    context->state[3] += d;
    context->state[4] += e;
    context->state[5] += f;
    context->state[6] += g;
    context->state[7] += h;
}

void josh_sha256_init(JoshSha256 *context) {
    context->state[0] = 0x6a09e667u;
    context->state[1] = 0xbb67ae85u;
    context->state[2] = 0x3c6ef372u;
    context->state[3] = 0xa54ff53au;
    context->state[4] = 0x510e527fu;
    context->state[5] = 0x9b05688cu;
    context->state[6] = 0x1f83d9abu;
    context->state[7] = 0x5be0cd19u;
    context->total_length = 0;
    context->block_length = 0;
}

void josh_sha256_update(JoshSha256 *context, const void *data, size_t length) {
    const uint8_t *input = (const uint8_t *)data;
    context->total_length += (uint64_t)length;
    while (length > 0) {
        size_t space = 64u - context->block_length;
        size_t take = length < space ? length : space;
        for (size_t i = 0; i < take; ++i)
            context->block[context->block_length + i] = input[i];
        context->block_length += take;
        input += take;
        length -= take;
        if (context->block_length == 64u) {
            transform(context, context->block);
            context->block_length = 0;
        }
    }
}

void josh_sha256_final(JoshSha256 *context, uint8_t digest[32]) {
    uint64_t bits = context->total_length * 8u;
    uint8_t marker = 0x80u;
    josh_sha256_update(context, &marker, 1u);
    while (context->block_length != 56u) {
        uint8_t zero = 0;
        josh_sha256_update(context, &zero, 1u);
    }
    uint8_t length_bytes[8];
    for (unsigned i = 0; i < 8u; ++i)
        length_bytes[i] = (uint8_t)(bits >> (56u - i * 8u));
    josh_sha256_update(context, length_bytes, 8u);
    for (unsigned i = 0; i < 8u; ++i)
        store_be32(digest + i * 4u, context->state[i]);
}

void josh_sha256(const void *data, size_t length, uint8_t digest[32]) {
    JoshSha256 context;
    josh_sha256_init(&context);
    josh_sha256_update(&context, data, length);
    josh_sha256_final(&context, digest);
}
