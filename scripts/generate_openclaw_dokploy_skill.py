#!/usr/bin/env python3

"""Generate a comprehensive modular OpenClaw Dokploy skill from OpenAPI."""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
SOURCE_DOC = ROOT / "dokploy-api-docs.json"
OUTPUT_ROOT = ROOT / "openclaw" / "skills" / "dokploy"
OPENAPI_REFERENCE_URL = "https://dokploy.achals.me/api/trpc/settings.getOpenApiDocument"
API_KEY_HEADER = "x-api-key"
AUTH_SCHEME_NAME = "apiKey"


@dataclass(frozen=True)
class Operation:
    method: str
    path: str
    operation_id: str
    summary: str
    description: str
    tags: tuple[str, ...]
    security: tuple[str, ...]
    required_inputs: tuple[str, ...]
    request_kind: str
    parameters: tuple["ParameterDoc", ...] = ()
    body_fields: tuple["BodyFieldDoc", ...] = ()

    @property
    def primary_tag(self) -> str:
        if self.tags:
            return self.tags[0]
        clean = self.path.lstrip("/")
        return clean.split(".", 1)[0] if clean else "misc"


@dataclass(frozen=True)
class ParameterDoc:
    location: str
    name: str
    required: bool
    type_label: str
    description: str


@dataclass(frozen=True)
class BodyFieldDoc:
    path: str
    requirement: str
    type_label: str
    description: str


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = re.sub(r"-{2,}", "-", value)
    return value.strip("-") or "misc"


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.rstrip() + "\n")


def first_line(text: str) -> str:
    return text.splitlines()[0].strip() if text else ""


def read_openapi() -> dict[str, Any]:
    payload = json.loads(SOURCE_DOC.read_text())
    return payload["result"]["data"]["json"]


def refresh_source_document(url: str, api_key: str | None = None) -> None:
    request = urllib.request.Request(url)
    if api_key:
        request.add_header(API_KEY_HEADER, api_key)

    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8")
    payload = json.loads(body)
    if "result" not in payload:
        raise ValueError("Unexpected OpenAPI document wrapper from reference URL")
    SOURCE_DOC.write_text(json.dumps(payload, separators=(",", ":")))


def infer_request_kind(spec: dict[str, Any]) -> str:
    body = spec.get("requestBody", {})
    content = body.get("content", {})
    if "application/json" in content:
        return "json"
    if "multipart/form-data" in content:
        return "multipart"
    if "application/x-www-form-urlencoded" in content:
        return "form"
    if body:
        return "body"
    if spec.get("parameters"):
        return "params"
    return "none"


def infer_required_inputs(spec: dict[str, Any]) -> tuple[str, ...]:
    required: list[str] = []

    for param in spec.get("parameters", []):
        if param.get("required"):
            name = param.get("name")
            location = param.get("in", "param")
            if name:
                required.append(f"{location}.{name}")

    body = spec.get("requestBody", {})
    if body.get("required"):
        content = body.get("content", {})
        schema = content.get("application/json", {}).get("schema")
        if isinstance(schema, dict):
            for name in schema.get("required", []):
                required.append(f"body.{name}")

    seen: set[str] = set()
    deduped: list[str] = []
    for item in required:
        if item not in seen:
            deduped.append(item)
            seen.add(item)
    return tuple(deduped)


def schema_type_label(schema: dict[str, Any]) -> str:
    if not schema:
        return "any"

    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]

    enum_values = schema.get("enum")
    if enum_values:
        values = ", ".join(str(value) for value in enum_values[:6])
        if len(enum_values) > 6:
            values += ", ..."
        return f"enum({values})"

    if "anyOf" in schema:
        parts = [schema_type_label(item) for item in schema.get("anyOf", [])]
        uniq: list[str] = []
        for part in parts:
            if part not in uniq:
                uniq.append(part)
        return " | ".join(uniq) if uniq else "any"

    if "oneOf" in schema:
        parts = [schema_type_label(item) for item in schema.get("oneOf", [])]
        uniq: list[str] = []
        for part in parts:
            if part not in uniq:
                uniq.append(part)
        return " oneOf " + " | ".join(uniq) if uniq else "oneOf"

    if "allOf" in schema:
        parts = [schema_type_label(item) for item in schema.get("allOf", [])]
        uniq: list[str] = []
        for part in parts:
            if part not in uniq:
                uniq.append(part)
        return " & ".join(uniq) if uniq else "allOf"

    value_type = schema.get("type")
    if isinstance(value_type, list):
        return " | ".join(value_type)
    if value_type == "array":
        return f"array<{schema_type_label(schema.get('items', {}))}>"
    if value_type:
        return value_type

    return "any"


