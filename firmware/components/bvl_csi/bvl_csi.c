// bvl_csi: Wi-Fi STA (never connected) + ESP-NOW broadcast probes on a fixed channel and PHY rate (card A1.3),
// CSI capture + node MAC table, CSI lines formatted in a task, never in the callback (card A1.4),
// relay delivery hooks for CONFIG_BVL_RELAY_MODE (card A1.11, see bvl_relay.c).
// Structure follows esp-csi `csi_send` (Apache-2.0). Callbacks only touch counters: no printing.
// Verify API names against the installed ESP-IDF (written without a toolchain).
#include "bvl_csi.h"

#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bvl_csi_priv.h"
#include "bvl_io.h"
#include "esp_attr.h"
#include "esp_event.h"
#include "esp_idf_version.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "nvs.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#define TX_TASK_STACK 3072
#define TX_TASK_PRIO 10
#define HB_TASK_STACK 3072
#define HB_TASK_PRIO 4

static const uint8_t BROADCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

static atomic_uint s_tx_ok, s_tx_fail, s_rx_probe;
static atomic_uint s_rx_csi;            // CSI from known nodes / bound ext transmitters (RX watchdog)
static volatile uint16_t s_rate_hz = CONFIG_BVL_DEFAULT_RATE_HZ;
static volatile uint8_t s_channel = CONFIG_BVL_DEFAULT_CHANNEL;
static uint32_t s_seq;

// ---- node MAC table (A1.4), learned from probes
typedef struct {
    uint8_t mac[6];
    volatile bool known;
    volatile uint32_t last_seq;
} bvl_node_t;
static bvl_node_t s_nodes[4];

// ---- CSI queue (A1.4)
#define CSI_QUEUE_LEN 32
#define FMT_TASK_STACK 4096
#define FMT_TASK_PRIO 18            // below the Wi-Fi task
typedef struct {
    bvl_csi_fields_t f;
    uint8_t buf[CONFIG_BVL_CSI_OUT_BYTES];
} csi_item_t;
static QueueHandle_t s_csi_q;
static atomic_uint s_drop_unknown, s_drop_queue;

uint32_t bvl_csi_tx_ok(void) { return (uint32_t)atomic_load(&s_tx_ok); }
uint32_t bvl_csi_tx_fail(void) { return (uint32_t)atomic_load(&s_tx_fail); }
uint32_t bvl_csi_rx_probe(void) { return (uint32_t)atomic_load(&s_rx_probe); }
uint8_t bvl_csi_channel(void) { return s_channel; }

void bvl_csi_set_rate(uint16_t hz)
{
    if (hz >= 1 && hz <= 200) {
        s_rate_hz = hz;
    }
}

static void log_err(const char *what, esp_err_t err)
{
    char buf[96];
    snprintf(buf, sizeof buf, "LOG,%u,E,%s failed %s", (unsigned)bvl_node_id(), what, esp_err_to_name(err));
    bvl_out_line(buf);
}

// ------------------------------------------------------------------ callbacks (counters only)
#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 5, 0)
static void on_sent(const esp_now_send_info_t *tx_info, esp_now_send_status_t status)
{
    const uint8_t *mac = tx_info ? tx_info->des_addr : NULL;
#else
static void on_sent(const uint8_t *mac, esp_now_send_status_t status)
{
#endif
    if (mac != NULL && memcmp(mac, BROADCAST, 6) != 0) {
        return;                     // A1.11 relay unicast, not a probe
    }
    if (status == ESP_NOW_SEND_SUCCESS) {
        atomic_fetch_add(&s_tx_ok, 1);
    } else {
        atomic_fetch_add(&s_tx_fail, 1);
    }
}

static void on_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len)
{
#if CONFIG_BVL_RELAY_MODE
    if (bvl_relay_is_frame(data, len)) {
        bvl_relay_on_recv(data, len);   // copy + queue only
        return;
    }
#endif
    if (len != (int)sizeof(bvl_probe_t) || data == NULL) {
        return;
    }
    const bvl_probe_t *p = (const bvl_probe_t *)data;
    if (memcmp(p->magic, "BVL1", 4) != 0) {
        return;
    }
    atomic_fetch_add(&s_rx_probe, 1);
    uint8_t id = p->node_id;
    if (id <= 3 && id != bvl_node_id() && info != NULL && info->src_addr != NULL) {
        memcpy(s_nodes[id].mac, info->src_addr, 6);
        s_nodes[id].last_seq = p->seq;
        s_nodes[id].known = true;
    }
}

