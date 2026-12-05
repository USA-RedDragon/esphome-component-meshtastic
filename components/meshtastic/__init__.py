import base64
import binascii
import re

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import automation
from esphome.components import binary_sensor, spi, switch
from esphome.const import CONF_ID, CONF_NAME, CONF_TRIGGER_ID
from esphome.core import CORE

from . import _enums

CODEOWNERS = ["@USA-RedDragon"]
MULTI_CONF = True
AUTO_LOAD = ["socket"]

CONF_MESHTASTIC_ID = "meshtastic_id"
CONF_RADIO = "radio"
CONF_LONG_NAME = "long_name"
CONF_SHORT_NAME = "short_name"
CONF_NODE_NUM = "node_num"
CONF_PRIVATE_KEY = "private_key"
CONF_KNOWN_NODES = "known_nodes"
CONF_POSITION = "position"
CONF_PUBLIC_KEY = "public_key"
CONF_CHANNELS = "channels"
CONF_PSK = "psk"
CONF_UPLINK = "uplink"
CONF_DOWNLINK = "downlink"
CONF_ROLE = "role"
CONF_HOP_LIMIT = "hop_limit"
CONF_NODE_INFO_INTERVAL = "node_info_interval"
CONF_HW_MODEL = "hw_model"
CONF_NODE_DB_SIZE = "node_db_size"
CONF_REQUEST_UNKNOWN_NODE_INFO = "request_unknown_node_info"
CONF_PERSIST_NODE_DB = "persist_node_db"
CONF_NODE_DB_EXTERNAL_FLASH = "node_db_external_flash"
CONF_OFFSET = "offset"
CONF_SIZE = "size"
EXT_FLASH_SECTOR = 4096
CONF_UDP = "udp"
CONF_ADDRESS = "address"
CONF_PORT = "port"
CONF_MQTT = "mqtt"
CONF_ROOT_TOPIC = "root_topic"
CONF_REGION = "region"
CONF_ENCRYPTION_ENABLED = "encryption_enabled"
CONF_JSON = "json"
CONF_MAP_REPORTING = "map_reporting"
CONF_ENABLED = "enabled"
CONF_INTERVAL = "interval"
CONF_POSITION_PRECISION = "position_precision"
CONF_REMOTE_HARDWARE = "remote_hardware"
CONF_PINS = "pins"
CONF_GPIO = "gpio"
CONF_SWITCH = "switch"
CONF_BINARY_SENSOR = "binary_sensor"
CONF_ON_PACKET = "on_packet"
CONF_ON_TEXT = "on_text"
CONF_ON_NODEINFO = "on_nodeinfo"
CONF_ON_POSITION = "on_position"
CONF_ON_TELEMETRY = "on_telemetry"
CONF_ON_ENVIRONMENT_METRICS = "on_environment_metrics"
CONF_ON_AIR_QUALITY_METRICS = "on_air_quality_metrics"
CONF_ON_POWER_METRICS = "on_power_metrics"
CONF_ON_LOCAL_STATS = "on_local_stats"
CONF_ON_HEALTH_METRICS = "on_health_metrics"
CONF_ON_TRACEROUTE_RESPONSE = "on_traceroute_response"
CONF_ON_TRACEROUTE_REQUEST = "on_traceroute_request"
CONF_ON_NEIGHBOR_INFO = "on_neighbor_info"
CONF_ON_WAYPOINT = "on_waypoint"
CONF_ON_DETECTION = "on_detection"
CONF_ON_REPLY = "on_reply"
CONF_ON_RANGE_TEST = "on_range_test"
CONF_ON_KEY_VERIFICATION = "on_key_verification"
CONF_NEIGHBOR_INFO_INTERVAL = "neighbor_info_interval"
CONF_TEXT = "text"
CONF_CHANNEL = "channel"
CONF_TO = "to"
CONF_WANT_ACK = "want_ack"
# send_position
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_ALTITUDE = "altitude"
CONF_PRECISION_BITS = "precision_bits"
# send_telemetry
CONF_BATTERY_LEVEL = "battery_level"
CONF_VOLTAGE = "voltage"
CONF_CHANNEL_UTILIZATION = "channel_utilization"
CONF_AIR_UTIL_TX = "air_util_tx"
CONF_UPTIME_SECONDS = "uptime_seconds"
# send_environment_metrics
CONF_TEMPERATURE = "temperature"
CONF_RELATIVE_HUMIDITY = "relative_humidity"
CONF_BAROMETRIC_PRESSURE = "barometric_pressure"
CONF_GAS_RESISTANCE = "gas_resistance"
CONF_CURRENT = "current"
CONF_IAQ = "iaq"
CONF_DISTANCE = "distance"
CONF_LUX = "lux"
CONF_WHITE_LUX = "white_lux"
CONF_IR_LUX = "ir_lux"
CONF_UV_LUX = "uv_lux"
CONF_WIND_DIRECTION = "wind_direction"
CONF_WIND_SPEED = "wind_speed"
CONF_WIND_GUST = "wind_gust"
CONF_WIND_LULL = "wind_lull"
CONF_WEIGHT = "weight"
CONF_RADIATION = "radiation"
CONF_RAINFALL_1H = "rainfall_1h"
CONF_RAINFALL_24H = "rainfall_24h"
CONF_SOIL_MOISTURE = "soil_moisture"
CONF_SOIL_TEMPERATURE = "soil_temperature"
CONF_ONE_WIRE_TEMPERATURE = "one_wire_temperature"

MIN_NODE_INFO_INTERVAL_MS = 60 * 60 * 1000


def default_node_db_size():
    if CORE.is_esp8266:
        return 40
    if CORE.is_esp32:
        return 100
    return 80


