"""Strict YAML configuration loader for model routes."""

from dataclasses import dataclass
import ipaddress
import math
from typing import Any
from urllib.parse import urlsplit

import yaml
from yaml.constructor import ConstructorError


class ConfigError(ValueError):
    """Raised when configuration is invalid or unsafe to apply."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader that refuses repeated mapping keys."""


def _construct_unique_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False):
    loader.flatten_mapping(node)
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in result
        except TypeError as exc:
            raise ConstructorError("while constructing a mapping", node.start_mark,
                                   "unhashable mapping key", key_node.start_mark) from exc
        if duplicate:
            raise ConstructorError("while constructing a mapping", node.start_mark,
                                   f"duplicate key {key!r}", key_node.start_mark)
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
                                 _construct_unique_mapping)


@dataclass(frozen=True)
class ModelRoute:
    source_model_id: str
    target_model_id: str
    request_overrides: dict[str, Any] | None


@dataclass(frozen=True)
class ProxyConfig:
    host: str
    port: int
    upstream_url: str
    routes: tuple[ModelRoute, ...]
    route_by_id: dict[str, ModelRoute]

    @property
    def catalogue_routes(self) -> tuple[ModelRoute, ...]:
        return self.routes

    def resolve(self, model_id: str) -> ModelRoute | None:
        return self.route_by_id.get(model_id)


def _mapping(value: Any, description: str) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{description} must be a mapping")
    if any(not isinstance(key, str) for key in value):
        raise ConfigError(f"{description} keys must be strings")
    return value


def _reject_unknown(value: dict, allowed: set[str], description: str) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ConfigError(f"unknown {description} field(s): {', '.join(unknown)}")


def _identifier(value: Any, description: str) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ConfigError(f"{description} must be a non-empty string without surrounding whitespace")
    if any(ord(char) < 32 for char in value):
        raise ConfigError(f"{description} must not contain control characters")
    return value


def _upstream_url(value: Any) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ConfigError("upstream_url must be an HTTPS origin URL")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise ConfigError("upstream_url must be an HTTPS origin URL") from None
    if (parsed.scheme not in {"https", "http"} or not parsed.hostname or
            parsed.username is not None or parsed.password is not None or
            parsed.path not in {"", "/"} or parsed.query or parsed.fragment or
            (port is not None and not 1 <= port <= 65535)):
        raise ConfigError("upstream_url must be an HTTPS origin URL")
    if parsed.scheme == "http":
        try:
            loopback = ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            loopback = parsed.hostname.lower() == "localhost"
        if not loopback:
            raise ConfigError("plain HTTP upstream is allowed only on loopback")
    return f"{parsed.scheme}://{parsed.netloc}"


def _json_value(value: Any, description: str) -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if math.isfinite(value):
            return
        raise ConfigError(f"{description} must contain only finite JSON numbers")
    if isinstance(value, list):
        for item in value:
            _json_value(item, description)
        return
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ConfigError(f"{description} keys must be strings")
        for item in value.values():
            _json_value(item, description)
        return
    raise ConfigError(f"{description} must contain only JSON-compatible values")


def load_config_text(text: str) -> ProxyConfig:
    """Parse and validate the complete config, refusing partial application."""
    try:
        raw = yaml.load(text, Loader=_UniqueKeyLoader)
    except yaml.YAMLError as exc:
        # Do not include excerpts or YAML scalar values in errors; they might
        # contain credentials copied into a malformed config by mistake.
        problem = "duplicate mapping key" if "duplicate key" in str(exc) else "malformed YAML"
        raise ConfigError(f"configuration contains {problem}") from None
    root = _mapping(raw, "configuration")
    _reject_unknown(root, {"listen", "upstream_url", "models"}, "configuration")
    upstream = _upstream_url(root.get("upstream_url"))

    listen_raw = root.get("listen", {})
    listen = _mapping(listen_raw, "listen")
    _reject_unknown(listen, {"host", "port"}, "listen")
    host = listen.get("host", "127.0.0.1")
    if not isinstance(host, str):
        raise ConfigError("listen.host must be a loopback IP address")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        raise ConfigError("listen.host must be a loopback IP address") from None
    if not address.is_loopback:
        raise ConfigError("listen.host must be a loopback IP address")
    port = listen.get("port", 8000)
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ConfigError("listen.port must be an integer from 1 to 65535")

    model_list = root.get("models")
    if not isinstance(model_list, list) or not model_list:
        raise ConfigError("models must be a non-empty list")

    routes: list[ModelRoute] = []
    source_ids: set[str] = set()
    exposed_ids: set[str] = set()
    for index, item in enumerate(model_list, start=1):
        entry = _mapping(item, f"models[{index}]")
        _reject_unknown(entry, {"source_model_id", "target_model_id", "request_overrides"},
                        f"models[{index}]")
        source = _identifier(entry.get("source_model_id"), f"models[{index}].source_model_id")
        target = (_identifier(entry["target_model_id"], f"models[{index}].target_model_id")
                  if "target_model_id" in entry else source)
        overrides = None
        if "request_overrides" in entry:
            overrides = entry["request_overrides"]
            overrides = _mapping(overrides, f"models[{index}].request_overrides")
            if "model" in overrides:
                raise ConfigError("request_overrides must not replace the model field")
            _json_value(overrides, f"models[{index}].request_overrides")
        if source in source_ids:
            raise ConfigError("source_model_id values must be unique")
        if target in exposed_ids:
            raise ConfigError("target model IDs must be unique")
        source_ids.add(source)
        exposed_ids.add(target)
        routes.append(ModelRoute(source, target, overrides))

    if len(source_ids | exposed_ids) != len(source_ids) + len(exposed_ids):
        # Source IDs are accepted as input alongside target IDs, so collisions
        # would make reverse mapping ambiguous even if catalogue listing works.
        for route in routes:
            if route.target_model_id != route.source_model_id and route.target_model_id in source_ids:
                raise ConfigError("a target_model_id must not collide with any source_model_id")

    route_by_id: dict[str, ModelRoute] = {}
    for route in routes:
        route_by_id[route.source_model_id] = route
        route_by_id[route.target_model_id] = route
    return ProxyConfig(host, port, upstream, tuple(routes), route_by_id)


def load_config(path: str) -> ProxyConfig:
    """Load UTF-8 config while avoiding echoing its contents in errors."""
    try:
        with open(path, "r", encoding="utf-8") as config_file:
            return load_config_text(config_file.read())
    except OSError as exc:
        raise ConfigError(f"cannot read configuration file ({type(exc).__name__})") from None
    except UnicodeError:
        raise ConfigError("configuration file must be valid UTF-8") from None