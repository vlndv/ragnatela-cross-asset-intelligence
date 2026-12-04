"""Versioned, authenticated and strictly read-only WSGI intelligence API."""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any

from ragnatela.canonical import canonical_json_bytes
from ragnatela.driver_registry import DRIVERS
from ragnatela.health import health_report
from ragnatela.intelligence import CrossAssetSnapshot
from ragnatela.intelligence_snapshot import build_intelligence_snapshot
from ragnatela.market_memory import MarketMemory, ObservationQuery, VersionSelection
from ragnatela.observatory_contracts import iso
from ragnatela.observatory_storage import ObservatoryStore

SOURCE_CAPABILITIES = (
    {"source_id": "FEDERAL_RESERVE_BOARD_H15", "mode": "DELAYED_OFFICIAL_QUALIFIED",
     "instruments": ["US02Y", "US10Y"], "live_collection": True},
    {"source_id": "FEDERAL_RESERVE_BOARD_H10", "mode": "DELAYED_OFFICIAL_QUALIFIED",
     "instruments": ["USD_INDEX_PROXY_FED_BROAD"], "live_collection": True},
    {"source_id": "OANDA_PRACTICE", "mode": "CURRENT_PERIODIC_QUALIFIED",
     "instruments": ["XAUUSD", "XAGUSD"], "live_collection": True},
)


@dataclass(frozen=True, slots=True)
class ApiLimits:
    max_query_bytes: int = 4096
    max_response_bytes: int = 2_000_000
    max_requests_per_minute: int = 120
    max_page_size: int = 500


class FixedWindowLimiter:
    def __init__(self, limit: int, *, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self.clock = clock
        self.requests: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, identity: str) -> bool:
        now = self.clock()
        window = self.requests[identity]
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= self.limit:
            return False
        window.append(now)
        return True


def assets_payload() -> dict[str, object]:
    return {"assets": [{"instrument": driver.driver_id, "channel": driver.channel.value,
                         "source_status": driver.source_status.value,
                         "research_status": driver.research_status.value} for driver in DRIVERS],
            "qualification": "NO_DEFENSIBLE_CANDIDATE"}


def route_payload(path: str, snapshot: CrossAssetSnapshot | None = None) -> tuple[HTTPStatus, dict[str, object]]:
    """Compatibility route for V1 offline capability inspection."""
    if path == "/v1/health":
        return HTTPStatus.OK, health_report().payload()
    if path == "/v1/sources":
        return HTTPStatus.OK, {"sources": list(SOURCE_CAPABILITIES)}
    if path == "/v1/assets":
        return HTTPStatus.OK, assets_payload()
    analytics = {"/v1/market-state", "/v1/relative-strength", "/v1/correlations",
                 "/v1/divergences", "/v1/regimes"}
    if path in analytics:
        if snapshot is None:
            return HTTPStatus.SERVICE_UNAVAILABLE, {"status": "UNAVAILABLE",
                "reason": "NO_QUALIFIED_SNAPSHOT_CONFIGURED", "classification": "UNKNOWN"}
        if path == "/v1/market-state":
            return HTTPStatus.OK, {"snapshot": snapshot.payload(), "fingerprint": snapshot.fingerprint}
        return HTTPStatus.NOT_IMPLEMENTED, {"status": "UNSUPPORTED",
            "reason": "NO_VERSIONED_API_PROJECTION_FOR_THIS_ANALYTIC",
            "snapshot_fingerprint": snapshot.fingerprint}
    return HTTPStatus.NOT_FOUND, {"status": "NOT_FOUND"}


def _timestamp(value: str | None, *, default: datetime | None = None) -> datetime | None:
    if value is None:
        return default
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamps require a UTC offset")
    return parsed.astimezone(UTC)


def _one(parameters: dict[str, list[str]], name: str) -> str | None:
    values = parameters.get(name)
    if not values:
        return None
    if len(values) != 1:
        raise ValueError(f"{name} must occur once")
    return values[0]


