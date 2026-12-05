.PHONY: gen proto-gen proto-clean clean format lint test test-cpp test-py test-vectors
PROTO_ROOT=./meshtastic-protobufs
PROTO_DIR=$(PROTO_ROOT)/meshtastic
PROTO_OUT=./components/meshtastic

# Hand-written sources only (generated *.pb.* / enum_names.* / _enums.py are excluded).
CPP_FILES=$(shell find components/meshtastic tests/cpp \( -name '*.cpp' -o -name '*.h' \) | grep -vE '\.pb\.|enum_names|/pb(_common|_encode|_decode)?\.h$$|/doctest\.h$$|/build/')
PY_FILES=components/meshtastic/__init__.py components/meshtastic/sensor/__init__.py \
         components/meshtastic/text_sensor/__init__.py components/meshtastic/packet_transport/__init__.py \
         scripts/gen_enums.py tests/cpp/gen_vectors.py $(wildcard tests/python/*.py)

# Transitive imports reachable from mesh.proto + mqtt.proto + deviceonly.proto.
PROTO_NAMES=atak channel config device_ui deviceonly localonly mesh module_config mqtt portnums remote_hardware telemetry xmodem

PROTO_FILES=$(addprefix $(PROTO_DIR)/,$(addsuffix .proto,$(PROTO_NAMES)))

clean: proto-clean gen-clean test-clean

proto-gen:
	@echo "Generating protobuf files..."
	@mkdir -p $(PROTO_OUT)
	@if [ ! -f $(PROTO_DIR)/mesh.proto ]; then \
		echo "Error: meshtastic-protobufs not found. Please run: git submodule update --init --recursive"; \
		exit 1; \
	fi
	@command -v protoc >/dev/null 2>&1 || { echo "protoc not found. Please install Protocol Buffers compiler."; exit 1; }
	@command -v protoc-gen-nanopb >/dev/null 2>&1 || { echo "protoc-gen-nanopb not found. Please install nanopb generator."; exit 1; }
	protoc \
		--proto_path=$(PROTO_ROOT) \
		--nanopb_opt=-I$(PROTO_ROOT) \
		--nanopb_opt=-Q'#include "../%s"' \
		--nanopb_opt=-L'#include "%s"' \
		--nanopb_out=$(PROTO_OUT) \
		$(PROTO_FILES)
	mv -f $(PROTO_OUT)/meshtastic/*.pb.c $(PROTO_OUT)/meshtastic/*.pb.h $(PROTO_OUT)/
	rmdir $(PROTO_OUT)/meshtastic
	@for h in $(PROTO_OUT)/*.pb.h; do \
		if grep -q '#include <vector>' "$$h" && [ -f "$${h%.h}.c" ]; then \
			mv "$${h%.h}.c" "$${h%.h}.cpp"; \
		fi; \
	done
	@echo "Protobuf generation complete"

proto-clean:
	@echo "Cleaning generated protobuf files..."
	@rm -f $(PROTO_OUT)/*.pb.c $(PROTO_OUT)/*.pb.h $(PROTO_OUT)/*.pb.cpp
	@echo "Protobuf files cleaned"

gen: proto-gen
	@echo "Generating YAML enums..."
	python3 scripts/gen_enums.py --proto-root $(PROTO_ROOT) --out components/meshtastic/_enums.py

gen-clean:
	@echo "Cleaning generated enums..."
	@rm -f components/meshtastic/_enums.py components/meshtastic/enum_names.h components/meshtastic/enum_names.cpp
	@echo "Generated enums cleaned"

format:
	clang-format -i $(CPP_FILES)
	ruff format $(PY_FILES)
	ruff check --fix $(PY_FILES)

lint:
	clang-format --dry-run --Werror $(CPP_FILES)
	ruff format --check $(PY_FILES)
	ruff check $(PY_FILES)

COMP=components/meshtastic
TEST_DIR=tests/cpp
TEST_BUILD=$(TEST_DIR)/build
CXX?=g++
TEST_CXXFLAGS=-std=c++17 -O1 -g -Wall -Wextra -Werror -I$(TEST_DIR)/stubs -I$(TEST_DIR) -I$(COMP)

# Legacy mbedtls_* API backend. Distros that ship Mbed TLS 4 under /usr/include keep 3.x in a side directory.
LEGACY_INC?=$(if $(wildcard /usr/include/mbedtls3/mbedtls/cipher.h),-I/usr/include/mbedtls3)
COMMA=,
LEGACY_LIB?=$(if $(wildcard /usr/lib/mbedtls3/libmbedcrypto.so),-L/usr/lib/mbedtls3 -Wl$(COMMA)-rpath$(COMMA)/usr/lib/mbedtls3) -lmbedcrypto
# PSA backend: Mbed TLS >= 4 / TF-PSA-Crypto.
PSA_INC?=
PSA_LIB?=-ltfpsacrypto

# The major version the headers found with the given flags report ("none" if there are none).
mbedtls_major=$(shell echo MBEDTLS_VERSION_MAJOR | $(CXX) -E -P -x c++ -include mbedtls/build_info.h $(1) - 2>/dev/null | tail -n 1 | grep -E '^[0-9]+$$' || echo none)
LEGACY_MAJOR=$(call mbedtls_major,$(LEGACY_INC))
PSA_MAJOR=$(call mbedtls_major,$(PSA_INC))

# Set to 1 (CI does) to fail instead of skip when a crypto backend has no usable Mbed TLS.
REQUIRE_CRYPTO?=0

$(TEST_BUILD):
	@mkdir -p $@

$(TEST_BUILD)/main.o: $(TEST_DIR)/main.cpp $(TEST_DIR)/doctest.h | $(TEST_BUILD)
	$(CXX) $(TEST_CXXFLAGS) -c $< -o $@


$(TEST_BUILD)/test_channel_legacy: $(TEST_DIR)/test_channel.cpp $(COMP)/channel.cpp $(COMP)/crypto.cpp $(TEST_DIR)/vectors.h $(TEST_BUILD)/main.o
	$(CXX) $(TEST_CXXFLAGS) -DMESHTASTIC_CRYPTO_LEGACY $(LEGACY_INC) $(filter %.cpp,$^) $(TEST_BUILD)/main.o $(LEGACY_LIB) -o $@

$(TEST_BUILD)/test_crypto_legacy: $(TEST_DIR)/test_crypto.cpp $(COMP)/crypto.cpp $(TEST_DIR)/vectors.h $(TEST_BUILD)/main.o
	$(CXX) $(TEST_CXXFLAGS) -DMESHTASTIC_CRYPTO_LEGACY $(LEGACY_INC) $(filter %.cpp,$^) $(TEST_BUILD)/main.o $(LEGACY_LIB) -o $@

$(TEST_BUILD)/test_crypto_psa: $(TEST_DIR)/test_crypto.cpp $(COMP)/crypto.cpp $(TEST_DIR)/vectors.h $(TEST_BUILD)/main.o
	$(CXX) $(TEST_CXXFLAGS) -DMESHTASTIC_CRYPTO_PSA $(PSA_INC) $(filter %.cpp,$^) $(TEST_BUILD)/main.o $(PSA_LIB) -o $@

$(TEST_BUILD)/test_channel_psa: $(TEST_DIR)/test_channel.cpp $(COMP)/channel.cpp $(COMP)/crypto.cpp $(TEST_DIR)/vectors.h $(TEST_BUILD)/main.o
	$(CXX) $(TEST_CXXFLAGS) -DMESHTASTIC_CRYPTO_PSA $(PSA_INC) $(filter %.cpp,$^) $(TEST_BUILD)/main.o $(PSA_LIB) -o $@

$(TEST_BUILD)/test_nodedb: $(TEST_DIR)/test_nodedb.cpp $(COMP)/nodedb.cpp $(TEST_BUILD)/main.o
	$(CXX) $(TEST_CXXFLAGS) $(filter %.cpp,$^) $(TEST_BUILD)/main.o -o $@

$(TEST_BUILD)/test_router: $(TEST_DIR)/test_router.cpp $(COMP)/router.cpp $(TEST_BUILD)/main.o
	$(CXX) $(TEST_CXXFLAGS) $(filter %.cpp,$^) $(TEST_BUILD)/main.o -o $@

$(TEST_BUILD)/test_extflash: $(TEST_DIR)/test_extflash.cpp $(COMP)/nodedb_ext_flash.cpp $(TEST_BUILD)/main.o
	$(CXX) $(TEST_CXXFLAGS) -DUSE_MESHTASTIC_NODEDB_EXT_FLASH $(filter %.cpp,$^) $(TEST_BUILD)/main.o -o $@

TEST_CPP_BINS=test_nodedb test_router test_extflash
TEST_LEGACY_BINS=test_crypto_legacy test_channel_legacy
TEST_PSA_BINS=test_crypto_psa test_channel_psa

test-cpp:
	@$(MAKE) --no-print-directory $(addprefix $(TEST_BUILD)/,$(TEST_CPP_BINS))
	@set -e; for t in $(TEST_CPP_BINS); do echo "== $$t"; $(TEST_BUILD)/$$t; done
	@if [ "$(LEGACY_MAJOR)" = 3 ]; then \
		$(MAKE) --no-print-directory $(addprefix $(TEST_BUILD)/,$(TEST_LEGACY_BINS)); \
		set -e; for t in $(TEST_LEGACY_BINS); do echo "== $$t"; $(TEST_BUILD)/$$t; done; \
	elif [ "$(REQUIRE_CRYPTO)" = 1 ]; then \
		echo "legacy backend needs Mbed TLS 3.x headers, found: $(LEGACY_MAJOR)"; exit 1; \
	else \
		echo "== legacy backend tests skipped: need Mbed TLS 3.x headers (LEGACY_INC/LEGACY_LIB), found: $(LEGACY_MAJOR)"; \
	fi
	@if [ "$(PSA_MAJOR)" != none ] && [ "$(PSA_MAJOR)" -ge 4 ]; then \
		$(MAKE) --no-print-directory $(addprefix $(TEST_BUILD)/,$(TEST_PSA_BINS)); \
		set -e; for t in $(TEST_PSA_BINS); do echo "== $$t"; $(TEST_BUILD)/$$t; done; \
	elif [ "$(REQUIRE_CRYPTO)" = 1 ]; then \
		echo "PSA backend needs Mbed TLS >= 4 headers, found: $(PSA_MAJOR)"; exit 1; \
	else \
		echo "== PSA backend tests skipped: need Mbed TLS >= 4 headers (PSA_INC/PSA_LIB), found: $(PSA_MAJOR)"; \
	fi

test-py:
	python3 -m pytest -p no:cacheprovider tests/python

test: test-cpp test-py

test-vectors:
	python3 $(TEST_DIR)/gen_vectors.py > $(TEST_DIR)/vectors.h
	clang-format -i $(TEST_DIR)/vectors.h

test-clean:
	rm -rf $(TEST_BUILD)
