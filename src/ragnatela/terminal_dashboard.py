"""Read-only Textual terminal dashboard backed by observatory snapshots."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
from pathlib import Path
from typing import Any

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
    def __init__(self, database_path: Path, *, clock=lambda: datetime.now(timezone.utc)) -> None:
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
            return {"screen": screen.value, "as_of": iso(moment), "assets": ASSET_UNIVERSE, "latest": latest}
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
            return {"screen": screen.value, "as_of": iso(moment), "graph": graph or {"nodes": [], "edges": []}}
        if screen is DashboardScreen.RESEARCH:
            documents = self._read(lambda store: store.search_documents("RAGNATELA", limit=20)) or []
            return {"screen": screen.value, "as_of": iso(moment), "documents": documents,
                    "instruction": "Use `ragnatela research --question ... --as-of ...` for deterministic calculations."}
        status = self._read(lambda store: store.service_status())
        return {"screen": screen.value, "as_of": iso(moment), "sources": ASSET_UNIVERSE,
                "service": status or {"state": "NO_DATABASE"}}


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
        BINDINGS = [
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
    "DashboardController", "DashboardReader", "DashboardScreen", "SCREENS",
    "create_textual_app", "render_graph", "render_snapshot", "run_dashboard",
]
