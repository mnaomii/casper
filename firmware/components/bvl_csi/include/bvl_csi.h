// ESP-NOW probes and CSI capture (contract §10.2). Cards A1.3, A1.4, A1.6a, A1.7, A1.8.
#pragma once

#include <stdint.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct __attribute__((packed)) {
    char     magic[4];   // "BVL1"
    uint8_t  node_id;
    uint32_t seq;
    uint32_t cycle;      // 0 if free-running (A1.6b uses it)
    uint8_t  flags;      // bit0 = sync master (A1.6b)
} bvl_probe_t;

esp_err_t bvl_csi_start(void);
uint32_t  bvl_csi_tx_ok(void);
uint32_t  bvl_csi_tx_fail(void);
uint32_t  bvl_csi_rx_probe(void);
uint8_t   bvl_csi_channel(void);
void      bvl_csi_set_rate(uint16_t hz);       // used by A1.6a

#ifdef __cplusplus
}
#endif
