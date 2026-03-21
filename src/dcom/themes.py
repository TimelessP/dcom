from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DcomTheme:
    name: str
    description: str
    surface: str
    panel: str
    accent: str
    accent_alt: str
    text: str
    muted: str
    ok: str
    warning: str
    border: str
    selection_bg: str
    selection_fg: str


THEMES: tuple[DcomTheme, ...] = (
    DcomTheme(
        name="desert-camo",
        description="Sand, canvas, oxidized steel, and scrub green.",
        surface="#17130f",
        panel="#241d17",
        accent="#c59d52",
        accent_alt="#6f7b54",
        text="#f0e1bf",
        muted="#b79c76",
        ok="#94b26a",
        warning="#d58f57",
        border="#846640",
        selection_bg="#6f7b54",
        selection_fg="#fff4d8",
    ),
    DcomTheme(
        name="sun-bleached",
        description="Dusty ivory with rusted copper accents.",
        surface="#211d19",
        panel="#2c2620",
        accent="#d8a36b",
        accent_alt="#8d5631",
        text="#f6ecd4",
        muted="#c7b08a",
        ok="#a7bf82",
        warning="#e08a5b",
        border="#9e7350",
        selection_bg="#8d5631",
        selection_fg="#fff5e8",
    ),
    DcomTheme(
        name="night-dune",
        description="Cooler moonlit desert with amber navigation cues.",
        surface="#11141a",
        panel="#1b2230",
        accent="#d5a24d",
        accent_alt="#4e6e73",
        text="#dce4ee",
        muted="#98a8b8",
        ok="#8eb68d",
        warning="#d37d56",
        border="#556b76",
        selection_bg="#4e6e73",
        selection_fg="#f3fbff",
    ),
)


def theme_by_name(name: str) -> DcomTheme:
    for theme in THEMES:
        if theme.name == name:
            return theme
    return THEMES[0]


def next_theme_name(current: str) -> str:
    names = [theme.name for theme in THEMES]
    if current not in names:
        return names[0]
    return names[(names.index(current) + 1) % len(names)]
