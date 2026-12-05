// Serial line output, console commands and node id (contract §10.1, §10.3, §10.4).
#pragma once

#include <stdint.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

esp_err_t bvl_io_start(void);
void      bvl_out_line(const char *line);   // contract §10.4, line WITHOUT '\n'
uint8_t   bvl_node_id(void);

#ifdef __cplusplus
}
#endif
