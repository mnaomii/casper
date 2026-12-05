// ESP-NOW probes and CSI capture (contract §10.2). Filled by A1.3 / A1.4.
#pragma once

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

esp_err_t bvl_csi_start(void);

#ifdef __cplusplus
}
#endif
