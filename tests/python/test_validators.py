import base64

import esphome.config_validation as cv
import pytest

DEFAULT_KEY = base64.b64decode("1PG7OiApB1nwvP+rz05pAQ==")


def b64(data):
    return base64.b64encode(bytes(data)).decode()


def default_with_last(value):
    key = bytearray(DEFAULT_KEY)
    key[-1] = value
    return b64(key)


class TestValidatePsk:
    def test_none(self, meshtastic):
        assert meshtastic.validate_psk("none") == ""
        assert meshtastic.validate_psk("NONE") == ""
        assert meshtastic.validate_psk(" None ") == ""
        assert meshtastic.validate_psk(0) == ""

    def test_default(self, meshtastic):
        assert meshtastic.validate_psk("default") == b64(DEFAULT_KEY)
        assert meshtastic.validate_psk("Default") == b64(DEFAULT_KEY)

    def test_default_key_matches_meshtastic(self, meshtastic):
        assert bytes(meshtastic.DEFAULT_PSK) == DEFAULT_KEY
        assert len(DEFAULT_KEY) == 16

    def test_index_one_is_the_default_key(self, meshtastic):
        assert meshtastic.validate_psk(1) == b64(DEFAULT_KEY)
        assert meshtastic.validate_psk("1") == b64(DEFAULT_KEY)
        assert meshtastic.validate_psk("AQ==") == b64(DEFAULT_KEY)

    def test_index_bumps_the_last_byte(self, meshtastic):
        assert meshtastic.validate_psk(2) == default_with_last((DEFAULT_KEY[-1] + 1) & 0xFF)
        assert meshtastic.validate_psk(10) == default_with_last((DEFAULT_KEY[-1] + 9) & 0xFF)

    def test_index_wraps_the_last_byte(self, meshtastic):
        assert meshtastic.validate_psk(255) == default_with_last((DEFAULT_KEY[-1] + 254) & 0xFF)

    def test_index_as_string_forms(self, meshtastic):
        assert meshtastic.validate_psk("0x02") == meshtastic.validate_psk(2)
        assert meshtastic.validate_psk("7") == meshtastic.validate_psk(7)

    @pytest.mark.parametrize("idx", [256, 1000, -1])
    def test_index_out_of_range(self, meshtastic, idx):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_psk(idx)

    def test_hex_16_bytes(self, meshtastic):
        raw = bytes(range(16))
        assert meshtastic.validate_psk(raw.hex()) == b64(raw)
        assert meshtastic.validate_psk("0x" + raw.hex()) == b64(raw)
        assert meshtastic.validate_psk(raw.hex().upper()) == b64(raw)

    def test_hex_32_bytes(self, meshtastic):
        raw = bytes(range(32))
        assert meshtastic.validate_psk(raw.hex()) == b64(raw)

    def test_hex_with_only_decimal_digits_is_not_an_index(self, meshtastic):
        raw = bytes.fromhex("12345678901234567890123456789012")
        assert meshtastic.validate_psk("12345678901234567890123456789012") == b64(raw)

    def test_hex_16_bytes_starting_with_0x_is_not_an_index(self, meshtastic):
        raw = bytes.fromhex("0102030405060708090a0b0c0d0e0f10")
        assert meshtastic.validate_psk("0x0102030405060708090a0b0c0d0e0f10") == b64(raw)

    def test_base64_16_bytes(self, meshtastic):
        raw = bytes(range(100, 116))
        assert meshtastic.validate_psk(b64(raw)) == b64(raw)

    def test_base64_32_bytes(self, meshtastic):
        raw = bytes(range(100, 132))
        assert meshtastic.validate_psk(b64(raw)) == b64(raw)

    def test_base64_one_byte_is_an_index(self, meshtastic):
        assert meshtastic.validate_psk(b64([1])) == b64(DEFAULT_KEY)
        assert meshtastic.validate_psk(b64([0])) == ""
        assert meshtastic.validate_psk(b64([3])) == meshtastic.validate_psk(3)

    def test_base64_empty_is_none(self, meshtastic):
        assert meshtastic.validate_psk("") == ""

    @pytest.mark.parametrize("length", [2, 15, 17, 24, 31, 33, 64])
    def test_base64_bad_length(self, meshtastic, length):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_psk(b64(b"\xfb" * length))

    @pytest.mark.parametrize("value", ["not base64!", "!!!!", "zz" * 16, "0xzz", "AQ=", "Aé=="])
    def test_garbage(self, meshtastic, value):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_psk(value)

    @pytest.mark.parametrize("value", [1.5, [1], {"a": 1}, None])
    def test_wrong_type(self, meshtastic, value):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_psk(value)

    def test_output_is_always_valid_base64_of_0_16_or_32_bytes(self, meshtastic):
        for value in ["none", "default", 5, "0x" + "ab" * 16, b64(bytes(32))]:
            assert len(base64.b64decode(meshtastic.validate_psk(value), validate=True)) in (0, 16, 32)


