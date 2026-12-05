// bvl_radiowatch: deauth/disassoc watcher (card D4.1a, contract §10.2, §10.4, §18 items 1 and 5).
//
// - Watch only: it never transmits, injects or replays any frame (contract §18.1).
// - It sees only the channel the radio is on (the sensing channel); it never hops channels.
// - Promiscuous filter is management frames only; data frames are never captured.
// - Only the 802.11 header and the reason code (payload bytes 0..25) are read; nothing after
//   the reason code is logged, copied or hashed (contract §18.5). Parsing lives in bvl_rw_util.c.
// - Output goes through bvl_out_line only; the Wi-Fi callback never prints or logs.
// - CSI (bvl_csi) uses its own CSI callback, not the promiscuous rx callback, so the two coexist;
//   the on-air coexistence test is card D4.1b.
#include "bvl_radiowatch.h"

#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>

#include "bvl_io.h"
#include "bvl_rw_util.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "sdkconfig.h"

static const char *TAG = "bvl_rw";

static atomic_uint_least32_t s_deauth;
static atomic_uint_least32_t s_disassoc;
static atomic_uint_least32_t s_dropped;

// Only touched from rw_cb, which always runs in the single Wi-Fi task: no lock needed.
static bvl_rw_ratelimit_t s_rl;

static esp_timer_handle_t s_sum_timer;
static bool s_started;

static void rw_cb(void *buf, wifi_promiscuous_pkt_type_t type)
{
    if (type != WIFI_PKT_MGMT || buf == NULL) {
        return;
    }
    const wifi_promiscuous_pkt_t *p = (const wifi_promiscuous_pkt_t *)buf;
    bvl_rw_frame_t f;
    // sig_len = frame length incl. FCS; bvl_rw_parse reads at most bytes 0..25.
    if (!bvl_rw_parse(p->payload, p->rx_ctrl.sig_len, &f) || f.kind == BVL_RW_NONE) {
        return;
    }
    if (f.kind == BVL_RW_DEAUTH) {
        atomic_fetch_add(&s_deauth, 1);
    } else {
        atomic_fetch_add(&s_disassoc, 1);
    }
    int64_t now = esp_timer_get_time();
    if (bvl_rw_ratelimit_allow(&s_rl, now)) {
        char line[128];
        if (bvl_rw_format_mgmt(line, sizeof line, bvl_node_id(), now, p->rx_ctrl.rssi, &f) > 0) {
            bvl_out_line(line);
        }
    } else {
        atomic_fetch_add(&s_dropped, 1);
    }
}

// Runs in the esp_timer task: formats MGMTSUM and resets the counters.
static void rw_sum_cb(void *arg)
{
    (void)arg;
    uint32_t deauth = atomic_exchange(&s_deauth, 0);
    uint32_t disassoc = atomic_exchange(&s_disassoc, 0);
    uint32_t dropped = atomic_exchange(&s_dropped, 0);
    char line[96];
    if (bvl_rw_format_sum(line, sizeof line, bvl_node_id(), esp_timer_get_time(),
                          deauth, disassoc, dropped) > 0) {
        bvl_out_line(line);
    }
}

esp_err_t bvl_radiowatch_start(void)
{
    if (s_started) {
        return ESP_ERR_INVALID_STATE;
    }
    atomic_store(&s_deauth, 0);
    atomic_store(&s_disassoc, 0);
    atomic_store(&s_dropped, 0);
    bvl_rw_ratelimit_init(&s_rl, CONFIG_BVL_RADIOWATCH_RATE_LIMIT_PER_S);

    // Management frames only: never the data or catch-all filter masks.
    wifi_promiscuous_filter_t filt = { .filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT };
    esp_err_t err = esp_wifi_set_promiscuous_filter(&filt);
    if (err == ESP_OK) {
        err = esp_wifi_set_promiscuous_rx_cb(&rw_cb);
    }
    if (err == ESP_OK) {
        err = esp_wifi_set_promiscuous(true);
    }
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "promiscuous setup failed: %s", esp_err_to_name(err));
        esp_wifi_set_promiscuous_rx_cb(NULL);
        return err;
    }

    const esp_timer_create_args_t targs = {
        .callback = &rw_sum_cb,
        .arg = NULL,
        .dispatch_method = ESP_TIMER_TASK,
        .name = "bvl_rw_sum",
    };
    err = esp_timer_create(&targs, &s_sum_timer);
    if (err == ESP_OK) {
        err = esp_timer_start_periodic(s_sum_timer,
                                       (uint64_t)CONFIG_BVL_RADIOWATCH_SUMMARY_S * 1000000ULL);
        if (err != ESP_OK) {
            esp_timer_delete(s_sum_timer);
            s_sum_timer = NULL;
        }
    }
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "summary timer failed: %s", esp_err_to_name(err));
        esp_wifi_set_promiscuous(false);
        esp_wifi_set_promiscuous_rx_cb(NULL);
        return err;
    }

    s_started = true;
    return ESP_OK;
}
