// Body-vs-Logs sensing node (contract §10). Cards A1.1 onwards.
#include "bvl_io.h"
#include "bvl_csi.h"

void app_main(void)
{
    bvl_io_start();
    bvl_csi_start();
}