class TestValidatePrivateKey:
    def test_accepts_32_bytes(self, meshtastic):
        key = b64(bytes(range(32)))
        assert meshtastic.validate_private_key(key) == key

    @pytest.mark.parametrize("length", [0, 1, 16, 31, 33, 64])
    def test_rejects_other_lengths(self, meshtastic, length):
        with pytest.raises(cv.Invalid, match="32 bytes"):
            meshtastic.validate_private_key(b64(bytes(length)))

    def test_rejects_non_base64(self, meshtastic):
        with pytest.raises(cv.Invalid, match="base64"):
            meshtastic.validate_private_key("not base64!!")

    def test_rejects_non_string(self, meshtastic):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_private_key(["a"])


class TestValidatePublicKey:
    def test_returns_the_raw_bytes_as_a_list(self, meshtastic):
        raw = bytes(range(32))
        assert meshtastic.validate_public_key(b64(raw)) == list(raw)

    @pytest.mark.parametrize("length", [0, 16, 31, 33])
    def test_rejects_other_lengths(self, meshtastic, length):
        with pytest.raises(cv.Invalid, match="32 bytes"):
            meshtastic.validate_public_key(b64(bytes(length)))

    def test_rejects_non_base64(self, meshtastic):
        with pytest.raises(cv.Invalid, match="base64"):
            meshtastic.validate_public_key("***")


PUBLIC_KEY = b64(bytes(range(32)))


def node(num="0x1234", **extra):
    return {"node_num": num, "public_key": PUBLIC_KEY, **extra}


class TestKnownNodes:
    def test_single_mapping_becomes_a_list(self, meshtastic):
        out = meshtastic.validate_known_nodes(node())
        assert len(out) == 1
        assert out[0]["node_num"] == 0x1234
        assert out[0]["public_key"] == list(range(32))

    def test_defaults(self, meshtastic):
        out = meshtastic.validate_known_nodes([node()])[0]
        assert out["long_name"] == ""
        assert out["short_name"] == ""
        assert "role" not in out

    def test_role_and_names(self, meshtastic):
        out = meshtastic.validate_known_nodes([node(role="router", long_name="Hilltop", short_name="HILL")])[0]
        assert out["long_name"] == "Hilltop"
        assert out["short_name"] == "HILL"
        assert out["role"] == "ROUTER"

    def test_several_nodes(self, meshtastic):
        out = meshtastic.validate_known_nodes([node("0x1"), node("0x2"), node("0xABCDEF01")])
        assert [n["node_num"] for n in out] == [1, 2, 0xABCDEF01]

    @pytest.mark.parametrize("num", ["0x0", "0xFFFFFFFF"])
    def test_reserved_node_numbers(self, meshtastic, num):
        with pytest.raises(cv.Invalid, match="invalid node_num"):
            meshtastic.validate_known_nodes([node(num)])

    def test_duplicate_node_numbers(self, meshtastic):
        with pytest.raises(cv.Invalid, match="duplicate node_num"):
            meshtastic.validate_known_nodes([node("0x10"), node("0x20"), node("0x10")])

    def test_missing_public_key(self, meshtastic):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_known_nodes([{"node_num": "0x10"}])

    def test_missing_node_num(self, meshtastic):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_known_nodes([{"public_key": PUBLIC_KEY}])

    def test_bad_public_key(self, meshtastic):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_known_nodes([node(public_key=b64(bytes(5)))])

    def test_short_name_limit(self, meshtastic):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_known_nodes([node(short_name="TOOLONG")])

    def test_long_name_limit(self, meshtastic):
        meshtastic.validate_known_nodes([node(long_name="x" * 39)])
        with pytest.raises(cv.Invalid):
            meshtastic.validate_known_nodes([node(long_name="x" * 40)])

    def test_unknown_role(self, meshtastic):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_known_nodes([node(role="NOT_A_ROLE")])


class TestNodeInfoInterval:
    @pytest.mark.parametrize("value", ["never", "NEVER", " never ", "0s", "0ms"])
    def test_disabled(self, meshtastic, value):
        assert meshtastic.validate_node_info_interval(value).total_milliseconds == 0

    @pytest.mark.parametrize("value", ["1s", "59min", "3599s", "30min"])
    def test_below_one_hour_is_rejected(self, meshtastic, value):
        with pytest.raises(cv.Invalid, match="at least 1h"):
            meshtastic.validate_node_info_interval(value)

    @pytest.mark.parametrize(
        ("value", "millis"),
        [("1h", 3_600_000), ("60min", 3_600_000), ("3600s", 3_600_000), ("3h", 10_800_000), ("1d", 86_400_000)],
    )
    def test_one_hour_or_more(self, meshtastic, value, millis):
        assert meshtastic.validate_node_info_interval(value).total_milliseconds == millis

    def test_negative(self, meshtastic):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_node_info_interval("-1h")

    def test_garbage(self, meshtastic):
        with pytest.raises(cv.Invalid):
            meshtastic.validate_node_info_interval("often")


class TestNeighborInfoInterval:
    def test_minimum_four_hours(self, meshtastic):
        with pytest.raises(cv.Invalid, match="at least 4h"):
            meshtastic.validate_neighbor_info_interval("239min")
        assert meshtastic.validate_neighbor_info_interval("4h").total_milliseconds == 4 * 3_600_000
