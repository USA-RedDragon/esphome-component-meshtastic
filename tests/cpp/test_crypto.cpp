#include "doctest.h"

#include <cstdio>
#include <cstring>
#include <vector>

#include "crypto.h"
#include "vectors.h"

#if __has_include("mbedtls/build_info.h")
#include "mbedtls/build_info.h"
#elif __has_include("mbedtls/version.h")
#include "mbedtls/version.h"
#endif

using esphome::meshtastic::aes_ccm_decrypt;
using esphome::meshtastic::aes_ccm_encrypt;
using esphome::meshtastic::aes_ctr;
using esphome::meshtastic::sha256_hash;
using esphome::meshtastic::x25519_shared;
using vectors::Bytes;

namespace {

struct BackendBanner {
  BackendBanner() {
#ifdef MESHTASTIC_CRYPTO_PSA
    const char *name = "PSA";
#else
    const char *name = "legacy mbedtls";
#endif
#ifdef MBEDTLS_VERSION_STRING
    fprintf(stderr, "crypto backend: %s, Mbed TLS %s\n", name, MBEDTLS_VERSION_STRING);
#else
    fprintf(stderr, "crypto backend: %s\n", name);
#endif
  }
} banner;

Bytes ctr_once(const Bytes &key, const Bytes &iv, const Bytes &in) {
  Bytes out(in.size());
  REQUIRE(aes_ctr(key.data(), key.size(), iv.data(), in.data(), out.data(), in.size()));
  return out;
}

}  // namespace

TEST_CASE("aes_ctr matches NIST SP 800-38A F.5.1") {
  const auto &v = vectors::NIST_CTR_AES128;
  CHECK(ctr_once(v.key, v.iv, v.plain) == v.cipher);
}

TEST_CASE("aes_ctr known answers for AES-128 and AES-256") {
  for (const auto &v : vectors::CTR) {
    CAPTURE(v.key.size());
    CAPTURE(v.plain.size());
    CHECK(ctr_once(v.key, v.iv, v.plain) == v.cipher);
    CHECK(ctr_once(v.key, v.iv, v.cipher) == v.plain);
  }
}

TEST_CASE("aes_ctr in place gives the same result as out of place") {
  for (const auto &v : vectors::CTR) {
    CAPTURE(v.key.size());
    CAPTURE(v.plain.size());
    Bytes buf = v.plain;
    REQUIRE(aes_ctr(v.key.data(), v.key.size(), v.iv.data(), buf.data(), buf.data(), buf.size()));
    CHECK(buf == v.cipher);
  }
}

TEST_CASE("aes_ctr in place beyond the 64 byte chunk size") {
  for (const auto &v : vectors::CTR) {
    if (v.plain.size() <= 64)
      continue;
    CAPTURE(v.plain.size());
    Bytes buf = v.cipher;
    REQUIRE(aes_ctr(v.key.data(), v.key.size(), v.iv.data(), buf.data(), buf.data(), buf.size()));
    CHECK(buf == v.plain);
  }
}

TEST_CASE("aes_ctr does not touch bytes past len and does not modify the iv") {
  const auto &v = vectors::CTR.back();
  Bytes iv = v.iv;
  Bytes out(v.plain.size() + 32, 0xEE);
  REQUIRE(aes_ctr(v.key.data(), v.key.size(), iv.data(), v.plain.data(), out.data(), v.plain.size()));
  CHECK(Bytes(out.begin(), out.begin() + v.plain.size()) == v.cipher);
  for (size_t i = v.plain.size(); i < out.size(); i++)
    CHECK(out[i] == 0xEE);
  CHECK(iv == v.iv);
}

TEST_CASE("aes_ctr rejects key lengths other than 16 and 32") {
  const Bytes key(32, 0x42);
  const Bytes iv(16, 0);
  const Bytes in(20, 0x11);
  Bytes out(20);
  for (size_t bad : {size_t{0}, size_t{8}, size_t{15}, size_t{24}, size_t{31}, size_t{33}, size_t{64}}) {
    CAPTURE(bad);
    CHECK_FALSE(aes_ctr(key.data(), bad, iv.data(), in.data(), out.data(), in.size()));
  }
}

TEST_CASE("aes_ccm_encrypt known answers (AES-256, 13 byte nonce, 8 byte tag)") {
  for (const auto &v : vectors::CCM) {
    CAPTURE(v.plain.size());
    Bytes cipher(v.plain.size());
    Bytes tag(8);
    REQUIRE(aes_ccm_encrypt(v.key.data(), v.nonce.data(), v.nonce.size(), v.plain.data(), v.plain.size(), cipher.data(),
                            tag.data(), tag.size()));
    CHECK(cipher == v.cipher);
    CHECK(tag == v.tag);
  }
}

TEST_CASE("aes_ccm_decrypt known answers") {
  for (const auto &v : vectors::CCM) {
    CAPTURE(v.plain.size());
    Bytes plain(v.cipher.size());
    CHECK(aes_ccm_decrypt(v.key.data(), v.nonce.data(), v.nonce.size(), v.cipher.data(), v.cipher.size(), v.tag.data(),
                          v.tag.size(), plain.data()));
    CHECK(plain == v.plain);
  }
}

