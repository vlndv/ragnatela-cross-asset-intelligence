"""Small read-only WSGI API for standalone capability and snapshot access."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from http import HTTPStatus
from typing import Any

from ragnatela.canonical import canonical_json_bytes
from ragnatela.driver_registry import DRIVERS
from ragnatela.health import health_report
from ragnatela.intelligence import CrossAssetSnapshot


SOURCE_CAPABILITIES = (
    {
        "source_id": "FEDERAL_RESERVE_BOARD_H15",
        "mode": "SUPPLIED_HISTORICAL_REPRESENTATION",
        "instruments": ["US02Y", "US10Y", "US10Y_REAL"],
        "live_collection": False,
    },
    {
        "source_id": "FEDERAL_RESERVE_BOARD_H10",
        "mode": "SUPPLIED_HISTORICAL_REPRESENTATION",
        "instruments": ["USD_INDEX_PROXY_FED_BROAD"],
        "live_collection": False,
    },
    {
        "source_id": "OANDA_EXTERNAL_LOCAL_STORE",
        "mode": "EXTERNAL_READ_ONLY",
        "instruments": ["XAUUSD", "XAGUSD"],
        "live_collection": False,
    },
)


def assets_payload() -> dict[str, object]:
    return {
        "assets": [
            {
                "instrument": driver.driver_id,
                "channel": driver.channel.value,
                "source_status": driver.source_status.value,
                "research_status": driver.research_status.value,
            }
            for driver in DRIVERS
        ],
        "qualification": "NO_DEFENSIBLE_CANDIDATE",
    }


def route_payload(path: str, snapshot: CrossAssetSnapshot | None = None) -> tuple[HTTPStatus, dict[str, object]]:
    if path == "/v1/health":
        return HTTPStatus.OK, health_report().payload()
    if path == "/v1/sources":
        return HTTPStatus.OK, {"sources": list(SOURCE_CAPABILITIES)}
    if path == "/v1/assets":
        return HTTPStatus.OK, assets_payload()
    analytics = {
        "/v1/market-state", "/v1/relative-strength", "/v1/correlations",
        "/v1/divergences", "/v1/regimes",
    }
    if path in analytics:
        if snapshot is None:
            return HTTPStatus.SERVICE_UNAVAILABLE, {
                "status": "UNAVAILABLE",
                "reason": "NO_QUALIFIED_SNAPSHOT_CONFIGURED",
                "classification": "UNKNOWN",
            }
        if path == "/v1/market-state":
            return HTTPStatus.OK, {
                "snapshot": snapshot.payload(),
                "fingerprint": snapshot.fingerprint,
            }
        return HTTPStatus.NOT_IMPLEMENTED, {
            "status": "UNSUPPORTED",
            "reason": "NO_VERSIONED_API_PROJECTION_FOR_THIS_ANALYTIC",
            "snapshot_fingerprint": snapshot.fingerprint,
        }
    return HTTPStatus.NOT_FOUND, {"status": "NOT_FOUND"}


StartResponse = Callable[[str, list[tuple[str, str]]], Any]


def create_app(snapshot: CrossAssetSnapshot | None = None) -> Callable[[dict[str, Any], StartResponse], Iterable[bytes]]:
    def application(environ: dict[str, Any], start_response: StartResponse) -> Iterable[bytes]:
        if environ.get("REQUEST_METHOD", "GET") != "GET":
            status, payload = HTTPStatus.METHOD_NOT_ALLOWED, {"status": "READ_ONLY"}
        else:
            status, payload = route_payload(environ.get("PATH_INFO", ""), snapshot)
        body = canonical_json_bytes(payload)
        start_response(
            f"{status.value} {status.phrase}",
            [("Content-Type", "application/json; charset=utf-8"),
             ("Content-Length", str(len(body))),
             ("Cache-Control", "no-store")],
        )
        return [body]

    return application


application = create_app()
