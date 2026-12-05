// bvl_io: thread-safe line output queue, console command parser, persistent node id (card A1.2).
//
// bvl_out_line() only copies into a FreeRTOS queue (never blocks, never prints), so it is safe
// from Wi-Fi / ESP-NOW callbacks. One output task drains the queue to the console.
// Verify the console API names against the installed ESP-IDF (written without a toolchain).
#include "bvl_io.h"

#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_mac.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "sdkconfig.h"

#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
#include "driver/usb_serial_jtag.h"
#define BVL_CONSOLE_USB_JTAG 1
#elif CONFIG_ESP_CONSOLE_UART
#include "driver/uart.h"
#define BVL_CONSOLE_UART 1
#define BVL_UART_NUM CONFIG_ESP_CONSOLE_UART_NUM
#endif

#define OUT_QUEUE_LEN 64
#define OUT_TASK_STACK 4096
#define OUT_TASK_PRIO 20            // just below the Wi-Fi task (23)
#define CON_TASK_STACK 4096
#define CON_TASK_PRIO 5
#define MAX_COMMANDS 8
#define CMD_NAME_MAX 8

static QueueHandle_t s_out_q;
static atomic_uint s_dropped;
static uint8_t s_node_id;
static bool s_started;
static volatile bvl_out_hook_t s_out_hook;   // A1.11 relay: consumes lines instead of the console

typedef struct {
    char name[CMD_NAME_MAX];
    bvl_cmd_handler_t handler;
} bvl_cmd_t;

static bvl_cmd_t s_cmds[MAX_COMMANDS];
static int s_n_cmds;

// ------------------------------------------------------------------ output
void bvl_out_line(const char *line)
{
    if (s_out_q == NULL || line == NULL) {
        return;
    }
    char buf[BVL_LINE_MAX];
    strncpy(buf, line, BVL_LINE_MAX - 1);
    buf[BVL_LINE_MAX - 1] = '\0';
    if (xQueueSend(s_out_q, buf, 0) != pdTRUE) {
        atomic_fetch_add(&s_dropped, 1);
    }
}

uint32_t bvl_io_dropped(void)
{
    return (uint32_t)atomic_load(&s_dropped);
}

static void console_write(const char *s, size_t len)
{
#if defined(BVL_CONSOLE_USB_JTAG)
    usb_serial_jtag_write_bytes(s, len, portMAX_DELAY);
#elif defined(BVL_CONSOLE_UART)
    uart_write_bytes(BVL_UART_NUM, s, len);
#else
    fwrite(s, 1, len, stdout);
    fflush(stdout);
#endif
}

void bvl_io_set_output_hook(bvl_out_hook_t hook)
{
    s_out_hook = hook;
}

// Final step for one line (no '\n' in `line`, room for one more char): relay hook first, else console.
static void emit_final(char *line)
{
    bvl_out_hook_t hook = s_out_hook;
    if (hook != NULL && hook(line)) {
        return;
    }
    size_t len = strnlen(line, BVL_LINE_MAX - 1);
    line[len] = '\n';
    console_write(line, len + 1);
}

