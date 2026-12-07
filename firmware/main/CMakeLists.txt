# Card A1.9: D's badge component is linked only if its folder exists (config is not known at this stage);
# it is started from main.c behind CONFIG_BVL_ENABLE_BADGE.
set(bvl_main_requires bvl_io bvl_csi)
if(EXISTS ${CMAKE_CURRENT_LIST_DIR}/../components/bvl_badge)
    list(APPEND bvl_main_requires bvl_badge)
endif()

idf_component_register(SRCS "main.c" INCLUDE_DIRS "." PRIV_REQUIRES ${bvl_main_requires})
