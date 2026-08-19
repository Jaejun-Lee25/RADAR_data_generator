from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def load_schema(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "null": return value is None
    if expected == "object": return isinstance(value, dict)
    if expected == "array": return isinstance(value, list)
    if expected == "string": return isinstance(value, str)
    if expected == "boolean": return isinstance(value, bool)
    if expected == "integer": return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number": return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def validate_instance(instance: Any, schema: dict, path: str = "$") -> list[str]:
    errors: list[str] = []
    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_type_matches(instance, item) for item in types):
            return [f"{path}: type must be {types}, got {type(instance).__name__}"]
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: must be one of {schema['enum']!r}")
    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0): errors.append(f"{path}: string is too short")
        if "pattern" in schema and re.fullmatch(schema["pattern"], instance) is None:
            errors.append(f"{path}: does not match {schema['pattern']!r}")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]: errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]: errors.append(f"{path}: above maximum {schema['maximum']}")
    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0): errors.append(f"{path}: has fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]: errors.append(f"{path}: has more than {schema['maxItems']} items")
        item_schema = schema.get("items")
        if item_schema:
            for index, value in enumerate(instance): errors.extend(validate_instance(value, item_schema, f"{path}[{index}]"))
    if isinstance(instance, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in instance: errors.append(f"{path}: missing required property {key!r}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in properties: errors.append(f"{path}: unexpected property {key!r}")
        for key, child_schema in properties.items():
            if key in instance: errors.extend(validate_instance(instance[key], child_schema, f"{path}.{key}"))
    return errors


def validate_items_against_schema(items: list[dict], schema: dict) -> dict:
    issues = []
    for index, item in enumerate(items):
        item_errors = validate_instance(item, schema)
        item.setdefault("validation", {}).setdefault("schema_errors", [])
        item["validation"]["schema_errors"] = item_errors
        item["validation"]["schema_status"] = "fail" if item_errors else "pass"
        if item_errors: issues.append({"index": index, "item_id": item.get("item_id"), "errors": item_errors})
    return {"validator": "project_json_schema_draft_2020_12_subset", "total": len(items), "passed": len(items)-len(issues), "failed": len(issues), "issues": issues}
