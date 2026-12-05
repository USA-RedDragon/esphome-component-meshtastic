#include "doctest.h"

#include <cstring>
#include <vector>

#include "nodedb_ext_flash.h"
#include "zephyr/drivers/flash.h"
#include "zephyr/sys/crc.h"

using esphome::meshtastic::NodeDbExtFlash;
using Record = std::vector<uint8_t>;

namespace {

constexpr uint32_t OWNER = 0x00C0FFEE;
constexpr uint32_t RECORD_SIZE = 256;
constexpr uint32_t OFFSET = 0x10000;
constexpr uint32_t SECTOR = 4096;

uint32_t block_size_for(uint32_t max_records) {
  return (32 + RECORD_SIZE * max_records + SECTOR - 1) / SECTOR * SECTOR;
}

struct Flash {
  NodeDbExtFlash dev;

  Flash() { fake_flash::reset(); }

  bool open(uint32_t max_records, uint32_t blocks, uint32_t owner = OWNER, uint32_t record_size = RECORD_SIZE) {
    dev = NodeDbExtFlash();
    dev.configure(OFFSET, blocks * block_size_for(max_records));
    return dev.init(owner, record_size, max_records);
  }
};

std::vector<Record> make_records(uint32_t count, uint8_t seed) {
  std::vector<Record> out;
  for (uint32_t i = 0; i < count; i++) {
    Record r(RECORD_SIZE);
    for (uint32_t j = 0; j < RECORD_SIZE; j++)
      r[j] = (uint8_t) (seed + i * 13 + j * 3);
    out.push_back(r);
  }
  return out;
}

bool save(NodeDbExtFlash &dev, const std::vector<Record> &records) {
  if (!dev.begin_save())
    return false;
  bool done = false;
  while (!done) {
    if (!dev.erase_step(&done))
      return false;
  }
  for (const auto &r : records) {
    if (!dev.write_record(r.data()))
      return false;
  }
  return dev.commit();
}

std::vector<Record> load(NodeDbExtFlash &dev) {
  std::vector<Record> out;
  for (uint32_t i = 0; i < dev.stored_count(); i++) {
    Record r(RECORD_SIZE);
    REQUIRE(dev.read_record(i, r.data()));
    out.push_back(r);
  }
  return out;
}

std::vector<uint8_t> snapshot(uint32_t addr, uint32_t len) {
  return std::vector<uint8_t>(fake_flash::data.begin() + addr, fake_flash::data.begin() + addr + len);
}

}  // namespace

TEST_CASE("crc32_ieee stub matches the standard check value and chains") {
  const uint8_t msg[] = {'1', '2', '3', '4', '5', '6', '7', '8', '9'};
  CHECK(crc32_ieee(msg, sizeof(msg)) == 0xCBF43926u);
  CHECK(crc32_ieee_update(crc32_ieee_update(0, msg, 4), msg + 4, 5) == 0xCBF43926u);
}

TEST_CASE("fake flash refuses writes to bytes that are not erased") {
  fake_flash::reset();
  const uint8_t a[4] = {1, 2, 3, 4};
  CHECK(flash_write(nullptr, 0, a, 4) == 0);
  CHECK(flash_write(nullptr, 0, a, 4) != 0);
  CHECK(flash_erase(nullptr, 0, SECTOR) == 0);
  CHECK(flash_write(nullptr, 0, a, 4) == 0);
  CHECK(flash_write(nullptr, 2, a, 4) != 0);
  CHECK(flash_erase(nullptr, 1, SECTOR) != 0);
}

TEST_CASE("blank flash has nothing stored") {
  Flash f;
  REQUIRE(f.open(40, 4));
  CHECK(f.dev.ready());
  CHECK(f.dev.stored_count() == 0);
  CHECK(f.dev.current_seq() == 0);
  CHECK(f.dev.block_count() == 4);
  Record r(RECORD_SIZE);
  CHECK_FALSE(f.dev.read_record(0, r.data()));
}