def schema_notes(schema: dict[str, Any]) -> str:
    notes: list[str] = []
    if "format" in schema:
        notes.append(f"format={schema['format']}")
    if "minLength" in schema:
        notes.append(f"minLength={schema['minLength']}")
    if "maxLength" in schema:
        notes.append(f"maxLength={schema['maxLength']}")
    if "minimum" in schema:
        notes.append(f"minimum={schema['minimum']}")
    if "maximum" in schema:
        notes.append(f"maximum={schema['maximum']}")
    if "pattern" in schema:
        notes.append(f"pattern={schema['pattern']}")
    if schema.get("default") is not None:
        notes.append(f"default={schema['default']}")
    return "; ".join(notes)


def parse_parameters(spec: dict[str, Any]) -> tuple[ParameterDoc, ...]:
    docs: list[ParameterDoc] = []
    for parameter in spec.get("parameters", []):
        name = parameter.get("name") or "unknown"
        location = parameter.get("in") or "param"
        required = bool(parameter.get("required"))
        schema = parameter.get("schema") or {}
        description = first_line(parameter.get("description") or "")
        notes = schema_notes(schema)
        if notes:
            description = f"{description}; {notes}" if description else notes
        docs.append(
            ParameterDoc(
                location=location,
                name=name,
                required=required,
                type_label=schema_type_label(schema),
                description=description or "-",
            )
        )
    return tuple(docs)


def flatten_body_fields(
    schema: dict[str, Any],
    *,
    prefix: str,
    parent_required: bool,
    max_depth: int = 6,
    depth: int = 0,
) -> list[BodyFieldDoc]:
    if depth > max_depth:
        return []

    if not schema:
        return []

    if "$ref" in schema:
        return [
            BodyFieldDoc(
                path=prefix or "body",
                requirement="required" if parent_required else "optional",
                type_label=schema_type_label(schema),
                description="schema reference",
            )
        ]

    if "anyOf" in schema or "oneOf" in schema or "allOf" in schema:
        return [
            BodyFieldDoc(
                path=prefix or "body",
                requirement="required" if parent_required else "optional",
                type_label=schema_type_label(schema),
                description=first_line(schema.get("description") or "-") or "-",
            )
        ]

    schema_type = schema.get("type")
    if schema_type == "object":
        properties = schema.get("properties", {})
        required_names = set(schema.get("required", []))
        docs: list[BodyFieldDoc] = []

        if not properties and prefix:
            docs.append(
                BodyFieldDoc(
                    path=prefix,
                    requirement="required" if parent_required else "optional",
                    type_label="object",
                    description=first_line(schema.get("description") or "-") or "-",
                )
            )
            return docs

        for name, child_schema in properties.items():
            child_prefix = f"{prefix}.{name}" if prefix else name
            is_required_here = name in required_names
            if is_required_here and parent_required:
                requirement = "required"
            elif is_required_here:
                requirement = "required-if-body-present"
            else:
                requirement = "optional"

            child_type = schema_type_label(child_schema)
            description = first_line(child_schema.get("description") or "")
            notes = schema_notes(child_schema)
            if notes:
                description = f"{description}; {notes}" if description else notes

            docs.append(
                BodyFieldDoc(
                    path=child_prefix,
                    requirement=requirement,
                    type_label=child_type,
                    description=description or "-",
                )
            )

            docs.extend(
                flatten_body_fields(
                    child_schema,
                    prefix=child_prefix,
                    parent_required=(parent_required and is_required_here),
                    max_depth=max_depth,
                    depth=depth + 1,
                )
            )
        return docs

    if schema_type == "array":
        items_schema = schema.get("items", {})
        docs = [
            BodyFieldDoc(
                path=prefix,
                requirement="required" if parent_required else "optional",
                type_label=schema_type_label(schema),
                description=first_line(schema.get("description") or "-") or "-",
            )
        ]
        item_prefix = f"{prefix}[]" if prefix else "items[]"
        docs.extend(
            flatten_body_fields(
                items_schema,
                prefix=item_prefix,
                parent_required=parent_required,
                max_depth=max_depth,
                depth=depth + 1,
            )
        )
        return docs

    if prefix:
        description = first_line(schema.get("description") or "")
        notes = schema_notes(schema)
        if notes:
            description = f"{description}; {notes}" if description else notes
        return [
            BodyFieldDoc(
                path=prefix,
                requirement="required" if parent_required else "optional",
                type_label=schema_type_label(schema),
                description=description or "-",
            )
        ]

    return []


