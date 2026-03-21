from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Literal, cast

from rich.console import Group
from rich.panel import Panel
from rich.text import Text
from textual.app import App, ComposeResult, SystemCommand
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Static

from dcom.terminal import TerminalBridge
from dcom.themes import DcomTheme, THEMES, next_theme_name, theme_by_name


def human_size(size: int) -> str:
    units = ["B", "K", "M", "G", "T"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.0f}{unit}" if unit == "B" else f"{value:.1f}{unit}"
        value /= 1024
    return f"{size}B"


def sort_entries(entries: Iterable[Path]) -> list[Path]:
    return sorted(entries, key=lambda entry: (not entry.is_dir(), entry.name.lower()))


def looks_like_text(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        chunk = path.read_bytes()[:2048]
    except OSError:
        return False
    return b"\x00" not in chunk


def path_is_relative_to(path: Path, other: Path) -> bool:
    return path == other or path.is_relative_to(other)


@dataclass
class PaneState:
    title: str
    path: Path
    entries: list[Path] = field(default_factory=list)
    cursor: int = 0
    show_hidden: bool = False

    def refresh(self) -> None:
        try:
            items = [entry for entry in self.path.iterdir() if self.show_hidden or not entry.name.startswith(".")]
            self.entries = sort_entries(items)
        except OSError:
            self.entries = []
        self.cursor = min(self.cursor, max(len(self.entries) - 1, 0))

    def move(self, delta: int) -> None:
        if not self.entries:
            self.cursor = 0
            return
        self.cursor = min(max(self.cursor + delta, 0), len(self.entries) - 1)

    def set_path(self, path: Path) -> None:
        self.path = path.expanduser().resolve()
        self.refresh()

    def selected(self) -> Path | None:
        if not self.entries:
            return None
        return self.entries[self.cursor]


class PaneTable(DataTable):
    def __init__(self, pane_id: str, state: PaneState, theme: DcomTheme) -> None:
        super().__init__(show_header=False, show_row_labels=False, cursor_type="row", zebra_stripes=True, id=f"{pane_id}-pane")
        self.pane_id = pane_id
        self.state = state
        self.palette = theme
        self._row_paths: list[Path] = []
        self.cursor_type = "row"
        self.cell_padding = 1
        self._apply_palette()

    def on_focus(self) -> None:
        if hasattr(self.app, "_on_pane_focus_change"):
            self.app._on_pane_focus_change()  # type: ignore[attr-defined]

    def update_palette(self, theme: DcomTheme) -> None:
        self.palette = theme
        self._apply_palette()
        self.refresh_entries()

    def _apply_palette(self) -> None:
        self.styles.background = self.palette.panel
        self.styles.color = self.palette.text

    def refresh_entries(self, preserve: Path | None = None) -> None:
        selected = preserve if preserve is not None else self.selected_path()
        self.state.refresh()
        if not self.columns:
            self.add_columns("Entry", "Size")
        self.clear(columns=False)
        self._row_paths = list(self.state.entries)
        for entry in self._row_paths:
            self.add_row(self._entry_cell(entry), self._size_cell(entry), key=str(entry))
        if self._row_paths:
            target_index = self._row_paths.index(selected) if selected in self._row_paths else 0
            self.state.cursor = target_index
            self.move_cursor(row=target_index, column=0, animate=False, scroll=True)
        else:
            self.state.cursor = 0

    def selected_path(self) -> Path | None:
        if not self._row_paths:
            return None
        row = self.cursor_row
        if 0 <= row < len(self._row_paths):
            self.state.cursor = row
            return self._row_paths[row]
        return None

    def set_path(self, path: Path, preserve: Path | None = None) -> None:
        self.state.set_path(path)
        self.refresh_entries(preserve=preserve)

    def go_parent(self) -> None:
        self.set_path(self.state.path.parent)

    def go_home(self) -> None:
        self.set_path(Path.home())

    def open_selected(self) -> Path | None:
        selected = self.selected_path()
        if selected and selected.is_dir():
            self.set_path(selected)
        return selected

    def toggle_hidden(self) -> None:
        selected = self.selected_path()
        self.state.show_hidden = not self.state.show_hidden
        self.refresh_entries(preserve=selected)

    def set_state(self, state: PaneState) -> None:
        self.state = state
        self.refresh_entries()

    def _entry_cell(self, entry: Path) -> Text:
        text = Text()
        if entry.is_dir():
            text.append("DIR  ", style=f"bold {self.palette.accent_alt}")
            text.append(f"{entry.name}/", style=f"bold {self.palette.accent_alt}")
        else:
            text.append("FILE ", style=self.palette.muted)
            text.append(entry.name, style=self.palette.text)
        return text

    def _size_cell(self, entry: Path) -> Text:
        if entry.is_dir():
            return Text("<DIR>", style=self.palette.muted)
        try:
            size = human_size(entry.stat().st_size)
        except OSError:
            size = "?"
        return Text(size, style=self.palette.muted)


class TextPromptScreen(ModalScreen[str | None]):
    AUTO_FOCUS = "#prompt-input"
    BINDINGS = [Binding("escape", "cancel", "Cancel", show=False)]
    CSS = """
    TextPromptScreen {
        align: center middle;
    }

    #prompt-dialog {
        width: 60;
        max-width: 90%;
        padding: 1 2;
        background: #201913;
        border: tall #846640;
    }

    #prompt-title {
        padding-bottom: 1;
        text-style: bold;
        color: #d8c08a;
    }

    #prompt-text {
        padding-bottom: 1;
        color: #fff4d8;
    }

    #prompt-input {
        margin-bottom: 1;
    }

    #prompt-error {
        min-height: 1;
        color: #ff9b7a;
        padding-bottom: 1;
    }

    .dialog-buttons {
        align-horizontal: right;
        height: auto;
    }

    .dialog-buttons Button {
        margin-left: 1;
    }
    """

    def __init__(
        self,
        title: str,
        prompt: str,
        *,
        initial_value: str = "",
        placeholder: str = "",
        confirm_label: str = "OK",
        allow_empty: bool = False,
    ) -> None:
        super().__init__()
        self.dialog_title = title
        self.prompt = prompt
        self.initial_value = initial_value
        self.placeholder = placeholder
        self.confirm_label = confirm_label
        self.allow_empty = allow_empty

    def compose(self) -> ComposeResult:
        with Vertical(id="prompt-dialog"):
            yield Label(self.dialog_title, id="prompt-title")
            yield Label(self.prompt, id="prompt-text")
            yield Input(self.initial_value, placeholder=self.placeholder, id="prompt-input")
            yield Static("", id="prompt-error")
            with Horizontal(classes="dialog-buttons"):
                yield Button(self.confirm_label, id="prompt-confirm", variant="primary")
                yield Button("Cancel", id="prompt-cancel")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "prompt-input":
            self._submit(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "prompt-cancel":
            self.dismiss(None)
            return
        if event.button.id == "prompt-confirm":
            value = self.query_one("#prompt-input", Input).value
            self._submit(value)

    def _submit(self, value: str) -> None:
        trimmed = value.strip()
        if not self.allow_empty and not trimmed:
            self.query_one("#prompt-error", Static).update("A value is required.")
            return
        self.dismiss(trimmed)


class ConfirmScreen(ModalScreen[bool | None]):
    AUTO_FOCUS = "#confirm-cancel"
    BINDINGS = [Binding("escape", "cancel", "Cancel", show=False)]
    CSS = """
    ConfirmScreen {
        align: center middle;
    }

    #confirm-dialog {
        width: 60;
        max-width: 90%;
        padding: 1 2;
        background: #201913;
        border: tall #846640;
    }

    #confirm-title {
        padding-bottom: 1;
        text-style: bold;
        color: #d8c08a;
    }

    #confirm-text {
        padding-bottom: 1;
        color: #fff4d8;
    }

    .dialog-buttons {
        align-horizontal: right;
        height: auto;
    }

    .dialog-buttons Button {
        margin-left: 1;
    }
    """

    def __init__(
        self,
        title: str,
        prompt: str,
        *,
        confirm_label: str = "Confirm",
        confirm_variant: Literal["default", "primary", "success", "warning", "error"] = "error",
    ) -> None:
        super().__init__()
        self.dialog_title = title
        self.prompt = prompt
        self.confirm_label = confirm_label
        self.confirm_variant = confirm_variant

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-dialog"):
            yield Label(self.dialog_title, id="confirm-title")
            yield Label(self.prompt, id="confirm-text")
            with Horizontal(classes="dialog-buttons"):
                yield Button(
                    self.confirm_label,
                    id="confirm-yes",
                    variant=cast(Literal["default", "primary", "success", "warning", "error"], self.confirm_variant),
                )
                yield Button("Cancel", id="confirm-cancel")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "confirm-yes":
            self.dismiss(True)
        elif event.button.id == "confirm-cancel":
            self.dismiss(False)


class DesertCommanderApp(App[None]):
    ENABLE_COMMAND_PALETTE = True
    TITLE = "dcom"
    SUB_TITLE = "Desert Commander"
    CSS = """
    Screen {
        background: #17130f;
    }

    #workspace {
        height: 1fr;
        layout: horizontal;
        padding: 0 1;
    }

    .pane-column {
        width: 1fr;
        height: 1fr;
        margin-right: 1;
    }

    #right-column {
        margin-right: 0;
    }

    .pane-title {
        height: 2;
        padding: 0 1;
    }

    PaneTable {
        height: 1fr;
        min-height: 8;
        scrollbar-gutter: stable;
        scrollbar-size: 1 1;
    }

    PaneTable > .datatable--cursor {
        background: #556b43;
        color: #fff4d8;
        text-style: bold;
    }

    PaneTable:focus > .datatable--cursor {
        background: #6f7b54;
        color: #fff7e7;
        text-style: bold;
    }

    PaneTable > .datatable--even-row {
        background: #2a221b;
    }

    .-theme-desert-camo PaneTable {
        scrollbar-color: #846640;
        scrollbar-color-hover: #c59d52;
        scrollbar-color-active: #c59d52;
        scrollbar-background: #241d17;
        scrollbar-background-hover: #2f261d;
        scrollbar-background-active: #2f261d;
    }

    .-theme-desert-camo PaneTable > .datatable--cursor {
        background: #556b43;
        color: #fff4d8;
    }

    .-theme-desert-camo PaneTable:focus > .datatable--cursor {
        background: #6f7b54;
        color: #fff7e7;
    }

    .-theme-sun-bleached PaneTable {
        scrollbar-color: #9e7350;
        scrollbar-color-hover: #d8a36b;
        scrollbar-color-active: #d8a36b;
        scrollbar-background: #2c2620;
        scrollbar-background-hover: #372f28;
        scrollbar-background-active: #372f28;
    }

    .-theme-sun-bleached PaneTable > .datatable--cursor {
        background: #7f4e2e;
        color: #fff4ea;
    }

    .-theme-sun-bleached PaneTable:focus > .datatable--cursor {
        background: #8d5631;
        color: #fff8ef;
    }

    .-theme-night-dune PaneTable {
        scrollbar-color: #556b76;
        scrollbar-color-hover: #d5a24d;
        scrollbar-color-active: #d5a24d;
        scrollbar-background: #1b2230;
        scrollbar-background-hover: #243043;
        scrollbar-background-active: #243043;
    }

    .-theme-night-dune PaneTable > .datatable--cursor {
        background: #3f6268;
        color: #eefcff;
    }

    .-theme-night-dune PaneTable:focus > .datatable--cursor {
        background: #4e6e73;
        color: #f3fbff;
    }

    #inspector {
        height: 9;
        layout: horizontal;
        padding: 0 1 1 1;
    }

    #preview {
        width: 2fr;
        height: 1fr;
        margin-right: 1;
    }

    #terminal {
        width: 1fr;
        height: 1fr;
    }
    """

    BINDINGS = [
        Binding("tab", "focus_other", "Pane", key_display="tab"),
        Binding("backspace", "go_parent", "Up", key_display="bksp"),
        Binding("f2", "rename_entry", "Rename"),
        Binding("f5", "copy_entry", "Copy"),
        Binding("f6", "move_entry", "Move"),
        Binding("f7", "make_directory", "Mkdir"),
        Binding("f8", "delete_entry", "Delete"),
        Binding("h", "go_home", "Home", show=False),
        Binding(".", "toggle_hidden", "Hidden"),
        Binding("t", "cycle_theme", "Theme", show=False),
        Binding("s", "swap_panes", "Swap", show=False),
        Binding("p", "copy_path", "Copy", show=False),
        Binding("o", "open_external", "Open", show=False),
        Binding("m", "remember_bookmark", "Mark", show=False),
        Binding("r", "restore_bookmark", "Recall", show=False),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, left_path: Path | None = None, right_path: Path | None = None) -> None:
        super().__init__()
        cwd = (left_path or Path.cwd()).expanduser().resolve()
        home = (right_path or Path.home()).expanduser().resolve()
        self.palette_name = THEMES[0].name
        self.bridge = TerminalBridge()
        self.bookmark: Path | None = None
        self.left_state = PaneState(title="LEFT", path=cwd)
        self.right_state = PaneState(title="RIGHT", path=home)
        self.left_title = Static(classes="pane-title", id="left-title")
        self.right_title = Static(classes="pane-title", id="right-title")
        self.left_pane = PaneTable("left", self.left_state, self.palette)
        self.right_pane = PaneTable("right", self.right_state, self.palette)
        self.preview = Static(id="preview")
        self.terminal = Static(id="terminal")
        self.footer = Footer(show_command_palette=True)
        self.footer.compact = True
        self.pending_operation_pane_id: str | None = None

    @property
    def palette(self) -> DcomTheme:
        return theme_by_name(self.palette_name)

    @property
    def active_pane(self) -> PaneTable:
        return self.right_pane if self.right_pane.has_focus else self.left_pane

    @property
    def inactive_pane(self) -> PaneTable:
        return self.left_pane if self.right_pane.has_focus else self.right_pane

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="workspace"):
            with Vertical(classes="pane-column", id="left-column"):
                yield self.left_title
                yield self.left_pane
            with Vertical(classes="pane-column", id="right-column"):
                yield self.right_title
                yield self.right_pane
        with Horizontal(id="inspector"):
            yield self.preview
            yield self.terminal
        yield self.footer

    def on_mount(self) -> None:
        self.left_pane.focus()
        self._apply_theme()
        self._refresh_everything("Ready")

    def _on_pane_focus_change(self) -> None:
        self._refresh_titles()
        self._refresh_preview("Switched pane")
        self._refresh_terminal_bar("Switched pane")
        self._announce_terminal()

    def _refresh_everything(self, message: str) -> None:
        self.left_pane.refresh_entries()
        self.right_pane.refresh_entries()
        self._refresh_titles()
        self._refresh_preview(message)
        self._refresh_terminal_bar(message)
        self._announce_terminal()

    def _refresh_titles(self) -> None:
        self.left_title.update(self._pane_title(self.left_state, self.left_pane.has_focus))
        self.right_title.update(self._pane_title(self.right_state, self.right_pane.has_focus))

    def _pane_title(self, state: PaneState, active: bool) -> Group:
        theme = self.palette
        first_line = Text()
        first_line.append("> " if active else "  ", style=f"bold {theme.accent}")
        first_line.append(f"{state.title} ", style=f"bold {theme.accent}")
        first_line.append(Text(str(state.path), style=theme.text, overflow="ellipsis", no_wrap=True))

        selected = state.selected()
        selection_name = selected.name if selected else "empty"
        second_line = Text()
        second_line.append(f"{len(state.entries)} items", style=theme.muted)
        second_line.append("  ")
        second_line.append("hidden on" if state.show_hidden else "hidden off", style=theme.accent_alt)
        second_line.append("  ")
        second_line.append(Text(selection_name, style=theme.text, overflow="ellipsis", no_wrap=True))
        return Group(first_line, second_line)

    def _refresh_preview(self, message: str = "") -> None:
        selected = self._current_selection_path()
        theme = self.palette
        details: list[Text] = []
        if selected is None:
            details.append(Text("No selection.", style=theme.muted))
        elif selected.is_dir():
            details.append(Text(f"Directory: {selected}", style=f"bold {theme.accent}"))
            try:
                children = list(selected.iterdir())
                dir_count = sum(1 for child in children if child.is_dir())
                file_count = sum(1 for child in children if child.is_file())
                details.append(Text(f"{dir_count} directories, {file_count} files", style=theme.text))
            except OSError as error:
                details.append(Text(f"Cannot inspect directory: {error}", style=theme.warning))
        elif looks_like_text(selected):
            details.append(Text(f"Preview: {selected.name}", style=f"bold {theme.accent}"))
            try:
                stat = selected.stat()
                details.append(Text(f"{human_size(stat.st_size)}  modified {datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M')}", style=theme.muted))
                snippet = selected.read_text(encoding="utf-8", errors="replace").splitlines()[:5]
                for line in snippet:
                    details.append(Text(line[:160], style=theme.text))
            except OSError as error:
                details.append(Text(f"Cannot read file: {error}", style=theme.warning))
        else:
            details.append(Text(f"Binary or non-text file: {selected.name}", style=f"bold {theme.warning}"))
            try:
                stat = selected.stat()
                details.append(Text(f"Size: {human_size(stat.st_size)}", style=theme.text))
                details.append(Text(f"Modified: {datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M')}", style=theme.muted))
            except OSError:
                details.append(Text("Size unavailable", style=theme.muted))

        if message:
            details.append(Text(message, style=theme.muted))
        self.preview.update(Panel(Group(*details), title="Quick Look", border_style=theme.border, style=theme.panel))

    def _refresh_terminal_bar(self, message: str) -> None:
        theme = self.palette
        features = self.bridge.features
        active = self.active_pane.state
        text = Text()
        text.append(f"terminal {features.name}", style=f"bold {theme.accent}")
        text.append("  ")
        text.append(features.summary, style=theme.text)
        text.append("\n")
        text.append(f"theme {theme.name}", style=theme.accent_alt)
        text.append("  ")
        text.append(f"active {active.path}", style=theme.text)
        if self.bookmark:
            text.append("  ")
            text.append(f"bookmark {self.bookmark}", style=theme.ok)
        if message:
            text.append("\n")
            text.append(message, style=theme.muted)
        self.terminal.update(Panel(text, title="Terminal Tricks", border_style=theme.border, style=theme.panel))

    def _announce_terminal(self) -> None:
        self.bridge.announce(path=self.active_pane.state.path, theme_name=self.palette_name)

    def _apply_theme(self) -> None:
        theme = self.palette
        for name in ("desert-camo", "sun-bleached", "night-dune"):
            self.remove_class(f"-theme-{name}")
        self.add_class(f"-theme-{self.palette_name}")
        self.screen.styles.background = theme.surface
        self.left_pane.update_palette(theme)
        self.right_pane.update_palette(theme)
        self.refresh()

    def get_system_commands(self, screen: Screen) -> Iterable[SystemCommand]:
        yield from super().get_system_commands(screen)
        yield SystemCommand("Focus left pane", "Move focus to the left file pane.", self.action_focus_left)
        yield SystemCommand("Focus right pane", "Move focus to the right file pane.", self.action_focus_right)
        yield SystemCommand("Swap panes", "Exchange the left and right working directories.", self.action_swap_panes)
        yield SystemCommand("Rename selected entry", "Rename the selected file or directory in the active pane.", self.action_rename_entry)
        yield SystemCommand("Copy to other pane", "Copy the selected file or directory to the other pane.", self.action_copy_entry)
        yield SystemCommand("Move to other pane", "Move the selected file or directory to the other pane.", self.action_move_entry)
        yield SystemCommand("Create directory", "Create a new directory in the active pane.", self.action_make_directory)
        yield SystemCommand("Delete selected entry", "Delete the selected file or directory after confirmation.", self.action_delete_entry)
        yield SystemCommand("Toggle hidden files", "Show or hide dotfiles in the active pane.", self.action_toggle_hidden)
        yield SystemCommand("Cycle theme", "Switch between desert-camo, sun-bleached, and night-dune.", self.action_cycle_theme)
        yield SystemCommand("Copy selected path", "Copy the selected path to the terminal clipboard.", self.action_copy_path)
        yield SystemCommand("Open externally", "Open the selected file or directory with the OS default app.", self.action_open_external)
        yield SystemCommand("Remember bookmark", "Store the active pane directory as a bookmark.", self.action_remember_bookmark)
        yield SystemCommand("Restore bookmark", "Jump the active pane back to the stored bookmark.", self.action_restore_bookmark)

    def _current_selection_path(self) -> Path | None:
        return self.active_pane.selected_path()

    def action_focus_other(self) -> None:
        self.inactive_pane.focus()

    def action_focus_left(self) -> None:
        self.left_pane.focus()

    def action_focus_right(self) -> None:
        self.right_pane.focus()

    def action_go_parent(self) -> None:
        self.active_pane.go_parent()
        self._refresh_titles()
        self._refresh_preview("Moved to parent directory")
        self._refresh_terminal_bar("Moved to parent directory")
        self._announce_terminal()

    def action_go_home(self) -> None:
        self.active_pane.go_home()
        self._refresh_titles()
        self._refresh_preview("Jumped home")
        self._refresh_terminal_bar("Jumped home")
        self._announce_terminal()

    def action_toggle_hidden(self) -> None:
        self.active_pane.toggle_hidden()
        self._refresh_titles()
        state = "shown" if self.active_pane.state.show_hidden else "hidden"
        self._refresh_preview(f"Dotfiles are now {state}")
        self._refresh_terminal_bar(f"Dotfiles are now {state}")

    def action_cycle_theme(self) -> None:
        self.palette_name = next_theme_name(self.palette_name)
        self._apply_theme()
        self._refresh_titles()
        self._refresh_preview(f"Theme switched to {self.palette_name}")
        self._refresh_terminal_bar(f"Theme switched to {self.palette_name}")
        self._announce_terminal()

    def action_swap_panes(self) -> None:
        left_state = self.left_pane.state
        right_state = self.right_pane.state
        self.left_pane.set_state(right_state)
        self.right_pane.set_state(left_state)
        self.left_state, self.right_state = self.left_pane.state, self.right_pane.state
        self._refresh_titles()
        self._refresh_preview("Swapped pane directories")
        self._refresh_terminal_bar("Swapped pane directories")
        self._announce_terminal()

    def action_open_entry(self) -> None:
        selected = self.active_pane.open_selected()
        if selected and selected.is_file():
            self._refresh_preview("Use 'o' to launch the file externally")
            return
        self._refresh_titles()
        self._refresh_preview("Opened directory")
        self._refresh_terminal_bar("Opened directory")
        self._announce_terminal()

    def action_rename_entry(self) -> None:
        selected = self._current_selection_path()
        if selected is None:
            self._refresh_preview("Nothing selected to rename")
            return
        self.pending_operation_pane_id = self.active_pane.pane_id
        self.push_screen(
            TextPromptScreen(
                "Rename Entry",
                f"Rename {selected.name} in {selected.parent}",
                initial_value=selected.name,
                placeholder="New name",
                confirm_label="Rename",
            ),
            self._handle_rename_result,
        )

    def action_copy_entry(self) -> None:
        self.copy_selected_to_inactive_pane()

    def action_move_entry(self) -> None:
        self.move_selected_to_inactive_pane()

    def action_make_directory(self) -> None:
        self.pending_operation_pane_id = self.active_pane.pane_id
        self.push_screen(
            TextPromptScreen(
                "Create Directory",
                f"Create a new directory in {self.active_pane.state.path}",
                placeholder="Directory name",
                confirm_label="Create",
            ),
            self._handle_mkdir_result,
        )

    def action_delete_entry(self) -> None:
        selected = self._current_selection_path()
        if selected is None:
            self._refresh_preview("Nothing selected to delete")
            return
        self.pending_operation_pane_id = self.active_pane.pane_id
        prompt = f"Delete {'directory' if selected.is_dir() else 'file'} {selected.name}?"
        self.push_screen(ConfirmScreen("Delete Entry", prompt, confirm_label="Delete", confirm_variant="error"), self._handle_delete_result)

    def action_copy_path(self) -> None:
        selected = self._current_selection_path()
        if selected is None:
            self._refresh_preview("Nothing to copy")
            return
        copied = self.bridge.copy_to_clipboard(str(selected.resolve()))
        message = f"Copied {selected}" if copied else "Clipboard sequence not supported by this terminal"
        self._refresh_preview(message)
        self._refresh_terminal_bar(message)

    def action_open_external(self) -> None:
        selected = self._current_selection_path()
        if selected is None:
            self._refresh_preview("Nothing selected")
            return
        try:
            self._open_path(selected)
            message = f"Opened {selected.name} externally"
        except OSError as error:
            message = f"Open failed: {error}"
        self._refresh_preview(message)
        self._refresh_terminal_bar(message)

    def action_remember_bookmark(self) -> None:
        self.bookmark = self.active_pane.state.path
        self._refresh_preview(f"Bookmarked {self.bookmark}")
        self._refresh_terminal_bar(f"Bookmarked {self.bookmark}")

    def action_restore_bookmark(self) -> None:
        if self.bookmark is None:
            self._refresh_preview("No bookmark stored yet")
            return
        self.active_pane.set_path(self.bookmark)
        self._refresh_titles()
        self._refresh_preview(f"Restored {self.bookmark}")
        self._refresh_terminal_bar(f"Restored {self.bookmark}")
        self._announce_terminal()

    def copy_selected_to_inactive_pane(self) -> None:
        selected = self._current_selection_path()
        if selected is None:
            self._refresh_preview("Nothing selected to copy")
            return
        destination_dir = self.inactive_pane.state.path
        if destination_dir == selected.parent:
            self._refresh_preview("Copy target matches the source directory")
            self._refresh_terminal_bar("Copy target matches the source directory")
            return
        target = destination_dir / selected.name
        try:
            self._copy_path(selected, target)
        except OSError as error:
            message = f"Copy failed: {error}"
            self._refresh_preview(message)
            self._refresh_terminal_bar(message)
            return
        self._refresh_after_file_operation(
            f"Copied {selected.name} to {destination_dir}",
            source_preserve=selected,
            target_preserve=target,
        )

    def move_selected_to_inactive_pane(self) -> None:
        selected = self._current_selection_path()
        if selected is None:
            self._refresh_preview("Nothing selected to move")
            return
        destination_dir = self.inactive_pane.state.path
        if destination_dir == selected.parent:
            self._refresh_preview("Move target matches the source directory")
            self._refresh_terminal_bar("Move target matches the source directory")
            return
        target = destination_dir / selected.name
        try:
            self._move_path(selected, target)
        except OSError as error:
            message = f"Move failed: {error}"
            self._refresh_preview(message)
            self._refresh_terminal_bar(message)
            return
        self._rebase_pane_paths(selected, target)
        self._refresh_after_file_operation(
            f"Moved {selected.name} to {destination_dir}",
            source_preserve=selected.parent,
            target_preserve=target,
            announce=True,
        )

    def rename_selected_entry_to(self, new_name: str) -> None:
        selected = self._current_selection_path()
        if selected is None:
            self._refresh_preview("Nothing selected to rename")
            return
        invalid_separators = [separator for separator in (os.sep, os.altsep) if separator and separator in new_name]
        if invalid_separators:
            message = "Rename uses a bare name only; use Move to change directories"
            self._refresh_preview(message)
            self._refresh_terminal_bar(message)
            return
        target = selected.with_name(new_name)
        if target == selected:
            self._refresh_preview("Name unchanged")
            self._refresh_terminal_bar("Name unchanged")
            return
        try:
            self._move_path(selected, target)
        except OSError as error:
            message = f"Rename failed: {error}"
            self._refresh_preview(message)
            self._refresh_terminal_bar(message)
            return
        self._rebase_pane_paths(selected, target)
        self._refresh_after_file_operation(
            f"Renamed {selected.name} to {target.name}",
            source_preserve=target,
            target_preserve=target,
            announce=True,
        )

    def make_directory_in_active_pane(self, name: str) -> None:
        invalid_separators = [separator for separator in (os.sep, os.altsep) if separator and separator in name]
        if invalid_separators:
            message = "Directory name must not contain path separators"
            self._refresh_preview(message)
            self._refresh_terminal_bar(message)
            return
        target = self.active_pane.state.path / name
        try:
            target.mkdir()
        except OSError as error:
            message = f"Create directory failed: {error}"
            self._refresh_preview(message)
            self._refresh_terminal_bar(message)
            return
        self._refresh_after_file_operation(
            f"Created directory {target.name}",
            source_preserve=target,
            target_preserve=target,
            announce=True,
        )

    def delete_selected_entry(self) -> None:
        selected = self._current_selection_path()
        if selected is None:
            self._refresh_preview("Nothing selected to delete")
            return
        try:
            self._delete_path(selected)
        except OSError as error:
            message = f"Delete failed: {error}"
            self._refresh_preview(message)
            self._refresh_terminal_bar(message)
            return
        self._move_panes_out_of_deleted_path(selected)
        self._refresh_after_file_operation(
            f"Deleted {selected.name}",
            source_preserve=selected.parent,
            target_preserve=selected.parent,
            announce=True,
        )

    def _handle_rename_result(self, result: str | None) -> None:
        self._restore_pending_operation_focus()
        if result is None:
            return
        self.rename_selected_entry_to(result)

    def _handle_mkdir_result(self, result: str | None) -> None:
        self._restore_pending_operation_focus()
        if result is None:
            return
        self.make_directory_in_active_pane(result)

    def _handle_delete_result(self, result: bool | None) -> None:
        self._restore_pending_operation_focus()
        if result:
            self.delete_selected_entry()

    def _restore_pending_operation_focus(self) -> None:
        if self.pending_operation_pane_id == "left":
            self.left_pane.focus()
        elif self.pending_operation_pane_id == "right":
            self.right_pane.focus()
        self.pending_operation_pane_id = None

    def _copy_path(self, source: Path, target: Path) -> None:
        if target.exists():
            raise FileExistsError(f"{target} already exists")
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)

    def _move_path(self, source: Path, target: Path) -> None:
        if target.exists():
            raise FileExistsError(f"{target} already exists")
        shutil.move(str(source), str(target))

    def _delete_path(self, target: Path) -> None:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()

    def _rebase_pane_paths(self, source_root: Path, target_root: Path) -> None:
        for pane in (self.left_pane, self.right_pane):
            current = pane.state.path
            if path_is_relative_to(current, source_root):
                relative = current.relative_to(source_root)
                pane.state.path = (target_root / relative).resolve()

    def _move_panes_out_of_deleted_path(self, deleted_root: Path) -> None:
        fallback = self._existing_ancestor(deleted_root.parent)
        for pane in (self.left_pane, self.right_pane):
            current = pane.state.path
            if path_is_relative_to(current, deleted_root):
                pane.state.path = fallback

    def _existing_ancestor(self, path: Path) -> Path:
        candidate = path.resolve()
        while not candidate.exists() and candidate != candidate.parent:
            candidate = candidate.parent
        return candidate if candidate.exists() else Path.home()

    def _refresh_after_file_operation(
        self,
        message: str,
        *,
        source_preserve: Path | None = None,
        target_preserve: Path | None = None,
        announce: bool = False,
    ) -> None:
        source_pane = self.active_pane
        target_pane = self.inactive_pane
        left_preserve = source_preserve if source_pane is self.left_pane else target_preserve
        right_preserve = source_preserve if source_pane is self.right_pane else target_preserve
        self.left_pane.refresh_entries(preserve=left_preserve)
        self.right_pane.refresh_entries(preserve=right_preserve)
        self._refresh_titles()
        self._refresh_preview(message)
        self._refresh_terminal_bar(message)
        if announce:
            self._announce_terminal()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table not in (self.left_pane, self.right_pane):
            return
        pane = cast(PaneTable, event.data_table)
        pane.state.cursor = event.cursor_row
        self._refresh_titles()
        if pane is self.active_pane:
            self._refresh_preview()
            self._refresh_terminal_bar("Browsing")

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table not in (self.left_pane, self.right_pane):
            return
        if event.data_table is not self.active_pane:
            event.data_table.focus()
        self.action_open_entry()

    def _open_path(self, path: Path) -> None:
        if os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]
            return
        if sys_platform() == "darwin":
            subprocess.Popen(["open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def sys_platform() -> str:
    return sys.platform
