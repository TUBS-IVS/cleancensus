"""Read the annual municipal extract without losing leading zeroes."""
import json
from pathlib import Path

import pandas as pd

AGE_MIN = (0, 3, 6, 10, 15, 18, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 75)
SEX = ("male", "female")


def _counts(frame, columns):
    for name in columns:
        if name not in frame or not frame[name].str.fullmatch("[0-9]+").all():
            raise ValueError(f"Expected nonnegative integers for {name}")
        frame[name] = frame[name].astype("int64")


def load_controls(folder: Path, year: int) -> pd.DataFrame:
    """Validate keys, group definitions and both sex margins against the register."""
    sources = json.loads((folder / "sources.json").read_text(encoding="utf-8-sig"))
    if sources.get("reference_date") != f"{year}-12-31":
        raise ValueError(f"Expected the register for December 31, {year}")
    cities = pd.read_csv(folder / "municipalities.csv", dtype=str, keep_default_na=False)
    detail = pd.read_csv(folder / "age_sex.csv", dtype=str, keep_default_na=False)
    if cities.empty or cities.ars.duplicated().any() or cities.ags.duplicated().any():
        raise ValueError("Missing or duplicate municipality")
    if not (cities.ars.str.fullmatch("[0-9]{12}") &
            cities.ags.eq(cities.ars.str[:5] + cities.ars.str[-3:])).all():
        raise ValueError("Invalid ARS or AGS")
    keys = cities.set_index("ars").ags
    expected = detail.ags.mask(detail.ags.str.endswith("000"), detail.ags.str[:5])
    if not (detail.ars.map(keys).eq(detail.ags) & detail.source_key.eq(expected)).all():
        raise ValueError("Municipality or statistical source key mismatch")

    total, group_total = f"residents_{year}_12_31", f"residents_{year}"
    counts = [f"{sex}_{year}" for sex in SEX]
    _counts(cities, [*counts, total, f"residential_buildings_{year}", f"dwellings_{year}"])
    _counts(detail, [*counts, group_total, "age_min_inclusive"])
    for frame, col in ((cities, total), (detail, group_total)):
        if not frame[counts].sum(axis=1).eq(frame[col]).all():
            raise ValueError(f"Sex totals disagree with {col}")

    detail = detail.rename(columns={"age_min_inclusive": "age_min"})
    bounds = pd.MultiIndex.from_product([keys.index, AGE_MIN], names=["ars", "age_min"])
    if not detail.set_index(["ars", "age_min"]).sort_index().index.equals(bounds.sort_values()):
        raise ValueError("Missing, duplicate or unexpected age groups")
    upper = pd.to_numeric(detail.age_max_exclusive.replace("", "101"))
    expected_upper = dict(zip(AGE_MIN, (*AGE_MIN[1:], 101)))
    if not (upper.eq(detail.age_min.map(expected_upper)) &
            detail.age_max_exclusive.eq("").eq(detail.age_min.eq(75))).all():
        raise ValueError("Invalid age boundaries")
    if not detail.groupby("ars")[counts].sum().equals(cities.set_index("ars")[counts].sort_index()):
        raise ValueError("Age groups disagree with the municipal register")
    if not detail.female_derived_from_total.isin(["True", "False"]).all():
        raise ValueError("Invalid derivation flag")

    result = []
    for sex, count in zip(SEX, counts):
        derived = detail.female_derived_from_total.eq("True") & (sex == "female")
        result.append(detail[["ars", "ags", "age_min"]].assign(
            sex=sex, year=year, residents=detail[count], derived=derived))
    return pd.concat(result, ignore_index=True)
