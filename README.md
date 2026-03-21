# dcom

Desert Commander is a dual-pane terminal file manager for people who like classic commander workflows but want a more modern terminal experience.

It is not trying to be a byte-for-byte Norton Commander clone. The goal is a focused, keyboard-forward tool with a clear opinionated feature set:

- dual-pane navigation that works the same on Linux, macOS, and Windows
- scrollable, keyboard-driven file panes built on Textual's maintained table widget
- a live preview strip for files and directories
- dual-pane copy and move operations between the active and inactive pane
- rename, mkdir, and delete flows with modal confirmation or text prompts
- theme cycling with a desert-camo default palette
- Textual command palette integration with dcom-specific commands for pane focus, theme changes, bookmarks, and file actions
- clipboard and terminal integration through OSC sequences
- platform-aware external open support
- terminal niceties for iTerm2, Terminator, Windows Terminal, and other OSC-capable emulators
- compact footer defaults that fit better in 80x24 terminals, with file operations on function keys and the fuller action set available through `Ctrl+P`

## Why `dcom`

`dcom` stands for Desert Commander.

The visual direction leans into sand, canvas, rust, sun-faded greens, and high-contrast accents that still read well in a modern terminal.

## Feature Set In This First Cut

- left and right panes with independent working directories
- `Tab` to switch active pane
- `Enter` to descend into directories
- `Backspace` to go to the parent directory
- `F2` to rename the selected entry
- `F5` to copy the selected entry to the other pane
- `F6` to move the selected entry to the other pane
- `F7` to create a directory in the active pane
- `F8` to delete the selected entry after confirmation
- `.` to toggle hidden files
- `t` to cycle themes
- `s` to swap panes
- `p` to copy the selected absolute path to the terminal clipboard
- `o` to open the selected file or directory with the host OS default application
- `m` to store a bookmark for the active pane path
- `r` to restore the bookmark into the active pane
- live terminal capability display and per-pane terminal announcements

## Installation With `uv`

### Run directly from the repo

```bash
uv run dcom
```

### Install as a tool

```bash
uv tool install .
dcom
```

When developing from a local checkout, `uv` may keep the installed tool at the same package version unless you explicitly reinstall it.

```bash
uv tool install --reinstall .
```

If you want a fully clean local-tool refresh, remove it first and then install again:

```bash
uv tool uninstall dcom
uv tool install .
```

### Install from GitHub later

```bash
uv tool install --from git+https://github.com/TimelessP/dcom dcom
```

## Development

```bash
uv sync --extra dev
uv run pytest
uv run dcom
```

If you are iterating on the installed tool rather than running from the repo, use `uv tool install --reinstall .` after source changes.

## Keybindings

| Key | Action |
| --- | --- |
| `Tab` | Focus the other pane |
| `Up` / `Down` | Move selection |
| `PageUp` / `PageDown` | Move faster |
| `Enter` | Open selected directory |
| `Backspace` | Go to parent directory |
| `F2` | Rename selected file or directory |
| `F5` | Copy selected entry to the other pane |
| `F6` | Move selected entry to the other pane |
| `F7` | Create a directory in the active pane |
| `F8` | Delete selected file or directory |
| `h` | Jump to the home directory |
| `.` | Toggle hidden files |
| `t` | Cycle theme |
| `s` | Swap left and right pane directories |
| `p` | Copy selected absolute path via terminal clipboard |
| `o` | Open with OS default application |
| `m` | Remember current directory as bookmark |
| `r` | Recall bookmark into active pane |
| `q` | Quit |

The destructive and editing-oriented file operations live on function keys rather than letter shortcuts so they do not conflict with Textual's input widgets when a modal prompt is open.

## Terminal Integrations

`dcom` tries to do useful things with the terminal rather than just drawing boxes.

- OSC 0 updates the terminal title
- OSC 7 announces the working directory for supported terminals
- OSC 52 copies file paths to the clipboard when supported
- iTerm2 gets a live badge showing the active theme and path
- VTE/Terminator-friendly behavior is enabled through capability detection rather than hard-coding Linux-only assumptions

## Next Steps

The current implementation is a strong runnable foundation. Natural follow-ons are:

- archive browsing
- git-aware status columns
- fuzzy jump and command palette workflows
- integrated diff and quick-view modes