TEST_CASE("save then load round trip, also from a fresh instance") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const auto recs = make_records(17, 1);
  REQUIRE(save(f.dev, recs));
  CHECK(f.dev.stored_count() == 17);
  CHECK(f.dev.current_seq() == 1);
  CHECK(load(f.dev) == recs);

  NodeDbExtFlash again;
  again.configure(OFFSET, 4 * block_size_for(40));
  REQUIRE(again.init(OWNER, RECORD_SIZE, 40));
  CHECK(again.stored_count() == 17);
  CHECK(again.current_seq() == 1);
  CHECK(load(again) == recs);
}

TEST_CASE("saving zero records and a full block both work") {
  Flash f;
  REQUIRE(f.open(40, 4));
  REQUIRE(save(f.dev, {}));
  CHECK(f.dev.stored_count() == 0);
  CHECK(f.dev.current_seq() == 1);
  const auto full = make_records(40, 9);
  REQUIRE(save(f.dev, full));
  CHECK(load(f.dev) == full);
}

TEST_CASE("saves rotate through the ring and wrap around") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const uint32_t expected_block[] = {0, 1, 2, 3, 0, 1};
  for (uint32_t i = 0; i < 6; i++) {
    const auto recs = make_records(5 + i, (uint8_t) (i * 40));
    REQUIRE(save(f.dev, recs));
    CHECK(f.dev.current_block() == expected_block[i]);
    CHECK(f.dev.current_seq() == i + 1);

    NodeDbExtFlash fresh;
    fresh.configure(OFFSET, 4 * block_size_for(40));
    REQUIRE(fresh.init(OWNER, RECORD_SIZE, 40));
    CHECK(fresh.current_block() == expected_block[i]);
    CHECK(load(fresh) == recs);
  }
}

TEST_CASE("each save erases only its own target block") {
  Flash f;
  REQUIRE(f.open(40, 4));
  REQUIRE(save(f.dev, make_records(3, 1)));
  const unsigned before = fake_flash::erase_count;
  REQUIRE(save(f.dev, make_records(3, 2)));
  CHECK(fake_flash::erase_count - before == block_size_for(40) / SECTOR);
}

TEST_CASE("an interrupted save (erased, not committed) keeps the previous copy") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const auto old_recs = make_records(12, 3);
  REQUIRE(save(f.dev, old_recs));

  REQUIRE(f.dev.begin_save());
  bool done = false;
  while (!done)
    REQUIRE(f.dev.erase_step(&done));
  const auto partial = make_records(5, 77);
  for (const auto &r : partial)
    REQUIRE(f.dev.write_record(r.data()));

  NodeDbExtFlash rebooted;
  rebooted.configure(OFFSET, 4 * block_size_for(40));
  REQUIRE(rebooted.init(OWNER, RECORD_SIZE, 40));
  CHECK(rebooted.current_seq() == 1);
  CHECK(load(rebooted) == old_recs);
}

TEST_CASE("an interrupted save in the middle of the erase keeps the previous copy") {
  Flash f;
  REQUIRE(f.open(20, 4));
  const auto old_recs = make_records(20, 5);
  REQUIRE(save(f.dev, old_recs));
  REQUIRE(f.dev.begin_save());
  bool done = false;
  REQUIRE(f.dev.erase_step(&done));

  NodeDbExtFlash rebooted;
  rebooted.configure(OFFSET, 4 * block_size_for(20));
  REQUIRE(rebooted.init(OWNER, RECORD_SIZE, 20));
  CHECK(load(rebooted) == old_recs);
}

TEST_CASE("no header is written before commit") {
  Flash f;
  REQUIRE(f.open(40, 4));
  REQUIRE(f.dev.begin_save());
  bool done = false;
  while (!done)
    REQUIRE(f.dev.erase_step(&done));
  for (const auto &r : make_records(4, 1))
    REQUIRE(f.dev.write_record(r.data()));
  for (uint32_t i = 0; i < 32; i++)
    CHECK(fake_flash::data[OFFSET + i] == 0xFF);
  REQUIRE(f.dev.commit());
  CHECK(fake_flash::data[OFFSET] != 0xFF);
}

