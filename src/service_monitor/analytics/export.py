from pathlib import Path

import pandas as pd


def export_csv(
    df: pd.DataFrame,
    destination: Path,
) -> Path:
    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    df.to_csv(
        destination,
        index=False,
        encoding="utf-8-sig",
        float_format="%.2f",
    )

    return destination
