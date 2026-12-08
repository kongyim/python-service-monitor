import pytest
from pydantic import ValidationError

from service_monitor.api.schemas import (
    ServiceCreate,
    ServiceUpdate,
)


def test_service_name_is_trimmed() -> None:
    service = ServiceCreate.model_validate(
        {
            "name": "  Google  ",
            "url": "https://google.com",
        }
    )

    assert service.name == "Google"


def test_service_url_is_normalized() -> None:
    service = ServiceCreate.model_validate(
        {
            "name": "Google",
            "url": "https://google.com",
        }
    )

    assert str(service.url) == "https://google.com/"


def test_partial_update_fields_set() -> None:
    update = ServiceUpdate(
        is_active=False,
    )

    assert update.model_fields_set == {"is_active"}


def test_partial_update_dump() -> None:
    update = ServiceUpdate(
        is_active=False,
    )

    assert update.model_dump(
        exclude_unset=True,
    ) == {"is_active": False}


def test_empty_update_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ServiceUpdate()


def test_explicit_null_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ServiceUpdate(name=None)