TEST_CASE("an aborted save can be restarted and the old copy stays valid until commit") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const auto first = make_records(6, 1);
  REQUIRE(save(f.dev, first));
  REQUIRE(f.dev.begin_save());
  CHECK(f.dev.saving());
  f.dev.abort_save();
  CHECK_FALSE(f.dev.saving());
  CHECK(load(f.dev) == first);
  const auto second = make_records(7, 2);
  REQUIRE(save(f.dev, second));
  CHECK(load(f.dev) == second);
  CHECK(f.dev.current_seq() == 2);
}

TEST_CASE("a corrupted newest block falls back to the older one") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const auto older = make_records(8, 1);
  const auto newer = make_records(9, 2);
  REQUIRE(save(f.dev, older));
  REQUIRE(save(f.dev, newer));
  REQUIRE(f.dev.current_block() == 1);

  fake_flash::data[OFFSET + block_size_for(40) + 32 + 100] ^= 0x01;

  NodeDbExtFlash rebooted;
  rebooted.configure(OFFSET, 4 * block_size_for(40));
  REQUIRE(rebooted.init(OWNER, RECORD_SIZE, 40));
  CHECK(rebooted.current_seq() == 1);
  CHECK(rebooted.current_block() == 0);
  CHECK(load(rebooted) == older);
}

TEST_CASE("a corrupted newest header falls back to the older block") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const auto older = make_records(8, 1);
  REQUIRE(save(f.dev, older));
  REQUIRE(save(f.dev, make_records(9, 2)));
  fake_flash::data[OFFSET + block_size_for(40) + 14] ^= 0x40;

  NodeDbExtFlash rebooted;
  rebooted.configure(OFFSET, 4 * block_size_for(40));
  REQUIRE(rebooted.init(OWNER, RECORD_SIZE, 40));
  CHECK(load(rebooted) == older);
}

TEST_CASE("when every block is corrupted nothing is loaded") {
  Flash f;
  REQUIRE(f.open(40, 4));
  REQUIRE(save(f.dev, make_records(8, 1)));
  fake_flash::data[OFFSET + 32 + 5] ^= 0x01;

  NodeDbExtFlash rebooted;
  rebooted.configure(OFFSET, 4 * block_size_for(40));
  REQUIRE(rebooted.init(OWNER, RECORD_SIZE, 40));
  CHECK(rebooted.stored_count() == 0);
}

TEST_CASE("data saved under another owner is ignored") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const auto recs = make_records(10, 1);
  REQUIRE(save(f.dev, recs));

  NodeDbExtFlash other;
  other.configure(OFFSET, 4 * block_size_for(40));
  REQUIRE(other.init(OWNER + 1, RECORD_SIZE, 40));
  CHECK(other.stored_count() == 0);

  NodeDbExtFlash same;
  same.configure(OFFSET, 4 * block_size_for(40));
  REQUIRE(same.init(OWNER, RECORD_SIZE, 40));
  CHECK(load(same) == recs);
}

TEST_CASE("data saved with another record size is ignored") {
  Flash f;
  REQUIRE(f.open(40, 4));
  REQUIRE(save(f.dev, make_records(10, 1)));
  NodeDbExtFlash other;
  other.configure(OFFSET, 4 * block_size_for(40));
  REQUIRE(other.init(OWNER, RECORD_SIZE + 4, 40));
  CHECK(other.stored_count() == 0);
}

TEST_CASE("shrinking node_db_size from 40 to 20 keeps the first 20 records of the newest copy") {
  Flash f;
  REQUIRE(f.open(40, 8));
  const auto older = make_records(40, 1);
  const auto newer = make_records(40, 2);
  REQUIRE(save(f.dev, older));
  REQUIRE(save(f.dev, newer));
  REQUIRE(block_size_for(20) != block_size_for(40));

  NodeDbExtFlash shrunk;
  shrunk.configure(OFFSET, 12 * block_size_for(20));
  REQUIRE(shrunk.init(OWNER, RECORD_SIZE, 20));
  REQUIRE(shrunk.stored_count() == 20);
  CHECK(load(shrunk) == std::vector<Record>(newer.begin(), newer.begin() + 20));
}