def validate_node_info_interval(value):
    # "never" (or 0) disables the periodic NodeInfo broadcast
    if isinstance(value, str) and value.strip().lower() == "never":
        value = "0ms"
    value = cv.positive_time_period_milliseconds(value)
    if value.total_milliseconds == 0:
        return value
    if value.total_milliseconds < MIN_NODE_INFO_INTERVAL_MS:
        raise cv.Invalid("node_info_interval must be at least 1h (Meshtastic minimum), or 'never'")
    return value


MIN_NEIGHBOR_INFO_INTERVAL_MS = 4 * 60 * 60 * 1000


def validate_neighbor_info_interval(value):
    value = cv.positive_time_period_milliseconds(value)
    if value.total_milliseconds < MIN_NEIGHBOR_INFO_INTERVAL_MS:
        raise cv.Invalid("neighbor_info_interval must be at least 4h (Meshtastic minimum)")
    return value


# Meshtastic's well-known default channel key ("AQ==" index 1 expands to this).
DEFAULT_PSK = list(base64.b64decode("1PG7OiApB1nwvP+rz05pAQ=="))

meshtastic_ns = cg.esphome_ns.namespace("meshtastic")
Meshtastic = meshtastic_ns.class_("Meshtastic", cg.Component)

# Generated nanopb structs handed whole to the domain triggers (read any field via .<field>).
meshtastic_User = cg.global_ns.struct("meshtastic_User")
meshtastic_Position = cg.global_ns.struct("meshtastic_Position")
meshtastic_DeviceMetrics = cg.global_ns.struct("meshtastic_DeviceMetrics")
meshtastic_EnvironmentMetrics = cg.global_ns.struct("meshtastic_EnvironmentMetrics")
meshtastic_AirQualityMetrics = cg.global_ns.struct("meshtastic_AirQualityMetrics")
meshtastic_PowerMetrics = cg.global_ns.struct("meshtastic_PowerMetrics")
meshtastic_LocalStats = cg.global_ns.struct("meshtastic_LocalStats")
meshtastic_HealthMetrics = cg.global_ns.struct("meshtastic_HealthMetrics")
meshtastic_RouteDiscovery = cg.global_ns.struct("meshtastic_RouteDiscovery")
meshtastic_NeighborInfo = cg.global_ns.struct("meshtastic_NeighborInfo")
meshtastic_Waypoint = cg.global_ns.struct("meshtastic_Waypoint")
meshtastic_KeyVerification = cg.global_ns.struct("meshtastic_KeyVerification")

PacketTrigger = meshtastic_ns.class_(
    "PacketTrigger",
    automation.Trigger.template(
        cg.uint32, cg.uint32, cg.uint32, cg.std_vector.template(cg.uint8), cg.float_, cg.float_
    ),
)
TextTrigger = meshtastic_ns.class_(
    "TextTrigger",
    automation.Trigger.template(cg.uint32, cg.uint32, cg.std_string, cg.std_string, cg.float_, cg.float_),
)
NodeInfoTrigger = meshtastic_ns.class_(
    "NodeInfoTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_User, cg.float_, cg.float_),
)
PositionTrigger = meshtastic_ns.class_(
    "PositionTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_Position, cg.float_, cg.float_),
)
TelemetryTrigger = meshtastic_ns.class_(
    "TelemetryTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_DeviceMetrics, cg.float_, cg.float_),
)
EnvironmentTrigger = meshtastic_ns.class_(
    "EnvironmentTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_EnvironmentMetrics, cg.float_, cg.float_),
)
AirQualityTrigger = meshtastic_ns.class_(
    "AirQualityTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_AirQualityMetrics, cg.float_, cg.float_),
)
PowerTrigger = meshtastic_ns.class_(
    "PowerTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_PowerMetrics, cg.float_, cg.float_),
)
LocalStatsTrigger = meshtastic_ns.class_(
    "LocalStatsTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_LocalStats, cg.float_, cg.float_),
)
HealthTrigger = meshtastic_ns.class_(
    "HealthTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_HealthMetrics, cg.float_, cg.float_),
)
TraceRouteResponseTrigger = meshtastic_ns.class_(
    "TraceRouteResponseTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_RouteDiscovery, cg.float_, cg.float_),
)
TraceRouteRequestTrigger = meshtastic_ns.class_(
    "TraceRouteRequestTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_RouteDiscovery, cg.float_, cg.float_),
)
NeighborInfoTrigger = meshtastic_ns.class_(
    "NeighborInfoTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_NeighborInfo, cg.float_, cg.float_),
)
WaypointTrigger = meshtastic_ns.class_(
    "WaypointTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_Waypoint, cg.float_, cg.float_),
)
DetectionTrigger = meshtastic_ns.class_(
    "DetectionTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, cg.std_string, cg.float_, cg.float_),
)
ReplyTrigger = meshtastic_ns.class_(
    "ReplyTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, cg.std_string, cg.float_, cg.float_),
)
RangeTestTrigger = meshtastic_ns.class_(
    "RangeTestTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, cg.std_string, cg.float_, cg.float_),
)
KeyVerificationTrigger = meshtastic_ns.class_(
    "KeyVerificationTrigger",
    automation.Trigger.template(cg.uint32, cg.std_string, meshtastic_KeyVerification, cg.float_, cg.float_),
)
SendTextAction = meshtastic_ns.class_("SendTextAction", automation.Action)
SendDetectionAction = meshtastic_ns.class_("SendDetectionAction", automation.Action)
SendPositionAction = meshtastic_ns.class_("SendPositionAction", automation.Action)
SetPositionAction = meshtastic_ns.class_("SetPositionAction", automation.Action)
SendTelemetryAction = meshtastic_ns.class_("SendTelemetryAction", automation.Action)
SendEnvironmentMetricsAction = meshtastic_ns.class_("SendEnvironmentMetricsAction", automation.Action)
SendNodeInfoAction = meshtastic_ns.class_("SendNodeInfoAction", automation.Action)
SendTraceRouteAction = meshtastic_ns.class_("SendTraceRouteAction", automation.Action)


