/* Host test for the pure bvl_badge helpers (card D1.2). Build and run from the repo root:
 *   gcc -Wall -Werror -Ifirmware/components/bvl_badge/include
 *       firmware/components/bvl_badge/src/bvl_badge_util.c
 *       firmware/components/bvl_badge/test_host/test_util.c -o /tmp/bvl_badge_test && /tmp/bvl_badge_test
 */
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "bvl_badge_util.h"

static const uint8_t UID4[] = {0x04, 0xA1, 0xB2, 0xC3};

static void test_uid_to_hex(void)
{
    char out[2 * BVL_BADGE_UID_MAX + 1];
    assert(bvl_badge_uid_to_hex(UID4, 4, out, sizeof out) == 8);
    assert(strcmp(out, "04A1B2C3") == 0);

    uint8_t uid11[11] = {0};
    char big[64];
    assert(bvl_badge_uid_to_hex(UID4, 0, out, sizeof out) == -1);
    assert(bvl_badge_uid_to_hex(uid11, 11, big, sizeof big) == -1);
    assert(bvl_badge_uid_to_hex(UID4, 4, out, 8) == -1);
    assert(bvl_badge_uid_to_hex(UID4, 4, out, 9) == 8);

    const uint8_t uid7[] = {0x04, 0x1a, 0x2b, 0x3c, 0x4d, 0x5e, 0xff};
    assert(bvl_badge_uid_to_hex(uid7, 7, out, sizeof out) == 14);
    assert(strcmp(out, "041A2B3C4D5EFF") == 0);

    const uint8_t uid10[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9};
    assert(bvl_badge_uid_to_hex(uid10, 10, out, sizeof out) == 20);
    assert(strcmp(out, "00010203040506070809") == 0);
}

static void test_format_line(void)
{
    char line[48];
    int n = bvl_badge_format_line(line, sizeof line, 0, 1234567, UID4, 4);
    assert(n == (int)strlen("BADGE,0,1234567,04A1B2C3"));
    assert(strcmp(line, "BADGE,0,1234567,04A1B2C3") == 0);

    n = bvl_badge_format_line(line, sizeof line, 3, 9223372036854775807LL, UID4, 4);
    assert(n > 0);
    assert(strcmp(line, "BADGE,3,9223372036854775807,04A1B2C3") == 0);

    assert(bvl_badge_format_line(line, sizeof line, 0, 1, UID4, 0) == -1);
    assert(bvl_badge_format_line(line, 10, 0, 1234567, UID4, 4) == -1);
}

static void test_debounce(void)
{
    const int64_t w = 2000000;
    bvl_badge_debounce_t d;
    bvl_badge_debounce_init(&d);
    assert(bvl_badge_debounce_allow(&d, "04A1B2C3", 0, w) == true);
    assert(bvl_badge_debounce_allow(&d, "04A1B2C3", 1999999, w) == false);
    assert(bvl_badge_debounce_allow(&d, "04A1B2C3", 2000000, w) == true);
    assert(bvl_badge_debounce_allow(&d, "93F00A11", 2100000, w) == true);
    assert(bvl_badge_debounce_allow(&d, "04A1B2C3", 2500000, w) == true);
}

int main(void)
{
    test_uid_to_hex();
    test_format_line();
    test_debounce();
    printf("ALL TESTS PASSED\n");
    return 0;
}
