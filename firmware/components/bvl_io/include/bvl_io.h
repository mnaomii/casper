// Serial line output, console commands and node id (contract §10.1, §10.3, §10.4).
#pragma once

#include <stdbool.h>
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

// A1.11 relay: called by the output task for every line (no '\n'); return true if the hook consumed it
// (then it is not written to the console). NULL = console only.
typedef bool (*bvl_out_hook_t)(const char *line);
void      bvl_io_set_output_hook(bvl_out_hook_t hook);

// Runs one command line as if it was typed on the console (A1.11: commands relayed by node 0).
// Call from a normal task, never from a Wi-Fi callback (handlers may sleep or restart).
void      bvl_io_exec(const char *line);

#ifdef __cplusplus
}
#endif