@automation.register_action(
    "meshtastic.send_text",
    SendTextAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(Meshtastic),
            cv.Required(CONF_TEXT): cv.templatable(cv.string),
            cv.Optional(CONF_CHANNEL, default=""): cv.templatable(cv.string),
            cv.Optional(CONF_TO, default=0xFFFFFFFF): cv.templatable(cv.hex_uint32_t),
            cv.Optional(CONF_WANT_ACK, default=False): cv.templatable(cv.boolean),
        }
    ),
    synchronous=True,
)
async def send_text_to_code(config, action_id, template_arg, args):
    var = cg.new_Pvariable(action_id, template_arg, await cg.get_variable(config[CONF_ID]))
    cg.add(var.set_text(await cg.templatable(config[CONF_TEXT], args, cg.std_string)))
    cg.add(var.set_channel(await cg.templatable(config[CONF_CHANNEL], args, cg.std_string)))
    cg.add(var.set_dest(await cg.templatable(config[CONF_TO], args, cg.uint32)))
    cg.add(var.set_want_ack(await cg.templatable(config[CONF_WANT_ACK], args, cg.bool_)))
    return var


@automation.register_action(
    "meshtastic.send_detection",
    SendDetectionAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(Meshtastic),
            cv.Required(CONF_TEXT): cv.templatable(cv.string),
            cv.Optional(CONF_CHANNEL, default=""): cv.templatable(cv.string),
            cv.Optional(CONF_WANT_ACK, default=False): cv.templatable(cv.boolean),
        }
    ),
    synchronous=True,
)
async def send_detection_to_code(config, action_id, template_arg, args):
    var = cg.new_Pvariable(action_id, template_arg, await cg.get_variable(config[CONF_ID]))
    cg.add(var.set_text(await cg.templatable(config[CONF_TEXT], args, cg.std_string)))
    cg.add(var.set_channel(await cg.templatable(config[CONF_CHANNEL], args, cg.std_string)))
    cg.add(var.set_want_ack(await cg.templatable(config[CONF_WANT_ACK], args, cg.bool_)))
    return var


# Common channel/want_ack fields for the origination actions.
_SEND_BASE = {
    cv.GenerateID(): cv.use_id(Meshtastic),
    cv.Optional(CONF_CHANNEL, default=""): cv.templatable(cv.string),
    cv.Optional(CONF_WANT_ACK, default=False): cv.templatable(cv.boolean),
}


async def _add_channel_want_ack(var, config, args):
    cg.add(var.set_channel(await cg.templatable(config[CONF_CHANNEL], args, cg.std_string)))
    cg.add(var.set_want_ack(await cg.templatable(config[CONF_WANT_ACK], args, cg.bool_)))


@automation.register_action(
    "meshtastic.send_position",
    SendPositionAction,
    cv.Schema(
        {
            **_SEND_BASE,
            cv.Required(CONF_LATITUDE): cv.templatable(cv.float_),
            cv.Required(CONF_LONGITUDE): cv.templatable(cv.float_),
            cv.Optional(CONF_ALTITUDE, default=0): cv.templatable(cv.int_),
            cv.Optional(CONF_PRECISION_BITS, default=32): cv.templatable(cv.int_range(min=0, max=32)),
        }
    ),
    synchronous=True,
)
async def send_position_to_code(config, action_id, template_arg, args):
    var = cg.new_Pvariable(action_id, template_arg, await cg.get_variable(config[CONF_ID]))
    cg.add(var.set_latitude(await cg.templatable(config[CONF_LATITUDE], args, cg.double)))
    cg.add(var.set_longitude(await cg.templatable(config[CONF_LONGITUDE], args, cg.double)))
    cg.add(var.set_altitude(await cg.templatable(config[CONF_ALTITUDE], args, cg.int32)))
    cg.add(var.set_precision_bits(await cg.templatable(config[CONF_PRECISION_BITS], args, cg.uint32)))
    await _add_channel_want_ack(var, config, args)
    return var


# meshtastic.set_position: update our stored position WITHOUT transmitting (no channel/want_ack). It is only
# returned as a direct reply to position requests addressed to us (see the `position:` option).
@automation.register_action(
    "meshtastic.set_position",
    SetPositionAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(Meshtastic),
            cv.Required(CONF_LATITUDE): cv.templatable(cv.float_range(min=-90, max=90)),
            cv.Required(CONF_LONGITUDE): cv.templatable(cv.float_range(min=-180, max=180)),
            cv.Optional(CONF_ALTITUDE, default=0): cv.templatable(cv.int_),
            cv.Optional(CONF_PRECISION_BITS, default=32): cv.templatable(cv.int_range(min=0, max=32)),
        }
    ),
    synchronous=True,
)
async def set_position_to_code(config, action_id, template_arg, args):
    var = cg.new_Pvariable(action_id, template_arg, await cg.get_variable(config[CONF_ID]))
    cg.add(var.set_latitude(await cg.templatable(config[CONF_LATITUDE], args, cg.double)))
    cg.add(var.set_longitude(await cg.templatable(config[CONF_LONGITUDE], args, cg.double)))
    cg.add(var.set_altitude(await cg.templatable(config[CONF_ALTITUDE], args, cg.int32)))
    cg.add(var.set_precision_bits(await cg.templatable(config[CONF_PRECISION_BITS], args, cg.uint32)))
    return var


