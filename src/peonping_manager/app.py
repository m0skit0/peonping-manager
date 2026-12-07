"""Initial read-only pack browser."""

import os
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.events import Key
from textual.widgets import DataTable, Footer, Header, Input, Select, Static
from textual import work

from .catalog import load_registry, merge
from .local import inventory


class PackSearch(Input):
    """Move from search to the pack list with either vertical arrow."""

    def on_key(self, event: Key) -> None:
        if event.key in ("up", "down", "enter"):
            self.app.query_one("#packs", DataTable).focus()
            event.stop()
            event.prevent_default()


class PeonPingApp(App):
    TITLE = "Peon Ping Manager"
    BINDINGS = [
        Binding("/", "search", "Search"),
        Binding("r", "refresh_inventory", "Refresh"),
        Binding("q", "quit", "Quit"),
    ]
    CSS = """
    #filters { height: 3; }
    #search { width: 1fr; }
    #language { width: 24; }
    #pack-status { width: 20; }
    #content { height: 1fr; }
    #packs { width: 55%; }
    #details { width: 45%; padding: 1 2; overflow-y: auto; }
    #status { height: 3; padding: 0 1; }
    """

    def __init__(self, data: Path, config: Path, executable: str):
        super().__init__()
        self.data = data
        self.config_path = config
        self.executable = executable
        self.packs = []
        self.config = {}

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="filters"):
            yield PackSearch(placeholder="Filter packs by name, description or tag", id="search")
            yield PackSearch(placeholder="Language (e.g. en)", id="language")
            yield Select([("All packs", "all"), ("Installed", "installed"),
                          ("Available", "available")], value="all", allow_blank=False,
                         id="pack-status")
        with Horizontal(id="content"):
            yield DataTable(id="packs", cursor_type="row")
            with Vertical(id="details"):
                yield Static("Select a pack to view details.", id="detail-text", markup=False)
        yield Static("Loading inventory…", id="status", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#packs", DataTable).add_columns("Pack", "Language", "Sounds", "Status")
        self.action_refresh_inventory()

    @work(thread=True, exclusive=True, group="inventory")
    def action_refresh_inventory(self) -> None:
        self.call_from_thread(self._set_status, "Loading registry and local packs…")
        try:
            local, config, warnings = inventory(self.data, self.config_path)
            cache_root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
            registry, status = load_registry(cache_root / "peonping-manager/registry.json")
            self.call_from_thread(self._apply_inventory, merge(registry, local), config,
                                  "; ".join([status, *warnings]))
        except (OSError, ValueError) as exc:
            self.call_from_thread(self._set_status, f"Inventory error: {exc}")

    def _set_status(self, message: str) -> None:
        self.query_one("#status", Static).update(f"{message}\nConfig: {self.config_path}")

    def _apply_inventory(self, packs, config, status: str) -> None:
        self.packs = packs
        self.config = config
        self._set_status(status)
        self._render_packs()

    def _render_packs(self) -> None:
        query = self.query_one("#search", Input).value.casefold().strip()
        language = self.query_one("#language", Input).value.casefold().strip()
        status = self.query_one("#pack-status", Select).value
        table = self.query_one("#packs", DataTable)
        table.clear()
        for pack in self.packs:
            text = " ".join((pack.name, pack.display_name, pack.description, *pack.tags)).casefold()
            if query not in text:
                continue
            languages = [value.strip().casefold() for value in pack.language.split(",")]
            if language and not any(value == language or value.startswith(language + "-")
                                    for value in languages):
                continue
            if status == "installed" and not pack.installed:
                continue
            if status == "available" and pack.installed:
                continue
            flags = [label for label, value in (
                ("default", pack.default), ("installed", pack.installed),
                ("partial", pack.partial), ("draft", pack.draft)) if value]
            style = "green" if pack.installed else "cyan"
            table.add_row(Text(pack.name, style=style), pack.language or "-",
                          str(pack.sound_count or "-"),
                          Text(", ".join(flags) or "available", style=style), key=pack.name)
        self.query_one("#detail-text", Static).update("Select a pack to view details.")

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id in ("search", "language"):
            self._render_packs()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "pack-status":
            self._render_packs()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        pack = next((p for p in self.packs if p.name == str(event.row_key.value)), None)
        if not pack:
            return
        lines = [pack.display_name, pack.name, "", pack.description or "No description available."]
        if pack.installed:
            lines.extend(["", "Sounds:"])
            lines.extend(f"{s.category}: {s.filename}" + (f" — {s.label}" if s.label else "")
                         for s in pack.sounds)
        else:
            lines.extend(["", "Remote sound details are not yet available."])
        if self.config.get("pack_rotation") or self.config.get("path_rules") or self.config.get("ide_bindings") or self.config.get("pack_rotation_mode") in ("session_override", "agentskill"):
            lines.extend(["", "Playback may use another pack due to rotation or bindings."])
        self.query_one("#detail-text", Static).update("\n".join(lines))

    def action_search(self) -> None:
        self.query_one("#search", Input).focus()
