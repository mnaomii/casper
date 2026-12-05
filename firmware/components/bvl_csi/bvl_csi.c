// bvl_csi: Wi-Fi STA (never connected) + ESP-NOW broadcast probes on a fixed channel and PHY rate (card A1.3).
// Structure follows esp-csi `csi_send` (Apache-2.0). Callbacks only touch counters: no printing.
// Verify API names against the installed ESP-IDF (written without a toolchain).
#include "bvl_csi.h"

#include <stdatomic.h>
#include <stdio.h>
#include <string.h>

#include "bvl_io.h"
#include "esp_event.h"
#include "esp_idf_version.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#define TX_TASK_STACK 3072
#define TX_TASK_PRIO 10
#define DBG_TASK_STACK 3072
#define DBG_TASK_PRIO 4

static const uint8_t BROADCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

static atomic_uint s_tx_ok, s_tx_fail, s_rx_probe;
static volatile uint16_t s_rate_hz = CONFIG_BVL_DEFAULT_RATE_HZ;
static volatile uint8_t s_channel = CONFIG_BVL_DEFAULT_CHANNEL;
static uint32_t s_seq;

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
    (void)tx_info;
#else
static void on_sent(const uint8_t *mac, esp_now_send_status_t status)
{
    (void)mac;
#endif
    if (status == ESP_NOW_SEND_SUCCESS) {
        atomic_fetch_add(&s_tx_ok, 1);
    } else {
        atomic_fetch_add(&s_tx_fail, 1);
    }
}

static void on_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len)
{
    (void)info;
    if (len != (int)sizeof(bvl_probe_t) || data == NULL) {
        return;
    }
    const bvl_probe_t *p = (const bvl_probe_t *)data;
    if (memcmp(p->magic, "BVL1", 4) != 0) {
        return;
    }
    atomic_fetch_add(&s_rx_probe, 1);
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
        uint32_t ms = 1000u / (s_rate_hz ? s_rate_hz : 1);
        vTaskDelay(pdMS_TO_TICKS(ms) > 0 ? pdMS_TO_TICKS(ms) : 1);
    }
}

// Temporary 1 s debug line (A1.7 replaces it with HB).
static void dbg_task(void *arg)
{
    (void)arg;
    char buf[96];
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(1000));
        snprintf(buf, sizeof buf, "LOG,%u,I,probe tx_ok=%lu tx_fail=%lu rx=%lu", (unsigned)bvl_node_id(),
                 (unsigned long)bvl_csi_tx_ok(), (unsigned long)bvl_csi_tx_fail(),
                 (unsigned long)bvl_csi_rx_probe());
        bvl_out_line(buf);
    }
}

// ------------------------------------------------------------------ start
static esp_err_t set_phy_rate(void)
{
#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 4, 0)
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
    esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW_HT20);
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

    xTaskCreate(tx_task, "bvl_tx", TX_TASK_STACK, NULL, TX_TASK_PRIO, NULL);
    xTaskCreate(dbg_task, "bvl_dbg", DBG_TASK_STACK, NULL, DBG_TASK_PRIO, NULL);
    return ESP_OK;
}
