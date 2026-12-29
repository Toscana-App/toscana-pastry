"""Every request body rejects unknown fields and bounds its text and lists (US-SEC-14).

The test walks the OpenAPI schema that `app.openapi()` builds from the routes,
so it also covers endpoints added later and does not depend on `openapi_url`
being served. A body that cannot follow the rules goes in
`EXEMPT_REQUEST_BODIES` with the reason.
"""

from typing import Any

import pytest

from main import app

# (method, path) -> why the body is not checked.
EXEMPT_REQUEST_BODIES: dict[tuple[str, str], str] = {
    ("POST", "/api/v1/imports"): (
        "multipart upload: FastAPI builds the form model, the file is capped by "
        "MAX_FILE_BYTES and the body by MaxBodySizeMiddleware (US-SEC-06)"
    ),
    ("POST", "/api/v1/orders/{id}/receipt"): (
        "multipart upload: the file is capped by MAX_RECEIPT_BYTES and the body "
        "by MaxBodySizeMiddleware (US-SEC-06)"
    ),
    ("POST", "/api/v1/products/{product_id}/image"): (
        "multipart upload: the file is capped by MAX_IMAGE_BYTES and the body "
        "by MaxBodySizeMiddleware (US-SEC-06)"
    ),
}

# Strings that are parsed into another type before they are stored.
_PARSED_STRING_FORMATS = {"date", "date-time", "time", "uuid"}
_NUMERIC_TYPES = {"number", "integer"}

Schema = dict[str, Any]


def _resolve(schema: Schema, defs: dict[str, Schema]) -> tuple[Schema, str | None]:
    ref = schema.get("$ref")
    if ref is None:
        return schema, None
    name = ref.rsplit("/", 1)[-1]
    return defs[name], name


def _is_decimal_union(options: list[Schema]) -> bool:
    """Pydantic renders Decimal as `number | string`; the string is parsed."""
    return any(option.get("type") in _NUMERIC_TYPES for option in options)


def _collect_problems(
    schema: Schema,
    defs: dict[str, Schema],
    where: str,
    problems: list[str],
    seen: frozenset[str],
) -> None:
    schema, name = _resolve(schema, defs)
    if name is not None:
        if name in seen:
            return
        seen = seen | {name}
        where = name

    for key in ("anyOf", "oneOf", "allOf"):
        options = schema.get(key, [])
        decimal_union = _is_decimal_union(options)
        for option in options:
            if decimal_union and option == {"type": "string"}:
                continue
            _collect_problems(option, defs, where, problems, seen)

    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        if "properties" in schema and schema.get("additionalProperties") is not False:
            problems.append(f"{where}: no rechaza campos extra (extra='forbid')")
        extra = schema.get("additionalProperties")
        if isinstance(extra, dict):
            if "maxProperties" not in schema:
                problems.append(f"{where}: diccionario sin tope de claves")
            _collect_problems(extra, defs, f"{where}{{}}", problems, seen)
        for field, field_schema in (schema.get("properties") or {}).items():
            _collect_problems(field_schema, defs, f"{where}.{field}", problems, seen)
    elif kind == "string":
        closed = "enum" in schema or "const" in schema
        parsed = schema.get("format") in _PARSED_STRING_FORMATS
        if not closed and not parsed and "maxLength" not in schema:
            problems.append(f"{where}: texto sin max_length")
    elif kind == "array":
        if "maxItems" not in schema:
            problems.append(f"{where}: lista sin max_length")
        if "items" in schema:
            _collect_problems(schema["items"], defs, f"{where}[]", problems, seen)


def _request_bodies() -> list[tuple[str, str, Schema]]:
    spec = app.openapi()
    bodies = []
    for path, operations in spec["paths"].items():
        for method, operation in operations.items():
            content = operation.get("requestBody", {}).get("content", {})
            for media in content.values():
                bodies.append((method.upper(), path, media.get("schema", {})))
    return bodies


def test_every_request_body_rejects_extra_fields_and_bounds_text_and_lists():
    defs = app.openapi().get("components", {}).get("schemas", {})
    problems: list[str] = []
    for method, path, schema in _request_bodies():
        if (method, path) in EXEMPT_REQUEST_BODIES:
            continue
        found: list[str] = []
        _collect_problems(schema, defs, "body", found, frozenset())
        problems.extend(f"{method} {path} -> {problem}" for problem in found)

    assert not problems, "Schemas de request sin endurecer:\n" + "\n".join(
        sorted(set(problems))
    )


def test_exemptions_point_at_existing_bodies_and_give_a_reason():
    with_body = {(method, path) for method, path, _ in _request_bodies()}
    for key, reason in EXEMPT_REQUEST_BODIES.items():
        assert key in with_body, f"{key} ya no existe o no tiene body"
        assert reason.strip()


@pytest.mark.parametrize(
    ("schema", "expected"),
    [
        (
            {"type": "object", "properties": {"a": {"type": "integer"}}},
            ["body: no rechaza"],
        ),
        ({"type": "string"}, ["body: texto sin max_length"]),
        (
            {"type": "array", "items": {"type": "integer"}},
            ["body: lista sin max_length"],
        ),
        ({"anyOf": [{"type": "number"}, {"type": "string"}]}, []),
        ({"type": "string", "enum": ["a"]}, []),
        ({"type": "string", "format": "date"}, []),
        ({"type": "string", "maxLength": 3}, []),
    ],
)
def test_checker_flags_what_it_should(schema, expected):
    problems: list[str] = []
    _collect_problems(schema, {}, "body", problems, frozenset())
    assert [p[: len(e)] for p, e in zip(problems, expected, strict=False)] == expected
    assert len(problems) == len(expected)
