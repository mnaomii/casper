// Pure C helpers for bvl_radiowatch (card D4.1a). No ESP-IDF includes: host-testable with gcc.
#pragma once

#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum { BVL_RW_NONE = 0, BVL_RW_DEAUTH, BVL_RW_DISASSOC } bvl_rw_kind_t;

typedef struct {
    bvl_rw_kind_t kind;
    uint8_t addr1[6];
    uint8_t addr2[6];
    uint8_t addr3[6];
    uint16_t reason;
} bvl_rw_frame_t;

/* true only if len >= 26, frame-control type bits (fc0 >> 2) & 3 == 0 (management) and
   subtype (fc0 >> 4) == 12 (DEAUTH) or 10 (DISASSOC).
   addr1 = bytes 4..9, addr2 = 10..15, addr3 = 16..21, reason = byte 24 | byte 25 << 8.
   Reads nothing beyond byte 25. */
bool bvl_rw_parse(const uint8_t *frame, size_t len, bvl_rw_frame_t *out);

/* "MGMT,<node>,<ts_us>,<DEAUTH|DISASSOC>,<rssi>,<addr1>,<addr2>,<addr3>,<reason>"
   (lowercase colon MACs, reason decimal); returns length or -1 */
int bvl_rw_format_mgmt(char *out, size_t out_sz, uint8_t node, int64_t ts_us, int rssi,
                       const bvl_rw_frame_t *f);

/* "MGMTSUM,<node>,<ts_us>,<deauth>,<disassoc>,<dropped>"; returns length or -1 */
int bvl_rw_format_sum(char *out, size_t out_sz, uint8_t node, int64_t ts_us,
                      uint32_t deauth, uint32_t disassoc, uint32_t dropped);

typedef struct {
    int64_t window_start_us;
    uint32_t count;
    uint32_t limit_per_s;
} bvl_rw_ratelimit_t;

void bvl_rw_ratelimit_init(bvl_rw_ratelimit_t *r, uint32_t limit_per_s);

/* fixed 1 s windows: first call opens a window; up to limit_per_s true per window;
   the next window starts when now_us - window_start_us >= 1000000 */
bool bvl_rw_ratelimit_allow(bvl_rw_ratelimit_t *r, int64_t now_us);

#ifdef __cplusplus
}
#endif