TEST_CASE("growing node_db_size from 20 to 40 keeps every record of the newest copy") {
  Flash f;
  REQUIRE(f.open(20, 8));
  const auto recs = make_records(20, 4);
  REQUIRE(save(f.dev, make_records(20, 1)));
  REQUIRE(save(f.dev, make_records(20, 2)));
  REQUIRE(save(f.dev, recs));
  REQUIRE(f.dev.current_block() == 2);

  NodeDbExtFlash grown;
  grown.configure(OFFSET, 8 * block_size_for(20));
  REQUIRE(grown.init(OWNER, RECORD_SIZE, 40));
  REQUIRE(grown.stored_count() == 20);
  CHECK(load(grown) == recs);
  CHECK(grown.current_seq() == 3);
}

TEST_CASE("growing with the newest block aligned to the new layout loads it directly") {
  Flash f;
  REQUIRE(f.open(20, 8));
  const auto recs = make_records(15, 6);
  REQUIRE(save(f.dev, recs));

  NodeDbExtFlash grown;
  grown.configure(OFFSET, 8 * block_size_for(20));
  REQUIRE(grown.init(OWNER, RECORD_SIZE, 40));
  CHECK(load(grown) == recs);
}

TEST_CASE("a layout change does not overwrite the old copy before the new commit") {
  Flash f;
  REQUIRE(f.open(20, 8));
  const auto recs = make_records(20, 4);
  REQUIRE(save(f.dev, make_records(20, 1)));
  REQUIRE(save(f.dev, make_records(20, 2)));
  REQUIRE(save(f.dev, recs));
  const uint32_t old_addr = OFFSET + 2 * block_size_for(20);
  const auto old_copy = snapshot(old_addr, block_size_for(20));

  NodeDbExtFlash grown;
  grown.configure(OFFSET, 8 * block_size_for(20));
  REQUIRE(grown.init(OWNER, RECORD_SIZE, 40));
  REQUIRE(grown.stored_count() == 20);

  REQUIRE(grown.begin_save());
  bool done = false;
  while (!done)
    REQUIRE(grown.erase_step(&done));
  const auto fresh = make_records(25, 50);
  for (const auto &r : fresh)
    REQUIRE(grown.write_record(r.data()));
  CHECK(snapshot(old_addr, block_size_for(20)) == old_copy);

  NodeDbExtFlash rebooted;
  rebooted.configure(OFFSET, 8 * block_size_for(20));
  REQUIRE(rebooted.init(OWNER, RECORD_SIZE, 40));
  CHECK(load(rebooted) == recs);

  REQUIRE(grown.commit());
  NodeDbExtFlash after;
  after.configure(OFFSET, 8 * block_size_for(20));
  REQUIRE(after.init(OWNER, RECORD_SIZE, 40));
  CHECK(after.current_seq() == 4);
  CHECK(load(after) == fresh);
}

TEST_CASE("shrinking does not overwrite the old copy before the new commit") {
  Flash f;
  REQUIRE(f.open(40, 8));
  const auto recs = make_records(40, 8);
  REQUIRE(save(f.dev, make_records(40, 1)));
  REQUIRE(save(f.dev, recs));
  const uint32_t old_addr = OFFSET + block_size_for(40);
  const auto old_copy = snapshot(old_addr, block_size_for(40));

  NodeDbExtFlash shrunk;
  shrunk.configure(OFFSET, 12 * block_size_for(20));
  REQUIRE(shrunk.init(OWNER, RECORD_SIZE, 20));
  REQUIRE(shrunk.stored_count() == 20);
  REQUIRE(shrunk.begin_save());
  bool done = false;
  while (!done)
    REQUIRE(shrunk.erase_step(&done));
  for (const auto &r : make_records(20, 99))
    REQUIRE(shrunk.write_record(r.data()));
  CHECK(snapshot(old_addr, block_size_for(40)) == old_copy);

  REQUIRE(shrunk.commit());
  CHECK(shrunk.current_seq() == 3);
  CHECK(load(shrunk) == make_records(20, 99));
}

