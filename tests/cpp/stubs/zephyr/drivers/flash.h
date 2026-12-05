#pragma once

#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <algorithm>
#include <cstring>
#include <vector>

#include "zephyr/device.h"

namespace fake_flash {

constexpr uint32_t SIZE = 2u * 1024u * 1024u;
constexpr uint32_t SECTOR = 4096;

inline std::vector<uint8_t> data(SIZE, 0xFF);
inline bool fail_erase = false;
inline bool fail_write = false;
inline unsigned erase_count = 0;

inline void reset() {
  std::fill(data.begin(), data.end(), 0xFF);
  fail_erase = false;
  fail_write = false;
  erase_count = 0;
}

}  // namespace fake_flash

inline int flash_read(const device *, long addr, void *out, size_t len) {
  if (addr < 0 || (uint64_t) addr + len > fake_flash::SIZE)
    return -EINVAL;
  memcpy(out, fake_flash::data.data() + addr, len);
  return 0;
}

inline int flash_write(const device *, long addr, const void *in, size_t len) {
  if (fake_flash::fail_write)
    return -EIO;
  if (addr < 0 || (uint64_t) addr + len > fake_flash::SIZE || addr % 4 != 0 || len % 4 != 0)
    return -EINVAL;
  for (size_t i = 0; i < len; i++) {
    if (fake_flash::data[addr + i] != 0xFF)
      return -EINVAL;
  }
  memcpy(fake_flash::data.data() + addr, in, len);
  return 0;
}

inline int flash_erase(const device *, long addr, size_t len) {
  if (fake_flash::fail_erase)
    return -EIO;
  if (addr < 0 || (uint64_t) addr + len > fake_flash::SIZE || addr % fake_flash::SECTOR != 0 ||
      len % fake_flash::SECTOR != 0)
    return -EINVAL;
  memset(fake_flash::data.data() + addr, 0xFF, len);
  fake_flash::erase_count += len / fake_flash::SECTOR;
  return 0;
}
