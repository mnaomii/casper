idf_component_register(
    SRCS "src/bvl_radiowatch.c" "src/bvl_rw_util.c"
    INCLUDE_DIRS "include"
    REQUIRES bvl_io esp_timer
    PRIV_REQUIRES esp_wifi esp_event log)