TEST_CASE("init rejects unusable configurations") {
  fake_flash::reset();
  NodeDbExtFlash dev;
  const uint32_t two_blocks = 2 * block_size_for(40);

  dev.configure(OFFSET + 4, two_blocks);
  CHECK_FALSE(dev.init(OWNER, RECORD_SIZE, 40));
  CHECK_FALSE(dev.ready());

  dev.configure(OFFSET, two_blocks + 100);
  CHECK_FALSE(dev.init(OWNER, RECORD_SIZE, 40));

  dev.configure(0x1FC000, two_blocks);
  CHECK_FALSE(dev.init(OWNER, RECORD_SIZE, 40));

  dev.configure(OFFSET, two_blocks);
  CHECK_FALSE(dev.init(OWNER, 250, 40));
  CHECK_FALSE(dev.init(OWNER, RECORD_SIZE, 0));

  dev.configure(OFFSET, block_size_for(40));
  CHECK_FALSE(dev.init(OWNER, RECORD_SIZE, 40));

  dev.configure(OFFSET, two_blocks);
  CHECK(dev.init(OWNER, RECORD_SIZE, 40));
}

TEST_CASE("the save sequence enforces its order") {
  Flash f;
  NodeDbExtFlash &dev = f.dev;
  CHECK_FALSE(dev.begin_save());
  REQUIRE(f.open(40, 4));
  const Record rec(RECORD_SIZE, 0x11);
  bool done = false;

  CHECK_FALSE(dev.erase_step(&done));
  CHECK_FALSE(dev.write_record(rec.data()));
  CHECK_FALSE(dev.commit());

  REQUIRE(dev.begin_save());
  CHECK_FALSE(dev.begin_save());
  CHECK_FALSE(dev.write_record(rec.data()));
  CHECK_FALSE(dev.commit());
  while (!done)
    REQUIRE(dev.erase_step(&done));
  for (uint32_t i = 0; i < 40; i++)
    REQUIRE(dev.write_record(rec.data()));
  CHECK_FALSE(dev.write_record(rec.data()));
  CHECK(dev.commit());
  CHECK_FALSE(dev.commit());
}

TEST_CASE("an erase failure stops the save and keeps the previous copy") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const auto recs = make_records(5, 1);
  REQUIRE(save(f.dev, recs));
  REQUIRE(f.dev.begin_save());
  fake_flash::fail_erase = true;
  bool done = false;
  CHECK_FALSE(f.dev.erase_step(&done));
  CHECK_FALSE(done);
  CHECK_FALSE(f.dev.saving());
  fake_flash::fail_erase = false;
  CHECK(load(f.dev) == recs);
}

TEST_CASE("a write failure stops the save and keeps the previous copy") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const auto recs = make_records(5, 1);
  REQUIRE(save(f.dev, recs));
  REQUIRE(f.dev.begin_save());
  bool done = false;
  while (!done)
    REQUIRE(f.dev.erase_step(&done));
  fake_flash::fail_write = true;
  CHECK_FALSE(f.dev.write_record(recs[0].data()));
  CHECK_FALSE(f.dev.saving());
  fake_flash::fail_write = false;

  NodeDbExtFlash rebooted;
  rebooted.configure(OFFSET, 4 * block_size_for(40));
  REQUIRE(rebooted.init(OWNER, RECORD_SIZE, 40));
  CHECK(load(rebooted) == recs);
}

TEST_CASE("a failed header write at commit keeps the previous copy") {
  Flash f;
  REQUIRE(f.open(40, 4));
  const auto recs = make_records(5, 1);
  REQUIRE(save(f.dev, recs));
  REQUIRE(f.dev.begin_save());
  bool done = false;
  while (!done)
    REQUIRE(f.dev.erase_step(&done));
  for (const auto &r : make_records(6, 9))
    REQUIRE(f.dev.write_record(r.data()));
  fake_flash::fail_write = true;
  CHECK_FALSE(f.dev.commit());
  fake_flash::fail_write = false;
  CHECK(f.dev.current_seq() == 1);
  CHECK(load(f.dev) == recs);
}

TEST_CASE("read_record rejects an index past the stored count") {
  Flash f;
  REQUIRE(f.open(40, 4));
  REQUIRE(save(f.dev, make_records(3, 1)));
  Record r(RECORD_SIZE);
  CHECK(f.dev.read_record(2, r.data()));
  CHECK_FALSE(f.dev.read_record(3, r.data()));
}
