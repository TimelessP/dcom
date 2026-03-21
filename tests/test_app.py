import asyncio

from dcom.app import DesertCommanderApp


def test_pane_scrolls_with_cursor(tmp_path, monkeypatch) -> None:
    for index in range(80):
        (tmp_path / f"file_{index:03d}.txt").write_text(f"row {index}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    async def scenario() -> None:
        app = DesertCommanderApp(left_path=tmp_path, right_path=tmp_path)
        async with app.run_test() as pilot:
            for _ in range(30):
                await pilot.press("down")
            assert app.left_pane.cursor_row == 30
            assert app.left_pane.scroll_y > 0

    asyncio.run(scenario())


def test_app_uses_cwd_with_spaces(tmp_path, monkeypatch) -> None:
    spaced_cwd = tmp_path / "dir with spaces"
    spaced_cwd.mkdir()
    monkeypatch.chdir(spaced_cwd)

    app = DesertCommanderApp()

    assert app.left_state.path == spaced_cwd.resolve()


def test_open_directory_with_spaces(tmp_path) -> None:
    target = tmp_path / "child folder"
    target.mkdir()

    async def scenario() -> None:
        app = DesertCommanderApp(left_path=tmp_path, right_path=tmp_path)
        async with app.run_test() as pilot:
            app.left_pane.focus()
            app.action_open_entry()
            assert app.left_state.path == target.resolve()

    asyncio.run(scenario())


def test_command_palette_opens_and_closes(tmp_path) -> None:
    async def scenario() -> None:
        app = DesertCommanderApp(left_path=tmp_path, right_path=tmp_path)
        async with app.run_test() as pilot:
            assert app.ENABLE_COMMAND_PALETTE is True
            titles = {command.title for command in app.get_system_commands(app.screen)}
            assert "Cycle theme" in titles
            assert "Focus left pane" in titles
            assert "Copy to other pane" in titles
            assert "Rename selected entry" in titles
            original_depth = len(app.screen_stack)
            await pilot.press("ctrl+p")
            assert len(app.screen_stack) == original_depth + 1
            await pilot.press("escape")
            assert len(app.screen_stack) == original_depth

    asyncio.run(scenario())


def test_file_operation_bindings_are_unique() -> None:
    keys = [binding.key for binding in DesertCommanderApp.BINDINGS]

    assert len(keys) == len(set(keys))
    assert "f2" in keys
    assert "f5" in keys
    assert "f6" in keys
    assert "f7" in keys
    assert "f8" in keys


def test_copy_selected_to_other_pane(tmp_path) -> None:
    left = tmp_path / "left"
    right = tmp_path / "right"
    left.mkdir()
    right.mkdir()
    source = left / "alpha.txt"
    source.write_text("alpha\n", encoding="utf-8")

    async def scenario() -> None:
        app = DesertCommanderApp(left_path=left, right_path=right)
        async with app.run_test() as pilot:
            app.left_pane.focus()
            app.copy_selected_to_inactive_pane()
            assert source.exists()
            assert (right / "alpha.txt").read_text(encoding="utf-8") == "alpha\n"

    asyncio.run(scenario())


def test_move_selected_to_other_pane(tmp_path) -> None:
    left = tmp_path / "left"
    right = tmp_path / "right"
    left.mkdir()
    right.mkdir()
    source = left / "beta.txt"
    source.write_text("beta\n", encoding="utf-8")

    async def scenario() -> None:
        app = DesertCommanderApp(left_path=left, right_path=right)
        async with app.run_test() as pilot:
            app.left_pane.focus()
            app.move_selected_to_inactive_pane()
            assert not source.exists()
            assert (right / "beta.txt").read_text(encoding="utf-8") == "beta\n"

    asyncio.run(scenario())


def test_rename_selected_entry(tmp_path) -> None:
    target = tmp_path / "rename-me.txt"
    target.write_text("rename\n", encoding="utf-8")

    async def scenario() -> None:
        app = DesertCommanderApp(left_path=tmp_path, right_path=tmp_path)
        async with app.run_test() as pilot:
            app.left_pane.focus()
            app.rename_selected_entry_to("renamed.txt")
            assert not target.exists()
            assert (tmp_path / "renamed.txt").read_text(encoding="utf-8") == "rename\n"

    asyncio.run(scenario())


def test_modal_mkdir_accepts_text_input_without_shortcut_conflicts(tmp_path) -> None:
    async def scenario() -> None:
        app = DesertCommanderApp(left_path=tmp_path, right_path=tmp_path)
        async with app.run_test() as pilot:
            await pilot.press("f7")
            assert len(app.screen_stack) == 2
            await pilot.press("n", "e", "w", "space", "d", "i", "r", "enter")
            assert len(app.screen_stack) == 1
            assert (tmp_path / "new dir").is_dir()

    asyncio.run(scenario())


def test_delete_selected_entry(tmp_path) -> None:
    target = tmp_path / "delete-me.txt"
    target.write_text("delete\n", encoding="utf-8")

    async def scenario() -> None:
        app = DesertCommanderApp(left_path=tmp_path, right_path=tmp_path)
        async with app.run_test() as pilot:
            app.left_pane.focus()
            app.delete_selected_entry()
            assert not target.exists()

    asyncio.run(scenario())