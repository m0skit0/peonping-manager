"""Initial read-only pack browser."""

import os
import math
from collections import deque
from http.client import HTTPException
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult, SystemCommand
from textual.binding import Binding
from textual.command import CommandInput, CommandPalette, SimpleProvider
from textual.containers import Horizontal, Vertical
from textual.coordinate import Coordinate
from textual.events import Click, Key, MouseDown, MouseMove, MouseUp
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Header, Input, OptionList, Select, Static
from textual import work

from .catalog import load_registry, load_remote_sounds, manifest_source, merge
from .local import inventory, is_paused
from .models import normalize_tags
from .peon_cli import manage_pack, set_volume, toggle_pause


class PackSearch(Input):
    """Move from search to the pack list with either vertical arrow."""

    def on_key(self, event: Key) -> None:
        if event.key in ("up", "down", "enter"):
            self.app.query_one("#packs", DataTable).focus()
            event.stop()
            event.prevent_default()


class TagSearch(Input):
    """Allow moving from the tag search into its results."""

    def on_key(self, event: Key) -> None:
        if event.key == "down":
            self.screen.query_one("#tag-options", OptionList).focus()
            event.stop()
            event.prevent_default()


class TagDropdown(ModalScreen[str | None]):
    """Searchable, single-select tag dropdown anchored to its button."""

    CSS = """
    TagDropdown { background: transparent; layers: base overlay; }
    #tag-dropdown {
        layer: overlay; width: 30; height: 15; background: $surface;
        border: solid $primary;
    }
    #tag-options { height: 1fr; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel", show=False)]

    def __init__(self, tags: list[str], x: int, y: int):
        super().__init__()
        self.tags = tags
        self.x, self.y = x, y

    def compose(self) -> ComposeResult:
        with Vertical(id="tag-dropdown"):
            yield TagSearch(placeholder="Search tags", id="tag-search")
            yield OptionList(id="tag-options")

    def on_mount(self) -> None:
        dropdown = self.query_one("#tag-dropdown")
        dropdown.styles.offset = (max(0, min(self.x, self.app.size.width - 30)),
                                  max(0, min(self.y, self.app.size.height - 15)))
        self._update_options("")
        self.query_one("#tag-search", Input).focus()

    def _update_options(self, query: str) -> None:
        options = self.query_one("#tag-options", OptionList)
        options.clear_options()
        options.add_option("All tags")
        normalized = normalize_tags([query])
        term = normalized[0] if normalized else ""
        options.add_options(tag for tag in self.tags if term in tag)
        options.highlighted = 0

    def on_input_changed(self, event: Input.Changed) -> None:
        self._update_options(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        options = self.query_one("#tag-options", OptionList)
        if options.option_count > 1:
            self.dismiss(str(options.get_option_at_index(1).prompt))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss("" if event.option_index == 0 else str(event.option.prompt))

    def on_click(self, event: Click) -> None:
        if event.widget is self:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class PackTable(DataTable):
    """Select on a single click; install or activate on a double click."""

    async def _on_click(self, event: Click) -> None:
        meta = event.style.meta
        row, column = meta.get("row"), meta.get("column")
        if event.button == 3:
            if (isinstance(row, int) and 0 <= row < self.row_count
                    and isinstance(column, int) and column >= 0):
                self.focus()
                self.cursor_coordinate = Coordinate(row, column)
                name = self.coordinate_to_cell_key(self.cursor_coordinate).row_key.value
                self.app.show_pack_menu(name, event.screen_x, event.screen_y)
            event.stop()
            event.prevent_default()
            return
        if event.button != 1:
            event.stop()
            return
        if (event.chain == 2 and isinstance(row, int) and 0 <= row < self.row_count
                and isinstance(column, int) and column >= 0):
            self.focus()
            self.cursor_coordinate = Coordinate(row, column)
            name = self.coordinate_to_cell_key(self.cursor_coordinate).row_key.value
            pack = next((pack for pack in self.app.packs if pack.name == name), None)
            if pack:
                if pack.installed:
                    self.app.action_activate_pack(name)
                else:
                    self.app.action_install_pack(name)
            event.stop()
            event.prevent_default()
            return
        if (event.chain != 2 and isinstance(row, int) and row >= 0
                and isinstance(column, int) and column >= 0):
            self.focus()
            self.cursor_coordinate = Coordinate(row, column)
            self._scroll_cursor_into_view(animate=True)
            event.stop()
            event.prevent_default()
            return


class PackContextMenu(ModalScreen[str | None]):
    """Actions for the pack under the pointer."""

    CSS = """
    PackContextMenu { background: transparent; }
    #pack-menu { layer: overlay; width: 22; height: auto; background: $surface; border: solid $primary; }
    #pack-menu Button { width: 100%; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel", show=False)]

    def __init__(self, pack, pending: bool, installing: bool, x: int, y: int):
        super().__init__()
        self.pack = pack
        self.pending = pending
        self.installing = installing
        self.x = x
        self.y = y

    def compose(self) -> ComposeResult:
        with Vertical(id="pack-menu"):
            yield Button("Install", id="menu-install", disabled=self.pending or self.pack.installed)
            yield Button("Uninstall", id="menu-uninstall",
                         disabled=(self.pending and not self.installing)
                         or (not self.pack.installed and not self.installing) or self.pack.default)
            yield Button("Activate", id="menu-activate",
                         disabled=(self.pending and not self.installing) or self.pack.default
                         or (not self.pack.installed and not self.pack.registry))

    def on_mount(self) -> None:
        menu = self.query_one("#pack-menu")
        menu.styles.offset = (max(0, min(self.x, self.app.size.width - 22)),
                              max(0, min(self.y, self.app.size.height - 11)))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id.removeprefix("menu-"))

    def on_click(self, event: Click) -> None:
        if event.widget is self:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ConfirmRemoval(ModalScreen[bool]):
    CSS = """
    ConfirmRemoval { align: center middle; }
    #confirm-box { width: 60; height: auto; padding: 1 2; background: $surface; border: solid $primary; }
    #confirm-buttons { height: 3; }
    """
    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("left,up", "focus_cancel", "Cancel button", show=False),
        Binding("right,down", "focus_confirm", "Uninstall button", show=False),
    ]

    def __init__(self, name: str):
        super().__init__()
        self.pack_name = name

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-box"):
            yield Static(f"Uninstall {self.pack_name}? This removes its files and may remove it from rotation.",
                         markup=False)
            with Horizontal(id="confirm-buttons"):
                yield Button("Cancel", id="cancel", variant="default")
                yield Button("Uninstall", id="confirm", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm")

    def action_cancel(self) -> None:
        self.dismiss(False)

    def action_focus_cancel(self) -> None:
        self.query_one("#cancel", Button).focus()

    def action_focus_confirm(self) -> None:
        self.query_one("#confirm", Button).focus()


class ConfirmQuit(ModalScreen[bool]):
    CSS = """
    ConfirmQuit { align: center middle; }
    #quit-box { width: 60; height: auto; padding: 1 2; background: $surface; border: solid $primary; }
    #quit-buttons { height: 3; }
    """
    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("left,up", "focus_cancel", "Cancel button", show=False),
        Binding("right,down", "focus_confirm", "Quit button", show=False),
    ]

    def __init__(self, busy: bool):
        super().__init__()
        self.busy = busy

    def compose(self) -> ComposeResult:
        message = "Quit Peon Ping Manager?"
        if self.busy:
            message += " A pack operation is running or queued; queued operations will be lost."
        with Vertical(id="quit-box"):
            yield Static(message, markup=False)
            with Horizontal(id="quit-buttons"):
                yield Button("Cancel", id="quit-cancel", variant="default")
                yield Button("Quit", id="quit-confirm", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "quit-confirm")

    def action_cancel(self) -> None:
        self.dismiss(False)

    def action_focus_cancel(self) -> None:
        self.query_one("#quit-cancel", Button).focus()

    def action_focus_confirm(self) -> None:
        self.query_one("#quit-confirm", Button).focus()


