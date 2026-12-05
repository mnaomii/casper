// bvl_relay: relay delivery over ESP-NOW (card A1.11), only with CONFIG_BVL_RELAY_MODE=y.
//
// Nodes 1..3 (power banks) do not print: every output line goes to node 0 as an ESP-NOW unicast
//   {magic "BVR1", node_id, type, len, data[<=240]}
// type 0 = text line (HB, LOG, ...), type 1 = CSI record in binary form (bvl_csi_fields_t + raw bytes,
// about 150 bytes instead of ~300 chars of hex). Node 0 (USB) rebuilds the identical text line with the
// same formatter as its own lines and prints it with the original `node` field.
// Callbacks only copy + queue; formatting and printing happen in tasks.
//
// Commands (type 2): the backend can only write to node 0's port, so node 0 forwards `CH` and `RATE`
// to nodes 1..3, and `TO <n> <cmd>` to one node, as an ESP-NOW broadcast
//   data = {target (1..3 or 0xFF = all), cmd_seq, cmd text}
// sent 3 times (broadcasts have no ACK); receivers drop repeats by cmd_seq and run the line with
// bvl_io_exec(), so their ACK/NAK come back over the relay with their own node id.
// Verify API names against the installed ESP-IDF (written without a toolchain).
#include "sdkconfig.h"

#if CONFIG_BVL_RELAY_MODE

#include <stdatomic.h>
#include <stdio.h>
#include <string.h>

#include "bvl_csi_priv.h"
#include "bvl_io.h"
#include "esp_idf_version.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

#define RELAY_MAGIC "BVR1"
#define RELAY_MAX 240
#define RELAY_TYPE_TEXT 0
#define RELAY_TYPE_CSI 1
#define RELAY_TYPE_CMD 2
#define CMD_REPEATS 3
#define CMD_REPEAT_GAP_MS 15
#define RX_QUEUE_LEN 32
#define RX_TASK_STACK 4096
#define RX_TASK_PRIO 17
#define STAT_TASK_STACK 2560
#define STAT_TASK_PRIO 3

typedef struct __attribute__((packed)) {
    char    magic[4];
    uint8_t node_id;
    uint8_t type;
    uint8_t len;                    // bytes used in data
    uint8_t data[RELAY_MAX];
} relay_pkt_t;

#define RELAY_HDR (sizeof(relay_pkt_t) - RELAY_MAX)

typedef struct {
    uint8_t len;
    uint8_t buf[sizeof(relay_pkt_t)];
} rx_item_t;

static QueueHandle_t s_rx_q;
static SemaphoreHandle_t s_peer_lock;
static uint8_t s_peer_mac[6];
static bool s_peer_added;
static atomic_uint s_drop_nopeer, s_drop_send, s_drop_big, s_drop_rxq, s_drop_bad;
static const uint8_t RELAY_BROADCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
static uint8_t s_cmd_seq_tx;            // node 0
static int s_cmd_seq_rx = -1;           // nodes 1..3: last command seen

static bool is_relay_sender(void)
{
    return bvl_node_id() != 0;
}

// ------------------------------------------------------------------ sender (nodes 1..3)
static bool ensure_peer(uint8_t mac_out[6])
{
    uint8_t mac[6];
    if (!bvl_csi_node_mac(0, mac)) {
        return false;
    }
    bool ok = true;
    xSemaphoreTake(s_peer_lock, portMAX_DELAY);
    if (!s_peer_added || memcmp(mac, s_peer_mac, 6) != 0) {
        if (s_peer_added) {
            esp_now_del_peer(s_peer_mac);
            s_peer_added = false;
        }
        esp_now_peer_info_t peer = {0};
        memcpy(peer.peer_addr, mac, 6);
        peer.ifidx = WIFI_IF_STA;
        peer.channel = 0;
        peer.encrypt = false;
        esp_err_t err = esp_now_add_peer(&peer);
        if (err == ESP_OK || err == ESP_ERR_ESPNOW_EXIST) {
            esp_now_rate_config_t rate = {
                .phymode = WIFI_PHY_MODE_HT20,
                .rate = WIFI_PHY_RATE_MCS0_LGI,
                .ersu = false,
                .dcm = false,
            };
            esp_now_set_peer_rate_config(mac, &rate);
            memcpy(s_peer_mac, mac, 6);
            s_peer_added = true;
        } else {
            ok = false;
        }
    }
    xSemaphoreGive(s_peer_lock);
    if (ok) {
        memcpy(mac_out, mac, 6);
    }
    return ok;
}