@automation.register_action(
    "meshtastic.send_telemetry",
    SendTelemetryAction,
    cv.Schema(
        {
            **_SEND_BASE,
            cv.Optional(CONF_BATTERY_LEVEL): cv.templatable(cv.int_range(min=0, max=100)),
            cv.Optional(CONF_VOLTAGE): cv.templatable(cv.float_),
            cv.Optional(CONF_CHANNEL_UTILIZATION): cv.templatable(cv.float_),
            cv.Optional(CONF_AIR_UTIL_TX): cv.templatable(cv.float_),
            cv.Optional(CONF_UPTIME_SECONDS): cv.templatable(cv.uint32_t),
        }
    ),
    synchronous=True,
)
async def send_telemetry_to_code(config, action_id, template_arg, args):
    var = cg.new_Pvariable(action_id, template_arg, await cg.get_variable(config[CONF_ID]))
    if CONF_BATTERY_LEVEL in config:
        cg.add(var.set_battery_level(await cg.templatable(config[CONF_BATTERY_LEVEL], args, cg.uint32)))
    if CONF_VOLTAGE in config:
        cg.add(var.set_voltage(await cg.templatable(config[CONF_VOLTAGE], args, cg.float_)))
    if CONF_CHANNEL_UTILIZATION in config:
        cg.add(var.set_channel_utilization(await cg.templatable(config[CONF_CHANNEL_UTILIZATION], args, cg.float_)))
    if CONF_AIR_UTIL_TX in config:
        cg.add(var.set_air_util_tx(await cg.templatable(config[CONF_AIR_UTIL_TX], args, cg.float_)))
    if CONF_UPTIME_SECONDS in config:
        cg.add(var.set_uptime_seconds(await cg.templatable(config[CONF_UPTIME_SECONDS], args, cg.uint32)))
    await _add_channel_want_ack(var, config, args)
    return var


_ENV_FIELDS = [
    (CONF_TEMPERATURE, "set_temperature", cv.float_, cg.float_),
    (CONF_RELATIVE_HUMIDITY, "set_relative_humidity", cv.float_, cg.float_),
    (CONF_BAROMETRIC_PRESSURE, "set_barometric_pressure", cv.float_, cg.float_),
    (CONF_GAS_RESISTANCE, "set_gas_resistance", cv.float_, cg.float_),
    (CONF_VOLTAGE, "set_voltage", cv.float_, cg.float_),
    (CONF_CURRENT, "set_current", cv.float_, cg.float_),
    (CONF_DISTANCE, "set_distance", cv.float_, cg.float_),
    (CONF_LUX, "set_lux", cv.float_, cg.float_),
    (CONF_WHITE_LUX, "set_white_lux", cv.float_, cg.float_),
    (CONF_IR_LUX, "set_ir_lux", cv.float_, cg.float_),
    (CONF_UV_LUX, "set_uv_lux", cv.float_, cg.float_),
    (CONF_WIND_SPEED, "set_wind_speed", cv.float_, cg.float_),
    (CONF_WIND_GUST, "set_wind_gust", cv.float_, cg.float_),
    (CONF_WIND_LULL, "set_wind_lull", cv.float_, cg.float_),
    (CONF_WEIGHT, "set_weight", cv.float_, cg.float_),
    (CONF_RADIATION, "set_radiation", cv.float_, cg.float_),
    (CONF_RAINFALL_1H, "set_rainfall_1h", cv.float_, cg.float_),
    (CONF_RAINFALL_24H, "set_rainfall_24h", cv.float_, cg.float_),
    (CONF_SOIL_TEMPERATURE, "set_soil_temperature", cv.float_, cg.float_),
    (CONF_IAQ, "set_iaq", cv.int_range(min=0, max=65535), cg.uint32),
    (CONF_WIND_DIRECTION, "set_wind_direction", cv.int_range(min=0, max=359), cg.uint32),
    (CONF_SOIL_MOISTURE, "set_soil_moisture", cv.int_range(min=0, max=100), cg.uint32),
]


@automation.register_action(
    "meshtastic.send_environment_metrics",
    SendEnvironmentMetricsAction,
    cv.Schema(
        {
            **_SEND_BASE,
            **{cv.Optional(conf): cv.templatable(validator) for conf, _s, validator, _t in _ENV_FIELDS},
            cv.Optional(CONF_ONE_WIRE_TEMPERATURE): cv.templatable(cv.ensure_list(cv.float_)),
        }
    ),
    synchronous=True,
)
async def send_environment_metrics_to_code(config, action_id, template_arg, args):
    var = cg.new_Pvariable(action_id, template_arg, await cg.get_variable(config[CONF_ID]))
    for conf, setter, _validator, typ in _ENV_FIELDS:
        if conf in config:
            cg.add(getattr(var, setter)(await cg.templatable(config[conf], args, typ)))
    if CONF_ONE_WIRE_TEMPERATURE in config:
        templ = await cg.templatable(config[CONF_ONE_WIRE_TEMPERATURE], args, cg.std_vector.template(cg.float_))
        cg.add(var.set_one_wire_temperature(templ))
    await _add_channel_want_ack(var, config, args)
    return var


@automation.register_action(
    "meshtastic.send_node_info",
    SendNodeInfoAction,
    cv.Schema({cv.GenerateID(): cv.use_id(Meshtastic)}),
    synchronous=True,
)
async def send_node_info_to_code(config, action_id, template_arg, args):
    return cg.new_Pvariable(action_id, template_arg, await cg.get_variable(config[CONF_ID]))


@automation.register_action(
    "meshtastic.traceroute",
    SendTraceRouteAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(Meshtastic),
            cv.Required(CONF_TO): cv.templatable(cv.hex_uint32_t),
            cv.Optional(CONF_CHANNEL, default=""): cv.templatable(cv.string),
            cv.Optional(CONF_WANT_ACK, default=False): cv.templatable(cv.boolean),
        }
    ),
    synchronous=True,
)
async def traceroute_to_code(config, action_id, template_arg, args):
    var = cg.new_Pvariable(action_id, template_arg, await cg.get_variable(config[CONF_ID]))
    cg.add(var.set_dest(await cg.templatable(config[CONF_TO], args, cg.uint32)))
    cg.add(var.set_channel(await cg.templatable(config[CONF_CHANNEL], args, cg.std_string)))
    cg.add(var.set_want_ack(await cg.templatable(config[CONF_WANT_ACK], args, cg.bool_)))
    return var


