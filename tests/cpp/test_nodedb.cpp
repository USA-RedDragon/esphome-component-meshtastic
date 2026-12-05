#include "doctest.h"

#include "esphome/core/helpers.h"
#include "nodedb.h"

using esphome::meshtastic::NodeDb;

namespace {

struct HeapGuard {
  size_t saved = esphome::test::free_heap;
  ~HeapGuard() { esphome::test::free_heap = saved; }
};

meshtastic_NodeInfoLite *add(NodeDb &db, uint32_t num, uint32_t last_heard, bool favorite = false) {
  bool is_new = false;
  auto *n = db.get_or_create(num, &is_new);
  REQUIRE(n != nullptr);
  n->last_heard = last_heard;
  n->is_favorite = favorite;
  return n;
}

}  // namespace

TEST_CASE("nodedb starts empty and enabled by default") {
  NodeDb db;
  CHECK(db.size() == 0);
  CHECK(db.enabled());
  CHECK(db.max_nodes() == 80);
  CHECK(db.find(1) == nullptr);
}

TEST_CASE("nodedb with max_nodes 0 reports disabled") {
  NodeDb db;
  db.set_max_nodes(0);
  CHECK_FALSE(db.enabled());
}

TEST_CASE("get_or_create creates once and then returns the same record") {
  NodeDb db;
  bool is_new = false;
  auto *a = db.get_or_create(0xABCD, &is_new);
  REQUIRE(a != nullptr);
  CHECK(is_new);
  CHECK(a->num == 0xABCD);
  CHECK(db.size() == 1);

  auto *again = db.get_or_create(0xABCD, &is_new);
  CHECK_FALSE(is_new);
  CHECK(again == a);
  CHECK(db.size() == 1);
  CHECK(db.find(0xABCD) == a);
}

TEST_CASE("get_or_create accepts a null is_new") {
  NodeDb db;
  CHECK(db.get_or_create(5, nullptr) != nullptr);
  CHECK(db.get_or_create(5, nullptr) != nullptr);
  CHECK(db.size() == 1);
}

TEST_CASE("nodedb never grows past max_nodes and reuses the oldest slot") {
  NodeDb db;
  db.set_max_nodes(3);
  add(db, 1, 100);
  add(db, 2, 50);
  add(db, 3, 200);
  REQUIRE(db.size() == 3);

  bool is_new = false;
  auto *fresh = db.get_or_create(4, &is_new);
  REQUIRE(fresh != nullptr);
  CHECK(is_new);
  CHECK(fresh->num == 4);
  CHECK(fresh->last_heard == 0);
  CHECK(db.size() == 3);
  CHECK(db.find(2) == nullptr);
  CHECK(db.find(1) != nullptr);
  CHECK(db.find(3) != nullptr);
}

TEST_CASE("eviction prefers non-favorites over older favorites") {
  NodeDb db;
  db.set_max_nodes(3);
  add(db, 1, 10, true);
  add(db, 2, 500);
  add(db, 3, 300);
  db.get_or_create(4, nullptr);
  CHECK(db.size() == 3);
  CHECK(db.find(1) != nullptr);
  CHECK(db.find(2) != nullptr);
  CHECK(db.find(3) == nullptr);
  CHECK(db.find(4) != nullptr);
}

TEST_CASE("favorites survive any number of new nodes while a non-favorite slot exists") {
  NodeDb db;
  db.set_max_nodes(4);
  add(db, 1, 1, true);
  add(db, 2, 2, true);
  add(db, 3, 3, true);
  add(db, 100, 4);
  for (uint32_t n = 200; n < 260; n++)
    add(db, n, 1000 + n);
  CHECK(db.size() == 4);
  CHECK(db.find(1) != nullptr);
  CHECK(db.find(2) != nullptr);
  CHECK(db.find(3) != nullptr);
  CHECK(db.find(259) != nullptr);
}

TEST_CASE("when every entry is a favorite the oldest overall is replaced") {
  NodeDb db;
  db.set_max_nodes(2);
  add(db, 1, 90, true);
  add(db, 2, 20, true);
  db.get_or_create(3, nullptr);
  CHECK(db.size() == 2);
  CHECK(db.find(1) != nullptr);
  CHECK(db.find(2) == nullptr);
  CHECK(db.find(3) != nullptr);
}

TEST_CASE("eviction picks the least recently heard among equal candidates deterministically") {
  NodeDb db;
  db.set_max_nodes(3);
  add(db, 1, 7);
  add(db, 2, 7);
  add(db, 3, 7);
  db.get_or_create(4, nullptr);
  CHECK(db.find(1) == nullptr);
  CHECK(db.find(2) != nullptr);
  CHECK(db.find(3) != nullptr);
}

TEST_CASE("low free heap stops growth and evicts instead") {
  HeapGuard guard;
  NodeDb db;
  db.set_max_nodes(10);
  add(db, 1, 10);
  add(db, 2, 20);
  esphome::test::free_heap = 1024;
  db.get_or_create(3, nullptr);
  CHECK(db.size() == 2);
  CHECK(db.find(1) == nullptr);
  CHECK(db.find(3) != nullptr);
}

TEST_CASE("count_active counts nodes heard within the window") {
  NodeDb db;
  add(db, 1, 1000);
  add(db, 2, 900);
  add(db, 3, 100);
  add(db, 4, 0);
  CHECK(db.count_active(1000, 100) == 2);
  CHECK(db.count_active(1000, 900) == 3);
  CHECK(db.count_active(1000, 1000) == 4);
  CHECK(db.count_active(1000, 0) == 1);
}

TEST_CASE("count_active ignores nodes heard in the future") {
  NodeDb db;
  add(db, 1, 5000);
  CHECK(db.count_active(1000, 100) == 0);
}

TEST_CASE("count_neighbors counts zero-hop nodes with a known hop count") {
  NodeDb db;
  for (uint32_t num = 1; num <= 4; num++)
    add(db, num, 1);
  auto *a = db.find(1);
  auto *b = db.find(2);
  auto *c = db.find(3);
  a->has_hops_away = true;
  a->hops_away = 0;
  b->has_hops_away = true;
  b->hops_away = 2;
  c->has_hops_away = false;
  c->hops_away = 0;
  CHECK(db.count_neighbors() == 1);
}