static void out_task(void *arg)
{
    (void)arg;
    static char line[BVL_LINE_MAX + 1];
    uint32_t reported = 0;
    for (;;) {
        if (xQueueReceive(s_out_q, line, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        uint32_t dropped = bvl_io_dropped();
        if (dropped != reported) {
            char warn[64];
            snprintf(warn, sizeof warn - 1, "LOG,%u,W,dropped %lu", (unsigned)s_node_id,
                     (unsigned long)(dropped - reported));
            emit_final(warn);
            reported = dropped;
        }
        line[BVL_LINE_MAX - 1] = '\0';
        emit_final(line);
    }
}

// ------------------------------------------------------------------ replies
static void emit_log(char level, const char *text)
{
    char buf[BVL_LINE_MAX];
    snprintf(buf, sizeof buf, "LOG,%u,%c,%s", (unsigned)s_node_id, level, text);
    bvl_out_line(buf);
}

void bvl_reply_ack(const char *cmdline)
{
    char buf[BVL_LINE_MAX];
    snprintf(buf, sizeof buf, "ACK %s", cmdline ? cmdline : "");
    emit_log('I', buf);
}

void bvl_reply_nak(const char *cmdline, const char *reason)
{
    char buf[BVL_LINE_MAX];
    snprintf(buf, sizeof buf, "NAK %s %s", cmdline ? cmdline : "", reason ? reason : "");
    emit_log('E', buf);
}

// ------------------------------------------------------------------ node id
uint8_t bvl_node_id(void)
{
    return s_node_id;
}

static esp_err_t nvs_init(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        err = nvs_flash_init();
    }
    return err;
}

static bool load_node_id(void)
{
    nvs_handle_t h;
    uint8_t id = 0xFF;
    if (nvs_open("bvl", NVS_READONLY, &h) == ESP_OK) {
        if (nvs_get_u8(h, "node_id", &id) != ESP_OK) {
            id = 0xFF;
        }
        nvs_close(h);
    }
    if (id <= 3) {
        s_node_id = id;
        return true;
    }
    uint8_t mac[6] = {0};
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    s_node_id = mac[5] % 4;
    return false;
}

static esp_err_t save_node_id(uint8_t id)
{
    nvs_handle_t h;
    esp_err_t err = nvs_open("bvl", NVS_READWRITE, &h);
    if (err != ESP_OK) {
        return err;
    }
    err = nvs_set_u8(h, "node_id", id);
    if (err == ESP_OK) {
        err = nvs_commit(h);
    }
    nvs_close(h);
    return err;
}

// ------------------------------------------------------------------ commands
esp_err_t bvl_io_register_command(const char *name, bvl_cmd_handler_t h)
{
    if (name == NULL || h == NULL || strlen(name) >= CMD_NAME_MAX) {
        return ESP_ERR_INVALID_ARG;
    }
    for (int i = 0; i < s_n_cmds; i++) {
        if (strcmp(s_cmds[i].name, name) == 0) {
            s_cmds[i].handler = h;
            return ESP_OK;
        }
    }
    if (s_n_cmds >= MAX_COMMANDS) {
        return ESP_ERR_NO_MEM;
    }
    strcpy(s_cmds[s_n_cmds].name, name);
    s_cmds[s_n_cmds].handler = h;
    s_n_cmds++;
    return ESP_OK;
}

static void restart_soon(void)
{
    vTaskDelay(pdMS_TO_TICKS(200));
    esp_restart();
}

static void handle_id(const char *arg)
{
    char *end = NULL;
    long v = strtol(arg, &end, 10);
    if (arg[0] == '\0' || end == NULL || *end != '\0' || v < 0 || v > 3) {
        bvl_reply_nak("ID", "bad_arg");
        return;
    }
    if (save_node_id((uint8_t)v) != ESP_OK) {
        bvl_reply_nak("ID", "nvs");
        return;
    }
    char cmd[16];
    snprintf(cmd, sizeof cmd, "ID %ld", v);
    bvl_reply_ack(cmd);
    restart_soon();
}

static void handle_line(char *line)
{
    // trim trailing CR/LF/spaces and leading spaces
    size_t len = strlen(line);
    while (len > 0 && (line[len - 1] == '\r' || line[len - 1] == '\n' || line[len - 1] == ' ')) {
        line[--len] = '\0';
    }
    while (*line == ' ') {
        line++;
    }
    if (*line == '\0') {
        return;
    }
    char word[CMD_NAME_MAX + 8];
    const char *sp = strchr(line, ' ');
    size_t wlen = sp ? (size_t)(sp - line) : strlen(line);
    if (wlen >= sizeof word) {
        bvl_reply_nak(line, "unknown");
        return;
    }
    memcpy(word, line, wlen);
    word[wlen] = '\0';
    const char *arg = sp ? sp + 1 : "";
    while (*arg == ' ') {
        arg++;
    }

    if (strcmp(word, "PING") == 0) {
        emit_log('I', "PONG");
    } else if (strcmp(word, "REBOOT") == 0) {
        bvl_reply_ack("REBOOT");
        restart_soon();
    } else if (strcmp(word, "ID") == 0) {
        handle_id(arg);
    } else {
        for (int i = 0; i < s_n_cmds; i++) {
            if (strcmp(s_cmds[i].name, word) == 0) {
                s_cmds[i].handler(arg);
                return;
            }
        }
        bvl_reply_nak(line, "unknown");
    }
}

void bvl_io_exec(const char *line)
{
    char buf[BVL_LINE_MAX];
    if (line == NULL) {
        return;
    }
    strncpy(buf, line, BVL_LINE_MAX - 1);
    buf[BVL_LINE_MAX - 1] = '\0';
    handle_line(buf);
}

static int console_read_byte(void)
{
    uint8_t c;
#if defined(BVL_CONSOLE_USB_JTAG)
    if (usb_serial_jtag_read_bytes(&c, 1, portMAX_DELAY) == 1) {
        return c;
    }
    return -1;
#elif defined(BVL_CONSOLE_UART)
    if (uart_read_bytes(BVL_UART_NUM, &c, 1, portMAX_DELAY) == 1) {
        return c;
    }
    return -1;
#else
    int ch = getchar();             // last resort (no driver API): blocking stdin
    if (ch == EOF) {
        vTaskDelay(pdMS_TO_TICKS(10));
        return -1;
    }
    c = (uint8_t)ch;
    return c;
#endif
}

static void console_task(void *arg)
{
    (void)arg;
    static char line[BVL_LINE_MAX];
    size_t len = 0;
    for (;;) {
        int c = console_read_byte();
        if (c < 0) {
            continue;
        }
        if (c == '\n' || c == '\r') {
            if (len > 0) {
                line[len] = '\0';
                handle_line(line);
                len = 0;
            }
        } else if (len < BVL_LINE_MAX - 1) {
            line[len++] = (char)c;
        }
    }
}

static esp_err_t console_driver_init(void)
{
#if defined(BVL_CONSOLE_USB_JTAG)
    usb_serial_jtag_driver_config_t cfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    cfg.tx_buffer_size = 4096;      // default 256 < one CSI line (~310 chars): the ringbuffer refuses it
    return usb_serial_jtag_driver_install(&cfg);
#elif defined(BVL_CONSOLE_UART)
    if (uart_is_driver_installed(BVL_UART_NUM)) {
        return ESP_OK;
    }
    return uart_driver_install(BVL_UART_NUM, 512, 2048, 0, NULL, 0);
#else
    return ESP_OK;
#endif
}

// ------------------------------------------------------------------ start
esp_err_t bvl_io_start(void)
{
    if (s_started) {
        return ESP_OK;
    }
    esp_err_t err = nvs_init();
    bool id_set = (err == ESP_OK) && load_node_id();
    if (err != ESP_OK) {
        load_node_id();             // falls back to the MAC default
    }

    s_out_q = xQueueCreate(OUT_QUEUE_LEN, BVL_LINE_MAX);
    if (s_out_q == NULL) {
        return ESP_ERR_NO_MEM;
    }
    console_driver_init();
    xTaskCreate(out_task, "bvl_out", OUT_TASK_STACK, NULL, OUT_TASK_PRIO, NULL);
    xTaskCreate(console_task, "bvl_con", CON_TASK_STACK, NULL, CON_TASK_PRIO, NULL);
    s_started = true;

    char boot[64];
    // rst = esp_reset_reason_t: 1 power-on, 3 software (esp_restart), 4 panic, 6 task wdt, 9 brownout, 11 USB, 12 JTAG
    snprintf(boot, sizeof boot, "boot fw=%s rst=%d", CONFIG_BVL_FW_VERSION, (int)esp_reset_reason());
    emit_log('I', boot);
    if (!id_set) {
        emit_log('W', "node_id not set using mac default");
    }
    if (err != ESP_OK) {
        emit_log('E', "nvs init failed");
    }
    return ESP_OK;
}
