"""Apply reviewed residential decisions only after statutory territorial changes."""
import pandas as pd

from . import households as h

KINDS = {"dated", "later", "building", "mixed", "outside", "profile"}


def assign(original, decisions, free, controls):
    """Apply one explicit model decision per cell without replacing valid assignments."""
    required = {"cell_id", "center_ars", "target_ars", "kind", "source"}
    if (decisions.empty or not required.issubset(decisions)
            or decisions.cell_id.duplicated().any()
            or decisions[list(required)].isna().any().any()
            or not decisions.source.str.strip().ne("").all()
            or not decisions.kind.isin(KINDS).all()
            or not decisions.center_ars.str.fullmatch("[0-9]{12}").all()
            or not decisions.target_ars.str.fullmatch("[0-9]{12}").all()):
        raise ValueError("Invalid residential decision list")
    by_id = decisions.set_index("cell_id")
    current = original.set_index(h.CELL, verify_integrity=True).reindex(by_id.index)
    profile = by_id.kind.eq("profile")
    valid_source = by_id.center_ars.isin(free) & ~by_id.center_ars.isin(controls)
    valid_target = by_id.target_ars.isin(controls)
    outside = by_id.kind.eq("outside")
    valid = (profile & valid_target & by_id.center_ars.eq(by_id.target_ars)
             | ~profile & valid_source & ~by_id.target_ars.isin(free) & (valid_target != outside))
    if (current.unresolved.any() or not current.target_ars.eq(by_id.center_ars).all()
            or not valid.all()):
        raise ValueError("Residential decision conflicts with reconciled geography")
    moved = original[h.CELL].isin(by_id.index[~profile])
    original.loc[moved, "target_ars"] = original.loc[moved, h.CELL].map(by_id.target_ars)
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