def _expand_psk_index(idx):
    # Meshtastic 1-byte PSK: 0 = no encryption, otherwise the default key with its last byte
    # bumped by (idx - 1). Any byte value 0-255 is valid (idx 1 == the unmodified default key).
    if idx == 0:
        return []
    if 1 <= idx <= 255:
        key = list(DEFAULT_PSK)
        key[-1] = (key[-1] + idx - 1) & 0xFF
        return key
    raise cv.Invalid(f"PSK index must be 0-255, got {idx}")


def _psk_bytes(value):
    if isinstance(value, int):
        return _expand_psk_index(value)
    if not isinstance(value, str):
        raise cv.Invalid("psk must be a string or an index 0-255")
    text = value.strip()
    low = text.lower()
    if low == "none":
        return []
    if low == "default":
        return list(DEFAULT_PSK)
    try:
        return _expand_psk_index(int(text, 0))
    except ValueError:
        pass
    hexstr = text[2:] if low.startswith("0x") else text
    if len(hexstr) in (32, 64) and all(c in "0123456789abcdefABCDEF" for c in hexstr):
        return list(bytes.fromhex(hexstr))
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise cv.Invalid("psk must be 'none', 'default', an index 0-255, hex, or base64 (16/32 bytes)")
    if len(raw) == 0:
        return []
    if len(raw) == 1:
        return _expand_psk_index(raw[0])
    if len(raw) in (16, 32):
        return list(raw)
    raise cv.Invalid("psk base64 must decode to 1, 16, or 32 bytes")


def validate_psk(value):
    return base64.b64encode(bytes(_psk_bytes(value))).decode()


def validate_private_key(value):
    # Curve25519 private key: 32 raw bytes, given as base64
    value = cv.string_strict(value)
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise cv.Invalid("private_key must be base64")
    if len(raw) != 32:
        raise cv.Invalid(f"private_key must decode to 32 bytes, got {len(raw)}")
    return value


def validate_public_key(value):
    # Curve25519 public key: 32 raw bytes, given as base64 (as shown by `meshtastic --info`)
    value = cv.string_strict(value)
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise cv.Invalid("public_key must be base64")
    if len(raw) != 32:
        raise cv.Invalid(f"public_key must decode to 32 bytes, got {len(raw)}")
    return list(raw)


# Statically known peers: seeded into the node DB at boot (pinned as favorites, never evicted) so DMs to
# them can be PKC-encrypted immediately, without first exchanging NodeInfo over the air.
KNOWN_NODE_SCHEMA = cv.Schema(
    {
        cv.Required(CONF_NODE_NUM): cv.hex_uint32_t,
        cv.Required(CONF_PUBLIC_KEY): validate_public_key,
        cv.Optional(CONF_LONG_NAME, default=""): cv.All(cv.string, cv.Length(max=39)),
        cv.Optional(CONF_SHORT_NAME, default=""): cv.All(cv.string, cv.Length(max=4)),
        cv.Optional(CONF_HW_MODEL, default="UNSET"): cv.enum(_enums.HARDWARE_MODELS, upper=True),
        # No default: an omitted role keeps the persisted one (new entries get CLIENT).
        cv.Optional(CONF_ROLE): cv.enum(_enums.ROLES, upper=True),
    }
)


# Sentinel passed to add_known_node() when `role:` is omitted (matches Meshtastic::KNOWN_NODE_ROLE_UNSET).
KNOWN_NODE_ROLE_UNSET = 0xFFFFFFFF


# Static own position: stored only (no transmission). Used to answer position requests addressed to us
# (POSITION_APP want_response) with a direct reply to the requester.
STATIC_POSITION_SCHEMA = cv.Schema(
    {
        cv.Required(CONF_LATITUDE): cv.float_range(min=-90, max=90),
        cv.Required(CONF_LONGITUDE): cv.float_range(min=-180, max=180),
        cv.Optional(CONF_ALTITUDE, default=0): cv.int_,
        cv.Optional(CONF_PRECISION_BITS, default=32): cv.int_range(min=0, max=32),
    }
)


def validate_known_nodes(value):
    value = cv.ensure_list(KNOWN_NODE_SCHEMA)(value)
    seen = set()
    for node in value:
        num = node[CONF_NODE_NUM]
        if num in (0, 0xFFFFFFFF):
            raise cv.Invalid(f"known_nodes: invalid node_num 0x{num:08x}")
        if num in seen:
            raise cv.Invalid(f"known_nodes: duplicate node_num 0x{num:08x}")
        seen.add(num)
    return value


CHANNEL_SCHEMA = cv.Schema(
    {
        cv.Required(CONF_NAME): cv.All(cv.string, cv.Length(max=11)),
        cv.Optional(CONF_PSK, default="default"): cv.sensitive(validate_psk),
        cv.Optional(CONF_UPLINK, default=False): cv.boolean,
        cv.Optional(CONF_DOWNLINK, default=False): cv.boolean,
    }
)


def _sector_multiple(value):
    if value % EXT_FLASH_SECTOR != 0:
        raise cv.Invalid(
            f"must be a multiple of the {EXT_FLASH_SECTOR}-byte erase sector (use KiB/MiB, e.g. 512KiB; KB is 1000)"
        )
    return value


def _flash_bytes(value):
    """Byte count: plain number, or with a binary (KiB/MiB) or metric (kB/MB) unit."""
    if isinstance(value, int):
        return cv.positive_int(value)
    m = re.match(r"^\s*([0-9]+)\s*(KiB|MiB)\s*$", str(value))
    if m:
        return int(m.group(1)) * (1024 if m.group(2) == "KiB" else 1024 * 1024)
    return cv.validate_bytes(value)


def _validate_ext_flash_platform(value):
    if not CORE.using_zephyr:
        raise cv.Invalid("node_db_external_flash is only supported on Zephyr (nRF52)")
    return value


