import sys
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from service_monitor.main import main


@pytest.fixture(autouse=True)
def mock_cli_logging() -> Iterator[MagicMock]:
    with patch("service_monitor.main.configure_logging") as mock_configure:
        yield mock_configure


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

    mock_main.assert_awaited_once_with(5)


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


def test_main_custom_concurrency(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["service-monitor", "--concurrency", "3"],
    )
    with patch(
        "service_monitor.main.async_main",
        new_callable=AsyncMock,
    ) as mock_main:
        main()

    mock_main.assert_awaited_once_with(3)


@pytest.mark.parametrize("concurrency", ["0", "-1"])
def test_main_invalid_concurrency(
    concurrency: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "argv", ["service-monitor", "--concurrency", concurrency])

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 2

    assert "--concurrency must be at least 1" in capsys.readouterr().err
