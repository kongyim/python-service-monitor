import sys
from unittest.mock import AsyncMock, patch

import pytest

from service_monitor.main import main


def test_main_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["service-monitor"],
    )

    with patch(
        "service_monitor.main.async_main",
        new_callable=AsyncMock,
    ) as mock_main:
        main()

    mock_main.assert_awaited_once()


def test_main_benchmark(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["service-monitor", "--benchmark"])

    with patch(
        "service_monitor.main.async_main_mock",
        new_callable=AsyncMock,
    ) as mock_benchmark:
        main()

    mock_benchmark.assert_awaited_once_with()


def test_main_help(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["service-monitor", "--help"],
    )
    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 0
    output = capsys.readouterr().out

    assert "--benchmark" in output


def test_main_invalid_argument(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["service-monitor", "--invalid"],
    )
    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 2
    output = capsys.readouterr().err

    assert "unrecognized arguments" in output
