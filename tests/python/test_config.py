import esphome.config_validation as cv
import pytest

KIB = 1024
MIB = 1024 * 1024


class TestNodeDbExternalFlash:
    def validate(self, meshtastic, value):
        return meshtastic.NODE_DB_EXTERNAL_FLASH_SCHEMA(value)

    def test_defaults(self, meshtastic, zephyr):
        assert self.validate(meshtastic, {}) == {"offset": 0, "size": 512 * KIB}

    def test_binary_units(self, meshtastic, zephyr):
        assert self.validate(meshtastic, {"size": "512KiB"})["size"] == 512 * KIB
        assert self.validate(meshtastic, {"size": "1MiB"})["size"] == MIB
        assert self.validate(meshtastic, {"size": "  2 MiB "})["size"] == 2 * MIB

    def test_plain_number(self, meshtastic, zephyr):
        assert self.validate(meshtastic, {"size": 65536})["size"] == 65536

    def test_hex_offset(self, meshtastic, zephyr):
        assert self.validate(meshtastic, {"offset": "0x100000"})["offset"] == MIB
        assert self.validate(meshtastic, {"offset": 0x1000})["offset"] == 4096

    def test_size_must_be_a_sector_multiple(self, meshtastic, zephyr):
        with pytest.raises(cv.Invalid, match="4096"):
            self.validate(meshtastic, {"size": 5000})
        with pytest.raises(cv.Invalid, match="4096"):
            self.validate(meshtastic, {"size": 4097})

    def test_metric_units_that_are_not_sector_multiples_are_rejected(self, meshtastic, zephyr):
        with pytest.raises(cv.Invalid, match="KiB/MiB"):
            self.validate(meshtastic, {"size": "500kB"})

    def test_metric_units_that_are_sector_multiples_are_accepted(self, meshtastic, zephyr):
        assert self.validate(meshtastic, {"size": "4096B"})["size"] == 4096

    def test_offset_must_be_a_sector_multiple(self, meshtastic, zephyr):
        with pytest.raises(cv.Invalid, match="4096"):
            self.validate(meshtastic, {"offset": "0x10"})
        with pytest.raises(cv.Invalid, match="4096"):
            self.validate(meshtastic, {"offset": "0x1001"})

    def test_zero_size_is_a_sector_multiple(self, meshtastic, zephyr):
        assert self.validate(meshtastic, {"size": 0})["size"] == 0

    def test_negative_size(self, meshtastic, zephyr):
        with pytest.raises(cv.Invalid):
            self.validate(meshtastic, {"size": -4096})

    def test_garbage_size(self, meshtastic, zephyr):
        with pytest.raises(cv.Invalid):
            self.validate(meshtastic, {"size": "lots"})

    def test_unknown_key(self, meshtastic, zephyr):
        with pytest.raises(cv.Invalid):
            self.validate(meshtastic, {"sektor": 1})

    @pytest.mark.parametrize("fixture", ["esp32", "esp8266"])
    def test_only_on_zephyr(self, meshtastic, request, fixture):
        request.getfixturevalue(fixture)
        with pytest.raises(cv.Invalid, match="only supported on Zephyr"):
            self.validate(meshtastic, {})

    def test_requires_persist_node_db(self, meshtastic):
        with pytest.raises(cv.Invalid, match="persist_node_db"):
            meshtastic._validate_node_db_external_flash({"node_db_external_flash": {}, "persist_node_db": False})
        config = {"node_db_external_flash": {}, "persist_node_db": True}
        assert meshtastic._validate_node_db_external_flash(config) is config
        config = {"persist_node_db": False}
        assert meshtastic._validate_node_db_external_flash(config) is config


class TestUdp:
    def validate(self, meshtastic, value):
        return meshtastic.UDP_SCHEMA(value)

    def test_defaults_on_esp32(self, meshtastic, esp32):
        assert self.validate(meshtastic, {}) == {"address": "224.0.0.69", "port": 4403}

    def test_overrides_on_esp32(self, meshtastic, esp32):
        out = self.validate(meshtastic, {"address": "239.0.0.1", "port": 5000})
        assert out == {"address": "239.0.0.1", "port": 5000}

    def test_port_range(self, meshtastic, esp32):
        with pytest.raises(cv.Invalid):
            self.validate(meshtastic, {"port": 70000})

    def test_rejected_on_esp8266(self, meshtastic, esp8266):
        with pytest.raises(cv.Invalid, match="ESP8266"):
            self.validate(meshtastic, {})

    def test_rejected_on_zephyr(self, meshtastic, zephyr):
        with pytest.raises(cv.Invalid, match="Zephyr"):
            self.validate(meshtastic, {})


class TestDefaultNodeDbSize:
    def test_per_platform(self, meshtastic, set_platform):
        set_platform("esp8266", "arduino")
        assert meshtastic.default_node_db_size() == 40
        set_platform("esp32", "esp-idf")
        assert meshtastic.default_node_db_size() == 100
        set_platform("nrf52", "zephyr")
        assert meshtastic.default_node_db_size() == 80


class TestChannelSchema:
    def test_defaults(self, meshtastic):
        out = meshtastic.CHANNEL_SCHEMA({"name": "LongFast"})
        assert out["psk"] == "1PG7OiApB1nwvP+rz05pAQ=="
        assert out["uplink"] is False
        assert out["downlink"] is False

    def test_name_limit(self, meshtastic):
        meshtastic.CHANNEL_SCHEMA({"name": "x" * 11})
        with pytest.raises(cv.Invalid):
            meshtastic.CHANNEL_SCHEMA({"name": "x" * 12})

    def test_psk_is_normalised(self, meshtastic):
        assert meshtastic.CHANNEL_SCHEMA({"name": "Open", "psk": "none"})["psk"] == ""
        assert meshtastic.CHANNEL_SCHEMA({"name": "Open", "psk": 1})["psk"] == "1PG7OiApB1nwvP+rz05pAQ=="


class TestSensitive:
    def test_psk_is_sensitive(self, meshtastic):
        schema = meshtastic.CHANNEL_SCHEMA.schema
        key = next(k for k in schema if str(k) == "psk")
        assert isinstance(schema[key], cv.SensitiveValidator)

    def test_private_key_is_sensitive(self, meshtastic):
        schema = meshtastic.CONFIG_SCHEMA.validators[0].schema
        key = next(k for k in schema if str(k) == "private_key")
        assert isinstance(schema[key], cv.SensitiveValidator)

    def test_public_keys_are_not_sensitive(self, meshtastic):
        schema = meshtastic.KNOWN_NODE_SCHEMA.schema
        key = next(k for k in schema if str(k) == "public_key")
        assert not isinstance(schema[key], cv.SensitiveValidator)

    def test_sensitive_wrapper_still_validates(self, meshtastic):
        schema = meshtastic.CHANNEL_SCHEMA.schema
        key = next(k for k in schema if str(k) == "psk")
        assert schema[key]("default") == "1PG7OiApB1nwvP+rz05pAQ=="
        with pytest.raises(cv.Invalid):
            schema[key]("not valid!!")
