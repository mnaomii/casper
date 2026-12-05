// RC522 RFID badge reader (contract §10.2 BADGE line, §10.4 component interface).
#pragma once

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

esp_err_t bvl_badge_start(void);   // pins from Kconfig; emits BADGE lines via bvl_out_line; second call returns ESP_ERR_INVALID_STATE

#ifdef __cplusplus
}
#endif
