idf_component_register(SRCS "bvl_csi.c" "bvl_relay.c" "bvl_ext.c" INCLUDE_DIRS "include" REQUIRES bvl_io nvs_flash esp_wifi esp_netif esp_event esp_timer)
