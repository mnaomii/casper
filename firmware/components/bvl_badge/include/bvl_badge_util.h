// Pure helpers for bvl_badge (no ESP-IDF includes, host-testable, see test_host/).
#pragma once

#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

#define BVL_BADGE_UID_MAX 10                       /* RC522 UIDs are 4, 7 or 10 bytes */

int  bvl_badge_uid_to_hex(const uint8_t *uid, size_t len, char *out, size_t out_sz);
        /* uppercase hex, no separators; returns chars written (2*len) or -1 if len==0, len>10 or out_sz < 2*len+1 */
int  bvl_badge_format_line(char *out, size_t out_sz, uint8_t node, int64_t ts_us, const uint8_t *uid, size_t len);
        /* "BADGE,<node>,<ts_us>,<UIDHEX>" (no newline); returns length or -1 */

typedef struct { char last_uid[2 * BVL_BADGE_UID_MAX + 1]; int64_t last_ts_us; bool have_last; } bvl_badge_debounce_t;

void bvl_badge_debounce_init(bvl_badge_debounce_t *d);
bool bvl_badge_debounce_allow(bvl_badge_debounce_t *d, const char *uid_hex, int64_t now_us, int64_t window_us);
        /* false only if uid_hex equals the last ALLOWED uid and now_us - last_ts_us < window_us; when true, remembers uid and now_us */

#ifdef __cplusplus
}
#endif