def parse_body_fields(spec: dict[str, Any]) -> tuple[BodyFieldDoc, ...]:
    request_body = spec.get("requestBody", {})
    if not request_body:
        return ()

    content = request_body.get("content", {})
    schema = None
    if "application/json" in content:
        schema = content["application/json"].get("schema")
    elif content:
        first_type = next(iter(content))
        schema = content[first_type].get("schema")

    if not isinstance(schema, dict):
        return ()

    body_required = bool(request_body.get("required"))
    fields = flatten_body_fields(schema, prefix="body", parent_required=body_required)

    # Deduplicate while preserving order.
    seen: set[tuple[str, str]] = set()
    deduped: list[BodyFieldDoc] = []
    for field in fields:
        key = (field.path, field.type_label)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(field)
    return tuple(deduped)


def parse_operations(openapi: dict[str, Any]) -> list[Operation]:
    methods = {"get", "post", "put", "patch", "delete", "options", "head"}
    result: list[Operation] = []

    for path, path_item in openapi.get("paths", {}).items():
        for method, spec in path_item.items():
            if method.lower() not in methods:
                continue
            raw_security = tuple(entry for req in spec.get("security", []) for entry in req.keys())
            security = (AUTH_SCHEME_NAME,) if raw_security else ()
            result.append(
                Operation(
                    method=method.upper(),
                    path=path,
                    operation_id=spec.get("operationId") or "",
                    summary=(spec.get("summary") or "").strip(),
                    description=(spec.get("description") or "").strip(),
                    tags=tuple(spec.get("tags") or ()),
                    security=security,
                    required_inputs=infer_required_inputs(spec),
                    request_kind=infer_request_kind(spec),
                    parameters=parse_parameters(spec),
                    body_fields=parse_body_fields(spec),
                )
            )

    result.sort(key=lambda op: (op.primary_tag.lower(), op.path, op.method))
    return result


def generate_main_readme(openapi: dict[str, Any], operations: list[Operation], counts: Counter[str]) -> str:
    info = openapi.get("info", {})
    servers = openapi.get("servers", [])
    base_server = servers[0]["url"] if servers else "https://dokploy.example.com/api"
    tag_lines = "\n".join(
        f"- `{tag}`: {counts[tag]} endpoints ([module](modules/{slugify(tag)}.md))"
        for tag in sorted(counts, key=lambda t: (-counts[t], t.lower()))
    )

    return f"""# Dokploy Skill for OpenClaw

This skill package is generated from the Dokploy OpenAPI document and is designed to be modular for OpenClaw workflows.

## API snapshot

- Source version: `{info.get('version', 'unknown')}`
- OpenAPI version: `{openapi.get('openapi', 'unknown')}`
- Base server: `{base_server}`
- Endpoint count: `{len(operations)}`
- Module count: `{len(counts)}`
- Playbooks: `5`

## How to use this skill in OpenClaw

- Start from `SKILL.md` for behavior and routing rules.
- Treat `modules/_index.md` as the endpoint routing map.
- Pick the domain module that matches the task (for example `modules/application.md`).
- Use operation IDs as stable references for planning and API invocation.
- Use API key authentication with header `{API_KEY_HEADER}` for protected routes.

## OpenAPI document source

- Live API docs endpoint: `{OPENAPI_REFERENCE_URL}`
- Authentication scheme: `{AUTH_SCHEME_NAME}` (`{AUTH_SCHEME_NAME}`)
- API key location: header `{API_KEY_HEADER}`
- Example:

```bash
curl -X GET "{OPENAPI_REFERENCE_URL}" -H "{API_KEY_HEADER}: $DOKPLOY_API_KEY"
```

## Request conventions

- Endpoint style follows tRPC-like names, for example `/application.create`.
- Most endpoints use `POST` with `application/json`.
- Auth is API key, not bearer token.
- Validate required fields from the module docs before calling an endpoint.
- Prefer idempotent update/delete ordering in automation: read -> validate -> mutate.

## Modules

{tag_lines}

## Regeneration

Run:

```bash
python scripts/generate_openclaw_dokploy_skill.py
DOKPLOY_API_KEY=your_key python scripts/generate_openclaw_dokploy_skill.py --refresh
```
"""


