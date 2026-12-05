#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>

namespace esphome {

namespace test {
inline size_t free_heap = 1u << 20;
inline uint32_t random_value = 0;
}  // namespace test

inline uint32_t random_uint32() { return test::random_value; }

inline bool random_bytes(uint8_t *data, size_t len) {
  for (size_t i = 0; i < len; i++)
    data[i] = (uint8_t) (0xA5 + i * 31);
  return true;
}

template<typename T> class RAMAllocator : public std::allocator<T> {
 public:
  RAMAllocator() = default;
  template<typename U> RAMAllocator(const RAMAllocator<U> &) {}
  template<typename U> struct rebind {
    using other = RAMAllocator<U>;
  };
  size_t get_free_heap_size() const { return test::free_heap; }
};

}  // namespace esphome
