"""Eclipse Ditto HTTP API v2 Connector (`ditto_connector.py` — Stage 5, Loop A).

Consumes Stage 4's Enriched Digital Twin JSON-LD (`dittoPayloads`) and provides:
  - ``plan_sync()``  : Read-only diff comparing desired payloads against existing Ditto Things.
  - ``sync_bundle()``: Idempotent create (PUT with ``If-None-Match: *``) and attribute-only
                       update (PATCH with ``If-Match: <etag>``) that **preserves** live
                       Ditto ``features`` and ``policies``.
  - ``export_things()``: Read current Things from a Ditto namespace.

Strictly standalone inside ``industrial_twin_engine`` — touches nothing outside this package.
"""

from __future__ import annotations

import base64
from dataclasses import asdict, dataclass, field
import http.client
import json
import math
import ssl
import time
from typing import Any, Callable
from urllib.parse import quote, urlencode, urlsplit

TRANSIENT_HTTP_STATUSES = frozenset({429, 502, 503, 504})


def _values_equal(current: Any, expected: Any) -> bool:
    if isinstance(current, bool) != isinstance(expected, bool):
        return False
    if isinstance(current, (int, float)) and isinstance(expected, (int, float)):
        return float(current) == float(expected)
    return current == expected


def compute_attribute_diff(
    current_attributes: dict[str, Any] | None,
    target_attributes: dict[str, Any],
) -> dict[str, Any]:
    """Compute minimal RFC 7396 merge-patch diff for Thing attributes without deleting live keys."""
    current = current_attributes or {}
    changes: dict[str, Any] = {}
    for key, expected in target_attributes.items():
        if key not in current:
            if expected is None:
                continue
            changes[key] = expected
        elif not _values_equal(current[key], expected):
            changes[key] = expected
    return changes


@dataclass
class DittoSyncPlan:
    namespace: str
    to_create: list[dict[str, Any]] = field(default_factory=list)
    to_update: list[dict[str, Any]] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    orphaned_in_ditto: list[str] = field(default_factory=list)
    mqtt_reconfigure_recommended: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "namespace": self.namespace,
            "create_count": len(self.to_create),
            "update_count": len(self.to_update),
            "unchanged_count": len(self.unchanged),
            "orphaned_count": len(self.orphaned_in_ditto),
            "mqtt_reconfigure_recommended": self.mqtt_reconfigure_recommended,
            "to_create": [t["thingId"] for t in self.to_create],
            "to_update": self.to_update,
            "unchanged": self.unchanged,
            "orphaned_in_ditto": self.orphaned_in_ditto,
        }


@dataclass
class DittoSyncReport:
    namespace: str
    preview: bool
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    plan: dict[str, Any] = field(default_factory=dict)

    @property
    def success(self) -> bool:
        return len(self.errors) == 0

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["success"] = self.success
        return out


