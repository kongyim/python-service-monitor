import runpy
import sys
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from service_monitor.checker import (
    HttpServiceChecker,
    MockServiceChecker,
)
from service_monitor.main import (
    async_main,
    async_main_mock,
    main,
)
from service_monitor.models import ServiceConfig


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


@pytest.mark.parametrize("concurrency", [1, 5, 10])
async def test_async_main_execution(
    concurrency: int,
    capsys: pytest.CaptureFixture[str],
) -> None:
    services = [
        ServiceConfig(
            name="Google",
            url="https://google.com",
        ),
        ServiceConfig(
            name="GitHub",
            url="https://github.com",
        ),
    ]

    results = []

    with (
        patch(
            "service_monitor.main.get_services",
            return_value=services,
        ) as mock_get_services,
        patch(
            "service_monitor.main.httpx.AsyncClient",
        ) as mock_client,
        patch(
            "service_monitor.main.run_checks",
            new_callable=AsyncMock,
            return_value=results,
        ) as mock_run_checks,
        patch(
            "service_monitor.main.perf_counter",
            side_effect=[10.0, 11.25],
        ),
        patch(
            "service_monitor.main.print_service_table",
        ) as mock_print_table,
        patch(
            "service_monitor.main.print_summary",
        ) as mock_print_summary,
    ):
        await async_main(max_concurrency=concurrency)

    mock_get_services.assert_called_once_with()

    mock_client.assert_called_once_with(
        timeout=5.0,
        follow_redirects=True,
    )

    mock_client.return_value.__aenter__.assert_awaited_once()
    mock_client.return_value.__aexit__.assert_awaited_once()

    mock_run_checks.assert_awaited_once()

    args = mock_run_checks.call_args.args
    kwargs = mock_run_checks.call_args.kwargs

    assert isinstance(args[0], HttpServiceChecker)
    assert args[1] == services
    assert kwargs == {"max_concurrency": concurrency}

    mock_print_table.assert_called_once_with(results)
    mock_print_summary.assert_called_once_with(results)

    output = capsys.readouterr().out

    assert "Total execution time: 1.25 seconds" in output


async def test_async_main_mock_execution(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with (
        patch(
            "service_monitor.main.run_checks",
            new_callable=AsyncMock,
            return_value=[],
        ) as mock_run_checks,
        patch(
            "service_monitor.main.perf_counter",
            side_effect=[
                0.0,
                10.0,
                10.0,
                15.0,
                15.0,
                19.0,
                19.0,
                21.0,
                21.0,
                22.0,
            ],
        ),
    ):
        await async_main_mock()

    assert mock_run_checks.await_count == 5

    expected_concurrencies = [1, 2, 3, 5, 10]

    for call, concurrency in zip(
        mock_run_checks.await_args_list,
        expected_concurrencies,
        strict=True,
    ):
        checker, services = call.args

        assert isinstance(checker, MockServiceChecker)

        assert len(services) == 10

        assert services[0] == ServiceConfig(
            name="Service 1",
            url="https://example.com/1",
        )

        assert services[-1] == ServiceConfig(
            name="Service 10",
            url="https://example.com/10",
        )

        assert call.kwargs == {
            "max_concurrency": concurrency,
        }

    output = capsys.readouterr().out

    expected_results = [
        (1, 10.0),
        (2, 5.0),
        (3, 4.0),
        (5, 2.0),
        (10, 1.0),
    ]

    for concurrency, elapsed in expected_results:
        assert (
            f"Concurrency: {concurrency:2d} | Execution time: {elapsed:.2f} seconds"
        ) in output


def test_package_entry_point() -> None:
    with patch(
        "service_monitor.main.main",
    ) as mock_main:
        runpy.run_module(
            "service_monitor.__main__",
            run_name="__main__",
        )

    mock_main.assert_called_once_with()
