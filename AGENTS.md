# AGENTS.md

Instructions for AI coding agents (and people) working on this repository. Read it before you change code or open a pull request.

## Project

An ESPHome external component that puts ESP32, ESP8266 and nRF52 boards with SX126x or SX127x LoRa radios on a Meshtastic mesh.

- `components/meshtastic/__init__.py`: config schema, validation and code generation.
- `components/meshtastic/*.cpp`, `*.h`: the runtime (radio I/O, routing, crypto, node DB, automations).
- `components/meshtastic/{sensor,text_sensor,packet_transport}/`: sub-platforms.
- `example.yaml`: the user documentation. Every option is shown there with a comment.
- `tests/components/meshtastic/`: the configs CI validates and compiles (`common.yaml` plus one `test.<target>.yaml` per target).
- `meshtastic-protobufs/`: git submodule with the upstream `.proto` files.

## Generated and vendored files: do not edit by hand

- `*.pb.c`, `*.pb.cpp`, `*.pb.h`, `enum_names.*`, `_enums.py`: generated. Change them only with `make gen` (needs `protoc` and `protoc-gen-nanopb`, and the submodule checked out).
- `pb.h`, `pb_common.*`, `pb_encode.*`, `pb_decode.*`, `NANOPB_LICENSE.txt`: the vendored nanopb runtime (0.4.9.1). Do not add nanopb back through `cg.add_library`; ESPHome's ESP8266 toolchain rejects its manifest.

## Setup

Use the ESPHome version CI uses: `ESPHOME_VERSION` in `.github/workflows/ci.yaml`. Use the lint tool versions CI pins in the same file.

```sh
git submodule update --init
python3 -m venv .venv && . .venv/bin/activate
pip install "esphome==<ESPHOME_VERSION from ci.yaml>" "ruff==<pinned>" "clang-format==<pinned>"
```

## Checks: run all of them before every push

CI runs these on every pull request. Pull requests from forks need a maintainer to approve each CI run, so a failure costs a round trip. Run them locally first.

```sh
make lint            # clang-format --dry-run --Werror, ruff format --check, ruff check
make format          # fixes what make lint reports

# validate every test config
for f in tests/components/meshtastic/test.*.yaml; do esphome config "$f" > /dev/null || echo "FAIL $f"; done

# compile every target CI compiles
for t in esp32-s3-idf esp32-arduino esp8266-arduino nrf52-xiao; do
  esphome compile "tests/components/meshtastic/test.$t.yaml" || echo "FAIL $t"
done
```

Validate `example.yaml` the way the `validate` job in `.github/workflows/ci.yaml` does (it points the external component at `components/` and writes a throwaway `secrets.yaml`; both files are gitignored).

```sh
make test       # test-cpp + test-py
make test-cpp   # host-side C++ unit tests (doctest) for crypto, channel, node DB, router, external flash
make test-py    # pytest for the config validators in __init__.py
```

The C++ tests compile the real component sources against small stubs of the ESPHome and Zephyr headers in `tests/cpp/stubs/`. The crypto and channel tests run once per backend that has headers: the legacy `mbedtls_*` backend needs Mbed TLS 3.x and the PSA backend needs Mbed TLS 4.x (`LEGACY_INC`, `LEGACY_LIB`, `PSA_INC`, `PSA_LIB`; see the `Makefile` and the `test` job in `.github/workflows/ci.yaml`). A backend without headers is skipped with a message; `REQUIRE_CRYPTO=1` makes that an error. Known-answer vectors come from `tests/cpp/gen_vectors.py` (`make test-vectors`, needs the `cryptography` package).

Tests do not replace hardware: "works" means lint clean, tests pass, every config validates, every target compiles, and the feature was exercised on real hardware. Say in the pull request which board and radio you tested on and what you observed.

## Every new option or action needs all of these

1. Schema and validation in `__init__.py`, with an error message that names the option and the allowed values.
2. Code generation in `to_code` and the C++ behind it.
3. A line in `dump_config` when the option is set.
4. An entry in `example.yaml` with a short comment saying what it does and its default.
5. A test for the new behaviour: C++ in `tests/cpp`, or Python in `tests/python` for validation. A bug fix comes with a test that fails without it.
6. Coverage in at least one `tests/components/meshtastic/test.*.yaml` or `common.yaml`, so CI compiles the new code path. Code behind a `#ifdef` or a platform guard counts as untested until a config turns it on.

