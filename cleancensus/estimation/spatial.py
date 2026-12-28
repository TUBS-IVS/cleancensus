"""Compare verified residential volumes and blend matched EstIP grid changes."""

import numpy as np
import pandas as pd

_KEYS = ["ars", "cell_id"]


def _values(frame, column, *, allow_missing):
    keys = [*_KEYS, "year"]
    if not set([*keys, column]).issubset(frame):
        raise ValueError(f"Expected {keys} and {column}")
    if frame[keys].isna().any().any() or frame.duplicated(keys).any():
        raise ValueError("Missing or duplicate cell keys")
    if not frame.empty and not pd.api.types.is_integer_dtype(frame.year):
        raise ValueError("Expected integer years")
    values = frame[column].astype(float)
    if (not allow_missing and values.isna().any()) or (values < 0).any() or np.isinf(values).any():
        raise ValueError(f"Invalid {column}")
    return frame.assign(**{column: values}).set_index(_KEYS)


def _evidence(frame, name):
    if name not in frame:
        return pd.Series(False, index=frame.index)
    if not pd.api.types.is_bool_dtype(frame[name]) or frame[name].isna().any():
        raise ValueError(f"Expected boolean {name} evidence")
    return frame[name]


def capacity_change(before: pd.DataFrame, after: pd.DataFrame) -> pd.DataFrame:
    """Compare two single-year snapshots of residential_volume in m³ per cell.

    The later snapshot supplies independent boolean evidence (confirmed for
    construction or partial changes, demolished for complete removal) and a
    residents_per_m3 rate from comparable housing. Unknown deltas stay missing.
    An absent baseline is not evidence that the site used to be vacant.
    """
    volume = "residential_volume"
    old = _values(before, volume, allow_missing=True)
    new = _values(after, volume, allow_missing=True)
    if (
        old.year.nunique() > 1
        or new.year.nunique() > 1
        or (not old.empty and not new.empty and old.year.iloc[0] >= new.year.iloc[0])
    ):
        raise ValueError("Expected one earlier and one later building snapshot")
    if "residents_per_m3" not in new:
        new["residents_per_m3"] = np.nan

    start, end = old[volume].align(new[volume])
    confirmed = _evidence(new, "confirmed").reindex(end.index, fill_value=False)
    gone = _evidence(new, "demolished").reindex(end.index, fill_value=False)
    if (gone & ~(start.gt(0) & end.eq(0))).any():
        raise ValueError("Demolition needs positive prior volume and explicit zero now")

    status = pd.Series("unknown", index=end.index)
    comparable = start.notna() & end.notna()
    status.loc[comparable] = "unconfirmed"
    status.loc[start.eq(end)] = "unchanged"
    status.loc[start.gt(0) & end.eq(0)] = "zero"
    status.loc[gone] = "demolished"
    changed = confirmed & comparable & start.ne(end) & end.gt(0)
    status.loc[changed] = "changed"
    status.loc[changed & start.eq(0)] = "new"

    rate = new.residents_per_m3.reindex(end.index).astype(float)
    if ((changed | gone) & ~(np.isfinite(rate) & rate.gt(0))).any():
        raise ValueError("Confirmed changes require a positive residents_per_m3")
    delta = (end - start).where(changed | gone | start.eq(end))
    change = (delta * rate).mask(delta.eq(0), 0.0)
    return pd.DataFrame({"status": status, "volume_change": delta, "change": change}).reset_index()


def blend_change(base: pd.DataFrame, estip: pd.DataFrame, alpha: float) -> pd.DataFrame:
    """Correct B shares within each municipality on common 100 m support.

    Both sources supply residents per ars, cell_id and year for 2023 and
    one later year. The EstIP source marker must be 'estip'. Missing grid
    cells retain B. Explicit zeroes take part in the comparison. In B, flag
    verified removals as demolished=True with zero target-year residents.
    Returns target-year shares before the separate age/sex calibration.
    """
    if not 0 <= alpha <= 1:
        raise ValueError("Expected alpha between zero and one")
    b = _values(base, "residents", allow_missing=False)
    e = _values(estip, "residents", allow_missing=True)
    years = sorted(b.year.unique())
    if len(years) != 2 or years[0] != 2023 or not e.year.isin(years).all():
        raise ValueError("Compare the same EstIP window starting in 2023")
    if "source" not in e or not e.source.fillna("").eq("estip").all():
        raise ValueError("Both grid vintages must be EstIP")

    target = b.loc[b.year == years[1]]
    counts = target.residents
    gone = _evidence(target, "demolished")
    if counts[gone].gt(0).any():
        raise ValueError("A demolished site cannot have B residents")
    if not b.index.isin(counts.index).all():
        raise ValueError("Missing target-year B stock")
    total = counts.groupby(level="ars").transform("sum")
    if total.le(0).any():
        raise ValueError("Cannot normalize a municipality with no B stock")

    paired = pd.DataFrame(
        {
            "b0": b.residents[b.year == 2023],
            "b1": counts,
            "e0": e.residents[e.year == 2023],
            "e1": e.residents[e.year == years[1]],
        },
        index=counts.index[~gone],
    ).dropna()
    share = counts / total
    status = pd.Series("unknown", index=counts.index)
    status.loc[gone] = "demolished"
    status.loc[paired.index] = "empty"
    sums = paired.groupby(level="ars").transform("sum")
    usable = sums.gt(0).all(axis=1)
    weights = paired.loc[usable] / sums.loc[usable]
    residual = (weights.e1 - weights.e0) - (weights.b1 - weights.b0)
    adjusted = (weights.b1 + alpha * residual).clip(lower=0)
    adjusted /= adjusted.groupby(level="ars").transform("sum")
    covered_share = sums.loc[usable, "b1"] / total.loc[adjusted.index]
    share.loc[adjusted.index] = adjusted * covered_share
    status.loc[weights.index] = "covered"
    status.loc[weights.index[weights.e1.eq(0)]] = "zero"
    return pd.DataFrame({"year": years[1], "share": share, "status": status}).reset_index()
