// External transmitters (BVL_EXT_TX_MODE): CSI from phones / laptops / a hotspot instead of ESP32 nodes.
//
// With only one ESP32 the receiver can still measure CSI from any 2.4 GHz device on its channel:
// a phone hotspot (beacons + downlink) and laptops sending small packets to it. Each such device is
// bound to a source slot 1..3 with `TX <slot> <mac>` and then shows up as `CSI,<node>,<slot>,...`
// lines, as if it were sensing node <slot>.
//
// Commands:
//   SEEN                   top transmitters heard on the current channel since the last SEEN
//                          (MAC, frames, last RSSI): use it to find the phone / laptop MACs
//   TX                     list the bound slots
//   TX <slot> <mac>        bind slot 1..3 to aa:bb:cc:dd:ee:ff (saved in NVS)
//   TX <slot> -            clear the slot
// Lines per slot are capped at CONFIG_BVL_EXT_MAX_HZ so a busy laptop cannot flood the serial port.

#include "sdkconfig.h"

#if CONFIG_BVL_EXT_TX_MODE

#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bvl_csi_priv.h"
#include "bvl_io.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "nvs.h"

#define EXT_SLOTS 4                 // index 1..3 used
#define SEEN_MAX 16
#define SEEN_PRINT 8

typedef struct {
    uint8_t mac[6];
    bool used;
} ext_slot_t;

typedef struct {
    uint8_t mac[6];
    uint32_t frames;
    int8_t rssi;
} seen_t;

static ext_slot_t s_slots[EXT_SLOTS];
static uint32_t s_seq[EXT_SLOTS];
static int64_t s_last_us[EXT_SLOTS];
static seen_t s_seen[SEEN_MAX];
static portMUX_TYPE s_seen_mux = portMUX_INITIALIZER_UNLOCKED;
static atomic_uint s_seen_overflow;

static void reply_info(const char *text)
{
    char buf[BVL_LINE_MAX];
    snprintf(buf, sizeof buf, "LOG,%u,I,%s", (unsigned)bvl_node_id(), text);
    bvl_out_line(buf);
}

// ------------------------------------------------------------------ CSI path (Wi-Fi task)
int bvl_ext_src_for_mac(const uint8_t *mac, int64_t ts_us)
{
    for (int i = 1; i < EXT_SLOTS; i++) {
        if (s_slots[i].used && memcmp(s_slots[i].mac, mac, 6) == 0) {
            int64_t min_gap = 1000000LL / CONFIG_BVL_EXT_MAX_HZ;
            if (s_last_us[i] != 0 && ts_us - s_last_us[i] < min_gap && ts_us >= s_last_us[i]) {
                return -2;          // rate cap: drop silently
            }
            s_last_us[i] = ts_us;
            return i;
        }
    }
    return -1;
}

uint32_t bvl_ext_next_seq(int slot)
{
    return (slot > 0 && slot < EXT_SLOTS) ? s_seq[slot]++ : 0;
}

// ------------------------------------------------------------------ SEEN (promiscuous counter)
static void on_promisc(void *buf, wifi_promiscuous_pkt_type_t type)
{
    if (type != WIFI_PKT_MGMT && type != WIFI_PKT_DATA) {
        return;
    }
    const wifi_promiscuous_pkt_t *pkt = (const wifi_promiscuous_pkt_t *)buf;
    if (pkt->rx_ctrl.sig_len < 16) {
        return;
    }
    const uint8_t *ta = pkt->payload + 10;      // 802.11 addr2 = transmitter
    portENTER_CRITICAL(&s_seen_mux);
    int free_i = -1;
    for (int i = 0; i < SEEN_MAX; i++) {
        if (s_seen[i].frames != 0 && memcmp(s_seen[i].mac, ta, 6) == 0) {
            s_seen[i].frames++;
            s_seen[i].rssi = pkt->rx_ctrl.rssi;
            portEXIT_CRITICAL(&s_seen_mux);
            return;
        }
        if (free_i < 0 && s_seen[i].frames == 0) {
            free_i = i;
        }
    }
    if (free_i >= 0) {
        memcpy(s_seen[free_i].mac, ta, 6);
        s_seen[free_i].frames = 1;
        s_seen[free_i].rssi = pkt->rx_ctrl.rssi;
    } else {
        atomic_fetch_add(&s_seen_overflow, 1);
    }
    portEXIT_CRITICAL(&s_seen_mux);
}

