from dcom.themes import THEMES, next_theme_name, theme_by_name


def test_theme_lookup_returns_requested_theme() -> None:
    theme = theme_by_name("desert-camo")
    assert theme.name == "desert-camo"


def test_theme_cycle_advances() -> None:
    next_name = next_theme_name(THEMES[0].name)
    assert next_name == THEMES[1].name
