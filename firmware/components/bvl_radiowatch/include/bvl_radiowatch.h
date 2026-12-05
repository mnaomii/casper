// Deauth/disassoc watcher (card D4.1a, contract §10.2, §10.4, §18).
// Watch only: this component never transmits or injects any frame.
#pragma once

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

// Enables management-frame capture and emits MGMT / MGMTSUM lines through bvl_out_line.
// Precondition: Wi-Fi already initialised and started by main (A).
// Second call -> ESP_ERR_INVALID_STATE. Returns the first error code, never aborts.
esp_err_t bvl_radiowatch_start(void);

#ifdef __cplusplus
}
#endif