def generate_skill_md(openapi: dict[str, Any], counts: Counter[str]) -> str:
    info = openapi.get("info", {})
    return f"""# Dokploy OpenClaw Skill

Use this skill when you need to automate Dokploy operations, troubleshoot deployments, or manage infrastructure resources via Dokploy API.

## Scope

- API version: `{info.get('version', 'unknown')}`
- Domain modules: `{len(counts)}`
- Endpoint coverage: all endpoints present in `openapi.json`

## Behavior contract

- Map user intent to the smallest matching domain module in `modules/`.
- For multi-step tasks, follow a playbook from `playbooks/` and adapt with live state.
- Validate required fields from module tables before issuing mutation calls.
- Prefer safe sequence for mutating actions: inspect -> confirm constraints -> mutate -> verify.
- Include operation IDs in planning notes for traceability.
- Use `{AUTH_SCHEME_NAME}` auth via header `{API_KEY_HEADER}` (not bearer auth).

## Routing hints

- Application lifecycle: `modules/application.md`, `modules/deployment.md`, `playbooks/application-lifecycle.md`
- Databases: `modules/mysql.md`, `modules/postgres.md`, `modules/redis.md`, `modules/mongo.md`, `modules/mariadb.md`
- Networking/TLS: `modules/domain.md`, `modules/redirects.md`, `modules/certificates.md`, `modules/port.md`
- Platform settings: `modules/settings.md`, `modules/security.md`, `modules/backup.md`
- Git providers: `modules/github.md`, `modules/gitlab.md`, `modules/bitbucket.md`, `modules/gitea.md`, `modules/gitprovider.md`

## Assets

- Domain index: `modules/_index.md`
- Playbooks index: `playbooks/_index.md`
- Full OpenAPI snapshot: `openapi.json`
- Live OpenAPI endpoint: `{OPENAPI_REFERENCE_URL}`
"""


def generate_index_md(counts: Counter[str]) -> str:
    rows = "\n".join(
        f"| `{tag}` | {counts[tag]} | [`modules/{slugify(tag)}.md`](./{slugify(tag)}.md) |"
        for tag in sorted(counts, key=lambda t: (-counts[t], t.lower()))
    )
    return f"""# Dokploy Domain Index

Use this index to route OpenClaw tasks to the right Dokploy module.

| Domain | Endpoints | File |
|---|---:|---|
{rows}
"""


