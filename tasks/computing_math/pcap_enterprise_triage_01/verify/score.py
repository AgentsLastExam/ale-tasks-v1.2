import json
import math
import re
from datetime import datetime
from typing import Any, Iterable

RFC3339_DATETIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)

def _normalize_string(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()

def _normalize_optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None

def _normalize_object(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

def _normalize_c2_servers(servers: Iterable[dict[str, Any]]) -> list[tuple[str, int, str, str]]:
    normalized = []
    for server in servers:
        normalized.append(
            (
                _normalize_string(server.get("ip")),
                int(server.get("port")),
                _normalize_string(server.get("protocol")).lower(),
                _normalize_string(server.get("first_seen")),
            )
        )
    return sorted(normalized)

def _normalize_infection_chain(steps: Iterable[dict[str, Any]]) -> list[tuple[int, str, str, str, str | None]]:
    normalized = []
    for step in steps:
        normalized.append(
            (
                int(step.get("step")),
                _normalize_string(step.get("timestamp")),
                _normalize_string(step.get("src_ip")),
                _normalize_string(step.get("dst_ip")),
                _normalize_optional_string(step.get("url_or_domain")),
            )
        )
    return normalized

def _normalize_ioc_list(values: Iterable[Any]) -> list[str]:
    return sorted({_normalize_string(value) for value in values if _normalize_string(value)})

def _score_equal(actual: Any, expected: Any) -> float:
    return 1.0 if actual == expected else 0.0

def _has_required_top_level_keys(report: dict[str, Any]) -> tuple[bool, list[str]]:
    required = [
        "malware_family",
        "compromised_host",
        "initial_vector",
        "c2_servers",
        "infection_chain",
        "exfiltration",
        "iocs",
    ]
    missing = [key for key in required if key not in report]
    return (len(missing) == 0, missing)

def _type_matches(value: Any, expected_type: str) -> bool:
    if expected_type == "object":
        return isinstance(value, dict)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "null":
        return value is None
    return True

def _is_rfc3339_datetime(value: str) -> bool:
    if not RFC3339_DATETIME_RE.match(value):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True

def _validate_schema(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    errors: list[str] = []

    expected_type = schema.get("type")
    if expected_type is not None:
        allowed_types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_type_matches(value, item) for item in allowed_types):
            return [f"{path}: expected {allowed_types}, got {type(value).__name__}"]

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']!r}")

    if schema.get("format") == "date-time":
        if not isinstance(value, str):
            errors.append(f"{path}: date-time format requires string value")
        elif not _is_rfc3339_datetime(value):
            errors.append(f"{path}: invalid date-time value {value!r}")

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required key {key!r}")
        properties = schema.get("properties", {})
        for key, subschema in properties.items():
            if key in value:
                errors.extend(_validate_schema(value[key], subschema, f"{path}.{key}"))
        return errors

    if isinstance(value, list):
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(value):
                errors.extend(_validate_schema(item, item_schema, f"{path}[{idx}]"))
        return errors

    return errors

def _load_hidden_reference(reference_text: str) -> dict[str, Any]:
    return json.loads(reference_text)

def _score_report(actual: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
    actual_initial = actual.get("initial_vector", {})
    expected_initial = expected.get("initial_vector", {})
    actual_exfil = actual.get("exfiltration", {})
    expected_exfil = expected.get("exfiltration", {})
    actual_iocs = actual.get("iocs", {})
    expected_iocs = expected.get("iocs", {})

    component_scores = {
        "malware_family": 0.15
        * _score_equal(
            _normalize_string(actual.get("malware_family")).lower(),
            _normalize_string(expected.get("malware_family")).lower(),
        ),
        "compromised_host": 0.20
        * _score_equal(
            _normalize_string(actual.get("compromised_host")),
            _normalize_string(expected.get("compromised_host")),
        ),
        "initial_vector": 0.15
        * _score_equal(
            _normalize_object(
                {
                    "type": _normalize_string(actual_initial.get("type")).lower(),
                    "url": _normalize_string(actual_initial.get("url")),
                    "source_ip": _normalize_string(actual_initial.get("source_ip")),
                    "timestamp": _normalize_string(actual_initial.get("timestamp")),
                }
            ),
            _normalize_object(
                {
                    "type": _normalize_string(expected_initial.get("type")).lower(),
                    "url": _normalize_string(expected_initial.get("url")),
                    "source_ip": _normalize_string(expected_initial.get("source_ip")),
                    "timestamp": _normalize_string(expected_initial.get("timestamp")),
                }
            ),
        ),
        "c2_servers": 0.15
        * _score_equal(
            _normalize_c2_servers(actual.get("c2_servers", [])),
            _normalize_c2_servers(expected.get("c2_servers", [])),
        ),
        "infection_chain": 0.20
        * _score_equal(
            _normalize_infection_chain(actual.get("infection_chain", [])),
            _normalize_infection_chain(expected.get("infection_chain", [])),
        ),
        "exfiltration": 0.05
        * _score_equal(
            _normalize_object(
                {
                    "detected": bool(actual_exfil.get("detected")),
                    "dst_ip": _normalize_optional_string(actual_exfil.get("dst_ip")),
                    "method": _normalize_optional_string(actual_exfil.get("method")),
                    "data_size_bytes": int(actual_exfil.get("data_size_bytes", 0)),
                }
            ),
            _normalize_object(
                {
                    "detected": bool(expected_exfil.get("detected")),
                    "dst_ip": _normalize_optional_string(expected_exfil.get("dst_ip")),
                    "method": _normalize_optional_string(expected_exfil.get("method")),
                    "data_size_bytes": int(expected_exfil.get("data_size_bytes", 0)),
                }
            ),
        ),
        "iocs": 0.10
        * _score_equal(
            _normalize_object(
                {
                    "malicious_ips": _normalize_ioc_list(actual_iocs.get("malicious_ips", [])),
                    "malicious_domains": _normalize_ioc_list(actual_iocs.get("malicious_domains", [])),
                    "malicious_urls": _normalize_ioc_list(actual_iocs.get("malicious_urls", [])),
                    "file_hashes": _normalize_ioc_list(actual_iocs.get("file_hashes", [])),
                }
            ),
            _normalize_object(
                {
                    "malicious_ips": _normalize_ioc_list(expected_iocs.get("malicious_ips", [])),
                    "malicious_domains": _normalize_ioc_list(expected_iocs.get("malicious_domains", [])),
                    "malicious_urls": _normalize_ioc_list(expected_iocs.get("malicious_urls", [])),
                    "file_hashes": _normalize_ioc_list(expected_iocs.get("file_hashes", [])),
                }
            ),
        ),
    }
    score = sum(component_scores.values())
    passed = math.isclose(score, 1.0, rel_tol=0.0, abs_tol=1e-9)
    return {
        "score": score,
        "passed": passed,
        "component_scores": component_scores,
    }