TEST_CASE("aes_ccm_decrypt rejects tampering") {
  for (const auto &v : vectors::CCM) {
    CAPTURE(v.plain.size());
    Bytes plain(v.cipher.size());

    Bytes bad_tag = v.tag;
    bad_tag[0] ^= 0x01;
    CHECK_FALSE(aes_ccm_decrypt(v.key.data(), v.nonce.data(), v.nonce.size(), v.cipher.data(), v.cipher.size(),
                                bad_tag.data(), bad_tag.size(), plain.data()));

    bad_tag = v.tag;
    bad_tag[7] ^= 0x80;
    CHECK_FALSE(aes_ccm_decrypt(v.key.data(), v.nonce.data(), v.nonce.size(), v.cipher.data(), v.cipher.size(),
                                bad_tag.data(), bad_tag.size(), plain.data()));

    if (!v.cipher.empty()) {
      Bytes bad_cipher = v.cipher;
      bad_cipher[bad_cipher.size() / 2] ^= 0x10;
      CHECK_FALSE(aes_ccm_decrypt(v.key.data(), v.nonce.data(), v.nonce.size(), bad_cipher.data(), bad_cipher.size(),
                                  v.tag.data(), v.tag.size(), plain.data()));
    }

    Bytes bad_nonce = v.nonce;
    bad_nonce[12] ^= 0x01;
    CHECK_FALSE(aes_ccm_decrypt(v.key.data(), bad_nonce.data(), bad_nonce.size(), v.cipher.data(), v.cipher.size(),
                                v.tag.data(), v.tag.size(), plain.data()));

    Bytes bad_key = v.key;
    bad_key[31] ^= 0x01;
    CHECK_FALSE(aes_ccm_decrypt(bad_key.data(), v.nonce.data(), v.nonce.size(), v.cipher.data(), v.cipher.size(),
                                v.tag.data(), v.tag.size(), plain.data()));
  }
}

TEST_CASE("aes_ccm round trip with a fresh key") {
  const Bytes key(32, 0x5A);
  const Bytes nonce(13, 0x07);
  const Bytes plain = {'m', 'e', 's', 'h', 0x00, 0xFF, 0x80};
  Bytes cipher(plain.size());
  Bytes tag(8);
  REQUIRE(aes_ccm_encrypt(key.data(), nonce.data(), nonce.size(), plain.data(), plain.size(), cipher.data(), tag.data(),
                          tag.size()));
  CHECK(cipher != plain);
  Bytes back(plain.size());
  REQUIRE(aes_ccm_decrypt(key.data(), nonce.data(), nonce.size(), cipher.data(), cipher.size(), tag.data(), tag.size(),
                          back.data()));
  CHECK(back == plain);
}

TEST_CASE("x25519_shared reproduces known shared secrets, both directions") {
  for (const auto &v : vectors::X25519) {
    Bytes ab(32), ba(32);
    REQUIRE(x25519_shared(v.priv_a.data(), v.pub_b.data(), ab.data()));
    REQUIRE(x25519_shared(v.priv_b.data(), v.pub_a.data(), ba.data()));
    CHECK(ab == v.shared);
    CHECK(ba == v.shared);
  }
}

TEST_CASE("x25519_shared with the base point derives the public key from the private key") {
  for (const auto &v : vectors::X25519) {
    Bytes pub(32);
    REQUIRE(x25519_shared(v.priv_a.data(), vectors::X25519_BASEPOINT.data(), pub.data()));
    CHECK(pub == v.pub_a);
    REQUIRE(x25519_shared(v.priv_b.data(), vectors::X25519_BASEPOINT.data(), pub.data()));
    CHECK(pub == v.pub_b);
  }
}

TEST_CASE("x25519_shared clamps the private key and does not modify it") {
  const auto &v = vectors::X25519[1];
  Bytes priv = v.priv_a;
  Bytes out(32);
  REQUIRE(x25519_shared(priv.data(), v.pub_b.data(), out.data()));
  CHECK(priv == v.priv_a);

  Bytes clamped = v.priv_a;
  clamped[0] &= 248;
  clamped[31] &= 127;
  clamped[31] |= 64;
  Bytes out_clamped(32);
  REQUIRE(x25519_shared(clamped.data(), v.pub_b.data(), out_clamped.data()));
  CHECK(out == out_clamped);
}

TEST_CASE("x25519_shared does not report success for the all-zero point") {
  const Bytes zero_pub(32, 0);
  const auto &v = vectors::X25519[0];
  Bytes out(32, 0xCC);
  bool ok = x25519_shared(v.priv_a.data(), zero_pub.data(), out.data());
  bool all_zero = true;
  for (uint8_t b : out)
    all_zero = all_zero && b == 0;
  CHECK_FALSE((ok && all_zero));
}

TEST_CASE("sha256_hash known answers") {
  for (const auto &v : vectors::SHA256) {
    CAPTURE(v.data.size());
    Bytes out(32);
    const uint8_t dummy = 0;
    REQUIRE(sha256_hash(v.data.empty() ? &dummy : v.data.data(), v.data.size(), out.data()));
    CHECK(out == v.digest);
  }
}
