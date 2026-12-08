"""Tests for the installable command-line package."""

import pytest

from clicktrack import cli


def test_parent_cli_dispatches_to_audio(monkeypatch):
    called = {}

    def fake_main(argv):
        called["argv"] = argv
        return 17

    monkeypatch.setattr(cli.audio, "main", fake_main)
    assert cli.main(["audio", "song.wav", "--mode", "both"]) == 17
    assert called["argv"] == ["song.wav", "--mode", "both"]


def test_parent_cli_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "audio" in capsys.readouterr().out