static int node_for_mac(const uint8_t *mac)
{
    for (int i = 0; i < 4; i++) {
        if (s_nodes[i].known && memcmp(s_nodes[i].mac, mac, 6) == 0) {
            return i;
        }
    }
    return -1;
}

bool bvl_csi_node_mac(uint8_t id, uint8_t mac[6])
{
    if (id > 3 || !s_nodes[id].known) {
        return false;
    }
    memcpy(mac, s_nodes[id].mac, 6);
    return true;
}

// ESP-NOW body starts 15 bytes into the action-frame payload (esp-csi csi_recv reads it there).
#define ESPNOW_BODY_OFFSET 15

// CSI callback: copy and queue only (runs in the Wi-Fi task).
static void on_csi(void *ctx, wifi_csi_info_t *info)
{
    (void)ctx;
    static csi_item_t item;         // only the Wi-Fi task runs this callback
    if (info == NULL || info->buf == NULL) {
        return;
    }
    int src = node_for_mac(info->mac);
    bool ext = false;
#if CONFIG_BVL_EXT_TX_MODE
    if (src < 0) {
        src = bvl_ext_src_for_mac(info->mac, esp_timer_get_time());   // rx_ctrl.timestamp is not usable on C6
        if (src == -2) {
            return;                 // external transmitter over its line-rate cap
        }
        ext = src > 0;
    }
#endif
    (void)ext;                      // only read when relay or external-transmitter mode is on
    if (src < 0) {
        atomic_fetch_add(&s_drop_unknown, 1);
        return;
    }
    atomic_fetch_add(&s_rx_csi, 1);     // RX watchdog: only frames from our nodes / bound transmitters count
    int32_t seq = (int32_t)s_nodes[src].last_seq;
#if CONFIG_BVL_EXT_TX_MODE
    if (ext) {
        seq = (int32_t)bvl_ext_next_seq(src);
    }
#endif
#if CONFIG_BVL_RELAY_MODE
    // Relay frames come from known MACs too: only our probes may produce CSI lines (A1.11).
    if (!ext && (info->payload == NULL || info->payload_len < ESPNOW_BODY_OFFSET + sizeof(bvl_probe_t) ||
        memcmp(info->payload + ESPNOW_BODY_OFFSET, "BVL1", 4) != 0)) {
        return;
    }
    if (!ext) {
        bvl_probe_t probe;
        memcpy(&probe, info->payload + ESPNOW_BODY_OFFSET, sizeof probe);
        seq = (int32_t)probe.seq;
    }
#endif
    const wifi_pkt_rx_ctrl_t *rx = &info->rx_ctrl;
    item.f.src = (int8_t)src;
    item.f.seq = seq;
    item.f.rssi = rx->rssi;
    item.f.noise_floor = rx->noise_floor;
    item.f.rate = rx->rate;
#if CONFIG_SOC_WIFI_HE_SUPPORT
    item.f.sig_mode = 0;            // HE chips (C5/C6/C61) have no sig_mode/mcs/cwb in rx_ctrl: 0
    item.f.mcs = 0;
    item.f.cwb = 0;
#else
    item.f.sig_mode = rx->sig_mode;
    item.f.mcs = rx->mcs;
    item.f.cwb = rx->cwb;
#endif
    item.f.channel = rx->channel;
    item.f.ts_us = rx->timestamp;
    item.f.first_word_invalid = info->first_word_invalid ? 1 : 0;
    item.f.len = info->len < CONFIG_BVL_CSI_OUT_BYTES ? info->len : CONFIG_BVL_CSI_OUT_BYTES;
    memcpy(item.buf, info->buf, item.f.len);
    if (xQueueSend(s_csi_q, &item, 0) != pdTRUE) {
        atomic_fetch_add(&s_drop_queue, 1);
    }
}

