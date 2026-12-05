// Pure helpers for bvl_badge: UID to hex, BADGE line formatting, per-UID debounce.
// No ESP-IDF includes so test_host/test_util.c can compile this file with plain gcc.
#include <stdio.h>
#include <string.h>

#include "bvl_badge_util.h"

int bvl_badge_uid_to_hex(const uint8_t *uid, size_t len, char *out, size_t out_sz)
{
    static const char hex[] = "0123456789ABCDEF";
    if (uid == NULL || out == NULL || len == 0 || len > BVL_BADGE_UID_MAX || out_sz < 2 * len + 1) {
        return -1;
    }
    for (size_t i = 0; i < len; i++) {
        out[2 * i] = hex[uid[i] >> 4];
        out[2 * i + 1] = hex[uid[i] & 0x0F];
    }
    out[2 * len] = '\0';
    return (int)(2 * len);
}

// int64 -> decimal by hand: newlib-nano printf (CONFIG_NEWLIB_NANO_FORMAT) has no 64-bit support.
static int i64_to_dec(int64_t v, char *out, size_t out_sz)
{
    char tmp[21];
    size_t n = 0;
    bool neg = v < 0;
    uint64_t u = neg ? (uint64_t)0 - (uint64_t)v : (uint64_t)v;
    do {
        tmp[n++] = (char)('0' + (u % 10));
        u /= 10;
    } while (u != 0);
    size_t total = n + (neg ? 1 : 0);
    if (out_sz < total + 1) {
        return -1;
    }
    size_t p = 0;
    if (neg) {
        out[p++] = '-';
    }
    while (n > 0) {
        out[p++] = tmp[--n];
    }
    out[p] = '\0';
    return (int)p;
}

int bvl_badge_format_line(char *out, size_t out_sz, uint8_t node, int64_t ts_us, const uint8_t *uid, size_t len)
{
    char uid_hex[2 * BVL_BADGE_UID_MAX + 1];
    char ts[21];
    if (out == NULL || out_sz == 0) {
        return -1;
    }
    if (bvl_badge_uid_to_hex(uid, len, uid_hex, sizeof uid_hex) < 0) {
        return -1;
    }
    if (i64_to_dec(ts_us, ts, sizeof ts) < 0) {
        return -1;
    }
    int n = snprintf(out, out_sz, "BADGE,%u,%s,%s", (unsigned)node, ts, uid_hex);
    if (n < 0 || (size_t)n >= out_sz) {
        out[0] = '\0';
        return -1;
    }
    return n;
}

void bvl_badge_debounce_init(bvl_badge_debounce_t *d)
{
    memset(d, 0, sizeof *d);
    d->have_last = false;
}

bool bvl_badge_debounce_allow(bvl_badge_debounce_t *d, const char *uid_hex, int64_t now_us, int64_t window_us)
{
    if (d->have_last && strcmp(d->last_uid, uid_hex) == 0 && now_us - d->last_ts_us < window_us) {
        return false;
    }
    strncpy(d->last_uid, uid_hex, sizeof d->last_uid - 1);
    d->last_uid[sizeof d->last_uid - 1] = '\0';
    d->last_ts_us = now_us;
    d->have_last = true;
    return true;
}
