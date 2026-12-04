"""Read-only Textual terminal dashboard backed by observatory snapshots."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any, ClassVar

from ragnatela.market_memory import MarketMemory, ObservationQuery
from ragnatela.observatory_contracts import iso
from ragnatela.observatory_providers import ASSET_UNIVERSE
from ragnatela.observatory_storage import ObservatoryStore


class DashboardScreen(str, Enum):
    OVERVIEW = "OVERVIEW"
    ASSETS = "ASSETS"
    CORRELATIONS = "CORRELATIONS"
    DIVERGENCES = "DIVERGENCES"
    REGIMES = "REGIMES"
    RELATIONSHIP_GRAPH = "RELATIONSHIP GRAPH"
    RESEARCH = "RESEARCH"
    SOURCES_HEALTH = "SOURCES & HEALTH"


SCREENS = tuple(DashboardScreen)


@dataclass(slots=True)
class DashboardController:
    screen: DashboardScreen = DashboardScreen.OVERVIEW

    def select(self, number: int) -> DashboardScreen:
        if not 1 <= number <= len(SCREENS):
            raise ValueError("screen number must be 1 through 8")
        self.screen = SCREENS[number - 1]
        return self.screen

    def next(self) -> DashboardScreen:
        return self.select((SCREENS.index(self.screen) + 1) % len(SCREENS) + 1)

    def previous(self) -> DashboardScreen:
        return self.select((SCREENS.index(self.screen) - 1) % len(SCREENS) + 1)


class DashboardReader:
    def __init__(self, database_path: Path, *, clock=lambda: datetime.now(UTC)) -> None:
        self.database_path = Path(database_path).resolve()
        self.clock = clock

    def _read(self, function):
        if not self.database_path.exists():
            return None
        with ObservatoryStore.open_read_only(self.database_path) as store:
            return function(store)

    def snapshot(self, screen: DashboardScreen, *, at: datetime | None = None) -> dict[str, Any]:
        moment = self.clock() if at is None else at
        if screen is DashboardScreen.OVERVIEW:
            status = self._read(lambda store: store.service_status())
            return {"screen": screen.value, "as_of": iso(moment), "service": status or {"state": "NO_DATABASE"}}
        if screen is DashboardScreen.ASSETS:
            observations = self._read(lambda store: store.observations(end=moment, available_as_of=moment, limit=500)) or []
            latest: dict[str, dict[str, Any]] = {}
            for row in observations:
                latest[str(row["instrument"])] = row
            assets = {name: dict(details) for name, details in ASSET_UNIVERSE.items()}
            for name, details in assets.items():
                row = latest.get(name)
                if row is None:
                    details["display_status"] = "UNAVAILABLE"
                    continue
                source_time = datetime.fromisoformat(row["source_timestamp"])
                age = max(0, int((moment - source_time).total_seconds()))
                threshold = 900 if row["timeframe"] == "M5" else 259_200
                details["display_status"] = "STALE" if age > threshold else row["quality"]
                details["age_seconds"] = age
            history = self._read(lambda store: MarketMemory(store).observations(ObservationQuery(
                known_at=moment, limit=50,
            ))) or {"availability": "NO_DATABASE", "observations": []}
            return {"screen": screen.value, "as_of": iso(moment), "assets": assets,
                    "latest": latest, "market_memory": history}
        kind = {
            DashboardScreen.CORRELATIONS: "CORRELATION",
            DashboardScreen.DIVERGENCES: "DIVERGENCE",
            DashboardScreen.REGIMES: "REGIME",
        }.get(screen)
        if kind:
            records = self._read(lambda store: store.relationships(as_of=moment, kind=kind, limit=200)) or []
            return {"screen": screen.value, "as_of": iso(moment), "relationships": records}
        if screen is DashboardScreen.RELATIONSHIP_GRAPH:
            graph = self._read(lambda store: store.graph_snapshot(valid_at=moment, known_at=moment))
            return {"screen": screen.value, "as_of": iso(moment),
                    "graph": graph or {"nodes": [], "edges": []},
                    "history_mode": "VALID_TIME_AND_INFORMATION_CUTOFF"}
        if screen is DashboardScreen.RESEARCH:
            combined = self._read(lambda store: {
                "documents": store.search_documents("RAGNATELA", limit=20),
                "events": [dict(row) for row in store.connection.execute(
                    "SELECT * FROM prospective_events ORDER BY observed_at DESC LIMIT 20"
                )],
                "event_history": store.event_history(known_at=moment, limit=50),
                "outcomes": [dict(row) for row in store.connection.execute(
                    "SELECT * FROM prospective_outcomes ORDER BY matures_at DESC LIMIT 50"
                )],
            }) or {"documents": [], "events": [], "event_history": [], "outcomes": []}
            return {"screen": screen.value, "as_of": iso(moment), **combined,
                    "instruction": "Use `ragnatela research --question ... --as-of ...` for deterministic calculations."}
        combined = self._read(lambda store: {
            "service": store.service_status(),
            "requests": store.provider_requests(limit=50),
            "gaps": store.gaps(limit=50),
        })
        return {"screen": screen.value, "as_of": iso(moment), "sources": ASSET_UNIVERSE,
                **(combined or {"service": {"state": "NO_DATABASE"}, "requests": [], "gaps": []})}


def render_graph(graph: dict[str, Any]) -> str:
    nodes = {row["node_id"]: row.get("label", row["node_id"][:8]) for row in graph.get("nodes", [])}
    lines = ["Relationship network — stable XAUUSD-centered evidence list", "", "                 [ XAUUSD ]"]
    edges = graph.get("edges", [])
    if not edges:
        lines.append("                     │")
        lines.append("              no recorded edges")
        return "\n".join(lines)
    for edge in edges:
        left = nodes.get(edge["from_node_id"], edge["from_node_id"][:8])
        right = nodes.get(edge["to_node_id"], edge["to_node_id"][:8])
        attributes = edge.get("attributes", {})
        marker = "!" if edge["edge_type"] == "DIVERGED_FROM" else "~"
        stale = " [STALE]" if attributes.get("quality") == "STALE" else ""
        value = attributes.get("value")
        lines.append(f" {marker} {left} ──{edge['edge_type']}── {right} value={value}{stale}")
    lines.append("")
    lines.append("Edges are descriptive recorded relationships, not causal claims.")
    return "\n".join(lines)


def render_snapshot(snapshot: dict[str, Any]) -> str:
    screen = snapshot["screen"]
    if screen == DashboardScreen.RELATIONSHIP_GRAPH.value:
        return render_graph(snapshot["graph"])
    return json.dumps(snapshot, indent=2, sort_keys=True, default=str)


def create_textual_app(database_path: Path):
    try:
        from textual.app import App, ComposeResult
        from textual.binding import Binding
        from textual.widgets import Footer, Header, Static
    except ImportError as exc:
        raise RuntimeError("install the 'dashboard' extra to run the terminal dashboard") from exc

    reader = DashboardReader(database_path)

    class RagnatelaDashboard(App):
        TITLE = "RAGNATELA — Cross-Asset Observatory"
        SUB_TITLE = "Read-only research dashboard"
        BINDINGS: ClassVar[list[Binding]] = [
            *[Binding(str(index), f"screen_{index}", screen.value) for index, screen in enumerate(SCREENS, 1)],
            Binding("left", "previous_screen", "Previous"),
            Binding("right", "next_screen", "Next"),
            Binding("r", "refresh", "Refresh"),
            Binding("q", "quit", "Quit"),
        ]

        def __init__(self) -> None:
            super().__init__()
            self.controller = DashboardController()

        def compose(self) -> ComposeResult:
            yield Header()
            yield Static(id="content")
            yield Footer()

        def on_mount(self) -> None:
            self.refresh_content()
            self.set_interval(5.0, self.refresh_content)

        def refresh_content(self) -> None:
            self.sub_title = self.controller.screen.value
            self.query_one("#content", Static).update(render_snapshot(reader.snapshot(self.controller.screen)))

        def action_refresh(self) -> None:
            self.refresh_content()

        def action_next_screen(self) -> None:
            self.controller.next()
            self.refresh_content()

        def action_previous_screen(self) -> None:
            self.controller.previous()
            self.refresh_content()

    for index in range(1, 9):
        async def select(self, selected=index):
            self.controller.select(selected)
            self.refresh_content()
        setattr(RagnatelaDashboard, f"action_screen_{index}", select)
    return RagnatelaDashboard()


def run_dashboard(database_path: Path) -> None:
    create_textual_app(database_path).run()


__all__ = [
    "SCREENS",
    "DashboardController",
    "DashboardReader",
    "DashboardScreen",
    "create_textual_app",
    "render_graph",
    "render_snapshot",
    "run_dashboard",
]