// ------------------------------------------------------------------ tasks
static void tx_task(void *arg)
{
    (void)arg;
    bvl_probe_t probe;
    for (;;) {
        memcpy(probe.magic, "BVL1", 4);
        probe.node_id = bvl_node_id();
        probe.seq = s_seq++;
        probe.cycle = 0;
        probe.flags = 0;
        esp_err_t err = esp_now_send(BROADCAST, (const uint8_t *)&probe, sizeof probe);
        if (err != ESP_OK) {
            atomic_fetch_add(&s_tx_fail, 1);
        }
        // A1.6a: free-running with +-20 % jitter so the nodes do not stay in lockstep.
        double period_ms = 1000.0 / (double)(s_rate_hz ? s_rate_hz : 1);
        double r = (double)esp_random() / 4294967295.0;
        TickType_t ticks = pdMS_TO_TICKS((uint32_t)(period_ms * (0.8 + 0.4 * r) + 0.5));
        vTaskDelay(ticks > 0 ? ticks : 1);
    }
}

// RX watchdog (CONFIG_BVL_RX_WATCHDOG_S): restart once when no useful frame arrives. The flag lives in
// RTC memory that survives esp_restart(), so a node that is still deaf after its restart does not loop.
#define RX_WD_MAGIC 0x52585744u     // "RXWD"
static RTC_NOINIT_ATTR uint32_t s_rx_wd_restarted;

static void rx_watchdog_tick(void)
{
#if CONFIG_BVL_RX_WATCHDOG_S > 0
    static uint32_t last_rx, quiet_s;
    static bool told;
    uint32_t rx = (uint32_t)atomic_load(&s_rx_probe) + (uint32_t)atomic_load(&s_rx_csi);
    if (rx != last_rx) {
        last_rx = rx;
        quiet_s = 0;
        told = false;
        s_rx_wd_restarted = 0;      // receiving again: a later stuck episode may restart again
        return;
    }
    if (++quiet_s < CONFIG_BVL_RX_WATCHDOG_S) {
        return;
    }
    char line[64];
    if (s_rx_wd_restarted != RX_WD_MAGIC) {
        s_rx_wd_restarted = RX_WD_MAGIC;
        snprintf(line, sizeof line, "LOG,%u,W,rx_stuck %lus restarting", (unsigned)bvl_node_id(),
                 (unsigned long)quiet_s);
        bvl_out_line(line);
        vTaskDelay(pdMS_TO_TICKS(300));     // let the line out
        esp_restart();
    }
    if (!told) {
        told = true;
        snprintf(line, sizeof line, "LOG,%u,W,rx_stuck %lus (already restarted once)", (unsigned)bvl_node_id(),
                 (unsigned long)quiet_s);
        bvl_out_line(line);
    }
#endif
}

// HB heartbeat once per second (A1.7, contract §10.2):
// HB,<node>,<ts_us>,<uptime_s>,<free_heap>,<tx_ok>,<tx_fail>,<rx_probe>,<channel>,<chip>,<fw>
static void hb_task(void *arg)
{
    (void)arg;
    char buf[128];
    TickType_t last = xTaskGetTickCount();
    for (;;) {
        vTaskDelayUntil(&last, pdMS_TO_TICKS(1000));
        int64_t now_us = esp_timer_get_time();
        snprintf(buf, sizeof buf, "HB,%u,%lu,%lu,%lu,%lu,%lu,%lu,%u,%s,%s", (unsigned)bvl_node_id(),
                 (unsigned long)(uint32_t)now_us, (unsigned long)(now_us / 1000000),
                 (unsigned long)esp_get_free_heap_size(), (unsigned long)bvl_csi_tx_ok(),
                 (unsigned long)bvl_csi_tx_fail(), (unsigned long)bvl_csi_rx_probe(),
                 (unsigned)bvl_csi_channel(), CONFIG_IDF_TARGET, CONFIG_BVL_FW_VERSION);
        bvl_out_line(buf);
        rx_watchdog_tick();
    }
}

