# dcom Skill

## Purpose

Use this skill when working on `dcom`, a Python + Textual dual-pane terminal file manager packaged with `uv`.

The goal is to preserve the current interaction model and avoid repeating framework-specific mistakes already discovered during implementation.

## Project Shape

- Packaging is defined in `pyproject.toml` using Hatchling.
- Runtime package code lives in `src/dcom/`.
- The main app is `src/dcom/app.py`.
- Theme definitions live in `src/dcom/themes.py`.
- Terminal integration helpers live in `src/dcom/terminal.py`.
- Tests live in `tests/` and are exercised with `uv run pytest`.

## Core Product Expectations

- `dcom` is keyboard-first and commander-style, not a literal Norton Commander clone.
- The UI should stay compact and usable in an 80x24 terminal.
- Linux, macOS, and Windows behavior all matter.
- Terminal integrations are part of the product, not an afterthought.
- The default visual identity is desert-camo, with theme cycling supported.

## Textual-Specific Rules

- Use Textual's maintained widgets when possible. The current file pane implementation is based on `DataTable`, not custom row rendering.
- Do not introduce app or widget attributes named `theme` or `scroll_offset`. Those names collide with Textual internals.
- On Textual 2.1.x, do not call `DataTable.add_columns` in `__init__`. Add columns only after the widget is mounted or during a later refresh path.
- `DataTable.add_columns` should be called with column labels, not tuple metadata.
- If an event callback receives a generic `DataTable` but dcom logic needs `PaneTable` state, cast it explicitly before accessing subclass fields.
- `Footer.compact` is a reactive attribute on Textual 2.1.2. Do not pass `compact=True` into the constructor.
- Only enable Textual's command palette when dcom-specific commands are intentionally wired through `get_system_commands`.

## UI and Interaction Constraints

- Keep both panes independently navigable.
- Preserve clear active-pane focus behavior.
- Keep file-management actions on deconflicted bindings. The current design uses function keys for rename / copy / move / mkdir / delete so modal text inputs are free to use ordinary character keys.
- Secondary actions can live in the command palette, but the visible footer should stay short.
- Preview and terminal status updates should remain in sync with navigation.
- Theme changes should update pane styling, cursor styling, and scrollbar styling together.

## Packaging and Install Rules

- Version metadata must stay in sync between `pyproject.toml` and `src/dcom/__init__.py`.
- During local development, `uv tool install .` may appear stale if the installed tool is not explicitly refreshed.
- Prefer `uv tool install --reinstall .` when testing the installed tool from a local checkout.
- If behavior still looks stale, `uv tool uninstall dcom` followed by `uv tool install .` is the clean fallback.
- If user-visible behavior changed materially, bump the package version so local tool upgrades are easier to reason about.

## Validation Workflow

After changing code, run the smallest set of checks that prove the change is real:

```bash
uv run pytest
```

Also use editor diagnostics for `app.py` when touching Textual event handlers or widget APIs.

When packaging or install behavior is involved, verify both paths if relevant:

```bash
uv run dcom
uv tool install --reinstall .
```

## Current Tested Behaviors

- Pane scrolling follows cursor movement.
- Command palette opens with `Ctrl+P` and exposes dcom commands.
- Theme cycling works.
- Terminal helper functions are covered by tests.

## Change Strategy

- Prefer minimal, targeted edits over broad refactors.
- Preserve the current public CLI entrypoint: `dcom`.
- Avoid reformatting unrelated parts of `app.py`; it is the highest-churn file.
- If Textual typing and runtime behavior disagree, satisfy runtime behavior first, then make the narrowest typing fix.
