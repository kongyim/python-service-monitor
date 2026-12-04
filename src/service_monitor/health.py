from typing import Literal


def get_status_description(status_code: int | None) -> Literal["UP", "DOWN"]:
    if status_code is None:
        return "DOWN"
    return "UP" if 200 <= status_code < 300 else "DOWN"
