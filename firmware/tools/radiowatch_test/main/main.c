// radiowatch_test (card D4.1b): runs bvl_radiowatch against the stub bvl_io (no A firmware needed).
// Watch only: nothing here transmits a deauth or any injected frame (contract §18).
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_err.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "nvs_flash.h"
#include "bvl_radiowatch.h"
#include "bvl_io.h"

void app_main(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_channel(CONFIG_RW_TEST_CHANNEL, WIFI_SECOND_CHAN_NONE));
    bvl_out_line("LOG,0,I,radiowatch_test start");
    ESP_ERROR_CHECK(bvl_radiowatch_start());
    while (1) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