class ConfirmInstallAndActivate(ModalScreen[bool]):
    CSS = """
    ConfirmInstallAndActivate { align: center middle; }
    #install-box { width: 60; height: auto; padding: 1 2; background: $surface; border: solid $primary; }
    #install-buttons { height: 3; }
    """
    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("left,up", "focus_cancel", "Cancel button", show=False),
        Binding("right,down", "focus_confirm", "Install button", show=False),
    ]

    def __init__(self, name: str):
        super().__init__()
        self.pack_name = name

    def compose(self) -> ComposeResult:
        with Vertical(id="install-box"):
            yield Static(f"Install {self.pack_name} and set it active?", markup=False)
            with Horizontal(id="install-buttons"):
                yield Button("Cancel", id="install-cancel", variant="default")
                yield Button("Install and activate", id="install-confirm", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "install-confirm")

    def action_cancel(self) -> None:
        self.dismiss(False)

    def action_focus_cancel(self) -> None:
        self.query_one("#install-cancel", Button).focus()

    def action_focus_confirm(self) -> None:
        self.query_one("#install-confirm", Button).focus()


class HelpScreen(ModalScreen[None]):
    """Keyboard and mouse controls for the pack browser."""

    CSS = """
    HelpScreen { align: center middle; }
    #help-box { width: 60; max-width: 100%; height: auto; max-height: 100%;
                padding: 1 2; background: $surface; border: solid $primary; overflow-y: auto; }
    """
    BINDINGS = [Binding("escape", "dismiss", "Close", show=False)]

    def compose(self) -> ComposeResult:
        with Vertical(id="help-box"):
            yield Static(
                "Keyboard and mouse shortcuts\n\n"
                "/  Search packs\n"
                "c  Clear tag filter\n"
                "i  Install selected pack\n"
                "u  Uninstall selected pack\n"
                "a / Enter  Activate selected pack\n"
                "r  Refresh inventory\n"
                "? / F1  Show help\n"
                "Ctrl+Q  Quit\n\n"
                "Open Global volume from the main menu to adjust volume.\n"
                "Right-click a pack for its action menu.\n"
                "Double-click an installed pack to activate it, or an available pack to install it.\n"
                "Escape closes this help.",
                id="help-text", markup=False,
            )
            yield Button("Close", id="help-close")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss()