class DittoHTTPClient:
    """Lightweight Eclipse Ditto HTTP API v2 client with keep-alive, ETags, retries, and HTTPS safety."""

    def __init__(
        self,
        origin: str,
        username: str,
        password: str,
        *,
        timeout: int = 20,
        max_retries: int = 3,
        retry_backoff: float = 0.25,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Ditto URL must be a clean server origin such as http://127.0.0.1:8090 without credentials or path."
            )
        if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("Remote Ditto servers require HTTPS. Plain HTTP is allowed only for loopback.")

        self.origin = origin.rstrip("/")
        self._scheme = parsed.scheme
        self._host = parsed.hostname
        self._port = parsed.port or (443 if parsed.scheme == "https" else 80)
        self._ssl_context = ssl.create_default_context() if parsed.scheme == "https" else None
        self.timeout = timeout
        self.max_retries = max(0, min(10, max_retries))
        self.retry_backoff = retry_backoff
        self._sleep = sleep_fn
        token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        self._auth_header = f"Basic {token}"

    def _open_conn(self) -> http.client.HTTPConnection:
        if self._scheme == "https":
            return http.client.HTTPSConnection(self._host, self._port, timeout=self.timeout, context=self._ssl_context)
        return http.client.HTTPConnection(self._host, self._port, timeout=self.timeout)

    def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        headers: dict[str, str] | None = None,
        *,
        allow_404: bool = False,
    ) -> tuple[int, Any, str | None]:
        payload = json.dumps(body, allow_nan=False).encode("utf-8") if body is not None else None
        req_headers = {
            "Authorization": self._auth_header,
            "Accept": "application/json",
            **(headers or {}),
        }
        if payload is not None:
            req_headers["Content-Type"] = (
                "application/merge-patch+json" if method == "PATCH" else "application/json"
            )
            req_headers["Content-Length"] = str(len(payload))

        full_path = "/api/2" + path
        last_err: str | None = None

        for attempt in range(self.max_retries + 1):
            conn = self._open_conn()
            try:
                conn.request(method, full_path, body=payload, headers=req_headers)
                resp = conn.getresponse()
                status = resp.status
                raw = resp.read()
                resp_headers = resp.headers
            except (http.client.HTTPException, OSError, TimeoutError) as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                if attempt < self.max_retries:
                    self._sleep(self.retry_backoff * (2**attempt))
                    continue
                raise RuntimeError(f"Ditto connection error for {method} {path}: {last_err}") from None
            finally:
                conn.close()

            if allow_404 and status == 404:
                return 404, None, None

            if status in TRANSIENT_HTTP_STATUSES and attempt < self.max_retries:
                self._sleep(self.retry_backoff * (2**attempt))
                continue

            if status >= 400:
                detail = raw.decode("utf-8", errors="replace").strip()
                raise RuntimeError(f"Ditto HTTP {status} for {method} {path}: {detail}")

            etag = (resp_headers.get("ETag") or "").removeprefix("W/") or None
            data = json.loads(raw.decode("utf-8")) if raw else None
            return status, data, etag

        raise RuntimeError(f"Ditto request exhausted retries for {method} {path}: {last_err}")

    def get_thing(self, thing_id: str) -> tuple[int, dict[str, Any] | None, str | None]:
        return self.request("GET", "/things/" + quote(thing_id, safe=""), allow_404=True)

    def put_thing(self, thing_id: str, payload: dict[str, Any]) -> None:
        body: dict[str, Any] = {"attributes": payload.get("attributes", {})}
        if payload.get("policyId"):
            body["policyId"] = payload["policyId"]
        if payload.get("features"):
            body["features"] = payload["features"]
        self.request(
            "PUT",
            "/things/" + quote(thing_id, safe=""),
            body,
            {"If-None-Match": "*"},
        )

    def patch_thing_attributes(self, thing_id: str, changes: dict[str, Any], etag: str | None) -> None:
        headers = {"If-Match": etag} if etag else {}
        self.request(
            "PATCH",
            "/things/" + quote(thing_id, safe=""),
            {"attributes": changes},
            headers,
        )

    def search_things_in_namespace(self, namespace: str, *, page_size: int = 200) -> list[dict[str, Any]]:
        things: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            option = f"size({page_size})" if not cursor else f"size({page_size}),cursor({cursor})"
            query = urlencode(
                {
                    "namespaces": namespace,
                    "fields": "thingId,policyId,attributes,features",
                    "option": option,
                }
            )
            _, result, _ = self.request("GET", "/search/things?" + query)
            items = (result or {}).get("items", [])
            things.extend(items)
            cursor = (result or {}).get("cursor")
            if not cursor:
                break
        return things


