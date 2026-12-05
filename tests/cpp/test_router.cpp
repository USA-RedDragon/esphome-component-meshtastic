#include "doctest.h"

#include "esphome/core/helpers.h"
#include "mesh.pb.h"
#include "router.h"

using esphome::meshtastic::PacketDedup;
using esphome::meshtastic::rebroadcast_delay_ms;
using esphome::meshtastic::role_rebroadcasts;

namespace {
constexpr uint32_t TTL_MS = 5 * 60 * 1000;
}

TEST_CASE("first sighting is not a duplicate, second is") {
  PacketDedup d;
  CHECK_FALSE(d.is_duplicate(1, 100, 0));
  CHECK(d.is_duplicate(1, 100, 1));
  CHECK(d.is_duplicate(1, 100, 1000));
}

TEST_CASE("sender and id both identify a packet") {
  PacketDedup d;
  CHECK_FALSE(d.is_duplicate(1, 100, 0));
  CHECK_FALSE(d.is_duplicate(2, 100, 0));
  CHECK_FALSE(d.is_duplicate(1, 101, 0));
  CHECK(d.is_duplicate(2, 100, 0));
  CHECK(d.is_duplicate(1, 101, 0));
}

TEST_CASE("duplicates expire after the five minute TTL") {
  PacketDedup d;
  CHECK_FALSE(d.is_duplicate(1, 1, 1000));
  CHECK(d.is_duplicate(1, 1, 1000 + TTL_MS - 1));
  CHECK_FALSE(d.is_duplicate(1, 1, 1000 + TTL_MS));
  CHECK(d.is_duplicate(1, 1, 1000 + TTL_MS + 1));
}

TEST_CASE("a duplicate does not extend the TTL") {
  PacketDedup d;
  CHECK_FALSE(d.is_duplicate(1, 1, 0));
  CHECK(d.is_duplicate(1, 1, TTL_MS - 10));
  CHECK_FALSE(d.is_duplicate(1, 1, TTL_MS));
}

TEST_CASE("TTL survives the millisecond counter wrapping") {
  PacketDedup d;
  const uint32_t start = UINT32_MAX - 1000;
  CHECK_FALSE(d.is_duplicate(9, 9, start));
  CHECK(d.is_duplicate(9, 9, start + 2000));
  CHECK_FALSE(d.is_duplicate(9, 9, start + TTL_MS));
}

TEST_CASE("the table remembers the 32 most recent packets") {
  PacketDedup d;
  for (uint32_t id = 0; id < 32; id++)
    CHECK_FALSE(d.is_duplicate(7, id, 0));
  for (uint32_t id = 0; id < 32; id++)
    CHECK(d.is_duplicate(7, id, 1));

  CHECK_FALSE(d.is_duplicate(7, 1000, 2));
  CHECK_FALSE(d.is_duplicate(7, 0, 3));
  CHECK(d.is_duplicate(7, 1000, 4));
}

TEST_CASE("node and packet id zero are tracked like any other") {
  PacketDedup d;
  CHECK_FALSE(d.is_duplicate(0, 0, 0));
  CHECK(d.is_duplicate(0, 0, 1));
}

TEST_CASE("only mute, sensor and tracker roles stay silent") {
  CHECK_FALSE(role_rebroadcasts(meshtastic_Config_DeviceConfig_Role_CLIENT_MUTE));
  CHECK_FALSE(role_rebroadcasts(meshtastic_Config_DeviceConfig_Role_SENSOR));
  CHECK_FALSE(role_rebroadcasts(meshtastic_Config_DeviceConfig_Role_TRACKER));
  CHECK(role_rebroadcasts(meshtastic_Config_DeviceConfig_Role_CLIENT));
  CHECK(role_rebroadcasts(meshtastic_Config_DeviceConfig_Role_ROUTER));
  CHECK(role_rebroadcasts(meshtastic_Config_DeviceConfig_Role_ROUTER_LATE));
  CHECK(role_rebroadcasts(meshtastic_Config_DeviceConfig_Role_CLIENT_BASE));
}

TEST_CASE("rebroadcast delay is tiered by role") {
  struct RandomGuard {
    ~RandomGuard() { esphome::test::random_value = 0; }
  } guard;

  esphome::test::random_value = 0;
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_ROUTER, 0.0f) == 0);
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_ROUTER_LATE, 0.0f) == 300);
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_CLIENT, 0.0f) == 100);

  esphome::test::random_value = 0xFFFFFFFF;
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_ROUTER, 0.0f) == 0xFFFFFFFFu % 100);
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_ROUTER_LATE, 0.0f) == 300 + 0xFFFFFFFFu % 200);
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_CLIENT, 0.0f) == 100 + 0xFFFFFFFFu % 300);
}

TEST_CASE("a strong signal adds 100 ms to the backoff") {
  struct RandomGuard {
    ~RandomGuard() { esphome::test::random_value = 0; }
  } guard;
  esphome::test::random_value = 0;
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_CLIENT, 5.0f) == 100);
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_CLIENT, 5.1f) == 200);
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_ROUTER, 12.0f) == 100);
  CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_CLIENT, -10.0f) == 100);
}

TEST_CASE("rebroadcast delay stays inside its role window for many random values") {
  struct RandomGuard {
    ~RandomGuard() { esphome::test::random_value = 0; }
  } guard;
  for (uint32_t r = 0; r < 5000; r += 7) {
    esphome::test::random_value = r * 1234567u;
    CHECK(rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_ROUTER, 0.0f) < 100);
    const uint32_t late = rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_ROUTER_LATE, 0.0f);
    CHECK(late >= 300);
    CHECK(late < 500);
    const uint32_t client = rebroadcast_delay_ms(meshtastic_Config_DeviceConfig_Role_CLIENT, 0.0f);
    CHECK(client >= 100);
    CHECK(client < 400);
  }
}
