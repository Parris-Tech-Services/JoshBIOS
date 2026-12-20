#ifndef JOSH_SHA256_H
#define JOSH_SHA256_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint32_t state[8];
    uint64_t total_length;
    uint8_t block[64];
    size_t block_length;
} JoshSha256;

void josh_sha256_init(JoshSha256 *context);
void josh_sha256_update(JoshSha256 *context, const void *data, size_t length);
void josh_sha256_final(JoshSha256 *context, uint8_t digest[32]);
void josh_sha256(const void *data, size_t length, uint8_t digest[32]);

#endif
