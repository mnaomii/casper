// RC522 badge reader -> BADGE lines (contract §10.2, §10.4; card D1.2).
// Built against abobija/rc522 3.5.2 (pinned in idf_component.yml; API per that version's README).
//
// The rc522 library polls the reader on its own task and calls on_picc_state_changed() from it.
// Each newly active card becomes one "BADGE,<node>,<ts_us>,<UIDHEX>" line via bvl_out_line(),
// debounced per UID (CONFIG_BVL_BADGE_DEBOUNCE_MS). The raw UID is sent as the contract says;
// the backend hashes it on ingestion (bvl.rules.badge_vs_body).
#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "driver/gpio.h"
#include "driver/spi_master.h"

#include "rc522.h"
#include "rc522_picc.h"
#include "driver/rc522_spi.h"

#include "bvl_io.h"
#include "bvl_badge.h"
#include "bvl_badge_util.h"

static const char *TAG = "bvl_badge";

static bool s_started;
static bvl_badge_debounce_t s_debounce;   // only touched from the rc522 task (event handler)
static rc522_driver_handle_t s_driver;
static rc522_handle_t s_scanner;

// The driver keeps a pointer to the bus config, so it must outlive bvl_badge_start().
static spi_bus_config_t s_bus_config;

static void on_picc_state_changed(void *arg, esp_event_base_t base, int32_t event_id, void *data)
{
    (void)arg;
    (void)base;
    (void)event_id;

    const rc522_picc_state_changed_event_t *event = (const rc522_picc_state_changed_event_t *)data;
    if (event == NULL || event->picc == NULL) {
        return;
    }
    const rc522_picc_t *picc = event->picc;
    if (picc->state != RC522_PICC_STATE_ACTIVE) {
        return;
    }

    const uint8_t *uid = picc->uid.value;
    size_t len = picc->uid.length;
    char hex[2 * BVL_BADGE_UID_MAX + 1];
    if (bvl_badge_uid_to_hex(uid, len, hex, sizeof hex) < 0) {
        ESP_LOGW(TAG, "unexpected UID length %u", (unsigned)len);
        return;
    }

    int64_t now_us = esp_timer_get_time();
    if (!bvl_badge_debounce_allow(&s_debounce, hex, now_us, (int64_t)CONFIG_BVL_BADGE_DEBOUNCE_MS * 1000LL)) {
        ESP_LOGD(TAG, "debounced repeat read");
        return;
    }

    char buf[48];
    if (bvl_badge_format_line(buf, sizeof buf, bvl_node_id(), esp_timer_get_time(), uid, len) < 0) {
        ESP_LOGW(TAG, "BADGE line formatting failed");
        return;
    }
    bvl_out_line(buf);
}

static void cleanup_after_failure(bool driver_installed)
{
    if (s_scanner != NULL) {
        if (rc522_destroy(s_scanner) != ESP_OK) {
            ESP_LOGW(TAG, "rc522_destroy failed");
        }
        s_scanner = NULL;
    }
    if (driver_installed && s_driver != NULL) {
        if (rc522_driver_uninstall(s_driver) != ESP_OK) {
            ESP_LOGW(TAG, "rc522_driver_uninstall failed");
        }
    }
    s_driver = NULL;
}

esp_err_t bvl_badge_start(void)
{
    if (s_started) {
        return ESP_ERR_INVALID_STATE;
    }

    bvl_badge_debounce_init(&s_debounce);

    s_bus_config = (spi_bus_config_t){
        .miso_io_num = CONFIG_BVL_BADGE_PIN_MISO,
        .mosi_io_num = CONFIG_BVL_BADGE_PIN_MOSI,
        .sclk_io_num = CONFIG_BVL_BADGE_PIN_SCK,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
    };

    rc522_spi_config_t spi_config = {
        .host_id = (spi_host_device_t)CONFIG_BVL_BADGE_SPI_HOST,
        .bus_config = &s_bus_config,
        .dev_config = {
            .spics_io_num = CONFIG_BVL_BADGE_PIN_SS,
            .clock_speed_hz = CONFIG_BVL_BADGE_SPI_CLOCK_HZ,
        },
        .rst_io_num = (gpio_num_t)CONFIG_BVL_BADGE_PIN_RST,
    };

    esp_err_t err = rc522_spi_create(&spi_config, &s_driver);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "rc522_spi_create failed: %s", esp_err_to_name(err));
        cleanup_after_failure(false);
        return err;
    }

    err = rc522_driver_install(s_driver);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "rc522_driver_install failed: %s", esp_err_to_name(err));
        cleanup_after_failure(false);   // a failed install already uninstalls itself
        return err;
    }

    rc522_config_t scanner_config = {
        .driver = s_driver,
    };
    err = rc522_create(&scanner_config, &s_scanner);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "rc522_create failed: %s", esp_err_to_name(err));
        cleanup_after_failure(true);
        return err;
    }

    err = rc522_register_events(s_scanner, RC522_EVENT_PICC_STATE_CHANGED, on_picc_state_changed, NULL);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "rc522_register_events failed: %s", esp_err_to_name(err));
        cleanup_after_failure(true);
        return err;
    }

    err = rc522_start(s_scanner);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "rc522_start failed: %s", esp_err_to_name(err));
        cleanup_after_failure(true);
        return err;
    }

    s_started = true;
    return ESP_OK;
}