## Platform rules

- ESPHome moves fast. Include what you use: `esphome/core/alloc_helpers.h` for `str_snprintf`, `base64_encode` and friends; do not rely on `helpers.h` pulling it in.
- ESP32 strips parts of mbedTLS by default. Code that needs a primitive must request it from `to_code` (see the `require_mbedtls_*` calls there), guarded with `hasattr` so older ESPHome versions still work.
- nRF52 (Zephyr) uses the PSA Crypto backend in `crypto.cpp`. It needs the `mbedtls` and `oberon-psa-crypto` west projects and `NRF_SECURITY`; `to_code` already requests them. Add new PSA features through `zephyr_add_prj_conf`.
- The UDP bridge needs IPv4 multicast. It is not available on ESP8266 or nRF52; reject it in validation, not with a compile error.
- Keep `crypto.cpp` behaviour identical across its backends (mbedTLS, PSA, BearSSL). A change to one backend must be made to all of them.

## Correctness rules (each of these was a real bug in a past pull request)

- Crypto fails closed. Never fall back to a fixed, zero or default key on error; return an error and make every caller check it. A packet that cannot be encrypted correctly is not sent.
- Do not assume a crypto API leaves the rest of an output buffer alone, and do not run "in place" through an API without proving it handles overlapping buffers.
- Privacy is opt-in. Position, identity and keys go only where the user configured them to go. Check every path that publishes data (radio, UDP, MQTT, the MQTT map report) before you add a new source of it. `precision_bits: 0` means "do not share".
- Secrets in the schema use `cv.sensitive(...)`. Never log private keys or channel keys; public keys are fine.
- Persisted data (preferences, flash) carries a version and a checksum, survives a reboot mid-write, and survives the user changing a related option (for example `node_db_size`). Never silently drop stored data; migrate it or log why it was dropped.
- Do not block the main loop. ESPHome warns past 50 ms. Split long flash or radio work across loop iterations with `defer` or `set_interval`.
- Reuse helpers instead of copying logic; if two functions need the same conversion, factor it out.

## Code style

- C++: `.clang-format` in the repo root; follow ESPHome conventions (`this->member_`, trailing underscore on protected members, `ESP_LOG*` with the component `TAG`).
- Python: ruff, line length 120 (`pyproject.toml`).
- No comments by default. Add one only where the code is genuinely confusing without it (a protocol quirk, a hardware workaround, a non-obvious invariant). Doc comments and docstrings are fine. No commented-out code.
- Zero compiler warnings from `components/meshtastic/` on every CI target; the compile job fails on any. Format 32-bit values with `PRIx32`/`PRIu32`/`PRId32` (`uint32_t` is `long` on ESP32), and cast them in YAML lambda `args` (`'(unsigned) from'`).
- Never silence a check with `# noqa`, `// NOLINT`, clang-format off markers or similar; fix the cause.

## Commits and pull requests

- Start from current `main` and rebase onto it before you push. Never create merge commits; `main` is linear and pull requests are landed by fast-forward.
- One commit per logical change. Subjects use a type prefix (`feat:`, `fix:`, `docs:`, `tests:`, `style:`, `refactor:`, `ci:`, `build:`), at most 72 characters; short body or none.
- Formatting fixes go in their own `style:` commit, not mixed into behaviour changes.
- No tool or model branding in commits, pull request descriptions, code or docs: no `Co-Authored-By` trailers for AI tools or models, no "Generated with ..." lines, no tool links or badges. They advertise the tool and help its vendor track which repositories and people use it.
- Keep the author and committer as yourself; maintainers rebase your commits without taking authorship.
- The pull request description says what changed, why, how it was tested (board, radio, observations), and anything left untested.
- No personal data in code, configs, tests or docs: no real call signs, coordinates, hostnames, IP addresses or keys. Use placeholders such as `example.com`, `192.0.2.1`, `0xDEAD`.
