#include <stdio.h>
#include <string.h>

#include "core/sha256.h"

static int failures;

static void check(const char *name, const void *input, size_t length, const char *expected) {
    uint8_t digest[32];
    char hex[65];
    josh_sha256(input, length, digest);
    for (unsigned i = 0; i < 32u; ++i)
        snprintf(hex + i * 2u, 3u, "%02x", digest[i]);
    hex[64] = '\0';
    if (strcmp(hex, expected) != 0) {
        printf("FAIL %s: %s\n", name, hex);
        ++failures;
    }
}

int main(void) {
    check("empty", "", 0u,
          "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    check("abc", "abc", 3u,
          "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    check("56-byte", "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq", 56u,
          "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
    check("112-byte",
          "abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmno"
          "ijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu", 112u,
          "cf5b16a778af8380036ce59e7b0492370b249b11e8f07a51afac45037afee9d1");

    {
        uint8_t digest[32];
        char hex[65];
        char chunk[1000];
        JoshSha256 context;
        memset(chunk, 'a', sizeof(chunk));
        josh_sha256_init(&context);
        for (unsigned i = 0; i < 1000u; ++i)
            josh_sha256_update(&context, chunk, sizeof(chunk));
        josh_sha256_final(&context, digest);
        for (unsigned i = 0; i < 32u; ++i)
            snprintf(hex + i * 2u, 3u, "%02x", digest[i]);
        hex[64] = '\0';
        if (strcmp(hex, "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0") != 0) {
            printf("FAIL million-a streaming: %s\n", hex);
            ++failures;
        }
    }

    if (failures) {
        printf("SHA-256 tests failed: %d\n", failures);
        return 1;
    }
    printf("SHA-256 tests passed\n");
    return 0;
}
