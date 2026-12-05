idf_component_register(
    SRCS "src/bvl_badge.c" "src/bvl_badge_util.c"
    INCLUDE_DIRS "include"
    REQUIRES bvl_io esp_timer
    PRIV_REQUIRES driver esp_event log)
