#pragma once

struct device {
  const char *name;
};

inline device test_flash_device{"fake_flash"};

inline bool device_is_ready(const device *dev) { return dev != nullptr; }
