import codecs
from pathlib import Path

import pandas as pd

from service_monitor.analytics.export import export_csv


def test_export_csv_creates_file(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "service_name": ["Google"],
            "availability": [100.0],
        }
    )

    destination = tmp_path / "metrics.csv"

    result = export_csv(df, destination)

    assert result == destination
    assert destination.is_file()


def test_export_csv_creates_parent_directories(
    tmp_path: Path,
) -> None:
    df = pd.DataFrame({"service_id": [1]})

    destination = tmp_path / "reports" / "analytics" / "metrics.csv"

    export_csv(df, destination)

    assert destination.is_file()
    assert destination.parent.is_dir()


def test_export_csv_content(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "service_name": ["Google", "GitHub"],
            "availability": [100.0, 98.125],
        }
    )

    destination = tmp_path / "metrics.csv"

    export_csv(df, destination)

    content = destination.read_text(encoding="utf-8-sig")

    assert content.splitlines() == [
        "service_name,availability",
        "Google,100.00",
        "GitHub,98.12",
    ]


def test_export_csv_utf8_encoding(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "service_name": ["香港網站", "英國網站"],
        }
    )

    destination = tmp_path / "metrics.csv"

    export_csv(df, destination)

    assert destination.read_bytes().startswith(codecs.BOM_UTF8)

    content = destination.read_text(encoding="utf-8-sig")

    assert "香港網站" in content
    assert "英國網站" in content


def test_export_empty_dataframe(tmp_path: Path) -> None:
    df = pd.DataFrame(columns=["service_id", "service_name"])

    destination = tmp_path / "empty.csv"

    export_csv(df, destination)

    content = destination.read_text(encoding="utf-8-sig")

    assert content.splitlines() == [
        "service_id,service_name",
    ]


def test_export_csv_overwrites_existing_file(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "metrics.csv"

    export_csv(
        pd.DataFrame({"service_name": ["Google"]}),
        destination,
    )

    export_csv(
        pd.DataFrame({"service_name": ["GitHub"]}),
        destination,
    )

    content = destination.read_text(encoding="utf-8-sig")

    assert content.splitlines() == [
        "service_name",
        "GitHub",
    ]
