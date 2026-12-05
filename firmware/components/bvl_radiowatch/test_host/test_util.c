/* Host test for bvl_rw_util (card D4.1a). Build and run from the repo root:
     gcc -Wall -Werror -Ifirmware/components/bvl_radiowatch/include
         firmware/components/bvl_radiowatch/src/bvl_rw_util.c
         firmware/components/bvl_radiowatch/test_host/test_util.c -o /tmp/bvl_rw_test && /tmp/bvl_rw_test */
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "bvl_rw_util.h"

static const uint8_t DEAUTH_FRAME[30] = {
    0xC0, 0x00, 0x3A, 0x01,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0xFF,
    0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0xFF,
    0x10, 0x00,
    0x07, 0x00,
    0x00, 0x00, 0x00, 0x00,
};

static void test_deauth(void)
{
    bvl_rw_frame_t f;
    char line[128];
    assert(bvl_rw_parse(DEAUTH_FRAME, sizeof DEAUTH_FRAME, &f));
    assert(f.kind == BVL_RW_DEAUTH);
    assert(f.reason == 7);
    int n = bvl_rw_format_mgmt(line, sizeof line, 1, 1234567, -52, &f);
    const char *want = "MGMT,1,1234567,DEAUTH,-52,ff:ff:ff:ff:ff:ff,aa:bb:cc:dd:ee:ff,aa:bb:cc:dd:ee:ff,7";
    assert(strcmp(line, want) == 0);
    assert(n == (int)strlen(want));
    // too small a buffer -> -1
    assert(bvl_rw_format_mgmt(line, 10, 1, 1234567, -52, &f) == -1);
}

static void test_disassoc(void)
{
    uint8_t fr[30];
    bvl_rw_frame_t f;
    char line[128];
    memcpy(fr, DEAUTH_FRAME, sizeof fr);
    fr[0] = 0xA0;
    assert(bvl_rw_parse(fr, sizeof fr, &f));
    assert(f.kind == BVL_RW_DISASSOC);
    assert(bvl_rw_format_mgmt(line, sizeof line, 1, 1234567, -52, &f) > 0);
    assert(strstr(line, ",DISASSOC,") != NULL);
}

static void test_rejects(void)
{
    uint8_t fr[30];
    bvl_rw_frame_t f;
    memcpy(fr, DEAUTH_FRAME, sizeof fr);
    fr[0] = 0x80;                                    // beacon
    assert(!bvl_rw_parse(fr, sizeof fr, &f));
    fr[0] = 0x08;                                    // data
    assert(!bvl_rw_parse(fr, sizeof fr, &f));
    assert(!bvl_rw_parse(DEAUTH_FRAME, 25, &f));     // too short
    assert(bvl_rw_parse(DEAUTH_FRAME, 26, &f));      // header + reason is enough
}

static void test_sum(void)
{
    char line[96];
    int n = bvl_rw_format_sum(line, sizeof line, 1, 5000000, 12, 3, 4);
    assert(strcmp(line, "MGMTSUM,1,5000000,12,3,4") == 0);
    assert(n == (int)strlen(line));
}

static void test_ratelimit(void)
{
    bvl_rw_ratelimit_t r;
    bvl_rw_ratelimit_init(&r, 20);
    for (int i = 0; i < 20; i++) {
        assert(bvl_rw_ratelimit_allow(&r, (int64_t)i * 1000));
    }
    assert(!bvl_rw_ratelimit_allow(&r, 20000));
    assert(bvl_rw_ratelimit_allow(&r, 1000000));     // new window

    bvl_rw_ratelimit_init(&r, 20);
    int ok = 0;
    for (int i = 0; i < 25; i++) {
        ok += bvl_rw_ratelimit_allow(&r, 5000000 + (int64_t)i * 100) ? 1 : 0;
    }
    assert(ok == 20);
}

int main(void)
{
    test_deauth();
    test_disassoc();
    test_rejects();
    test_sum();
    test_ratelimit();
    printf("ALL TESTS PASSED\n");
    return 0;
}