// `CSI,<node>,<src>,<seq>,<rssi>,<nf>,<rate>,<sig_mode>,<mcs>,<cwb>,<ch>,<ts_us>,<fwi>,<len>,<hex>`
// (contract §10.2). Shared by the local formatter and node 0's relay receiver, so relayed lines are
// byte-identical to direct ones.
int bvl_csi_format(char *line, size_t cap, unsigned node, const bvl_csi_fields_t *f, const uint8_t *raw)
{
    static const char HEX[] = "0123456789abcdef";
    int n = snprintf(line, cap, "CSI,%u,%d,%ld,%d,%d,%u,%u,%u,%u,%u,%lu,%u,%u,", node, (int)f->src,
                     (long)f->seq, (int)f->rssi, (int)f->noise_floor, f->rate, f->sig_mode, f->mcs, f->cwb,
                     f->channel, (unsigned long)f->ts_us, f->first_word_invalid, f->len);
    if (n <= 0 || (size_t)n + 2u * f->len >= cap) {
        return -1;
    }
    for (uint16_t i = 0; i < f->len; i++) {
        line[n++] = HEX[raw[i] >> 4];
        line[n++] = HEX[raw[i] & 0x0F];
    }
    line[n] = '\0';
    return n;
}

// Formats CSI lines outside the callback (or relays them in binary, A1.11); reports drops every 5 s.
static void csi_fmt_task(void *arg)
{
    (void)arg;
    static csi_item_t it;
    static char line[BVL_LINE_MAX];
    uint32_t rep_unknown = 0, rep_queue = 0;
    TickType_t next_report = xTaskGetTickCount() + pdMS_TO_TICKS(5000);
    for (;;) {
        if (xQueueReceive(s_csi_q, &it, pdMS_TO_TICKS(500)) == pdTRUE) {
#if CONFIG_BVL_RELAY_MODE
            if (bvl_relay_send_csi(&it.f, it.buf)) {
                continue;               // nodes 1..3: sent to node 0 in binary form
            }
#endif
            if (bvl_csi_format(line, sizeof line, bvl_node_id(), &it.f, it.buf) > 0) {
                bvl_out_line(line);
            } else {
                atomic_fetch_add(&s_drop_queue, 1);     // line would not fit BVL_LINE_MAX
            }
        }
        if ((int32_t)(xTaskGetTickCount() - next_report) >= 0) {
            next_report += pdMS_TO_TICKS(5000);
            uint32_t du = atomic_load(&s_drop_unknown), dq = atomic_load(&s_drop_queue);
            if (du != rep_unknown || dq != rep_queue) {
                snprintf(line, sizeof line, "LOG,%u,W,csi_drop unknown=%lu queue=%lu", (unsigned)bvl_node_id(),
                         (unsigned long)(du - rep_unknown), (unsigned long)(dq - rep_queue));
                bvl_out_line(line);
                rep_unknown = du;
                rep_queue = dq;
            }
        }
    }
}

static esp_err_t csi_start(void)
{
#if CONFIG_IDF_TARGET_ESP32C5 || CONFIG_IDF_TARGET_ESP32C61
    // As esp-csi csi_recv (master 8633d67152, see docs/hardware.md `## esp-csi notes`).
    wifi_csi_config_t csi = {
        .enable = true,
        .acquire_csi_legacy = false,
        .acquire_csi_force_lltf = 0,
        .acquire_csi_ht20 = true,
        .acquire_csi_ht40 = true,
        .acquire_csi_vht = false,
        .acquire_csi_su = false,
        .acquire_csi_mu = false,
        .acquire_csi_dcm = false,
        .acquire_csi_beamformed = false,
        .acquire_csi_he_stbc_mode = 2,
        .val_scale_cfg = 0,
        .dump_ack_en = false,
    };
#elif CONFIG_IDF_TARGET_ESP32C6
    wifi_csi_config_t csi = {
        .enable = true,
        .acquire_csi_legacy = true,
        .acquire_csi_ht20 = true,
        .acquire_csi_ht40 = true,
        .acquire_csi_su = true,
        .acquire_csi_mu = true,
        .acquire_csi_dcm = true,
        .acquire_csi_beamformed = true,
        .acquire_csi_he_stbc = 2,
        .val_scale_cfg = false,
        .dump_ack_en = false,
    };
#else
    wifi_csi_config_t csi = {
        .lltf_en = true,
        .htltf_en = true,
        .stbc_htltf2_en = true,
        .ltf_merge_en = true,
        .channel_filter_en = false,
        .manu_scale = false,
        .shift = 0,
    };
#endif
    esp_err_t err = esp_wifi_set_csi_config(&csi);
    if (err == ESP_OK) {
        err = esp_wifi_set_csi_rx_cb(on_csi, NULL);
    }
    if (err == ESP_OK) {
        err = esp_wifi_set_csi(true);
    }
    return err;
}

