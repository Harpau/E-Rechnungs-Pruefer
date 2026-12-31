"""Prepare the OpenAPI document of the application for the local overview page.

FastAPI's own documentation page loads Swagger UI from a public CDN. The
application must work without external requests and its Content-Security-Policy
blocks them, so ``/api/docs`` is rendered on the server instead.
"""

from __future__ import annotations

from typing import Any, Final

# Default texts of FastAPI for responses that carry no description of their own.
_DEFAULT_DESCRIPTIONS: Final = {
    "Successful Response": "Erfolgreiche Antwort.",
    "Validation Error": "Die Eingabe konnte nicht verarbeitet werden.",
}
_TYPE_LABELS: Final = {"string": "Text", "boolean": "true oder false", "integer": "Ganzzahl"}


def _resolve(document: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    reference = schema.get("$ref")
    if reference is None:
        return schema
    return document["components"]["schemas"][str(reference).rsplit("/", 1)[-1]]


def _values(schema: dict[str, Any]) -> str:
    if "contentMediaType" in schema or schema.get("format") == "binary":
        return "Datei"
    if "enum" in schema:
        return " | ".join(str(value) for value in schema["enum"])
    return _TYPE_LABELS.get(str(schema.get("type")), str(schema.get("type", "–")))


def _default(schema: dict[str, Any]) -> str:
    value = schema.get("default")
    if value is None:
        return "–"
    return str(value).lower() if isinstance(value, bool) else str(value)


def _fields(document: dict[str, Any], operation: dict[str, Any]) -> list[dict[str, Any]]:
    fields = [
        {
            "name": parameter["name"],
            "values": _values(parameter["schema"]),
            "required": parameter.get("required", False),
            "default": _default(parameter["schema"]),
            "description": parameter.get("description", ""),
        }
        for parameter in operation.get("parameters", [])
    ]
    for content in operation.get("requestBody", {}).get("content", {}).values():
        body = _resolve(document, content["schema"])
        fields.extend(
            {
                "name": name,
                "values": _values(schema),
                "required": name in body.get("required", []),
                "default": _default(schema),
                "description": schema.get("description", ""),
            }
            for name, schema in body["properties"].items()
        )
    return fields


def _responses(operation: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "status": status,
            "media_types": ", ".join(response.get("content", {})) or "–",
            "description": _DEFAULT_DESCRIPTIONS.get(response["description"], response["description"]),
            "headers": [
                {"name": name, "values": _values(header["schema"]), "description": header.get("description", "")}
                for name, header in response.get("headers", {}).items()
            ],
        }
        for status, response in sorted(operation["responses"].items())
    ]


def describe_endpoints(document: dict[str, Any]) -> list[dict[str, Any]]:
    """Return every documented ``/api/`` operation in the order of the routes."""

    return [
        {
            "method": method.upper(),
            "path": path,
            "summary": operation["summary"],
            "fields": _fields(document, operation),
            "responses": _responses(operation),
        }
        for path, operations in document["paths"].items()
        if path.startswith("/api/")
        for method, operation in operations.items()
    ]
