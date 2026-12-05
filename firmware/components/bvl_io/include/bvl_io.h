// Serial line output, console commands and node id (contract §10.1, §10.3, §10.4).
#pragma once

#include <stdint.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

#define BVL_LINE_MAX 384            // max chars per line incl. NUL

typedef void (*bvl_cmd_handler_t)(const char *arg);   // arg = text after the command word, "" if none

esp_err_t bvl_io_start(void);
void      bvl_out_line(const char *line);   // contract §10.4, line WITHOUT '\n'; never blocks, never prints
uint8_t   bvl_node_id(void);

esp_err_t bvl_io_register_command(const char *name, bvl_cmd_handler_t h);   // up to 8 commands (RATE A1.6a, CH A1.8)
void      bvl_reply_ack(const char *cmdline);                     // LOG,<node>,I,ACK <cmdline>
void      bvl_reply_nak(const char *cmdline, const char *reason); // LOG,<node>,E,NAK <cmdline> <reason>
uint32_t  bvl_io_dropped(void);                                   // lines dropped because the queue was full

#ifdef __cplusplus
}
#endif
