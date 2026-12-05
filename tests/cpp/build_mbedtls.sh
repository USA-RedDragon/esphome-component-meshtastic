#!/bin/sh
# Build a pinned Mbed TLS release from source into a prefix.
# Usage: build_mbedtls.sh VERSION SHA256 PREFIX
# Used by CI because Ubuntu 24.04 only packages Mbed TLS 2.28, whose API differs from the 3.x / 4.x
# releases the component runs against (ESP-IDF 5 uses 3.x, Zephyr and the PSA backend use PSA).
set -eu

version=$1
sha256=$2
prefix=$3

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

archive="$work/mbedtls-$version.tar.bz2"
curl -fsSL -o "$archive" "https://github.com/Mbed-TLS/mbedtls/releases/download/mbedtls-$version/mbedtls-$version.tar.bz2"
echo "$sha256  $archive" | sha256sum -c -
tar -xjf "$archive" -C "$work"

cmake -S "$work/mbedtls-$version" -B "$work/build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$prefix" \
  -DENABLE_PROGRAMS=OFF \
  -DENABLE_TESTING=OFF \
  -DUSE_SHARED_MBEDTLS_LIBRARY=OFF
cmake --build "$work/build" --parallel
cmake --install "$work/build"
