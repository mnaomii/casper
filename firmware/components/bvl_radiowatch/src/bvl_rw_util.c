// Pure C frame parsing, line formatting and rate limiting for bvl_radiowatch (card D4.1a).
// Only the 802.11 header and the reason code (bytes 0..25) are ever read (contract §18.5).
#include "bvl_rw_util.h"

#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#define RW_MIN_LEN        26      // 24-byte header + 2-byte reason code
#define RW_SUBTYPE_DISASSOC 10
#define RW_SUBTYPE_DEAUTH   12
#define RW_WINDOW_US      1000000

bool bvl_rw_parse(const uint8_t *frame, size_t len, bvl_rw_frame_t *out)
{
    if (frame == NULL || out == NULL || len < RW_MIN_LEN) {
        return false;
    }
    const uint8_t fc0 = frame[0];
    if (((fc0 >> 2) & 3) != 0) {            // not a management frame
        return false;
    }
    const uint8_t subtype = fc0 >> 4;
    bvl_rw_kind_t kind;
    if (subtype == RW_SUBTYPE_DEAUTH) {
        kind = BVL_RW_DEAUTH;
    } else if (subtype == RW_SUBTYPE_DISASSOC) {
        kind = BVL_RW_DISASSOC;
    } else {
        return false;                        // beacons, probes, auth, ...
    }
    out->kind = kind;
    memcpy(out->addr1, frame + 4, 6);
    memcpy(out->addr2, frame + 10, 6);
    memcpy(out->addr3, frame + 16, 6);
    out->reason = (uint16_t)(frame[24] | (frame[25] << 8));
    return true;
}

#define MACFMT "%02x:%02x:%02x:%02x:%02x:%02x"
#define MACARG(a) (a)[0], (a)[1], (a)[2], (a)[3], (a)[4], (a)[5]

static int finish(int n, size_t out_sz)
{
    if (n < 0 || (size_t)n >= out_sz) {
        return -1;                           // error or truncated
    }
    return n;
}

int bvl_rw_format_mgmt(char *out, size_t out_sz, uint8_t node, int64_t ts_us, int rssi,
                       const bvl_rw_frame_t *f)
{
    if (out == NULL || out_sz == 0 || f == NULL) {
        return -1;
    }
    const char *name;
    if (f->kind == BVL_RW_DEAUTH) {
        name = "DEAUTH";
    } else if (f->kind == BVL_RW_DISASSOC) {
        name = "DISASSOC";
    } else {
        return -1;
    }
    int n = snprintf(out, out_sz, "MGMT,%u,%" PRId64 ",%s,%d," MACFMT "," MACFMT "," MACFMT ",%u",
                     (unsigned)node, ts_us, name, rssi,
                     MACARG(f->addr1), MACARG(f->addr2), MACARG(f->addr3), (unsigned)f->reason);
    return finish(n, out_sz);
}

int bvl_rw_format_sum(char *out, size_t out_sz, uint8_t node, int64_t ts_us,
                      uint32_t deauth, uint32_t disassoc, uint32_t dropped)
{
    if (out == NULL || out_sz == 0) {
        return -1;
    }
    int n = snprintf(out, out_sz, "MGMTSUM,%u,%" PRId64 ",%" PRIu32 ",%" PRIu32 ",%" PRIu32,
                     (unsigned)node, ts_us, deauth, disassoc, dropped);
    return finish(n, out_sz);
}

void bvl_rw_ratelimit_init(bvl_rw_ratelimit_t *r, uint32_t limit_per_s)
{
    r->window_start_us = INT64_MIN;          // no window open yet
    r->count = 0;
    r->limit_per_s = limit_per_s;
}

bool bvl_rw_ratelimit_allow(bvl_rw_ratelimit_t *r, int64_t now_us)
{
    if (r->window_start_us == INT64_MIN || now_us - r->window_start_us >= RW_WINDOW_US) {
        r->window_start_us = now_us;
        r->count = 0;
    }
    if (r->count >= r->limit_per_s) {
        return false;
    }
    r->count++;
    return true;
}
