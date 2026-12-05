#include "nodedb_ext_flash.h"

#ifdef USE_MESHTASTIC_NODEDB_EXT_FLASH

#include "esphome/core/log.h"

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/sys/crc.h>
#include <cstring>

#if DT_HAS_COMPAT_STATUS_OKAY(nordic_qspi_nor)
#define MESH_EXT_FLASH_NODE DT_COMPAT_GET_ANY_STATUS_OKAY(nordic_qspi_nor)
#elif DT_HAS_COMPAT_STATUS_OKAY(jedec_spi_nor)
#define MESH_EXT_FLASH_NODE DT_COMPAT_GET_ANY_STATUS_OKAY(jedec_spi_nor)
#else
#error "node_db_external_flash: no enabled nordic,qspi-nor or jedec,spi-nor flash in the devicetree"
#endif

namespace esphome {
namespace meshtastic {

static const char *const TAG = "meshtastic.extflash";

static constexpr uint32_t SECTOR_SIZE = 4096;
static constexpr uint32_t MAGIC = 0x42444E4D;  // "MNDB"
static constexpr uint16_t VERSION = 1;
// Flash size from the devicetree (the `size` property is in bits)
static constexpr uint32_t FLASH_SIZE = DT_PROP(MESH_EXT_FLASH_NODE, size) / 8;

struct NodeDbExtFlash::Header {
  uint32_t magic;
  uint16_t version;
  uint16_t record_size;
  uint32_t seq;
  uint32_t count;
  uint32_t owner;  // our node number: a DB saved under another identity is ignored
  uint32_t data_crc;
  uint32_t reserved;
  uint32_t header_crc;  // CRC32 of all fields above
};
static_assert(sizeof(NodeDbExtFlash::Header) == 32, "header must stay 32 bytes (4-byte aligned writes)");

static uint32_t header_crc(const void *h) {
  return crc32_ieee(reinterpret_cast<const uint8_t *>(h), 32 - sizeof(uint32_t));
}

bool NodeDbExtFlash::init(uint32_t owner, size_t record_size, size_t max_records) {
  this->ready_ = false;
  this->has_valid_ = false;
  this->owner_ = owner;
  this->record_size_ = record_size;
  this->max_records_ = max_records;

  this->dev_ = DEVICE_DT_GET(MESH_EXT_FLASH_NODE);
  if (!device_is_ready(this->dev_)) {
    ESP_LOGE(TAG, "External flash %s not ready", this->dev_->name);
    return false;
  }
  if (record_size % 4 != 0 || max_records == 0) {
    ESP_LOGE(TAG, "Bad record layout (size %u, max %u)", (unsigned) record_size, (unsigned) max_records);
    return false;
  }
  if (this->offset_ % SECTOR_SIZE != 0 || this->size_ % SECTOR_SIZE != 0 ||
      (uint64_t) this->offset_ + this->size_ > FLASH_SIZE) {
    ESP_LOGE(TAG, "Region 0x%06X+0x%X does not fit the %u-byte flash in whole sectors", (unsigned) this->offset_,
             (unsigned) this->size_, (unsigned) FLASH_SIZE);
    return false;
  }
  const uint32_t raw = sizeof(Header) + record_size * max_records;
  this->block_size_ = (raw + SECTOR_SIZE - 1) / SECTOR_SIZE * SECTOR_SIZE;
  this->block_count_ = this->size_ / this->block_size_;
  if (this->block_count_ < 2) {
    ESP_LOGE(TAG, "Region too small: need at least 2 blocks of %u bytes", (unsigned) this->block_size_);
    return false;
  }

  // Newest valid block: highest sequence number whose header and data CRC check out. If the newest
  // header is valid but its data is not (should not happen: the header is written last), fall back to
  // the next older one.
  uint32_t limit = UINT32_MAX;
  bool limited = false;
  while (true) {
    bool found = false;
    uint32_t best_block = 0;
    Header best{};
    for (uint32_t b = 0; b < this->block_count_; b++) {
      Header h;
      if (!this->read_header_(b, &h))
        continue;
      if (limited && h.seq >= limit)
        continue;
      if (!found || h.seq > best.seq) {
        found = true;
        best = h;
        best_block = b;
      }
    }
    if (!found)
      break;
    if (this->verify_data_(this->block_addr_(best_block), best)) {
      this->has_valid_ = true;
      this->valid_block_ = best_block;
      this->valid_addr_ = this->block_addr_(best_block);
      this->valid_seq_ = best.seq;
      this->valid_count_ = best.count;
      break;
    }
    ESP_LOGW(TAG, "Block %u (seq %u): data CRC mismatch, trying an older one", (unsigned) best_block,
             (unsigned) best.seq);
    limit = best.seq;
    limited = true;
  }

  this->legacy_ = false;
  this->scan_legacy_();

  this->ready_ = true;
  if (this->has_valid_) {
    ESP_LOGD(TAG, "Region 0x%06X+0x%X: %u blocks of %u B, newest block %u seq %u with %u nodes",
             (unsigned) this->offset_, (unsigned) this->size_, (unsigned) this->block_count_,
             (unsigned) this->block_size_, (unsigned) this->valid_block_, (unsigned) this->valid_seq_,
             (unsigned) this->valid_count_);
  } else {
    ESP_LOGD(TAG, "Region 0x%06X+0x%X: %u blocks of %u B, no saved node DB", (unsigned) this->offset_,
             (unsigned) this->size_, (unsigned) this->block_count_, (unsigned) this->block_size_);
  }
  return true;
}

bool NodeDbExtFlash::header_ok_(const Header &h) const {
  return h.magic == MAGIC && h.version == VERSION && h.record_size == this->record_size_ && h.owner == this->owner_ &&
         h.header_crc == header_crc(&h);
}

bool NodeDbExtFlash::read_header_at_(uint32_t addr, Header *h) {
  return flash_read(this->dev_, addr, h, sizeof(*h)) == 0 && this->header_ok_(*h);
}

bool NodeDbExtFlash::read_header_(uint32_t block, Header *h) {
  return this->read_header_at_(this->block_addr_(block), h) && h->count <= this->max_records_;
}

// Look for a block written under a different block layout (node_db_size changed) that is newer than the
// current best one: after a layout change an old block can line up with the new grid by chance.
bool NodeDbExtFlash::scan_legacy_() {
  const uint32_t region_end = this->offset_ + this->size_;
  bool found = false;
  uint32_t best_addr = 0;
  Header best{};
  for (uint32_t addr = this->offset_; addr + sizeof(Header) <= region_end; addr += SECTOR_SIZE) {
    Header h;
    if (!this->read_header_at_(addr, &h))
      continue;
    if ((uint64_t) sizeof(Header) + (uint64_t) h.count * this->record_size_ > region_end - addr)
      continue;
    if (found && h.seq <= best.seq)
      continue;
    if (this->has_valid_ && h.seq <= this->valid_seq_)
      continue;
    if (!this->verify_data_(addr, h))
      continue;
    found = true;
    best = h;
    best_addr = addr;
  }
  if (!found)
    return false;
  const uint32_t kept = best.count < this->max_records_ ? best.count : this->max_records_;
  this->has_valid_ = true;
  this->legacy_ = true;
  this->valid_block_ = 0;
  this->valid_addr_ = best_addr;
  this->valid_seq_ = best.seq;
  this->valid_count_ = kept;
  const uint32_t used = sizeof(Header) + best.count * this->record_size_;
  this->legacy_end_ = best_addr + (used + SECTOR_SIZE - 1) / SECTOR_SIZE * SECTOR_SIZE;
  ESP_LOGW(TAG, "node DB layout changed (node_db_size), recovered %u of %u nodes", (unsigned) kept,
           (unsigned) best.count);
  return true;
}

bool NodeDbExtFlash::verify_data_(uint32_t addr, const Header &h) {
  uint8_t buf[64];
  uint32_t crc = 0;
  addr += sizeof(Header);
  uint32_t left = h.count * this->record_size_;
  while (left > 0) {
    const uint32_t n = left < sizeof(buf) ? left : sizeof(buf);
    if (flash_read(this->dev_, addr, buf, n) != 0)
      return false;
    crc = crc32_ieee_update(crc, buf, n);
    addr += n;
    left -= n;
  }
  return crc == h.data_crc;
}

bool NodeDbExtFlash::read_record(uint32_t index, void *out) {
  if (!this->ready_ || !this->has_valid_ || index >= this->valid_count_)
    return false;
  const uint32_t addr = this->valid_addr_ + sizeof(Header) + index * this->record_size_;
  return flash_read(this->dev_, addr, out, this->record_size_) == 0;
}

bool NodeDbExtFlash::begin_save() {
  if (!this->ready_ || this->saving_)
    return false;
  this->save_block_ = 0;
  if (this->has_valid_ && !this->legacy_) {
    this->save_block_ = (this->valid_block_ + 1) % this->block_count_;
  } else if (this->legacy_) {
    for (uint32_t b = 0; b < this->block_count_; b++) {
      const uint32_t start = this->block_addr_(b);
      if (start >= this->legacy_end_ || start + this->block_size_ <= this->valid_addr_) {
        this->save_block_ = b;
        break;
      }
    }
  }
  this->erase_pos_ = 0;
  this->write_count_ = 0;
  this->write_crc_ = 0;
  this->saving_ = true;
  return true;
}

bool NodeDbExtFlash::erase_step(bool *done) {
  *done = false;
  if (!this->saving_)
    return false;
  if (this->erase_pos_ >= this->block_size_) {
    *done = true;
    return true;
  }
  const int rc = flash_erase(this->dev_, this->block_addr_(this->save_block_) + this->erase_pos_, SECTOR_SIZE);
  if (rc != 0) {
    ESP_LOGE(TAG, "Erase of block %u failed: %d", (unsigned) this->save_block_, rc);
    this->saving_ = false;
    return false;
  }
  this->erase_pos_ += SECTOR_SIZE;
  *done = this->erase_pos_ >= this->block_size_;
  return true;
}

bool NodeDbExtFlash::write_record(const void *record) {
  if (!this->saving_ || this->erase_pos_ < this->block_size_ || this->write_count_ >= this->max_records_)
    return false;
  const uint32_t addr = this->block_addr_(this->save_block_) + sizeof(Header) + this->write_count_ * this->record_size_;
  const int rc = flash_write(this->dev_, addr, record, this->record_size_);
  if (rc != 0) {
    ESP_LOGE(TAG, "Write to block %u failed: %d", (unsigned) this->save_block_, rc);
    this->saving_ = false;
    return false;
  }
  this->write_crc_ = crc32_ieee_update(this->write_crc_, reinterpret_cast<const uint8_t *>(record), this->record_size_);
  this->write_count_++;
  return true;
}

bool NodeDbExtFlash::commit() {
  if (!this->saving_ || this->erase_pos_ < this->block_size_)
    return false;
  this->saving_ = false;
  Header h{};
  h.magic = MAGIC;
  h.version = VERSION;
  h.record_size = this->record_size_;
  h.seq = this->has_valid_ ? this->valid_seq_ + 1 : 1;
  h.count = this->write_count_;
  h.owner = this->owner_;
  h.data_crc = this->write_crc_;
  h.header_crc = header_crc(&h);
  int rc = flash_write(this->dev_, this->block_addr_(this->save_block_), &h, sizeof(h));
  if (rc != 0) {
    ESP_LOGE(TAG, "Header write to block %u failed: %d", (unsigned) this->save_block_, rc);
    return false;
  }
  // Read back and check the whole block before trusting it
  Header chk;
  if (!this->read_header_(this->save_block_, &chk) || chk.seq != h.seq ||
      !this->verify_data_(this->block_addr_(this->save_block_), chk)) {
    ESP_LOGE(TAG, "Verify of block %u failed", (unsigned) this->save_block_);
    return false;
  }
  this->has_valid_ = true;
  this->legacy_ = false;
  this->valid_block_ = this->save_block_;
  this->valid_addr_ = this->block_addr_(this->save_block_);
  this->valid_seq_ = h.seq;
  this->valid_count_ = h.count;
  return true;
}

}  // namespace meshtastic
}  // namespace esphome

#endif  // USE_MESHTASTIC_NODEDB_EXT_FLASH