static bool send_pkt(uint8_t type, const uint8_t *data, size_t len)
{
    if (len > RELAY_MAX) {
        atomic_fetch_add(&s_drop_big, 1);
        return true;
    }
    uint8_t mac[6];
    if (!ensure_peer(mac)) {
        atomic_fetch_add(&s_drop_nopeer, 1);     // node 0 not heard yet
        return true;
    }
    relay_pkt_t pkt;
    memcpy(pkt.magic, RELAY_MAGIC, 4);
    pkt.node_id = bvl_node_id();
    pkt.type = type;
    pkt.len = (uint8_t)len;
    memcpy(pkt.data, data, len);
    if (esp_now_send(mac, (const uint8_t *)&pkt, RELAY_HDR + len) != ESP_OK) {
        atomic_fetch_add(&s_drop_send, 1);
    }
    return true;
}

// Output hook (bvl_io output task): text lines of nodes 1..3 go to node 0, never to the console.
static bool relay_out_hook(const char *line)
{
    if (!is_relay_sender()) {
        return false;                // node 0 prints its own lines
    }
    return send_pkt(RELAY_TYPE_TEXT, (const uint8_t *)line, strnlen(line, BVL_LINE_MAX - 1));
}

bool bvl_relay_send_csi(const bvl_csi_fields_t *f, const uint8_t *raw)
{
    if (!is_relay_sender()) {
        return false;
    }
    uint8_t buf[RELAY_MAX];
    size_t n = sizeof *f + f->len;
    if (n > sizeof buf) {
        atomic_fetch_add(&s_drop_big, 1);
        return true;
    }
    memcpy(buf, f, sizeof *f);
    memcpy(buf + sizeof *f, raw, f->len);
    return send_pkt(RELAY_TYPE_CSI, buf, n);
}

void bvl_relay_forward_cmd(uint8_t target, const char *cmdline)
{
    if (is_relay_sender() || cmdline == NULL) {
        return;                     // only node 0 forwards
    }
    size_t n = strnlen(cmdline, RELAY_MAX - 2);
    relay_pkt_t pkt;
    memcpy(pkt.magic, RELAY_MAGIC, 4);
    pkt.node_id = 0;
    pkt.type = RELAY_TYPE_CMD;
    pkt.len = (uint8_t)(n + 2);
    pkt.data[0] = target;
    pkt.data[1] = ++s_cmd_seq_tx;
    memcpy(pkt.data + 2, cmdline, n);
    for (int i = 0; i < CMD_REPEATS; i++) {
        if (esp_now_send(RELAY_BROADCAST, (const uint8_t *)&pkt, RELAY_HDR + pkt.len) != ESP_OK) {
            atomic_fetch_add(&s_drop_send, 1);
        }
        vTaskDelay(pdMS_TO_TICKS(CMD_REPEAT_GAP_MS));
    }
}

// Nodes 1..3: a command from node 0.
static void handle_cmd(const relay_pkt_t *p)
{
    static char cmd[RELAY_MAX];
    if (p->node_id != 0 || p->len < 3) {
        atomic_fetch_add(&s_drop_bad, 1);
        return;
    }
    uint8_t target = p->data[0];
    if (target != BVL_RELAY_ALL && target != bvl_node_id()) {
        return;
    }
    if ((int)p->data[1] == s_cmd_seq_rx) {
        return;                     // repeat of the last command
    }
    s_cmd_seq_rx = p->data[1];
    size_t n = (size_t)p->len - 2;
    memcpy(cmd, p->data + 2, n);
    cmd[n] = '\0';
    if (memchr(cmd, '\n', n) != NULL || memchr(cmd, '\r', n) != NULL) {
        atomic_fetch_add(&s_drop_bad, 1);
        return;
    }
    bvl_io_exec(cmd);
}

// ------------------------------------------------------------------ receiver (node 0)
bool bvl_relay_is_frame(const uint8_t *data, int len)
{
    return data != NULL && len >= (int)RELAY_HDR && len <= (int)sizeof(relay_pkt_t) &&
           memcmp(data, RELAY_MAGIC, 4) == 0;
}

