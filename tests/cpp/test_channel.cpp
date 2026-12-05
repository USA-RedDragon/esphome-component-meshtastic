#include "doctest.h"

#include <string>
#include <vector>

#include "channel.h"
#include "vectors.h"

using esphome::meshtastic::Channel;
using esphome::meshtastic::channel_hash;
using vectors::Bytes;

TEST_CASE("channel_hash of the default LongFast channel is 0x08") {
  CHECK(channel_hash("LongFast", vectors::DEFAULT_PSK) == 0x08);
  CHECK(vectors::LONGFAST_HASH == 0x08);
}

TEST_CASE("channel_hash is the xor of the name bytes and the key bytes") {
  CHECK(channel_hash("LongFast", {}) == vectors::LONGFAST_NAME_HASH);
  CHECK(channel_hash("", vectors::HASH_KEY) == vectors::KEY_ONLY_HASH);
  CHECK(channel_hash("", {}) == 0);
  CHECK(channel_hash("A", {0x41}) == 0);
  CHECK(channel_hash("AB", {}) == (0x41 ^ 0x42));
  CHECK(channel_hash("LongFast", vectors::HASH_KEY) == (vectors::LONGFAST_NAME_HASH ^ vectors::KEY_ONLY_HASH));
}

TEST_CASE("channel without a key passes data through unchanged") {
  Channel ch;
  ch.name = "Open";
  CHECK_FALSE(ch.has_crypto());
  const Bytes in = {1, 2, 3, 4, 5};
  Bytes out(in.size());
  CHECK(ch.crypt(0x1234, 0x5678, in.data(), in.size(), out.data()));
  CHECK(out == in);
}

TEST_CASE("channel crypt matches Meshtastic packets built independently") {
  for (const auto &p : vectors::CHANNEL_PACKETS) {
    CAPTURE(p.key.size());
    CAPTURE(p.plain.size());
    Channel ch;
    ch.key = p.key;
    CHECK(ch.has_crypto());

    Bytes cipher(p.plain.size());
    REQUIRE(ch.crypt(p.from, p.id, p.plain.data(), p.plain.size(), cipher.data()));
    CHECK(cipher == p.cipher);

    Bytes plain(p.cipher.size());
    REQUIRE(ch.crypt(p.from, p.id, p.cipher.data(), p.cipher.size(), plain.data()));
    CHECK(plain == p.plain);
  }
}

TEST_CASE("channel crypt nonce depends on both sender and packet id") {
  const auto &p = vectors::CHANNEL_PACKETS[0];
  Channel ch;
  ch.key = p.key;
  Bytes base(p.plain.size()), other_from(p.plain.size()), other_id(p.plain.size());
  REQUIRE(ch.crypt(p.from, p.id, p.plain.data(), p.plain.size(), base.data()));
  REQUIRE(ch.crypt(p.from + 1, p.id, p.plain.data(), p.plain.size(), other_from.data()));
  REQUIRE(ch.crypt(p.from, p.id + 1, p.plain.data(), p.plain.size(), other_id.data()));
  CHECK(base != other_from);
  CHECK(base != other_id);
  CHECK(other_from != other_id);
}

TEST_CASE("channel crypt in place") {
  const auto &p = vectors::CHANNEL_PACKETS[1];
  Channel ch;
  ch.key = p.key;
  Bytes buf = p.plain;
  REQUIRE(ch.crypt(p.from, p.id, buf.data(), buf.size(), buf.data()));
  CHECK(buf == p.cipher);
  REQUIRE(ch.crypt(p.from, p.id, buf.data(), buf.size(), buf.data()));
  CHECK(buf == p.plain);
}

TEST_CASE("channel crypt fails closed on an unsupported key length") {
  Channel ch;
  ch.key = Bytes(24, 0x33);
  const Bytes in(16, 0x44);
  Bytes out(16, 0);
  CHECK_FALSE(ch.crypt(1, 2, in.data(), in.size(), out.data()));
}
