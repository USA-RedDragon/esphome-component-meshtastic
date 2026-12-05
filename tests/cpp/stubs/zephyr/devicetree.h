#pragma once

#include "zephyr/device.h"

#define DT_HAS_COMPAT_STATUS_OKAY(compat) 1
#define DT_COMPAT_GET_ANY_STATUS_OKAY(compat) fake_flash_node
#define DT_PROP(node, prop) (2u * 1024u * 1024u * 8u)
#define DEVICE_DT_GET(node) (&test_flash_device)