def _decode_query_component(value: str) -> str:
    output = bytearray()
    index = 0
    raw = value.encode("ascii", errors="strict")
    while index < len(raw):
        if raw[index] == 37:  # percent sign
            if index + 2 >= len(raw):
                raise ValueError("malformed percent encoding")
            try:
                output.append(int(raw[index + 1:index + 3].decode("ascii"), 16))
            except ValueError as exc:
                raise ValueError("malformed percent encoding") from exc
            index += 3
        else:
            output.append(32 if raw[index] == 43 else raw[index])
            index += 1
    return output.decode("utf-8", errors="strict")


def _parse_query(query_string: str) -> dict[str, list[str]]:
    parameters: dict[str, list[str]] = {}
    if not query_string:
        return parameters
    for field in query_string.split("&"):
        key, separator, value = field.partition("=")
        if not separator or not key:
            raise ValueError("malformed query parameter")
        decoded_key = _decode_query_component(key)
        decoded_value = _decode_query_component(value)
        parameters.setdefault(decoded_key, []).append(decoded_value)
    return parameters


def _database_payload(path: str, parameters: dict[str, list[str]], store: ObservatoryStore,
                      *, now: datetime, limits: ApiLimits) -> tuple[HTTPStatus, dict[str, Any]]:
    known = _timestamp(_one(parameters, "known_at"), default=now)
    valid = _timestamp(_one(parameters, "valid_as_of"), default=known)
    assert known is not None and valid is not None
    if path in {"/v1/intelligence/latest", "/v1/intelligence/snapshot"}:
        mode = "CURRENT_INTELLIGENCE" if path.endswith("latest") else "HISTORICAL_INTELLIGENCE"
        return HTTPStatus.OK, build_intelligence_snapshot(
            store, valid_as_of=valid, known_at=known, generated_at=now, mode=mode,
        )
    if path == "/v1/market-memory/observations":
        limit = int(_one(parameters, "limit") or "100")
        version = VersionSelection(_one(parameters, "version") or "AS_KNOWN")
        if limit > limits.max_page_size:
            raise ValueError("requested page exceeds API maximum")
        query = ObservationQuery(
            instrument=_one(parameters, "instrument"), timeframe=_one(parameters, "timeframe"),
            source=_one(parameters, "source"), price_basis=_one(parameters, "price_basis"),
            start=_timestamp(_one(parameters, "start")), end=_timestamp(_one(parameters, "end")),
            known_at=known, quality=_one(parameters, "quality"), version=version,
            limit=limit, after_record_id=_one(parameters, "after_record_id"),
        )
        return HTTPStatus.OK, MarketMemory(store).observations(query)
    if path == "/v1/relationships":
        rows = store.relationships(as_of=known, kind=_one(parameters, "kind"), limit=limits.max_page_size)
        return HTTPStatus.OK, {"schema": "RAGNATELA_RELATIONSHIP_RESPONSE_V1", "query_cutoff": iso(known),
                               "availability": "AVAILABLE" if rows else "NO_MATCHING_RELATIONSHIPS",
                               "relationships": rows}
    if path == "/v1/graph/snapshot":
        return HTTPStatus.OK, {"schema": "RAGNATELA_GRAPH_RESPONSE_V1", "query_cutoff": iso(known),
                               "graph": store.graph_snapshot(valid_at=valid, known_at=known)}
    if path == "/v1/events":
        rows = [dict(row) for row in store.connection.execute(
            "SELECT * FROM prospective_events WHERE available_at<=? AND registered_at<=? "
            "ORDER BY observed_at,event_id LIMIT ?", (iso(known), iso(known), limits.max_page_size))]
        return HTTPStatus.OK, {"schema": "RAGNATELA_EVENT_RESPONSE_V1", "query_cutoff": iso(known),
                               "events": rows}
    if path == "/v1/research/outcomes":
        rows = [dict(row) for row in store.connection.execute(
            "SELECT * FROM prospective_outcomes WHERE evaluated_at IS NULL OR evaluated_at<=? "
            "ORDER BY matures_at,event_id LIMIT ?", (iso(known), limits.max_page_size))]
        return HTTPStatus.OK, {"schema": "RAGNATELA_OUTCOME_RESPONSE_V1", "query_cutoff": iso(known),
                               "outcomes": rows}
    if path == "/v1/research/evidence":
        rows = store.search_documents(_one(parameters, "q") or "RAGNATELA", limit=50)
        return HTTPStatus.OK, {"schema": "RAGNATELA_EVIDENCE_RESPONSE_V1", "query_cutoff": iso(known),
                               "evidence": rows}
    if path == "/v1/sources":
        return HTTPStatus.OK, {"schema": "RAGNATELA_SOURCE_RESPONSE_V1", "sources": list(SOURCE_CAPABILITIES),
                               "provider_requests": store.provider_requests(limit=50)}
    if path == "/v1/assets":
        return HTTPStatus.OK, assets_payload()
    return HTTPStatus.NOT_FOUND, {"status": "NOT_FOUND"}


