"""Apply reviewed residential decisions only after statutory territorial changes."""
import pandas as pd

from . import households as h

KINDS = {"dated", "later", "building", "mixed", "outside", "profile"}


def assign(original, decisions, free, controls):
    """Validate geography first, then any profile decision on the receiving key."""
    required = {"cell_id", "center_ars", "target_ars", "kind", "source"}
    if (decisions.empty or not required.issubset(decisions)
            or decisions[list(required)].isna().any().any()
            or not decisions.source.str.strip().ne("").all()
            or not decisions.kind.isin(KINDS).all()
            or not decisions.center_ars.str.fullmatch("[0-9]{12}").all()
            or not decisions.target_ars.str.fullmatch("[0-9]{12}").all()):
        raise ValueError("Invalid residential decision list")
    profile = decisions.kind.eq("profile")
    moves = decisions.loc[~profile].set_index("cell_id", verify_integrity=True)
    requests = decisions.loc[profile].set_index("cell_id", verify_integrity=True)
    current = original.set_index(h.CELL, verify_integrity=True)
    if not decisions.cell_id.isin(current.index[~current.unresolved]).all():
        raise ValueError("Unknown or unresolved residential cell")
    keys = current.target_ars.reindex(moves.index)
    if (not keys.eq(moves.center_ars).all() or not keys.isin(free).all()
            or keys.isin(controls).any() or moves.target_ars.isin(free).any()
            or not moves.target_ars.isin(controls).eq(moves.kind.ne("outside")).all()):
        raise ValueError("Residential decision conflicts with reconciled geography")
    receiving = moves.target_ars.reindex(requests.index).fillna(current.target_ars)
    if (not receiving.isin(controls).all() or not receiving.eq(requests.center_ars).all()
            or not receiving.eq(requests.target_ars).all()):
        raise ValueError("Profile decision conflicts with receiving municipality")
    moved = original[h.CELL].isin(moves.index)
    original.loc[moved, "target_ars"] = original.loc[moved, h.CELL].map(moves.target_ars)
    original.loc[moved, "partial"] = True


def profiles(cells, profile_ids):
    """Build a separate fitting prior. Never reuse an inferred household as support."""
    missing = (cells[h.HH_ADJ_100].eq(0) & cells[h.POP].gt(cells[h.OUTSIDE])
               & cells[h.POP].gt(0))
    outside = (missing & cells[h.OUTSIDE].gt(0)
               & (cells[h.OUTSIDE].eq(cells[h.RESIDENTS])
                  | (cells[h.POP] - cells[h.OUTSIDE]).lt(1e-5)))
    if not set(profile_ids).issubset(cells.loc[missing & ~outside, h.CELL]):
        raise ValueError("Profile decision requires missing household support")

    trial = cells.astype({h.OUTSIDE: "float64"})
    trial.loc[outside, h.OUTSIDE] = cells.loc[outside, h.POP]
    report = cells.loc[missing, [h.CELL, h.ARS]].copy()
    report["profile"] = "open"
    report.loc[outside[missing], "profile"] = "outside"
    report["support_n"] = 0
    fields = [h.HH_ADJ_100, *h.SIZE, *h.LIVING, *h.FAMILY, *h.SENIOR, *h.MINORS,
              h.OWN_100, h.RENT_100]
    fields = [col for col in fields if col in cells]
    trial[fields] = trial[fields].astype("float64")
    eligible = cells[h.HH_ADJ_100].gt(0) & cells[h.POP].gt(cells[h.OUTSIDE])
    for i, row in cells.loc[cells[h.CELL].isin(profile_ids)].iterrows():
        support = cells.loc[eligible & cells[h.ARS].eq(row[h.ARS])]
        if support.empty:
            continue
        near = support.loc[support[h.PARENT].eq(row[h.PARENT])]
        if near.empty:
            near = support
        private = row[h.POP] - row[h.OUTSIDE]
        trial.loc[i, fields] = near[fields].sum() * private / (near[h.POP] - near[h.OUTSIDE]).sum()
        report.loc[i, ["profile", "support_n"]] = ["imputed", len(near)]
    return trial, report
