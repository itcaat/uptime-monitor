"""Read and validate the entire configuration before any network access."""

import os
import re
from urllib.parse import urlsplit

import yaml


class ConfigError(ValueError):
    pass


class Loader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise ConfigError(
                f"duplicate YAML key near line {node.start_mark.line + 1}"
            )
        return result


def require(condition, field):
    if not condition:
        raise ConfigError(f"invalid {field}")


def fields(obj, allowed, location):
    require(isinstance(obj, dict), location)
    for key in obj:
        require(key in allowed, f"field in {location}")


def duration(value):
    require(isinstance(value, str), "timeout")
    units = {
        "ns": 1e-9,
        "us": 1e-6,
        "µs": 1e-6,
        "μs": 1e-6,
        "ms": 0.001,
        "s": 1,
        "m": 60,
        "h": 3600,
    }
    total = 0.0
    rest = value.removeprefix("+")
    while rest:
        match = re.match(r"(\d+(?:\.\d*)?|\.\d+)(ns|us|µs|μs|ms|s|m|h)", rest)
        require(match, "timeout")
        total += float(match[1]) * units[match[2]]
        rest = rest[match.end() :]
    require(1e-9 <= total <= 9223372036, "timeout")
    return total


DEFAULTS = {"timeout": "5s", "failure_threshold": 3, "recovery_threshold": 1}
REDIRECTS = {301, 302, 303, 307, 308}


def validate_rules(obj):
    for key in ("failure_threshold", "recovery_threshold"):
        if key in obj:
            require(type(obj[key]) is int and obj[key] > 0, key)
    if "timeout" in obj:
        duration(obj["timeout"])


def validate_url(value, field="url"):
    require(isinstance(value, str), field)
    try:
        u = urlsplit(value)
        valid = (
            u.scheme in ("https", "http")
            and u.hostname
            and u.username is None
            and u.port != 0
            and not re.search(r"[\s\\]", value)
        )
    except ValueError:
        valid = False
    require(valid, field)


def parse(text):
    try:
        config = yaml.load(text, Loader=Loader)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        raise ConfigError(
            f"invalid YAML at line {mark.line + 1 if mark else '?'}"
        ) from None
    fields(config, {"checks", "settings", "notifications", "report"}, "config")
    settings = config.setdefault("settings", {})
    fields(settings, DEFAULTS.keys() | {"fail_on"}, "settings")
    validate_rules(settings)
    require(
        settings.setdefault("fail_on", "incident")
        in ("incident", "unhealthy", "never"),
        "fail_on",
    )
    report = config.setdefault("report", {})
    fields(report, {"enabled", "title", "history_days"}, "report")
    require(type(report.setdefault("enabled", False)) is bool, "report.enabled")
    require(
        isinstance(report.setdefault("title", "Service status"), str), "report.title"
    )
    days = report.setdefault("history_days", 90)
    require(type(days) is int and 1 <= days <= 90, "history_days")
    checks = config.get("checks")
    require(isinstance(checks, list) and checks, "checks")
    ids = set()
    for i, check in enumerate(checks):
        loc = f"checks[{i}]"
        fields(
            check,
            DEFAULTS.keys()
            | {
                "id",
                "type",
                "name",
                "public",
                "url",
                "expected_status",
                "host",
                "port",
            },
            loc,
        )
        uid = check.get("id")
        require(
            isinstance(uid, str)
            and re.fullmatch(r"[a-zA-Z0-9._-]+", uid)
            and uid not in ids,
            loc + ".id",
        )
        ids.add(uid)
        require(isinstance(check.setdefault("name", uid), str), loc + ".name")
        require(type(check.setdefault("public", False)) is bool, loc + ".public")
        for key, default in DEFAULTS.items():
            check.setdefault(key, settings.get(key, default))
        validate_rules(check)
        if check.get("type") == "http":
            require("host" not in check and "port" not in check, loc)
            validate_url(check.get("url"), loc + ".url")
            status = check.setdefault("expected_status", 200)
            require(
                type(status) is int
                and 200 <= status <= 599
                and status not in REDIRECTS,
                loc + ".expected_status",
            )
        else:
            require(check.get("type") == "tcp", loc + ".type")
            require("url" not in check and "expected_status" not in check, loc)
            host, port = check.get("host"), check.get("port")
            require(
                isinstance(host, str) and re.fullmatch(r"[^\s/]+", host), loc + ".host"
            )
            require(type(port) is int and 1 <= port <= 65535, loc + ".port")
    channels = config.setdefault("notifications", {})
    fields(channels, {"telegram", "webhook"}, "notifications")
    for name, options in channels.items():
        fields(options, {"enabled"}, name)
        require(type(options.get("enabled", False)) is bool, name + ".enabled")
        if not options.get("enabled"):
            continue
        if name == "telegram":
            require(
                os.getenv("TELEGRAM_CHAT_ID") and os.getenv("TELEGRAM_BOT_TOKEN"),
                "Telegram credentials",
            )
        else:
            endpoint = os.getenv("WEBHOOK_URL")
            validate_url(endpoint, "WEBHOOK_URL")
            require(endpoint.startswith("https://"), "WEBHOOK_URL")
    return config
