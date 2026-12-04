from dataclasses import FrozenInstanceError

import pytest

from service_monitor.models import CheckResult, ServiceStatus


@pytest.mark.parametrize(
    ("status_code", "expected_healthy"),
    [
        (None, False),
        (199, False),
        (200, True),
        (201, True),
        (204, True),
        (299, True),
        (300, False),
        (301, False),
        (404, False),
        (500, False),
        (503, False),
    ],
)
def test_check_result_health(
    status_code: int | None,
    expected_healthy: bool,
) -> None:
    result = CheckResult(
        name="Google",
        url="https://google.com",
        status_code=status_code,
        response_time=100.0,
        error=None,
    )
    expected_status = ServiceStatus.UP if expected_healthy else ServiceStatus.DOWN

    assert result.status == expected_status


@pytest.fixture
def healthy_result() -> CheckResult:
    return CheckResult(
        name="Google",
        url="https://google.com",
        status_code=200,
        response_time=100.0,
        error=None,
    )


def test_check_result_is_immutable(
    healthy_result: CheckResult,
) -> None:
    with pytest.raises(FrozenInstanceError):
        healthy_result.name = "GitHub"  # pyright: ignore[reportAttributeAccessIssue]