# Node DB on the board's external NOR flash (devicetree nordic,qspi-nor or jedec,spi-nor), e.g. the
# XIAO nRF52840's 2 MB P25Q16H, instead of the internal settings partition. Saves rotate through
# the region (wear levelling); the previous copy stays valid until a new one is fully written.
NODE_DB_EXTERNAL_FLASH_SCHEMA = cv.All(
    _validate_ext_flash_platform,
    cv.Schema(
        {
            cv.Optional(CONF_OFFSET, default=0): cv.All(cv.hex_uint32_t, _sector_multiple),
            cv.Optional(CONF_SIZE, default=512 * 1024): cv.All(_flash_bytes, _sector_multiple),
        }
    ),
)


def _validate_node_db_external_flash(config):
    if CONF_NODE_DB_EXTERNAL_FLASH in config and not config[CONF_PERSIST_NODE_DB]:
        raise cv.Invalid(f"{CONF_NODE_DB_EXTERNAL_FLASH} requires {CONF_PERSIST_NODE_DB}: true")
    return config


def _validate_udp_platform(value):
    # The bridge joins an IPv4 multicast group: Zephyr (nRF52) builds an IPv6-only stack, ESP8266 lacks ip_mreq.
    if CORE.using_zephyr:
        raise cv.Invalid("udp is not supported on Zephyr/nRF52 (IPv6-only network stack, no IPv4 multicast)")
    if CORE.is_esp8266:
        raise cv.Invalid("udp is not supported on ESP8266 (its socket layer has no IPv4 multicast membership)")
    return value


UDP_SCHEMA = cv.All(
    _validate_udp_platform,
    cv.Schema(
        {
            # Meshtastic-over-UDP local bridge. Default group 224.0.0.69:4403 (matches firmware; note the
            # group lies in a reserved range, so it can be overridden).
            cv.Optional(CONF_ADDRESS, default="224.0.0.69"): cv.string,
            cv.Optional(CONF_PORT, default=4403): cv.port,
        }
    ),
)

# MQTT gateway
MAP_REPORTING_SCHEMA = cv.Schema(
    {
        cv.Optional(CONF_ENABLED, default=True): cv.boolean,
        cv.Optional(CONF_INTERVAL, default="1h"): cv.All(
            cv.positive_time_period_seconds, cv.Range(min=cv.TimePeriod(hours=1))
        ),
        cv.Optional(CONF_POSITION_PRECISION, default=14): cv.int_range(min=0, max=32),
    }
)

MQTT_SCHEMA = cv.Schema(
    {
        cv.Optional(CONF_ROOT_TOPIC, default="msh"): cv.string,
        cv.Required(CONF_REGION): cv.string,
        cv.Optional(CONF_ENCRYPTION_ENABLED, default=True): cv.boolean,
        cv.Optional(CONF_JSON, default=True): cv.boolean,
        cv.Optional(CONF_MAP_REPORTING): MAP_REPORTING_SCHEMA,
    }
)

# Remote hardware: map a Meshtastic GPIO bit number onto a declared ESPHome switch (read+write) or
# binary_sensor (read+watch)
REMOTE_HW_PIN_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.Required(CONF_GPIO): cv.int_range(min=0, max=63),
            cv.Optional(CONF_SWITCH): cv.use_id(switch.Switch),
            cv.Optional(CONF_BINARY_SENSOR): cv.use_id(binary_sensor.BinarySensor),
        }
    ),
    cv.has_exactly_one_key(CONF_SWITCH, CONF_BINARY_SENSOR),
)

REMOTE_HARDWARE_SCHEMA = cv.Schema(
    {
        cv.Required(CONF_CHANNEL): cv.string,
        cv.Required(CONF_PINS): cv.ensure_list(REMOTE_HW_PIN_SCHEMA),
    }
)

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(Meshtastic),
        cv.Required(CONF_RADIO): cv.use_id(spi.SPIDevice),
        cv.Optional(CONF_LONG_NAME): cv.All(cv.string, cv.Length(max=40)),
        cv.Optional(CONF_SHORT_NAME): cv.All(cv.string, cv.Length(max=4)),
        cv.Optional(CONF_NODE_NUM): cv.hex_uint32_t,
        cv.Optional(CONF_PRIVATE_KEY): cv.sensitive(validate_private_key),  # else generated + persisted on first boot
        cv.Optional(CONF_ROLE, default="CLIENT"): cv.enum(_enums.ROLES, upper=True),
        cv.Optional(CONF_HOP_LIMIT, default=3): cv.int_range(min=0, max=7),
        cv.Optional(CONF_NODE_INFO_INTERVAL, default="3h"): validate_node_info_interval,
        cv.Optional(CONF_HW_MODEL, default="DIY_V1"): cv.enum(_enums.HARDWARE_MODELS, upper=True),
        cv.Optional(CONF_NODE_DB_SIZE): cv.int_range(min=0, max=500),  # 0 disables the node DB
        cv.Optional(CONF_REQUEST_UNKNOWN_NODE_INFO, default=False): cv.boolean,
        cv.Optional(CONF_PERSIST_NODE_DB, default=True): cv.boolean,
        cv.Optional(CONF_NODE_DB_EXTERNAL_FLASH): NODE_DB_EXTERNAL_FLASH_SCHEMA,
        cv.Optional(CONF_ON_PACKET): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(PacketTrigger)}
        ),
        cv.Optional(CONF_ON_TEXT): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(TextTrigger)}
        ),
        cv.Optional(CONF_ON_NODEINFO): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(NodeInfoTrigger)}
        ),
        cv.Optional(CONF_ON_POSITION): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(PositionTrigger)}
        ),
        cv.Optional(CONF_ON_TELEMETRY): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(TelemetryTrigger)}
        ),
        cv.Optional(CONF_ON_ENVIRONMENT_METRICS): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(EnvironmentTrigger)}
        ),
        cv.Optional(CONF_ON_AIR_QUALITY_METRICS): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(AirQualityTrigger)}
        ),
        cv.Optional(CONF_ON_POWER_METRICS): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(PowerTrigger)}
        ),
        cv.Optional(CONF_ON_LOCAL_STATS): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(LocalStatsTrigger)}
        ),
        cv.Optional(CONF_ON_HEALTH_METRICS): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(HealthTrigger)}
        ),
        cv.Optional(CONF_ON_TRACEROUTE_RESPONSE): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(TraceRouteResponseTrigger)}
        ),
        cv.Optional(CONF_ON_TRACEROUTE_REQUEST): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(TraceRouteRequestTrigger)}
        ),
        cv.Optional(CONF_ON_NEIGHBOR_INFO): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(NeighborInfoTrigger)}
        ),
        cv.Optional(CONF_ON_WAYPOINT): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(WaypointTrigger)}
        ),
        cv.Optional(CONF_ON_DETECTION): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(DetectionTrigger)}
        ),
        cv.Optional(CONF_ON_REPLY): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(ReplyTrigger)}
        ),
        cv.Optional(CONF_ON_RANGE_TEST): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(RangeTestTrigger)}
        ),
        cv.Optional(CONF_ON_KEY_VERIFICATION): automation.validate_automation(
            {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(KeyVerificationTrigger)}
        ),
        cv.Optional(CONF_NEIGHBOR_INFO_INTERVAL): validate_neighbor_info_interval,  # omit to disable
        cv.Optional(CONF_UDP): UDP_SCHEMA,
        cv.Optional(CONF_MQTT): MQTT_SCHEMA,
        cv.Optional(CONF_REMOTE_HARDWARE): REMOTE_HARDWARE_SCHEMA,
        cv.Optional(CONF_CHANNELS): cv.ensure_list(CHANNEL_SCHEMA),
        cv.Optional(CONF_KNOWN_NODES): validate_known_nodes,
        cv.Optional(CONF_POSITION): STATIC_POSITION_SCHEMA,
    }
).extend(cv.COMPONENT_SCHEMA)
CONFIG_SCHEMA = cv.All(CONFIG_SCHEMA, _validate_node_db_external_flash)