void bvl_relay_on_recv(const uint8_t *data, int len)
{
    static rx_item_t item;          // only the Wi-Fi task runs the receive callback
    if (s_rx_q == NULL) {
        return;
    }
    item.len = (uint8_t)len;
    memcpy(item.buf, data, (size_t)len);
    if (xQueueSend(s_rx_q, &item, 0) != pdTRUE) {
        atomic_fetch_add(&s_drop_rxq, 1);
    }
}

static void rx_task(void *arg)
{
    (void)arg;
    static rx_item_t it;
    static char line[BVL_LINE_MAX];
    for (;;) {
        if (xQueueReceive(s_rx_q, &it, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        const relay_pkt_t *p = (const relay_pkt_t *)it.buf;
        if (it.len < RELAY_HDR || p->len > RELAY_MAX || RELAY_HDR + p->len > it.len) {
            atomic_fetch_add(&s_drop_bad, 1);
            continue;
        }
        if (p->type == RELAY_TYPE_CMD) {
            if (is_relay_sender()) {
                handle_cmd(p);          // nodes 1..3
            }
            continue;                   // node 0 ignores commands (it sent them)
        }
        if (is_relay_sender() || p->node_id < 1 || p->node_id > 3) {
            if (!is_relay_sender()) {
                atomic_fetch_add(&s_drop_bad, 1);
            }
            continue;                   // only node 0 re-emits lines of nodes 1..3
        }
        if (p->type == RELAY_TYPE_TEXT) {
            _Static_assert(RELAY_MAX < BVL_LINE_MAX, "relay text must fit in one line");
            size_t n = p->len;      // <= RELAY_MAX (checked above), so it always fits
            memcpy(line, p->data, n);
            line[n] = '\0';
            if (memchr(line, '\n', n) != NULL || memchr(line, '\r', n) != NULL) {
                atomic_fetch_add(&s_drop_bad, 1);
                continue;
            }
            bvl_out_line(line);
        } else if (p->type == RELAY_TYPE_CSI && p->len >= sizeof(bvl_csi_fields_t)) {
            bvl_csi_fields_t f;
            memcpy(&f, p->data, sizeof f);
            if (sizeof f + f.len != p->len) {
                atomic_fetch_add(&s_drop_bad, 1);
                continue;
            }
            if (bvl_csi_format(line, sizeof line, p->node_id, &f, p->data + sizeof f) > 0) {
                bvl_out_line(line);
            } else {
                atomic_fetch_add(&s_drop_big, 1);
            }
        } else {
            atomic_fetch_add(&s_drop_bad, 1);
        }
    }
}

// ------------------------------------------------------------------ stats (both sides)
static void stat_task(void *arg)
{
    (void)arg;
    uint32_t last[5] = {0};
    char buf[128];
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(5000));
        uint32_t now[5] = {atomic_load(&s_drop_nopeer), atomic_load(&s_drop_send), atomic_load(&s_drop_big),
                           atomic_load(&s_drop_rxq), atomic_load(&s_drop_bad)};
        if (memcmp(now, last, sizeof now) != 0) {
            snprintf(buf, sizeof buf, "LOG,%u,W,relay_drop nopeer=%lu send=%lu big=%lu rxq=%lu bad=%lu",
                     (unsigned)bvl_node_id(), (unsigned long)(now[0] - last[0]), (unsigned long)(now[1] - last[1]),
                     (unsigned long)(now[2] - last[2]), (unsigned long)(now[3] - last[3]),
                     (unsigned long)(now[4] - last[4]));
            bvl_out_line(buf);      // on nodes 1..3 this travels over the relay too
            memcpy(last, now, sizeof now);
        }
    }
}

void bvl_relay_start(void)
{
    s_peer_lock = xSemaphoreCreateMutex();
    if (is_relay_sender()) {
        bvl_io_set_output_hook(relay_out_hook);
    }
    // Node 0 receives relayed lines; nodes 1..3 receive commands from node 0.
    s_rx_q = xQueueCreate(RX_QUEUE_LEN, sizeof(rx_item_t));
    if (s_rx_q != NULL) {
        xTaskCreate(rx_task, "bvl_relay_rx", RX_TASK_STACK, NULL, RX_TASK_PRIO, NULL);
    }
    xTaskCreate(stat_task, "bvl_relay_st", STAT_TASK_STACK, NULL, STAT_TASK_PRIO, NULL);
}

#endif  // CONFIG_BVL_RELAY_MODE
