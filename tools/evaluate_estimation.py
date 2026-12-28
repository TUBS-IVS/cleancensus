"""Evaluate already aggregated district predictions for Braunschweig.

All dates are December 31. Predictions and observations have one row per
district_id and year, with residents as a count. Predictions also have
method (or alpha for development). Observations carry the preassigned
block and split. Keep the two-digit district_id as text when reading CSV.
"""

from pathlib import Path

import numpy as np
import pandas as pd

REFERENCE = 252_811
ALPHAS = (0, 0.25, 0.5, 1)


def _paired(frame, years, value):
    """Align the same districts at both dates, preserving the raw counts."""
    keys = ["district_id", "year"]
    if frame.empty or frame[keys].isna().any().any() or frame.duplicated(keys).any():
        raise ValueError("Expected unique district-year pairs")
    counts = frame.pivot(index="district_id", columns="year", values="residents")
    if set(counts) != set(years) or counts.isna().any().any():
        raise ValueError("Incomplete district coverage")
    counts = counts.astype(float)
    if not np.isfinite(counts).all().all() or counts.lt(0).any().any() or counts.sum().le(0).any():
        raise ValueError("Invalid district population")
    return counts.add_prefix(value + "_")


def _errors(pred, observed, variant, years):
    start, end = years
    if pred.empty or pred[variant].isna().any():
        raise ValueError(f"Missing {variant}")
    reference = _paired(observed, years, "obs")
    rows = []
    for label, frame in pred.groupby(variant, observed=True):
        counts = _paired(frame, years, "pred")
        if not reference.index.equals(counts.index):
            raise ValueError("Predictions and observations cover different districts")
        both = counts.join(reference)
        normalized = both / both.sum() * REFERENCE
        stock = normalized[f"pred_{end}"] - normalized[f"obs_{end}"]
        initial = normalized[f"pred_{start}"] - normalized[f"obs_{start}"]
        both[variant] = label
        both["change_error"] = stock - initial
        both["stock_error"] = stock
        rows.append(both)
    return pd.concat(rows).reset_index()


def _split(observed):
    labels = observed[["district_id", "block", "split"]].drop_duplicates()
    if (
        labels.isna().any().any()
        or labels.district_id.duplicated().any()
        or labels.groupby("block").split.nunique().gt(1).any()
        or not labels.split.isin(["development", "holdout"]).all()
    ):
        raise ValueError("Expected fixed, disjoint district blocks")
    return labels


def select_alpha(pred: pd.DataFrame, observed: pd.DataFrame) -> float:
    """Minimize 2023–24 change MAE on development districts alone.

    Normalize within the development area so held-out counts cannot influence
    even the denominator. The smaller correction wins a tie.
    """
    years = (2023, 2024)
    data = observed.loc[observed.year.isin(years)]
    labels = _split(data)
    ids = labels.loc[labels.split == "development", "district_id"]
    training = data.loc[data.district_id.isin(ids)]
    candidates = pred.loc[pred.year.isin(years) & pred.district_id.isin(ids)]
    if not set(candidates.alpha).issubset(ALPHAS) or 0 not in candidates.alpha.values:
        raise ValueError("Expected a baseline and only predeclared alpha values")
    errors = _errors(candidates, training, "alpha", years)
    losses = errors.change_error.abs().groupby(errors.alpha).mean()
    return float(losses.idxmin())


def score_districts(pred: pd.DataFrame, observed: pd.DataFrame) -> pd.DataFrame:
    """Return original counts and signed errors in people at equal city totals.

    Normalize each whole city before restricting the comparison to holdouts.
    Each method supplies its own year-end 2022 stock.
    """
    years = (2022, 2025)
    # A development block must not reappear as a holdout in the final years.
    labels = _split(observed)
    register = observed.loc[observed.year.isin(years)]
    errors = _errors(pred.loc[pred.year.isin(years)], register, "method", years)
    return errors.merge(labels, on="district_id", validate="many_to_one")


def write_scores(pred: pd.DataFrame, observed: pd.DataFrame, out: Path) -> pd.DataFrame:
    """Write district-level evidence and paired MAEs, including block omissions."""
    errors = score_districts(pred, observed)
    holdout = errors.loc[errors.split == "holdout"]
    blocks = holdout.block.unique()
    if len(blocks) < 2:
        raise ValueError("Need at least two held-out blocks to check rank stability")

    def summarize(frame, scope, omitted=""):
        metrics = frame.assign(change=frame.change_error.abs(), stock=frame.stock_error.abs())
        return (
            metrics.groupby("method", as_index=False)
            .agg(
                districts=("district_id", "size"),
                change_mae=("change", "mean"),
                stock_mae=("stock", "mean"),
            )
            .assign(scope=scope, omitted_block=omitted)
        )

    summaries = [summarize(errors, "all"), summarize(holdout, "holdout")]
    for block in blocks:
        summaries.append(summarize(holdout.loc[holdout.block != block], "omit", block))
    scores = pd.concat(summaries, ignore_index=True)
    out.mkdir(parents=True, exist_ok=True)
    errors.to_csv(out / "district_errors.csv", index=False, mode="x")
    scores.to_csv(out / "scores.csv", index=False, mode="x")
    return scores


def improves(scores: pd.DataFrame, baseline: str, candidate: str) -> bool:
    """Require a 5% gain, no higher stock MAE and stable change ranking."""
    full = scores.loc[scores.scope == "holdout"].set_index("method", verify_integrity=True)
    omitted = scores.loc[scores.scope == "omit"].pivot(
        index="omitted_block", columns="method", values="change_mae"
    )
    available = full.index.intersection(omitted.columns)
    if len(omitted) < 2 or not {baseline, candidate}.issubset(available):
        raise ValueError("Missing method or block comparisons")
    first, second = full.loc[baseline], full.loc[candidate]
    return bool(
        first.change_mae > 0
        and second.change_mae <= 0.95 * first.change_mae
        and second.stock_mae <= first.stock_mae
        and (omitted[candidate] < omitted[baseline]).all()
    )