async def to_code(config):
    if CORE.is_esp32:
        from esphome.components import esp32

        # ESPHome 2026.11 trims mbedTLS; PKI direct messages need AES-CCM and X25519.
        if hasattr(esp32, "require_mbedtls_tls_extras"):
            esp32.require_mbedtls_tls_extras(["CONFIG_MBEDTLS_CCM_C"])
        if hasattr(esp32, "require_mbedtls_ecp"):
            esp32.require_mbedtls_ecp()
    if CORE.using_zephyr:
        # crypto.cpp uses the PSA Crypto API on Zephyr (nRF Connect SDK nrf_security)
        from esphome.components.nrf52.framework import include_west_project
        from esphome.components.zephyr import zephyr_add_prj_conf
        from esphome.const import KEY_CORE, KEY_FRAMEWORK_VERSION

        include_west_project("mbedtls")
        if CORE.data[KEY_CORE][KEY_FRAMEWORK_VERSION] >= cv.Version(2, 7, 0):
            include_west_project("oberon-psa-crypto")
        for opt in (
            "NRF_SECURITY",
            "MBEDTLS_PSA_CRYPTO_C",
            "PSA_WANT_KEY_TYPE_AES",
            "PSA_WANT_ALG_CTR",  # channel encryption
            "PSA_WANT_ALG_CCM",  # PKI direct messages
            "PSA_WANT_ALG_ECDH",  # X25519
            "PSA_WANT_ECC_MONTGOMERY_255",
            "PSA_WANT_KEY_TYPE_ECC_KEY_PAIR_IMPORT",
            "PSA_WANT_KEY_TYPE_ECC_KEY_PAIR_DERIVE",
            "PSA_WANT_ALG_SHA_256",
        ):
            zephyr_add_prj_conf(opt, True)

    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    radio = await cg.get_variable(config[CONF_RADIO])
    cg.add(var.set_radio(radio))

    if CONF_LONG_NAME in config:
        cg.add(var.set_long_name(config[CONF_LONG_NAME]))
    if CONF_SHORT_NAME in config:
        cg.add(var.set_short_name(config[CONF_SHORT_NAME]))
    if CONF_NODE_NUM in config:
        cg.add(var.set_node_num(config[CONF_NODE_NUM]))
    if CONF_PRIVATE_KEY in config:
        cg.add(var.set_private_key(list(base64.b64decode(config[CONF_PRIVATE_KEY]))))
    cg.add(var.set_role(config[CONF_ROLE]))
    cg.add(var.set_hop_limit(config[CONF_HOP_LIMIT]))
    cg.add(var.set_node_info_interval(config[CONF_NODE_INFO_INTERVAL]))
    if CONF_NEIGHBOR_INFO_INTERVAL in config:
        cg.add(var.set_neighbor_info_interval(config[CONF_NEIGHBOR_INFO_INTERVAL]))
    cg.add(var.set_hw_model(config[CONF_HW_MODEL]))
    node_db_size = config[CONF_NODE_DB_SIZE] if CONF_NODE_DB_SIZE in config else default_node_db_size()
    cg.add(var.set_node_db_size(node_db_size))
    cg.add(var.set_request_unknown_node_info(config[CONF_REQUEST_UNKNOWN_NODE_INFO]))
    cg.add(var.set_persist_node_db(config[CONF_PERSIST_NODE_DB]))
    if CONF_NODE_DB_EXTERNAL_FLASH in config:
        from esphome.components.zephyr import zephyr_add_prj_conf

        ext = config[CONF_NODE_DB_EXTERNAL_FLASH]
        zephyr_add_prj_conf("FLASH", True)
        zephyr_add_prj_conf("CRC", True)
        cg.add_define("USE_MESHTASTIC_NODEDB_EXT_FLASH")
        cg.add(var.set_node_db_external_flash(ext[CONF_OFFSET], ext[CONF_SIZE]))
    if CONF_UDP in config:
        cg.add(var.set_udp(config[CONF_UDP][CONF_ADDRESS], config[CONF_UDP][CONF_PORT]))

    if CONF_MQTT in config:
        mqtt_conf = config[CONF_MQTT]
        cg.add(var.set_mqtt_enabled(True))
        cg.add(var.set_mqtt_root_topic(mqtt_conf[CONF_ROOT_TOPIC]))
        cg.add(var.set_mqtt_region(mqtt_conf[CONF_REGION]))
        cg.add(var.set_mqtt_encryption_enabled(mqtt_conf[CONF_ENCRYPTION_ENABLED]))
        cg.add(var.set_mqtt_json_enabled(mqtt_conf[CONF_JSON]))
        if CONF_MAP_REPORTING in mqtt_conf:
            mr = mqtt_conf[CONF_MAP_REPORTING]
            cg.add(
                var.set_mqtt_map_reporting(
                    mr[CONF_ENABLED],
                    int(mr[CONF_INTERVAL].total_seconds),
                    mr[CONF_POSITION_PRECISION],
                )
            )

    if CONF_REMOTE_HARDWARE in config:
        rh = config[CONF_REMOTE_HARDWARE]
        cg.add(var.set_remote_hardware(rh[CONF_CHANNEL]))
        for pin in rh[CONF_PINS]:
            if CONF_SWITCH in pin:
                sw = await cg.get_variable(pin[CONF_SWITCH])
                cg.add(var.add_remote_hw_switch(pin[CONF_GPIO], sw))
            else:
                bs = await cg.get_variable(pin[CONF_BINARY_SENSOR])
                cg.add(var.add_remote_hw_binary_sensor(pin[CONF_GPIO], bs))

    for ch in config.get(CONF_CHANNELS, []):
        cg.add(var.add_channel(ch[CONF_NAME], list(base64.b64decode(ch[CONF_PSK])), ch[CONF_UPLINK], ch[CONF_DOWNLINK]))

    if pos := config.get(CONF_POSITION):
        cg.add(
            var.set_static_position(
                pos[CONF_LATITUDE], pos[CONF_LONGITUDE], pos[CONF_ALTITUDE], pos[CONF_PRECISION_BITS]
            )
        )

    for kn in config.get(CONF_KNOWN_NODES, []):
        cg.add(
            var.add_known_node(
                kn[CONF_NODE_NUM],
                kn[CONF_PUBLIC_KEY],
                kn[CONF_LONG_NAME],
                kn[CONF_SHORT_NAME],
                kn[CONF_HW_MODEL],
                kn.get(CONF_ROLE, KNOWN_NODE_ROLE_UNSET),
            )
        )

    for conf in config.get(CONF_ON_PACKET, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.uint32, "to"),
                (cg.uint32, "portnum"),
                (cg.std_vector.template(cg.uint8), "payload"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )
    for conf in config.get(CONF_ON_TEXT, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.uint32, "to"),
                (cg.std_string, "channel"),
                (cg.std_string, "text"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )
    for conf in config.get(CONF_ON_NODEINFO, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.std_string, "channel"),
                (meshtastic_User, "user"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )
    for conf in config.get(CONF_ON_POSITION, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.std_string, "channel"),
                (meshtastic_Position, "position"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )
    for conf in config.get(CONF_ON_TELEMETRY, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.std_string, "channel"),
                (meshtastic_DeviceMetrics, "metrics"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )
    # All remaining telemetry-variant triggers share the (from, channel, <metrics struct>, rssi, snr) shape.
    for conf_key, struct_t in (
        (CONF_ON_ENVIRONMENT_METRICS, meshtastic_EnvironmentMetrics),
        (CONF_ON_AIR_QUALITY_METRICS, meshtastic_AirQualityMetrics),
        (CONF_ON_POWER_METRICS, meshtastic_PowerMetrics),
        (CONF_ON_LOCAL_STATS, meshtastic_LocalStats),
        (CONF_ON_HEALTH_METRICS, meshtastic_HealthMetrics),
    ):
        for conf in config.get(conf_key, []):
            trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
            await automation.build_automation(
                trigger,
                [
                    (cg.uint32, "from"),
                    (cg.std_string, "channel"),
                    (struct_t, "metrics"),
                    (cg.float_, "rssi"),
                    (cg.float_, "snr"),
                ],
                conf,
            )

    for conf in config.get(CONF_ON_TRACEROUTE_RESPONSE, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.std_string, "channel"),
                (meshtastic_RouteDiscovery, "route"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )
    for conf in config.get(CONF_ON_TRACEROUTE_REQUEST, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.std_string, "channel"),
                (meshtastic_RouteDiscovery, "route"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )

    for conf in config.get(CONF_ON_NEIGHBOR_INFO, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.std_string, "channel"),
                (meshtastic_NeighborInfo, "info"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )

    for conf in config.get(CONF_ON_WAYPOINT, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.std_string, "channel"),
                (meshtastic_Waypoint, "waypoint"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )

    # Text-payload triggers (detection / reply / range_test) share (from, channel, text, rssi, snr).
    for conf_key in (CONF_ON_DETECTION, CONF_ON_REPLY, CONF_ON_RANGE_TEST):
        for conf in config.get(conf_key, []):
            trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
            await automation.build_automation(
                trigger,
                [
                    (cg.uint32, "from"),
                    (cg.std_string, "channel"),
                    (cg.std_string, "text"),
                    (cg.float_, "rssi"),
                    (cg.float_, "snr"),
                ],
                conf,
            )

    for conf in config.get(CONF_ON_KEY_VERIFICATION, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger,
            [
                (cg.uint32, "from"),
                (cg.std_string, "channel"),
                (meshtastic_KeyVerification, "kv"),
                (cg.float_, "rssi"),
                (cg.float_, "snr"),
            ],
            conf,
        )