class VolumeSlider(Static):
    """A keyboard- and mouse-operated volume control."""

    can_focus = True
    BINDINGS = [
        Binding("left,down", "adjust(-5)", "Decrease", show=False),
        Binding("right,up", "adjust(5)", "Increase", show=False),
        Binding("home", "set_value(0)", "Minimum", show=False),
        Binding("end", "set_value(100)", "Maximum", show=False),
    ]

    def __init__(self, value: int):
        super().__init__(id="volume-slider")
        self.value = value
        self.dragging = False

    def on_mount(self) -> None:
        self._render_value()

    def _render_value(self) -> None:
        position = round(self.value / 5)
        self.update("─" * position + "●" + "─" * (20 - position) + f"  {self.value}%")

    def action_set_value(self, value: int) -> None:
        self.value = max(0, min(100, value))
        self._render_value()

    def action_adjust(self, delta: int) -> None:
        self.action_set_value(self.value + delta)

    def on_mouse_down(self, event: MouseDown) -> None:
        if event.button != 1:
            return
        self.focus()
        self.dragging = True
        self.capture_mouse()
        self.action_set_value(max(0, min(20, event.x)) * 5)
        event.stop()

    def on_mouse_move(self, event: MouseMove) -> None:
        if self.dragging:
            self.action_set_value(max(0, min(20, event.x)) * 5)
            event.stop()

    def on_mouse_up(self, event: MouseUp) -> None:
        if self.dragging and event.button == 1:
            self.action_set_value(max(0, min(20, event.x)) * 5)
            self.dragging = False
            self.release_mouse()
            event.stop()

    def on_click(self, event: Click) -> None:
        event.stop()


