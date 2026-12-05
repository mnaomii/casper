# Card A1.9: D's components are linked only if their folders exist (config is not known at this stage);
# they are started from main.c behind CONFIG_BVL_ENABLE_BADGE / CONFIG_BVL_ENABLE_RADIOWATCH.
set(bvl_main_requires bvl_io bvl_csi)
if(EXISTS ${CMAKE_CURRENT_LIST_DIR}/../components/bvl_badge)
    list(APPEND bvl_main_requires bvl_badge)
endif()
if(EXISTS ${CMAKE_CURRENT_LIST_DIR}/../components/bvl_radiowatch)
    list(APPEND bvl_main_requires bvl_radiowatch)
endif()

idf_component_register(SRCS "main.c" INCLUDE_DIRS "." PRIV_REQUIRES ${bvl_main_requires})