def generate_module_md(tag: str, operations: list[Operation]) -> str:
    lines = [
        f"# {tag} module",
        "",
        f"This module contains `{len(operations)}` endpoints in the `{tag}` domain.",
        "",
        "## Endpoints",
        "",
        "| Method | Path | Operation ID | Auth | Input | Required fields | Description |",
        "|---|---|---|---|---|---|---|",
    ]

    for op in operations:
        description = first_line(op.summary) or first_line(op.description) or "-"
        auth = ",".join(op.security) if op.security else "public"
        required_fields = ", ".join(op.required_inputs) if op.required_inputs else "-"
        lines.append(
            "| "
            + " | ".join(
                [
                    op.method,
                    f"`{op.path}`",
                    f"`{op.operation_id}`" if op.operation_id else "-",
                    f"`{auth}`",
                    f"`{op.request_kind}`",
                    required_fields.replace("|", "\\|"),
                    description.replace("|", "\\|"),
                ]
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "## Endpoint details",
            "",
            "This section lists parameter and request-body fields for each operation.",
        ]
    )

    for op in operations:
        op_title = op.operation_id or f"{op.method} {op.path}"
        auth = ",".join(op.security) if op.security else "public"
        lines.extend(
            [
                "",
                f"### `{op_title}`",
                "",
                f"- Method: `{op.method}`",
                f"- Path: `{op.path}`",
                f"- Auth: `{auth}`",
                f"- Input: `{op.request_kind}`",
            ]
        )

        if op.parameters:
            lines.extend(
                [
                    "",
                    "| Param | In | Required | Type | Notes |",
                    "|---|---|---|---|---|",
                ]
            )
            for param in op.parameters:
                lines.append(
                    "| "
                    + " | ".join(
                        [
                            f"`{param.name}`",
                            f"`{param.location}`",
                            "yes" if param.required else "no",
                            f"`{param.type_label}`",
                            param.description.replace("|", "\\|"),
                        ]
                    )
                    + " |"
                )

        if op.body_fields:
            lines.extend(
                [
                    "",
                    "| Body field | Required | Type | Notes |",
                    "|---|---|---|---|",
                ]
            )
            for body in op.body_fields:
                lines.append(
                    "| "
                    + " | ".join(
                        [
                            f"`{body.path}`",
                            f"`{body.requirement}`",
                            f"`{body.type_label}`",
                            body.description.replace("|", "\\|"),
                        ]
                    )
                    + " |"
                )

        if not op.parameters and not op.body_fields:
            lines.extend(["", "No parameters or request body fields."])

    lines.extend(
        [
            "",
            "## Invocation template",
            "",
            "```bash",
            "curl -X POST \\",
            "  \"https://dokploy.example.com/api<endpoint>\" \\",
            "  -H \"Content-Type: application/json\" \\",
            "  -H \"x-api-key: $DOKPLOY_API_KEY\" \\",
            "  -d '{\"key\":\"value\"}'",
            "```",
        ]
    )

    return "\n".join(lines)


def generate_playbook_index() -> str:
    return """# Dokploy Playbooks

Playbooks are opinionated sequences for common multi-step Dokploy tasks.

| Playbook | Use case |
|---|---|
| [`application-lifecycle.md`](./application-lifecycle.md) | Create, configure, deploy, and validate app services |
| [`database-operations.md`](./database-operations.md) | Provision and manage database services |
| [`networking-and-tls.md`](./networking-and-tls.md) | Domains, ports, redirects, and certificates |
| [`backups-and-recovery.md`](./backups-and-recovery.md) | Backup setup, snapshots, and restore workflows |
| [`provider-integration.md`](./provider-integration.md) | Connect and maintain Git provider integrations |
"""


