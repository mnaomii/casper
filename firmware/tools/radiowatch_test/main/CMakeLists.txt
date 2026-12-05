idf_component_register(SRCS "main.c" INCLUDE_DIRS "."
                       REQUIRES bvl_radiowatch bvl_io
                       PRIV_REQUIRES esp_wifi esp_netif esp_event nvs_flash)
