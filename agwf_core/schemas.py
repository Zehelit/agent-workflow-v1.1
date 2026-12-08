"""JSON Schema for the six public commands and their boundary validator."""

import re

from .quota import finite


def _object(properties, required):
    return {"type": "object", "properties": properties, "required": list(required),
            "additionalProperties": False}


_RUN = {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"}
_TEXT = {"type": "string", "minLength": 1, "maxLength": 30_000}
_FILES = {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 1024},
          "maxItems": 4096}
_TASK = _object({"task_id": _RUN, "role": _RUN,
                 "depends_on": {"type": "array", "items": _RUN, "maxItems": 512},
                 "claimed_writes": _FILES, "file_inputs": _FILES,
                 "criteria": {"type": "array", "items": _TEXT, "maxItems": 128}}, ("task_id",))
SCHEMAS = {
    "agwf_start": _object({
        "mode": {"type": "string", "enum": ["fast", "debate", "build", "Fast", "Debate", "Build"]},
        "objective": _TEXT, "run_id": _RUN, "files": _FILES,
        "tasks": {"type": "array", "items": _TASK, "maxItems": 512},
        "estimated_minutes": {"type": "number", "minimum": 0},
        "weekly_exception_until": {"type": "number", "minimum": 0},
        "high_stakes": {"type": "boolean"}, "slot_limit": {"type": "integer", "minimum": 2},
        "fresh_r2": {"type": "boolean"},
    }, ("mode", "objective")),
    "agwf_status": _object({"run_id": _RUN}, ("run_id",)),
    "agwf_checkpoint": _object({"run_id": _RUN, "label": _TEXT}, ("run_id", "label")),
    "agwf_complete": _object({"run_id": _RUN, "summary": _TEXT}, ("run_id", "summary")),
    "agwf_pause_decision": _object({"run_id": _RUN, "question": _TEXT}, ("run_id", "question")),
    "agwf_resume": _object({"run_id": _RUN, "trigger": {
        "type": "string", "enum": ["user", "quota_reset", "telemetry_recovered"],
    }}, ("run_id", "trigger")),
}


def _validate(value, schema, path):
    kind = schema["type"]
    valid = {
        "object": type(value) is dict, "array": type(value) is list, "string": type(value) is str,
        "boolean": type(value) is bool, "integer": type(value) is int, "number": finite(value),
    }
    if not valid[kind] or "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"invalid value at {path}")
    if kind == "object":
        properties = schema["properties"]
        if set(schema["required"]) - value.keys() or value.keys() - properties.keys():
            raise ValueError(f"unexpected or missing properties at {path}")
        for key, item in value.items():
            _validate(item, properties[key], f"{path}.{key}")
    elif kind == "array":
        if len(value) > schema.get("maxItems", len(value)):
            raise ValueError(f"too many items at {path}")
        for index, item in enumerate(value):
            _validate(item, schema["items"], f"{path}[{index}]")
    elif kind == "string":
        if (not schema.get("minLength", 0) <= len(value) <= schema.get("maxLength", len(value))
                or "pattern" in schema and re.fullmatch(schema["pattern"], value) is None):
            raise ValueError(f"invalid string at {path}")
    elif kind in {"number", "integer"} and value < schema.get("minimum", value):
        raise ValueError(f"value is below minimum at {path}")


def validate_input(command: str, arguments: dict) -> dict:
    if command not in SCHEMAS:
        raise ValueError(f"unknown command: {command}")
    _validate(arguments, SCHEMAS[command], "arguments")
    return dict(arguments)