static void cmd_seen(const char *arg)
{
    (void)arg;
    seen_t snap[SEEN_MAX];
    portENTER_CRITICAL(&s_seen_mux);
    memcpy(snap, s_seen, sizeof snap);
    memset(s_seen, 0, sizeof s_seen);
    portEXIT_CRITICAL(&s_seen_mux);
    unsigned overflow = atomic_exchange(&s_seen_overflow, 0);
    char line[96];
    for (int n = 0; n < SEEN_PRINT; n++) {
        int best = -1;
        for (int i = 0; i < SEEN_MAX; i++) {
            if (snap[i].frames != 0 && (best < 0 || snap[i].frames > snap[best].frames)) {
                best = i;
            }
        }
        if (best < 0) {
            break;
        }
        const uint8_t *m = snap[best].mac;
        snprintf(line, sizeof line, "SEEN %02x:%02x:%02x:%02x:%02x:%02x frames=%lu rssi=%d",
                 m[0], m[1], m[2], m[3], m[4], m[5], (unsigned long)snap[best].frames, snap[best].rssi);
        reply_info(line);
        snap[best].frames = 0;
    }
    snprintf(line, sizeof line, "SEEN done overflow=%u", overflow);
    bvl_reply_ack(line);
}

// ------------------------------------------------------------------ TX (slot binding, NVS)
static void save_slots(void)
{
    uint8_t blob[EXT_SLOTS * 7];
    for (int i = 0; i < EXT_SLOTS; i++) {
        blob[i * 7] = s_slots[i].used ? 1 : 0;
        memcpy(&blob[i * 7 + 1], s_slots[i].mac, 6);
    }
    nvs_handle_t h;
    if (nvs_open("bvl", NVS_READWRITE, &h) == ESP_OK) {
        if (nvs_set_blob(h, "ext_tx", blob, sizeof blob) == ESP_OK) {
            nvs_commit(h);
        }
        nvs_close(h);
    }
}

static void load_slots(void)
{
    uint8_t blob[EXT_SLOTS * 7];
    size_t len = sizeof blob;
    nvs_handle_t h;
    if (nvs_open("bvl", NVS_READONLY, &h) != ESP_OK) {
        return;
    }
    if (nvs_get_blob(h, "ext_tx", blob, &len) == ESP_OK && len == sizeof blob) {
        for (int i = 1; i < EXT_SLOTS; i++) {
            s_slots[i].used = blob[i * 7] == 1;
            memcpy(s_slots[i].mac, &blob[i * 7 + 1], 6);
        }
    }
    nvs_close(h);
}

static bool parse_mac(const char *s, uint8_t mac[6])
{
    unsigned v[6];
    char tail;
    if (sscanf(s, "%x:%x:%x:%x:%x:%x%c", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &tail) != 6) {
        return false;
    }
    for (int i = 0; i < 6; i++) {
        if (v[i] > 0xFF) {
            return false;
        }
        mac[i] = (uint8_t)v[i];
    }
    return true;
}

static void list_slots(void)
{
    char line[64];
    for (int i = 1; i < EXT_SLOTS; i++) {
        const uint8_t *m = s_slots[i].mac;
        if (s_slots[i].used) {
            snprintf(line, sizeof line, "TX %d %02x:%02x:%02x:%02x:%02x:%02x", i, m[0], m[1], m[2], m[3], m[4], m[5]);
        } else {
            snprintf(line, sizeof line, "TX %d -", i);
        }
        reply_info(line);
    }
}

static void cmd_tx(const char *arg)
{
    char cmd[48];
    snprintf(cmd, sizeof cmd, "TX %s", arg);
    if (arg[0] == '\0') {
        list_slots();
        bvl_reply_ack("TX");
        return;
    }
    char *end = NULL;
    long slot = strtol(arg, &end, 10);
    if (end == arg || *end != ' ' || slot < 1 || slot > 3) {
        bvl_reply_nak(cmd, "bad_arg");
        return;
    }
    while (*end == ' ') {
        end++;
    }
    uint8_t mac[6];
    if (strcmp(end, "-") == 0) {
        s_slots[slot].used = false;
    } else if (parse_mac(end, mac)) {
        memcpy(s_slots[slot].mac, mac, 6);
        s_seq[slot] = 0;
        s_last_us[slot] = 0;
        s_slots[slot].used = true;
    } else {
        bvl_reply_nak(cmd, "bad_mac");
        return;
    }
    save_slots();
    bvl_reply_ack(cmd);
}

// ------------------------------------------------------------------ start
void bvl_ext_start(void)
{
    load_slots();
    wifi_promiscuous_filter_t filt = {.filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT | WIFI_PROMIS_FILTER_MASK_DATA};
    esp_wifi_set_promiscuous_filter(&filt);
    esp_wifi_set_promiscuous_rx_cb(on_promisc);
    esp_err_t err = esp_wifi_set_promiscuous(true);   // also lets CSI fire for frames not sent to us
    if (err != ESP_OK) {
        bvl_reply_nak("ext_start", esp_err_to_name(err));
    }
    bvl_io_register_command("TX", cmd_tx);
    bvl_io_register_command("SEEN", cmd_seen);
}

#endif  // CONFIG_BVL_EXT_TX_MODE