class VolumeScreen(ModalScreen[int | None]):
    CSS = """
    VolumeScreen { align: center middle; }
    #volume-box { width: 60; max-width: 100%; height: auto; padding: 1 2;
                  background: $surface; border: solid $primary; }
    #volume-slider { width: 30; height: 1; margin: 1 0; }
    #volume-slider:focus { background: $primary; }
    #volume-buttons { height: 3; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel", show=False)]

    def __init__(self, value: int, config: Path, scope: str):
        super().__init__()
        self.value, self.config_path, self.scope = value, config, scope

    def compose(self) -> ComposeResult:
        with Vertical(id="volume-box"):
            yield Static(f"Global volume (all packs)\nConfig ({self.scope}): {self.config_path}\n"
                         "Click or drag the slider, or use left/right arrows (5%); Home/End set the limits.",
                         markup=False)
            yield VolumeSlider(self.value)
            with Horizontal(id="volume-buttons"):
                yield Button("Cancel", id="volume-cancel")
                yield Button("Apply", id="volume-apply", variant="primary")

    def on_mount(self) -> None:
        self.query_one(VolumeSlider).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "volume-apply":
            self.app._change_volume(self.query_one(VolumeSlider).value)
        self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class CommandMenu(CommandPalette):
    """The standard command palette, without its search field."""

    AUTO_FOCUS = None
    CSS = """
    CommandMenu #--input { display: none; }
    """
    BINDINGS = [Binding("enter", "select_menu_command", "Select", show=False)]

    def on_mount(self) -> None:
        self.query_one(CommandInput).disabled = True
        self.set_focus(None)

    def action_select_menu_command(self) -> None:
        self._select_or_command()


class PeonPingApp(App):
    TITLE = "Peon Ping Manager"
    BINDINGS = [
        Binding("/", "search", "Search"),
        Binding("c", "clear_tag", "Clear tag"),
        Binding("r", "refresh_inventory", "Refresh"),
        Binding("i", "install_pack", "Install"),
        Binding("u", "uninstall_pack", "Uninstall"),
        Binding("a", "activate_pack", "Activate"),
        Binding("question_mark,f1", "help", "Help"),
        Binding("ctrl+q", "confirm_quit", "Quit", priority=True),
    ]
    CSS = """
    #filters { height: 3; }
    #search { border-left: none; }
    #search { width: 1fr; }
    #language { width: 24; }
    #tag-filter { width: 20; min-width: 12; }
    #pack-status { width: 20; }
    #pack-status SelectCurrent { border-right: none; }
    #content { height: 1fr; }
    #packs { width: 55%; }
    #details { width: 45%; padding: 1 2; overflow-y: auto; }
    #active-pack {
        height: 2;
        padding: 0 1;
        content-align: left middle;
        background: $success-darken-2;
        color: $text;
        text-style: bold;
    }
    #footer { height: 1; background: $primary; color: $text; }
    #peon-status { width: 1fr; padding: 0 1; }
    #version { width: auto; padding: 0 1; }
    ToastRack { scrollbar-size-vertical: 0; }
    """

    def __init__(self, data: Path, config: Path, executable: str):
        super().__init__()
        self.data = data
        self.config_path = config
        self.executable = executable
        self.packs = []
        self.config = {}
        self.busy = False
        self.pending = deque()
        self.current_operation = None
        self.registry = []
        self.cwd = Path.cwd()
        self.remote_sounds = {}
        self.remote_errors = {}
        self.remote_loading = set()
        self.inventory_generation = 0
        self.selected_tag = ""

    def get_system_commands(self, screen):
        for command in super().get_system_commands(screen):
            if command.title in ("Maximize", "Maximize current widget", "Save screenshot",
                                 "Show keys and help panel", "Hide keys and help panel"):
                continue
            if command.title == "Quit the application":
                command = command._replace(callback=self.action_confirm_quit)
            yield command
        yield SystemCommand("Help", "Show keyboard and mouse shortcuts", self.action_help)
        yield SystemCommand("Global volume", "Adjust volume for all packs", self.action_volume)
        yield SystemCommand("Toggle Peon Ping", "Pause or resume Peon Ping", self.action_toggle_peon)

    def action_show_help_panel(self) -> None:
        """Do not open Textual's built-in help panel."""

    def action_help(self) -> None:
        if not isinstance(self.screen, HelpScreen):
            self.push_screen(HelpScreen())

    def action_volume(self) -> None:
        value = self._volume()
        if self.busy or value is None:
            self._set_status("Global volume is unavailable while an operation is running."
                             if self.busy else "Global volume in the configuration is invalid.",
                             severity="warning")
            return
        project = self.cwd / ".claude/hooks/peon-ping/config.json"
        scope = "project-local" if os.path.abspath(self.config_path) == os.path.abspath(project) else "global"
        self.push_screen(VolumeScreen(value, self.config_path, scope))

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="filters"):
            yield PackSearch(placeholder="Filter packs by name, description or tag", id="search")
            yield PackSearch(placeholder="Language (e.g. en)", id="language")
            yield Button("All tags ▾", id="tag-filter")
            yield Select([("All packs", "all"), ("Installed", "installed"),
                          ("Available", "available")], value="all", allow_blank=False,
                         id="pack-status")
        with Horizontal(id="content"):
            yield PackTable(id="packs", cursor_type="row")
            with Vertical(id="details"):
                yield Static("Select a pack to view details.", id="detail-text", markup=False)
        yield Static("Active: loading…", id="active-pack", markup=False)
        try:
            app_version = version("peonping-manager")
        except PackageNotFoundError:
            app_version = "unknown"
        with Horizontal(id="footer"):
            yield Static("…", id="peon-status", markup=False)
            yield Static(f"v{app_version}", id="version", markup=False)

    def on_mount(self) -> None:
        self.main_screen = self.screen
        self.main_screen.query_one("#packs", DataTable).add_columns("Pack", "Language", "Sounds", "Status")
        self.action_refresh_inventory()

    @work(thread=True, exclusive=True, group="inventory")
    def action_refresh_inventory(self) -> None:
        generation = self.call_from_thread(self._begin_inventory_refresh)
        if generation is None:
            return
        self.call_from_thread(self._set_status, "Loading registry and local packs…")
        try:
            local, config, warnings = inventory(self.data, self.config_path)
            cache_root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
            registry, status = load_registry(cache_root / "peonping-manager/registry.json")
            self.call_from_thread(self._apply_inventory, merge(registry, local), config, registry,
                                  "; ".join([status, *warnings]), generation)
        except (OSError, ValueError) as exc:
            self.call_from_thread(self._set_status, f"Inventory error: {exc}")

    def _set_status(self, message: str, *, severity: str = "information") -> None:
        if self.current_operation:
            action, name = self.current_operation
            message += f"\nRunning: {action} {name} | Queued: {len(self.pending)}"
        self.notify(message, severity=severity, timeout=8)

    def _begin_inventory_refresh(self) -> int | None:
        if self.busy:
            return None
        self._update_peon_status()
        self.inventory_generation += 1
        return self.inventory_generation

    def _apply_inventory(self, packs, config, registry, status: str, generation: int) -> None:
        if generation != self.inventory_generation:
            return
        self.packs = packs
        self.config = config
        self.registry = registry
        tags = {tag for pack in packs for tag in pack.tags}
        if self.selected_tag not in tags:
            self.selected_tag = ""
        self._update_tag_button()
        self.remote_errors.clear()
        self._update_active_pack()
        self._set_status(status)
        self._render_packs()

    def _render_packs(self) -> None:
        table = self.main_screen.query_one("#packs", DataTable)
        scroll_y = table.scroll_y
        selected = (table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
                    if table.row_count else None)
        table.clear()
        visible = []
        for pack in self.packs:
            if not self._matches_filters(pack):
                continue
            table.add_row(*self._pack_cells(pack), key=pack.name)
            visible.append(pack.name)
        if selected in visible:
            table.move_cursor(row=visible.index(selected))
            table.call_after_refresh(table.scroll_to, y=scroll_y, animate=False, force=True)
        self._sync_pack_details()

    def _matches_filters(self, pack) -> bool:
        query = self.main_screen.query_one("#search", Input).value.casefold().strip()
        language = self.main_screen.query_one("#language", Input).value.casefold().strip()
        status = self.main_screen.query_one("#pack-status", Select).value
        text = " ".join((pack.name, pack.display_name, pack.description, *pack.tags)).casefold()
        languages = [value.strip().casefold() for value in pack.language.split(",")]
        return (query in text
                and (not self.selected_tag or self.selected_tag in pack.tags)
                and (not language or any(value == language or value.startswith(language + "-")
                                         for value in languages))
                and (status != "installed" or pack.installed)
                and (status != "available" or not pack.installed))

    def _pack_cells(self, pack):
        flags = [label for label, value in (
            ("active", pack.default), ("installed", pack.installed),
            ("partial", pack.partial), ("draft", pack.draft)) if value]
        if self.current_operation and self.current_operation[1] == pack.name:
            flags.append("running")
        elif any(name == pack.name for _, name in self.pending):
            flags.append("queued")
        style = "bold yellow" if pack.default else "green" if pack.installed else "cyan"
        return (Text(pack.name, style=style), pack.language or "-",
                str(pack.sound_count if pack.sound_count is not None else "-"),
                Text(", ".join(flags) or "available", style=style))

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id in ("search", "language"):
            self._render_packs()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "pack-status":
            self._render_packs()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id != "tag-filter":
            return
        tags = sorted({tag for pack in self.packs for tag in pack.tags})
        region = event.button.region
        self.push_screen(TagDropdown(tags, region.x, region.bottom), self._select_tag)

    def _select_tag(self, tag: str | None) -> None:
        if tag is not None:
            self.selected_tag = tag
            self._update_tag_button()
            self._render_packs()

    def action_clear_tag(self) -> None:
        if self.screen is self.main_screen:
            self._select_tag("")

    def _update_tag_button(self) -> None:
        self.main_screen.query_one("#tag-filter", Button).label = f"{self.selected_tag or 'All tags'} ▾"

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        self._sync_pack_details()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self.action_activate_pack()

    def _sync_pack_details(self) -> None:
        table = self.main_screen.query_one("#packs", DataTable)
        pack = None
        if table.row_count:
            name = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
            pack = next((p for p in self.packs if p.name == name), None)
        if pack is None:
            self.main_screen.query_one("#detail-text", Static).update("Select a pack to view details.")
        else:
            self._show_pack_details(pack)

    def _show_pack_details(self, pack) -> None:
        lines = [pack.display_name, pack.name, "", pack.description or "No description available."]
        metadata = self._registry_metadata(pack.registry)
        if metadata:
            lines.extend(["", *metadata])
        if pack.installed:
            lines.extend(["", "Sounds:"])
            lines.extend(f"{s.category}: {s.filename}" + (f" — {s.label}" if s.label else "")
                         for s in pack.sounds)
        else:
            try:
                source = manifest_source(pack.registry)
            except ValueError as exc:
                lines.extend(self._remote_preview(pack, str(exc)))
            else:
                if source in self.remote_sounds:
                    lines.extend(["", "Remote sounds:"])
                    lines.extend(f"{s.category}: {s.filename}" + (f" — {s.label}" if s.label else "")
                                 for s in self.remote_sounds[source])
                    if not self.remote_sounds[source]:
                        lines.append("No sounds listed.")
                elif source in self.remote_errors:
                    lines.extend(self._remote_preview(pack, self.remote_errors[source]))
                else:
                    lines.extend(["", "Loading remote sound details…"])
                    if source not in self.remote_loading:
                        self.remote_loading.add(source)
                        self._fetch_remote_sounds(source)
        if self._playback_may_vary():
            lines.extend(["", "Playback may use another pack due to rotation or bindings."])
        self.main_screen.query_one("#detail-text", Static).update("\n".join(lines))

    @staticmethod
    def _registry_metadata(registry):
        lines = []
        author = registry.get("author")
        if isinstance(author, dict):
            author = author.get("name") or author.get("github")
        if isinstance(author, str) and author.strip():
            lines.append(f"Author: {author.strip()}")
        size = registry.get("total_size_bytes")
        if isinstance(size, int) and not isinstance(size, bool) and size >= 0:
            lines.append(f"Registry size: {size / 1024:,.1f} KiB")
        trust = registry.get("trust_tier")
        if isinstance(trust, str) and trust.strip():
            lines.append(f"Registry trust tier: {trust.strip()}")
        return lines

    @staticmethod
    def _remote_preview(pack, error):
        lines = ["", f"Remote sound details unavailable: {error}"]
        previews = pack.registry.get("preview_sounds")
        if isinstance(previews, list):
            previews = [name for name in previews if isinstance(name, str)]
            if previews:
                lines.extend(["", "Registry preview (incomplete):", *previews])
        if pack.sound_count is not None:
            lines.append(f"Registry sound count: {pack.sound_count}")
        return lines

    @work(thread=True, group="remote-manifests")
    def _fetch_remote_sounds(self, source) -> None:
        try:
            sounds = load_remote_sounds(source)
        except (OSError, HTTPException, ValueError) as exc:
            self.call_from_thread(self._finish_remote_sounds, source, None, str(exc))
        else:
            self.call_from_thread(self._finish_remote_sounds, source, sounds, None)

    def _finish_remote_sounds(self, source, sounds, error) -> None:
        self.remote_loading.discard(source)
        if error is not None:
            self.remote_errors[source] = error
        else:
            self.remote_sounds[source] = sounds
        table = self.main_screen.query_one("#packs", DataTable)
        if not table.row_count:
            return
        name = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        pack = next((p for p in self.packs if p.name == name), None)
        if pack and not pack.installed:
            try:
                if manifest_source(pack.registry) == source:
                    self._show_pack_details(pack)
            except ValueError:
                pass

    def _playback_may_vary(self) -> bool:
        return bool(self.config.get("pack_rotation") or self.config.get("path_rules")
                    or self.config.get("ide_rules") or self.config.get("ide_bindings")
                    or self.config.get("pack_rotation_mode") in ("session_override", "agentskill"))

    def _update_active_pack(self) -> None:
        name = self.config.get("default_pack", self.config.get("active_pack", "peon"))
        suffix = "  ·  playback may vary" if self._playback_may_vary() else ""
        project_config = self.cwd / ".claude/hooks/peon-ping/config.json"
        scope = ("project-local" if os.path.abspath(self.config_path) == os.path.abspath(project_config)
                 else "global")
        self.main_screen.query_one("#active-pack", Static).update(
            f"Active: {name}{suffix}\nConfig ({scope}): {self.config_path}")

    def _update_peon_status(self) -> None:
        try:
            status = "Paused" if is_paused(self.data) else "Active"
        except OSError:
            status = "Unknown"
        self.main_screen.query_one("#peon-status", Static).update(status)

    def action_toggle_peon(self) -> None:
        if self.busy:
            self._set_status("Peon Ping cannot be toggled while an operation is running.",
                             severity="warning")
            return
        self.busy = True
        self.current_operation = ("toggle Peon Ping", "")
        self._toggle_peon()

    @work(thread=True, group="operations")
    def _toggle_peon(self) -> None:
        try:
            paused = toggle_pause(data=self.data, executable=self.executable, cwd=self.cwd)
        except (OSError, ValueError) as exc:
            self.call_from_thread(self._finish_toggle_peon, str(exc), "error")
        else:
            message = "Peon Ping paused." if paused else "Peon Ping resumed."
            self.call_from_thread(self._finish_toggle_peon, message, "information")

    def _finish_toggle_peon(self, message: str, severity: str) -> None:
        self.current_operation = None
        self.busy = False
        self._update_peon_status()
        self._set_status(message, severity=severity)
        if self.pending:
            self._run_next()

    def _volume(self) -> int | None:
        value = self.config.get("volume", 0.5)
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or not 0 <= value <= 1):
            return None
        return round(value * 100)

    def _change_volume(self, target: int) -> None:
        value = self._volume()
        if self.busy or value is None:
            return
        if target == value:
            return
        self.busy = True
        self.current_operation = ("volume", "")
        self.inventory_generation += 1
        self._set_volume(target)

    @work(thread=True, group="operations")
    def _set_volume(self, target: int) -> None:
        try:
            config = set_volume(target / 100, data=self.data, config=self.config_path,
                                executable=self.executable, cwd=self.cwd)
        except (OSError, ValueError) as exc:
            self.call_from_thread(self._finish_volume, None, str(exc))
        else:
            self.call_from_thread(self._finish_volume, config, f"Volume set to {target}%.")

    def _finish_volume(self, config, message: str) -> None:
        self.current_operation = None
        if config is not None:
            self.config = config
            self._update_active_pack()
        self.busy = False
        self._set_status(message, severity="information" if config is not None else "error")
        if self.pending:
            self._run_next()

    def action_search(self) -> None:
        self.main_screen.query_one("#search", Input).focus()

    def action_confirm_quit(self) -> None:
        if isinstance(self.screen, ConfirmQuit):
            return
        self.push_screen(ConfirmQuit(self.busy), lambda confirmed: self.exit() if confirmed else None)

    def action_command_palette(self) -> None:
        if self.use_command_palette and not CommandPalette.is_open(self):
            commands = sorted(self.get_system_commands(self.screen),
                              key=lambda command: (command.title == "Quit the application", command.title))
            provider = SimpleProvider(self.screen, [
                (command.title, command.callback, command.help)
                for command in commands if command.discover
            ])
            self.push_screen(CommandMenu(providers=[provider], id="--command-palette"))

    def _selected_pack(self):
        table = self.main_screen.query_one("#packs", DataTable)
        if not table.row_count:
            self._set_status("No pack selected.")
            return None
        name = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        return next((pack for pack in self.packs if pack.name == name), None)

    def show_pack_menu(self, name: str, x: int, y: int) -> None:
        pack = next((pack for pack in self.packs if pack.name == name), None)
        if pack is None:
            return

        def execute(action: str | None) -> None:
            if action:
                getattr(self, f"action_{action}_pack")(name)

        self.push_screen(PackContextMenu(pack, self._is_pending(name),
                                         self._can_follow_install(name), x, y), execute)

    def _pack_for_action(self, name: str | None):
        if name is None:
            return self._selected_pack()
        pack = next((pack for pack in self.packs if pack.name == name), None)
        if pack is None:
            self._set_status(f"{name} is no longer available.")
        return pack

    def action_install_pack(self, name: str | None = None) -> None:
        pack = self._pack_for_action(name)
        if pack:
            if self._is_pending(pack.name):
                self._set_status(f"{pack.name} already has a queued or running operation.")
            elif pack.installed:
                self._set_status(f"{pack.name} is already installed.")
            else:
                self._start_operation("install", pack.name)

    def action_uninstall_pack(self, name: str | None = None) -> None:
        pack = self._pack_for_action(name)
        if not pack:
            return
        if self._is_pending(pack.name) and not self._can_follow_install(pack.name):
            self._set_status(f"{pack.name} already has a queued or running operation.")
        elif not pack.installed and not self._can_follow_install(pack.name):
            self._set_status(f"{pack.name} is not installed.")
        elif pack.default:
            message = "Cannot uninstall the active pack. Switch to another active pack first."
            self._set_status(message, severity="warning")
        else:
            self.push_screen(ConfirmRemoval(pack.name),
                             lambda confirmed: self._queue_removal(pack.name)
                             if confirmed else self._set_status("Uninstall cancelled."))

    def _queue_removal(self, name: str) -> None:
        pack = self._pack_for_action(name)
        if not pack:
            return
        if pack.default:
            self._set_status("Cannot uninstall the active pack. Switch to another active pack first.",
                             severity="warning")
        elif self._can_follow_install(name):
            self.pending.append(("remove", name))
            self._update_pack_row(name)
            self._set_status(f"Queued uninstall for {name}.")
        elif self._is_pending(name):
            self._set_status(f"{name} already has a queued or running operation.")
        elif not pack.installed:
            self._set_status(f"{name} is not installed.")
        else:
            self._start_operation("remove", name)

    def action_activate_pack(self, name: str | None = None) -> None:
        pack = self._pack_for_action(name)
        if not pack:
            return
        if self._is_pending(pack.name):
            if self._can_follow_install(pack.name):
                self.pending.append(("use", pack.name))
                self._update_pack_row(pack.name)
                self._set_status(f"Queued activation for {pack.name}.")
            else:
                self._set_status(f"{pack.name} already has a queued or running operation.")
        elif not pack.installed:
            if not pack.registry:
                self._set_status(f"{pack.name} is not available in the registry.")
                return
            self.push_screen(ConfirmInstallAndActivate(pack.name),
                             lambda confirmed: self._start_operation("install-and-use", pack.name)
                             if confirmed else self._set_status("Installation cancelled."))
        elif pack.default and not any(action in ("use", "install-and-use")
                                      for action, _ in ([self.current_operation]
                                                        if self.current_operation else []) + list(self.pending)):
            self._set_status(f"{pack.name} is already active.")
        else:
            self._start_operation("use", pack.name)

    def _start_operation(self, action: str, name: str) -> None:
        if self._is_pending(name):
            self._set_status(f"{name} already has a queued or running operation.")
            return
        self.pending.append((action, name))
        self._update_pack_row(name)
        if self.current_operation is None:
            self._run_next()
        else:
            self._set_status(f"Queued {action} for {name}.")

    def _is_pending(self, name: str) -> bool:
        return ((self.current_operation is not None and self.current_operation[1] == name)
                or any(queued_name == name for _, queued_name in self.pending))

    def _can_follow_install(self, name: str) -> bool:
        operations = ([self.current_operation] if self.current_operation else []) + list(self.pending)
        actions = [action for action, pack_name in operations if pack_name == name]
        return actions == ["install"]

    def _run_next(self) -> None:
        if not self.pending:
            self.busy = False
            return
        self.busy = True
        self.inventory_generation += 1
        self.current_operation = self.pending.popleft()
        action, name = self.current_operation
        self._update_pack_row(name)
        verbs = {"install": "Installing", "remove": "Uninstalling", "use": "Activating",
                 "install-and-use": "Installing and activating"}
        self._set_status(f"{verbs[action]} {name}…")
        self._run_operation(action, name, {item["name"] for item in self.registry})

    @work(thread=True, group="operations")
    def _run_operation(self, action: str, name: str, registry_names: set[str]) -> None:
        success = True
        try:
            options = dict(data=self.data, config=self.config_path, executable=self.executable,
                           cwd=self.cwd, registry_names=registry_names)
            if action == "install-and-use":
                manage_pack("install", name, **options)
                try:
                    message = manage_pack("use", name, **options)
                except (OSError, ValueError) as exc:
                    raise ValueError(f"Installed {name}, but activation failed: {exc}") from exc
            else:
                message = manage_pack(action, name, **options, confirmed=action == "remove")
        except (OSError, ValueError) as exc:
            success = False
            message = str(exc)
        try:
            local, config, warnings = inventory(self.data, self.config_path)
            self.call_from_thread(self._finish_operation, name, merge(self.registry, local), config,
                                  "; ".join([message, *warnings]), success)
        except (OSError, ValueError) as exc:
            self.call_from_thread(self._finish_operation, name, None, None,
                                  f"{message} Could not refresh inventory: {exc}", success)

    def _finish_operation(self, name: str, packs, config, message: str, success: bool = True) -> None:
        if not success and self.current_operation == ("install", name):
            for action, label in (("use", "activation"), ("remove", "uninstall")):
                if (action, name) in self.pending:
                    self.pending.remove((action, name))
                    message += f" Queued {label} for {name} was cancelled."
        self.current_operation = None
        previous_active = {p.name for p in self.packs if p.default}
        if packs is not None:
            self.packs, self.config = packs, config
            self._update_active_pack()
        self._update_pack_row(name)
        for changed in previous_active.symmetric_difference({p.name for p in self.packs if p.default}) - {name}:
            self._update_pack_row(changed)
        self._sync_pack_details()
        self._set_status(message)
        if self.pending:
            self._run_next()
        else:
            self.busy = False

    def _update_pack_row(self, name: str) -> None:
        table = self.main_screen.query_one("#packs", DataTable)
        pack = next((p for p in self.packs if p.name == name), None)
        visible = any(key.value == name for key in table.rows)
        matches = pack is not None and self._matches_filters(pack)
        if visible and not matches:
            table.remove_row(name)
        elif visible:
            for column, value in zip(table.columns, self._pack_cells(pack)):
                table.update_cell(name, column, value)
        elif matches:
            table.add_row(*self._pack_cells(pack), key=name)
