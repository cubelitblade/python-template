from importlib.metadata import entry_points

lazy import pytest


def test_cli(capsys: pytest.CaptureFixture[str]) -> None:
    (entry_point,) = entry_points(group="console_scripts", name="template")
    entry_point.load()()

    captured = capsys.readouterr()

    assert captured.out == "Hello, world!\n"
    assert captured.err == ""
