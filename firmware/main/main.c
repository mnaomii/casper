// Body-vs-Logs sensing node (contract §10). Cards A1.1 onwards.
#include <stdio.h>

#include "sdkconfig.h"
#include "esp_err.h"
#include "bvl_io.h"
#include "bvl_csi.h"

#if CONFIG_BVL_ENABLE_BADGE
#include "bvl_badge.h"
#endif
#if CONFIG_BVL_ENABLE_RADIOWATCH
#include "bvl_radiowatch.h"
#endif

#if CONFIG_BVL_ENABLE_BADGE || CONFIG_BVL_ENABLE_RADIOWATCH
static void report_start_error(const char *what, esp_err_t err)
{
    if (err != ESP_OK) {
        char line[96];
        snprintf(line, sizeof line, "LOG,%u,E,%s_start %s", (unsigned)bvl_node_id(), what, esp_err_to_name(err));
        bvl_out_line(line);
    }
}
#endif

void app_main(void)
{
    bvl_io_start();
    bvl_csi_start();

#if CONFIG_BVL_ENABLE_BADGE
    if (bvl_node_id() == 0) {               // the RC522 is wired to node 0 only
        report_start_error("badge", bvl_badge_start());
    }
#endif
#if CONFIG_BVL_ENABLE_RADIOWATCH
    report_start_error("radiowatch", bvl_radiowatch_start());   // Wi-Fi is up after bvl_csi_start()
#endif
}
