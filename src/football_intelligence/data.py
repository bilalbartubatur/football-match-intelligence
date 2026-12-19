from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED = ["date", "home_team", "away_team", "home_corners", "away_corners"]


def load_matches(path: str | Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    missing = [column for column in REQUIRED if column not in frame.columns]
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")
    frame = frame[REQUIRED].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", utc=True)
    if frame["date"].isna().any():
        raise ValueError("Invalid date values found.")
    for column in ["home_team", "away_team"]:
        frame[column] = frame[column].astype("string").str.strip()
        if frame[column].isna().any() or frame[column].eq("").any():
            raise ValueError(f"{column} contains blank team names.")
    if frame["home_team"].eq(frame["away_team"]).any():
        raise ValueError("A team cannot play itself.")
    for column in ["home_corners", "away_corners"]:
        original = frame[column]
        numeric = pd.to_numeric(original, errors="coerce")
        if (original.notna() & numeric.isna()).any():
            raise ValueError(f"{column} contains non-numeric values.")
        values = numeric.to_numpy(dtype=float)
        if not np.isfinite(values).all() or (values < 0).any():
            raise ValueError(f"{column} must contain finite non-negative counts.")
        if not np.equal(values, np.floor(values)).all():
            raise ValueError(f"{column} must contain integer counts.")
        frame[column] = numeric
    if frame.duplicated(["date", "home_team", "away_team"]).any():
        raise ValueError("Duplicate fixture rows found.")
    return frame.sort_values(["date", "home_team", "away_team"]).reset_index(drop=True)
