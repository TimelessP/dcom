from pathlib import Path

from dcom.terminal import TerminalBridge, detect_terminal, iterm2_badge, osc52_set_clipboard, osc7_working_directory


def test_detect_iterm2_supports_badges() -> None:
    features = detect_terminal({"TERM_PROGRAM": "iTerm.app"})
    assert features.name == "iTerm2"
    assert features.supports_iterm2_badges is True
    assert features.supports_osc52 is True


def test_detect_terminator_supports_clipboard() -> None:
    features = detect_terminal({"TERM": "xterm-256color", "TERMINATOR_UUID": "abc", "COLORTERM": "truecolor"})
    assert features.name == "Terminator"
    assert features.supports_osc52 is True
    assert features.supports_truecolor is True


def test_clipboard_sequence_contains_base64_payload() -> None:
    assert "aGVsbG8=" in osc52_set_clipboard("hello")


def test_cwd_sequence_contains_file_url() -> None:
    sequence = osc7_working_directory(Path("/tmp"))
    assert "]7;file://" in sequence
    assert "/tmp" in sequence


def test_iterm2_badge_is_base64_encoded() -> None:
    assert "ZGVzZXJ0" in iterm2_badge("desert")


def test_bridge_uses_detected_features() -> None:
    bridge = TerminalBridge(detect_terminal({"WT_SESSION": "1"}))
    assert bridge.features.name == "Windows Terminal"