StartResponse = Callable[[str, list[tuple[str, str]]], Any]


def create_app(snapshot: CrossAssetSnapshot | None = None, *, database_path: Path | None = None,
               api_token: str | None = None, limits: ApiLimits | None = None,
               clock: Callable[[], datetime] = lambda: datetime.now(UTC),
               limiter: FixedWindowLimiter | None = None) -> Callable[[dict[str, Any], StartResponse], Iterable[bytes]]:
    configured_limits = limits or ApiLimits()
    request_limiter = limiter or FixedWindowLimiter(configured_limits.max_requests_per_minute)
    protected_prefixes = ("/v1/intelligence/", "/v1/market-memory/", "/v1/relationships",
                          "/v1/graph/", "/v1/events", "/v1/research/", "/v1/sources", "/v1/assets")

    def application(environ: dict[str, Any], start_response: StartResponse) -> Iterable[bytes]:
        method = str(environ.get("REQUEST_METHOD", "GET"))
        path = str(environ.get("PATH_INFO", ""))
        query_string = str(environ.get("QUERY_STRING", ""))
        try:
            if method != "GET":
                status, payload = HTTPStatus.METHOD_NOT_ALLOWED, {"status": "READ_ONLY"}
            elif len(query_string.encode("utf-8")) > configured_limits.max_query_bytes:
                status, payload = HTTPStatus.REQUEST_URI_TOO_LONG, {"status": "QUERY_TOO_LARGE"}
            elif not request_limiter.allow(str(environ.get("REMOTE_ADDR", "LOCAL"))):
                status, payload = HTTPStatus.TOO_MANY_REQUESTS, {"status": "RATE_LIMITED"}
            elif path.startswith(protected_prefixes) and database_path is not None and (
                not api_token or not hmac.compare_digest(
                    str(environ.get("HTTP_AUTHORIZATION", "")), f"Bearer {api_token}"
                )
            ):
                status, payload = HTTPStatus.UNAUTHORIZED, {"status": "AUTHENTICATION_REQUIRED"}
            elif database_path is None or path == "/v1/health":
                status, payload = route_payload(path, snapshot)
            elif not Path(database_path).is_file():
                status, payload = HTTPStatus.SERVICE_UNAVAILABLE, {"status": "UNAVAILABLE",
                                                                  "reason": "DATABASE_NOT_FOUND"}
            else:
                parameters = _parse_query(query_string)
                with ObservatoryStore.open_read_only(database_path) as store:
                    status, payload = _database_payload(
                        path, parameters, store, now=clock(), limits=configured_limits,
                    )
        except (ValueError, TypeError) as exc:
            status, payload = HTTPStatus.BAD_REQUEST, {"status": "INVALID_QUERY", "reason": str(exc)}
        except Exception:  # noqa: BLE001 - API boundary must not disclose internals
            status, payload = HTTPStatus.SERVICE_UNAVAILABLE, {"status": "UNAVAILABLE",
                                                               "reason": "INTERNAL_READ_FAILURE"}
        body = canonical_json_bytes(payload)
        if len(body) > configured_limits.max_response_bytes:
            status, body = HTTPStatus.REQUEST_ENTITY_TOO_LARGE, canonical_json_bytes({
                "status": "RESPONSE_LIMIT_EXCEEDED",
            })
        headers = [("Content-Type", "application/json; charset=utf-8"),
                   ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                   ("X-Content-Type-Options", "nosniff")]
        if status is HTTPStatus.UNAUTHORIZED:
            headers.append(("WWW-Authenticate", "Bearer"))
        start_response(f"{status.value} {status.phrase}", headers)
        return [body]

    return application


application = create_app()


__all__ = ["ApiLimits", "FixedWindowLimiter", "assets_payload", "create_app", "route_payload"]