def generate_playbook_docs() -> dict[str, str]:
    return {
        "application-lifecycle.md": """# Application lifecycle

Use this flow for end-to-end app onboarding and rollout.

1. Create app (`application-create`) under the target project.
2. Configure source provider (`application-saveGitProvider` or provider-specific save operation).
3. Set build and environment (`application-saveBuildType`, `application-saveEnvironment`).
4. Trigger deployment (`application-deploy`) and monitor (`deployment-*`, `application-readAppMonitoring`).
5. Validate runtime and routes (`application-one`, `application-readTraefikConfig`).
6. For failed rollouts, use stop/redeploy/cancel operations and inspect logs.
""",
        "database-operations.md": """# Database operations

Use this flow for MySQL/Postgres/Redis/Mongo/MariaDB services.

1. Create service with domain-specific create operation (`mysql-create`, `postgres-create`, etc.).
2. Apply environment and resource settings using update endpoints.
3. Deploy or restart service if required by the selected database module.
4. Verify status and connection details with `*-one` or `*-search` operations.
5. Snapshot before destructive changes using backup modules.
""",
        "networking-and-tls.md": """# Networking and TLS

Use this flow for domain routing and certificate lifecycle.

1. Register domain mapping (`domain-create`/`domain-update`).
2. Configure redirects and ports (`redirects-*`, `port-*`).
3. Issue or refresh certificates (`certificates-*`).
4. Verify reverse proxy state (`application-readTraefikConfig` or module-specific read operations).
5. Roll back routing changes with redirect/domain delete operations if validation fails.
""",
        "backups-and-recovery.md": """# Backups and recovery

Use this flow for backup policy enforcement and restore drills.

1. Configure backup destination and schedules (`backup-*`, `schedule-*`).
2. Create on-demand backups before upgrades.
3. Track backup artifacts and retention (`volumeBackups-*`).
4. Test restore path in non-production destinations.
5. Document recovery timings and adjust retention/frequency as needed.
""",
        "provider-integration.md": """# Provider integration

Use this flow to connect source control providers to Dokploy resources.

1. Configure provider credentials in corresponding module (`github-*`, `gitlab-*`, `bitbucket-*`, `gitea-*`).
2. Validate provider reachability and repo visibility with read/search endpoints.
3. Link provider to app (`application-save*Provider` operations).
4. Refresh tokens (`application-refreshToken`) and rotate secrets periodically.
5. Disconnect provider cleanly when decommissioning (`application-disconnectGitProvider`).
""",
    }


def generate_manifest(openapi: dict[str, Any], counts: Counter[str]) -> dict[str, Any]:
    info = openapi.get("info", {})
    servers = openapi.get("servers", [])
    return {
        "name": "dokploy",
        "title": "Dokploy API Skill",
        "description": "Comprehensive modular skill pack for Dokploy API automation in OpenClaw.",
        "version": info.get("version", "unknown"),
        "openapi": openapi.get("openapi", "unknown"),
        "baseUrl": servers[0]["url"] if servers else None,
        "auth": {
            "type": AUTH_SCHEME_NAME,
            "name": API_KEY_HEADER,
            "in": "header",
        },
        "entry": "SKILL.md",
        "modulesIndex": "modules/_index.md",
        "playbooksIndex": "playbooks/_index.md",
        "moduleFiles": [f"modules/{slugify(tag)}.md" for tag in sorted(counts)],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate modular OpenClaw Dokploy skill artifacts")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Refresh dokploy-api-docs.json from the reference URL before generation",
    )
    parser.add_argument(
        "--reference-url",
        default=OPENAPI_REFERENCE_URL,
        help="Reference URL for the wrapped OpenAPI document",
    )
    parser.add_argument(
        "--api-key",
        default=os.getenv("DOKPLOY_API_KEY"),
        help="API key for x-api-key header (defaults to DOKPLOY_API_KEY)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.refresh:
        refresh_source_document(args.reference_url, api_key=args.api_key)

    openapi = read_openapi()
    operations = parse_operations(openapi)

    grouped: dict[str, list[Operation]] = defaultdict(list)
    for op in operations:
        grouped[op.primary_tag].append(op)

    counts = Counter({tag: len(items) for tag, items in grouped.items()})

    write_text(OUTPUT_ROOT / "README.md", generate_main_readme(openapi, operations, counts))
    write_text(OUTPUT_ROOT / "SKILL.md", generate_skill_md(openapi, counts))
    write_text(OUTPUT_ROOT / "modules" / "_index.md", generate_index_md(counts))

    for tag in sorted(grouped):
        module_name = slugify(tag)
        write_text(OUTPUT_ROOT / "modules" / f"{module_name}.md", generate_module_md(tag, grouped[tag]))

    write_text(OUTPUT_ROOT / "playbooks" / "_index.md", generate_playbook_index())
    for file_name, body in generate_playbook_docs().items():
        write_text(OUTPUT_ROOT / "playbooks" / file_name, body)

    write_text(OUTPUT_ROOT / "manifest.json", json.dumps(generate_manifest(openapi, counts), indent=2))
    write_text(OUTPUT_ROOT / "openapi.json", json.dumps(openapi, indent=2))

    print(f"Generated {len(grouped)} modules, 5 playbooks, and {len(operations)} endpoints.")


if __name__ == "__main__":
    main()