// ------------------------------------------------------------------ commands
// RATE <hz> (A1.6a): 1..200, not stored in NVS.
static void cmd_rate(const char *arg)
{
    char cmd[32];
    char *end = NULL;
    long hz = strtol(arg, &end, 10);
    snprintf(cmd, sizeof cmd, "RATE %s", arg);
    if (arg[0] == '\0' || end == NULL || *end != '\0' || hz < 1 || hz > 200) {
        bvl_reply_nak(cmd, "bad_arg");
        return;
    }
    snprintf(cmd, sizeof cmd, "RATE %ld", hz);
#if CONFIG_BVL_RELAY_MODE
    bvl_relay_forward_cmd(BVL_RELAY_ALL, cmd);   // node 0 only (no-op on 1..3): same rate on every node
#endif
    bvl_csi_set_rate((uint16_t)hz);
    bvl_reply_ack(cmd);
}

// CH <c> (A1.8): change the sensing channel now and keep it in NVS "bvl"/"channel".
static uint8_t load_channel(void)
{
    nvs_handle_t h;
    uint8_t ch = 0;
    if (nvs_open("bvl", NVS_READONLY, &h) == ESP_OK) {
        if (nvs_get_u8(h, "channel", &ch) != ESP_OK) {
            ch = 0;
        }
        nvs_close(h);
    }
    return (ch >= 1 && ch <= 13) ? ch : (uint8_t)CONFIG_BVL_DEFAULT_CHANNEL;
}

static esp_err_t save_channel(uint8_t ch)
{
    nvs_handle_t h;
    esp_err_t err = nvs_open("bvl", NVS_READWRITE, &h);
    if (err != ESP_OK) {
        return err;
    }
    err = nvs_set_u8(h, "channel", ch);
    if (err == ESP_OK) {
        err = nvs_commit(h);
    }
    nvs_close(h);
    return err;
}

static void cmd_ch(const char *arg)
{
    char cmd[32];
    char *end = NULL;
    long c = strtol(arg, &end, 10);
    snprintf(cmd, sizeof cmd, "CH %s", arg);
    if (arg[0] == '\0' || end == NULL || *end != '\0' || c < 1 || c > 13) {
        bvl_reply_nak(cmd, "bad_arg");
        return;
    }
#if CONFIG_BVL_RELAY_MODE
    // Node 0 tells nodes 1..3 first, while everyone is still on the old channel, then switches itself.
    if (bvl_node_id() == 0) {
        char fwd[16];
        snprintf(fwd, sizeof fwd, "CH %ld", c);
        bvl_relay_forward_cmd(BVL_RELAY_ALL, fwd);
        vTaskDelay(pdMS_TO_TICKS(100));
    }
#endif
    esp_err_t err = esp_wifi_set_channel((uint8_t)c, WIFI_SECOND_CHAN_NONE);
    if (err != ESP_OK) {
        bvl_reply_nak(cmd, esp_err_to_name(err));
        return;
    }
    s_channel = (uint8_t)c;
    if (save_channel((uint8_t)c) != ESP_OK) {
        bvl_reply_nak(cmd, "nvs");          // channel is changed but will not survive a reboot
        return;
    }
    snprintf(cmd, sizeof cmd, "CH %ld", c);
    bvl_reply_ack(cmd);
}

#if CONFIG_BVL_RELAY_MODE
// TO <n> <cmd> (A1.11, node 0 only): send one command line to node n (1..3) over the relay,
// e.g. `TO 2 PING`, `TO 3 RATE 20`. The ACK/NAK comes back from node n itself.
static void cmd_to(const char *arg)
{
    char cmd[BVL_LINE_MAX];
    snprintf(cmd, sizeof cmd, "TO %s", arg);
    if (bvl_node_id() != 0) {
        bvl_reply_nak(cmd, "not_node0");
        return;
    }
    char *end = NULL;
    long n = strtol(arg, &end, 10);
    if (end == NULL || end == arg || *end != ' ' || n < 1 || n > 3) {
        bvl_reply_nak(cmd, "bad_arg");
        return;
    }
    while (*end == ' ') {
        end++;
    }
    if (*end == '\0') {
        bvl_reply_nak(cmd, "bad_arg");
        return;
    }
    bvl_relay_forward_cmd((uint8_t)n, end);
    bvl_reply_ack(cmd);
}
#endif

