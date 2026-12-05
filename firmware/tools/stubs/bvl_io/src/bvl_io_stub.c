// Stub bvl_io for tool projects only (badge_test, radiowatch_test). Never copy A's real bvl_io.
#include <stdio.h>
#include "bvl_io.h"

void bvl_out_line(const char *line)
{
    printf("%s\n", line);
    fflush(stdout);
}

uint8_t bvl_node_id(void)
{
    return 0;
}
