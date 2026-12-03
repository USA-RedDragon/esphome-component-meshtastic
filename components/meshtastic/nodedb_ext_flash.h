#pragma once

#include "esphome/core/defines.h"

#ifdef USE_MESHTASTIC_NODEDB_EXT_FLASH

#include <cstddef>
#include <cstdint>

struct device;

namespace esphome {
namespace meshtastic {

// Node DB storage on an external (QSPI/SPI) NOR flash, e.g. the XIAO nRF52840's 2 MB P25Q16H.
//
// The configured region is split into equal blocks (header + max_records records, rounded up to whole
// erase sectors). Every save goes to the next block in a ring, so wear is spread over the whole region,
// and the previous block stays valid until the new one is complete: the header (with CRCs and a sequence
// number) is written last and acts as the commit marker. On boot the valid block with the highest
// sequence number wins.
//
// A save is split into steps (one sector erase per step) so the main loop is never blocked for long:
// begin_save() -> erase_step() until it returns true -> write_record() per record -> commit().
class NodeDbExtFlash {
 public:
  void configure(uint32_t offset, uint32_t size) {
    this->offset_ = offset;
    this->size_ = size;
  }

  // Probe the device and scan the region. Returns false (and logs why) if unusable.
  bool init(uint32_t owner, size_t record_size, size_t max_records);
  bool ready() const { return this->ready_; }

  // Latest valid block, if any: number of records and a reader for record i (record_size bytes).
  uint32_t stored_count() const { return this->has_valid_ ? this->valid_count_ : 0; }
  bool read_record(uint32_t index, void *out);

  // Save sequence.
  bool begin_save();
  bool erase_step(bool *done);  // erases one sector of the target block; *done when the block is blank
  bool write_record(const void *record);
  bool commit();
  void abort_save() { this->saving_ = false; }
  bool saving() const { return this->saving_; }

  uint32_t block_size() const { return this->block_size_; }
  uint32_t block_count() const { return this->block_count_; }
  uint32_t current_seq() const { return this->has_valid_ ? this->valid_seq_ : 0; }
  uint32_t current_block() const { return this->valid_block_; }

  struct Header;  // on-flash block header, 32 bytes

 protected:
  bool read_header_(uint32_t block, Header *h);
  bool read_header_at_(uint32_t addr, Header *h);
  bool header_ok_(const Header &h) const;
  bool verify_data_(uint32_t addr, const Header &h);
  bool scan_legacy_();
  uint32_t block_addr_(uint32_t block) const { return this->offset_ + block * this->block_size_; }

  const struct device *dev_{nullptr};
  uint32_t offset_{0};
  uint32_t size_{0};
  uint32_t owner_{0};
  uint32_t record_size_{0};
  uint32_t max_records_{0};
  uint32_t block_size_{0};
  uint32_t block_count_{0};
  bool ready_{false};

  bool has_valid_{false};
  uint32_t valid_block_{0};
  uint32_t valid_addr_{0};
  bool legacy_{false};  // valid data lives in a block of a previous (node_db_size) layout
  uint32_t legacy_end_{0};
  uint32_t valid_seq_{0};
  uint32_t valid_count_{0};

  bool saving_{false};
  uint32_t save_block_{0};
  uint32_t erase_pos_{0};
  uint32_t write_count_{0};
  uint32_t write_crc_{0};
};

}  // namespace meshtastic
}  // namespace esphome

#endif  // USE_MESHTASTIC_NODEDB_EXT_FLASH
