from __future__ import annotations

import base64
import os
import socket
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping
from urllib.parse import quote


BEL = "\a"
ESC = "\x1b"


@dataclass(frozen=True)
class TerminalFeatures:
    name: str
    supports_title: bool
    supports_osc7: bool
    supports_osc52: bool
    supports_iterm2_badges: bool
    supports_truecolor: bool

    @property
    def summary(self) -> str:
        parts = []
        if self.supports_title:
            parts.append("title")
        if self.supports_osc7:
            parts.append("cwd")
        if self.supports_osc52:
            parts.append("clipboard")
        if self.supports_iterm2_badges:
            parts.append("badge")
        if self.supports_truecolor:
            parts.append("truecolor")
        return ", ".join(parts) if parts else "plain tty"


def detect_terminal(env: Mapping[str, str] | None = None) -> TerminalFeatures:
    values = dict(os.environ if env is None else env)
    term_program = values.get("TERM_PROGRAM", "")
    term = values.get("TERM", "")
    colorterm = values.get("COLORTERM", "")
    is_truecolor = "truecolor" in colorterm.lower() or "24bit" in colorterm.lower()

    if term_program == "iTerm.app":
        return TerminalFeatures(
            name="iTerm2",
            supports_title=True,
            supports_osc7=True,
            supports_osc52=True,
            supports_iterm2_badges=True,
            supports_truecolor=True,
        )

    if values.get("TERMINATOR_UUID") or values.get("TERMINATOR_DBUS_NAME"):
        return TerminalFeatures(
            name="Terminator",
            supports_title=True,
            supports_osc7=True,
            supports_osc52=True,
            supports_iterm2_badges=False,
            supports_truecolor=is_truecolor or "xterm" in term,
        )

    if values.get("WT_SESSION"):
        return TerminalFeatures(
            name="Windows Terminal",
            supports_title=True,
            supports_osc7=True,
            supports_osc52=True,
            supports_iterm2_badges=False,
            supports_truecolor=True,
        )

    if term_program == "Apple_Terminal":
        return TerminalFeatures(
            name="Terminal.app",
            supports_title=True,
            supports_osc7=True,
            supports_osc52=False,
            supports_iterm2_badges=False,
            supports_truecolor=is_truecolor,
        )

    vte_version = values.get("VTE_VERSION")
    if vte_version:
        return TerminalFeatures(
            name="VTE terminal",
            supports_title=True,
            supports_osc7=True,
            supports_osc52=True,
            supports_iterm2_badges=False,
            supports_truecolor=is_truecolor or int(vte_version) >= 5000,
        )

    return TerminalFeatures(
        name=term or "terminal",
        supports_title=sys.stdout.isatty(),
        supports_osc7=sys.stdout.isatty(),
        supports_osc52=sys.stdout.isatty(),
        supports_iterm2_badges=False,
        supports_truecolor=is_truecolor or "256color" in term,
    )


def osc_title(title: str) -> str:
    return f"{ESC}]0;{title}{BEL}"


def osc52_set_clipboard(text: str) -> str:
    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
    return f"{ESC}]52;c;{payload}{BEL}"


def osc7_working_directory(path: Path) -> str:
    host = socket.gethostname()
    quoted = quote(path.resolve().as_posix())
    return f"{ESC}]7;file://{host}{quoted}{BEL}"


def iterm2_badge(text: str) -> str:
    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
    return f"{ESC}]1337;SetBadgeFormat={payload}{BEL}"


class TerminalBridge:
    def __init__(self, features: TerminalFeatures | None = None) -> None:
        self.features = features or detect_terminal()

    def send(self, sequence: str) -> None:
        if not sys.stdout.isatty():
            return
        sys.__stdout__.write(sequence)
        sys.__stdout__.flush()

    def announce(self, *, path: Path, theme_name: str) -> None:
        title = f"dcom [{theme_name}] {path}"
        if self.features.supports_title:
            self.send(osc_title(title))
        if self.features.supports_osc7:
            self.send(osc7_working_directory(path))
        if self.features.supports_iterm2_badges:
            self.send(iterm2_badge(f"dcom\\n{theme_name}\\n{path.name or path}"))

    def copy_to_clipboard(self, text: str) -> bool:
        if not self.features.supports_osc52:
            return False
        self.send(osc52_set_clipboard(text))
        return True