class DittoConnector:
    """High-level Stage 5 connector syncing Stage 4 Enriched Digital Twin JSON-LD into Eclipse Ditto."""

    def __init__(self, client: DittoHTTPClient | None = None) -> None:
        self.client = client

    @classmethod
    def from_credentials(
        cls,
        origin: str,
        username: str,
        password: str,
        *,
        timeout: int = 20,
    ) -> "DittoConnector":
        return cls(DittoHTTPClient(origin, username, password, timeout=timeout))

    def plan_sync(
        self,
        enriched_bundle: dict[str, Any],
        existing_things: list[dict[str, Any]] | None = None,
    ) -> DittoSyncPlan:
        """Compare Stage 4 `dittoPayloads` against existing Ditto Things (read-only diff)."""
        namespace = str(enriched_bundle.get("metadata", {}).get("namespace") or "default")
        payloads: list[dict[str, Any]] = list(enriched_bundle.get("dittoPayloads") or [])
        existing_by_id = {
            t["thingId"]: t for t in (existing_things or []) if isinstance(t, dict) and t.get("thingId")
        }

        to_create: list[dict[str, Any]] = []
        to_update: list[dict[str, Any]] = []
        unchanged: list[str] = []
        mqtt_changed = False
        target_ids = {p["thingId"] for p in payloads}

        for target in payloads:
            tid = target["thingId"]
            target_attrs = target.get("attributes") or {}
            existing = existing_by_id.get(tid)
            if existing is None:
                to_create.append(target)
                if target_attrs.get("mqttTopic") or target_attrs.get("mqttTopics"):
                    mqtt_changed = True
            else:
                cur_attrs = existing.get("attributes") or {}
                diff = compute_attribute_diff(cur_attrs, target_attrs)
                if diff:
                    to_update.append({"thingId": tid, "changes": diff})
                    if "mqttTopic" in diff or "mqttTopics" in diff:
                        mqtt_changed = True
                else:
                    unchanged.append(tid)

        orphaned = sorted(tid for tid in existing_by_id if tid not in target_ids)
        return DittoSyncPlan(
            namespace=namespace,
            to_create=to_create,
            to_update=to_update,
            unchanged=unchanged,
            orphaned_in_ditto=orphaned,
            mqtt_reconfigure_recommended=mqtt_changed or bool(orphaned),
        )

    def sync_bundle(
        self,
        enriched_bundle: dict[str, Any],
        *,
        preview: bool = False,
        existing_things_override: list[dict[str, Any]] | None = None,
    ) -> DittoSyncReport:
        """Preview or apply idempotent Thing provisioning into Eclipse Ditto (preserving live features & policies)."""
        namespace = str(enriched_bundle.get("metadata", {}).get("namespace") or "default")

        if preview and self.client is None:
            plan = self.plan_sync(enriched_bundle, existing_things=existing_things_override or [])
            return DittoSyncReport(
                namespace=namespace,
                preview=True,
                unchanged=list(plan.unchanged),
                plan=plan.to_dict(),
            )

        if self.client is None:
            raise RuntimeError("DittoConnector requires a DittoHTTPClient when preview=False.")

        existing_list = (
            existing_things_override
            if existing_things_override is not None
            else self.client.search_things_in_namespace(namespace)
        )
        plan = self.plan_sync(enriched_bundle, existing_things=existing_list)

        if preview:
            return DittoSyncReport(
                namespace=namespace,
                preview=True,
                unchanged=list(plan.unchanged),
                plan=plan.to_dict(),
            )

        created: list[str] = []
        updated: list[str] = []
        errors: list[dict[str, Any]] = []

        for target in plan.to_create:
            tid = target["thingId"]
            try:
                self.client.put_thing(tid, target)
                created.append(tid)
            except Exception as exc:
                errors.append({"thingId": tid, "action": "create", "error": str(exc)})

        for item in plan.to_update:
            tid = item["thingId"]
            try:
                status, _, etag = self.client.get_thing(tid)
                if status == 404:
                    # Fallback if Thing disappeared between search and patch
                    full_target = next(p for p in enriched_bundle["dittoPayloads"] if p["thingId"] == tid)
                    self.client.put_thing(tid, full_target)
                    created.append(tid)
                else:
                    self.client.patch_thing_attributes(tid, item["changes"], etag)
                    updated.append(tid)
            except Exception as exc:
                errors.append({"thingId": tid, "action": "update", "error": str(exc)})

        return DittoSyncReport(
            namespace=namespace,
            preview=False,
            created=created,
            updated=updated,
            unchanged=list(plan.unchanged),
            errors=errors,
            plan=plan.to_dict(),
        )
