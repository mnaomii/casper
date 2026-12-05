// badge_test: runs bvl_badge against the stub bvl_io (no A firmware needed).
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_err.h"
#include "bvl_badge.h"
#include "bvl_io.h"

void app_main(void)
{
    bvl_out_line("LOG,0,I,badge_test start");
    ESP_ERROR_CHECK(bvl_badge_start());
    while (1) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
