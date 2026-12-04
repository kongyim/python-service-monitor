from typing import Literal


def get_status_description(status_code: int) -> Literal["UP", "DOWN"]:
    return "UP" if 200 <= status_code < 300 else "DOWN"
