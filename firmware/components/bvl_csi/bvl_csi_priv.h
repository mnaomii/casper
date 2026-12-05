// Internal interface between bvl_csi.c and bvl_relay.c (not part of the public API).
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "sdkconfig.h"

// Fields of one CSI record (contract §10.2). Packed: it is also the relay wire format (A1.11).
typedef struct __attribute__((packed)) {
    int8_t   src;
    int32_t  seq;
    int8_t   rssi;
    int8_t   noise_floor;
    uint8_t  rate, sig_mode, mcs, cwb, channel;
    uint32_t ts_us;
    uint8_t  first_word_invalid;
    uint16_t len;
} bvl_csi_fields_t;

// Formats `CSI,<node>,...,<hex>` into `line` (cap bytes). Returns the length, or -1 if it does not fit.
int  bvl_csi_format(char *line, size_t cap, unsigned node, const bvl_csi_fields_t *f, const uint8_t *raw);
bool bvl_csi_node_mac(uint8_t id, uint8_t mac[6]);   // MAC learned from probes (A1.4 table)

#if CONFIG_BVL_RELAY_MODE
void bvl_relay_start(void);                                   // after esp_now_init
bool bvl_relay_is_frame(const uint8_t *data, int len);        // "BVR1" packet?
void bvl_relay_on_recv(const uint8_t *data, int len);         // ESP-NOW recv callback: copy + queue only
bool bvl_relay_send_csi(const bvl_csi_fields_t *f, const uint8_t *raw);   // nodes 1..3; true if handled
#define BVL_RELAY_ALL 0xFF
void bvl_relay_forward_cmd(uint8_t target, const char *cmdline);  // node 0: send a command to node(s) 1..3
#endif

#if CONFIG_BVL_EXT_TX_MODE
// External transmitters (phones / laptops) bound to source slots 1..3 (bvl_ext.c).
void bvl_ext_start(void);
int bvl_ext_src_for_mac(const uint8_t *mac, int64_t ts_us);   // slot 1..3, -1 unknown, -2 rate-capped
uint32_t bvl_ext_next_seq(int slot);
#endif