// ------------------------------------------------------------------ start
static esp_err_t set_phy_rate(void)
{
#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 3, 0)   // present in v5.3, v5.4, v5.5 esp_now.h
    esp_now_rate_config_t rate = {
        .phymode = WIFI_PHY_MODE_HT20,
        .rate = WIFI_PHY_RATE_MCS0_LGI,
        .ersu = false,
        .dcm = false,
    };
    return esp_now_set_peer_rate_config(BROADCAST, &rate);
#else
    return esp_wifi_config_espnow_rate(WIFI_IF_STA, WIFI_PHY_RATE_MCS0_LGI);
#endif
}

esp_err_t bvl_csi_start(void)
{
    esp_err_t err;
    ESP_ERROR_CHECK(esp_netif_init());
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        log_err("event_loop", err);
        return err;
    }
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);
#if CONFIG_IDF_TARGET_ESP32C6
    // As esp-csi csi_recv: with 802.11ax enabled the C6 gives almost no CSI. Keep b/g/n so legacy frames from
    // phones / laptops (ext mode) and our HT20 probes still produce CSI.
    esp_wifi_set_protocol(WIFI_IF_STA, WIFI_PROTOCOL_11B | WIFI_PROTOCOL_11G | WIFI_PROTOCOL_11N);
#endif
    esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW_HT20);
    s_channel = load_channel();              // NVS set by CH (A1.8), else Kconfig default; bvl_io_start inits NVS
    err = esp_wifi_set_channel(s_channel, WIFI_SECOND_CHAN_NONE);
    if (err != ESP_OK) {
        log_err("set_channel", err);
    }
    // Never esp_wifi_connect(): the nodes never join a network (contract §4.2).

    ESP_ERROR_CHECK(esp_now_init());
    esp_now_register_send_cb(on_sent);
    esp_now_register_recv_cb(on_recv);
    esp_now_peer_info_t peer = {0};
    memcpy(peer.peer_addr, BROADCAST, 6);
    peer.ifidx = WIFI_IF_STA;
    peer.channel = 0;
    peer.encrypt = false;
    err = esp_now_add_peer(&peer);
    if (err != ESP_OK) {
        log_err("add_peer", err);
    }
    err = set_phy_rate();
    if (err != ESP_OK) {
        log_err("espnow_rate", err);
    }

#if CONFIG_BVL_RELAY_MODE
    bvl_relay_start();              // nodes 1..3: output hook to node 0; node 0: relay receiver (A1.11)
#endif
#if CONFIG_BVL_EXT_TX_MODE
    bvl_ext_start();                // phones / laptops as transmitters (TX, SEEN commands)
#endif

    s_csi_q = xQueueCreate(CSI_QUEUE_LEN, sizeof(csi_item_t));
    if (s_csi_q == NULL) {
        log_err("csi_queue", ESP_ERR_NO_MEM);
    } else {
        xTaskCreate(csi_fmt_task, "csi_fmt", FMT_TASK_STACK, NULL, FMT_TASK_PRIO, NULL);
        err = csi_start();
        if (err != ESP_OK) {
            log_err("csi_start", err);
        }
    }

    bvl_io_register_command("RATE", cmd_rate);
    bvl_io_register_command("CH", cmd_ch);
#if CONFIG_BVL_RELAY_MODE
    bvl_io_register_command("TO", cmd_to);
#endif
    xTaskCreate(tx_task, "bvl_tx", TX_TASK_STACK, NULL, TX_TASK_PRIO, NULL);
    if (esp_reset_reason() != ESP_RST_SW) {
        s_rx_wd_restarted = 0;      // RTC_NOINIT holds garbage after power-on; only our own restart keeps it
    }
    xTaskCreate(hb_task, "bvl_hb", HB_TASK_STACK, NULL, HB_TASK_PRIO, NULL);
    return ESP_OK;
}
