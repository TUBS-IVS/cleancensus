import dataclasses
import logging

import numpy as np
import pandas as pd
import pytest

from cleancensus.harmonization import (
    TrustBlend, TopicSpec, rake_to_margins, make_child_totals_adj,
    build_topic_specs_for_level, downscale_topic, downscale_topics_parallel, impute_orphan_rows_100m,
)
from cleancensus.stages import DOWNSCALE_KW
from cleancensus.topics import build_new_topic_specs


def test_rake_to_margins_hits_both_margins():
    X = np.array([[1.0, 1.0], [1.0, 1.0]])
    rows = np.array([10.0, 30.0])
    cols = np.array([15.0, 25.0])
    rake_to_margins(X, row_targets=rows, col_targets=cols)
    np.testing.assert_allclose(X.sum(axis=1), rows, atol=1e-8)
    np.testing.assert_allclose(X.sum(axis=0), cols, atol=1e-8)


def test_make_child_totals_adj_scales_group_to_parent():
    parent = pd.DataFrame({"PID": ["A"], "tot_adj": [100.0]})
    child = pd.DataFrame({"PID": ["A", "A"], "tot": [30.0, 50.0]})
    make_child_totals_adj(
        parent_df=parent, child_df=child,
        parent_id_col="PID", child_parent_id_col="PID",
        parent_adj_col="tot_adj", child_total_col="tot", out_col="tot_adj",
    )
    assert child["tot_adj"].sum() == pytest.approx(100.0)
    # shape preserved: 30/80 vs 50/80
    np.testing.assert_allclose(child["tot_adj"].values, [37.5, 62.5])


def test_make_child_totals_adj_equal_split_when_child_sum_zero():
    parent = pd.DataFrame({"PID": ["A"], "tot_adj": [10.0]})
    child = pd.DataFrame({"PID": ["A", "A"], "tot": [0.0, 0.0]})
    make_child_totals_adj(
        parent_df=parent, child_df=child,
        parent_id_col="PID", child_parent_id_col="PID",
        parent_adj_col="tot_adj", child_total_col="tot", out_col="tot_adj",
    )
    np.testing.assert_allclose(child["tot_adj"].values, [5.0, 5.0])


def _tiny_topic_frames():
    # one 1km parent with 2 categories, three 100m children
    parent = pd.DataFrame({
        "GITTER_ID_1km": ["P1"],
        "cat_a_1km": [60.0], "cat_b_1km": [40.0],
    })
    child = pd.DataFrame({
        "GITTER_ID_1km": ["P1", "P1", "P1"],
        "cat_a_100m": [10.0, 0.0, 5.0],
        "cat_b_100m": [0.0, 8.0, 5.0],
        "tot_adj":    [40.0, 30.0, 30.0],   # sums to parent total 100
    })
    spec = TopicSpec(
        name="tiny",
        parent_cat_cols=["cat_a_1km", "cat_b_1km"],
        child_cat_cols=["cat_a_100m", "cat_b_100m"],
        child_row_total_col="tot_adj",
        alpha=0.85, blend=TrustBlend(w_min=0.4, t_pc=5.0),
    )
    return parent, child, spec


def test_downscale_topic_satisfies_row_and_col_margins():
    parent, child, spec = _tiny_topic_frames()
    res = downscale_topic(
        parent_df=parent, child_df=child,
        parent_id_col="GITTER_ID_1km", child_parent_id_col="GITTER_ID_1km",
        spec=spec,
    )
    np.testing.assert_allclose(
        res[spec.child_cat_cols].sum(axis=1).values, child["tot_adj"].values, rtol=1e-6)
    np.testing.assert_allclose(
        res[spec.child_cat_cols].sum(axis=0).values, [60.0, 40.0], atol=1e-2)
    assert (res.values >= 0).all()


def _warnings_of_five_parents(caplog, monkeypatch, **kw):
    """Warnings and 100 m result of two topics; P0 and P1 keep the parent shares, so the
    first iteration is exact for them, the other three need several."""
    parent, child, spec = _tiny_topic_frames()
    pids = [f"P{i}" for i in range(5)]
    parent = pd.concat([parent.assign(GITTER_ID_1km=p) for p in pids], ignore_index=True)
    even = child.assign(cat_a_100m=child["tot_adj"] * 0.6, cat_b_100m=child["tot_adj"] * 0.4)
    child = pd.concat([(even if p in ("P0", "P1") else child).assign(GITTER_ID_1km=p)
                       for p in pids], ignore_index=True)
    child[["cat_c_100m", "cat_d_100m"]] = child[spec.child_cat_cols]
    exact = dataclasses.replace(spec, name="exact", alpha=0.0,      # stays at the parent shares
                                child_cat_cols=["cat_c_100m", "cat_d_100m"])
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    caplog.clear()
    with caplog.at_level("INFO", logger="cleancensus"):
        result = downscale_topics_parallel(
            parent, child, parent_id_col="GITTER_ID_1km", child_parent_id_col="GITTER_ID_1km",
            specs=[spec, exact], outer_iters=1, **kw)
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING], result


@pytest.mark.parametrize("workers", [1, 2])
def test_ipf_that_stops_at_its_limit_warns_once_per_topic(caplog, monkeypatch, workers):
    warnings, result = _warnings_of_five_parents(caplog, monkeypatch, rake_max_iter=1,
                                                 max_workers=workers, n_chunks=6)
    (message,) = warnings
    assert "tiny (tot_adj)" in message and "limit of 1 " in message
    assert "3 of 5 parents" in message
    sums = result["tiny"].to_numpy().reshape(5, 3, 2).sum(axis=1)
    error = np.abs(sums - [60.0, 40.0]).max()
    assert error > 1e-3 and f"largest remaining margin error {error:.3g}" in message


def test_ipf_that_converges_does_not_warn(caplog, monkeypatch):
    assert _warnings_of_five_parents(caplog, monkeypatch, rake_max_iter=1000,
                                      max_workers=1)[0] == []


@pytest.mark.parametrize("topic", [
    "Familienstand", "Energietraeger", "Heizungsart", "Raeume", "Wohnflaeche",
    "Geb_Gebaeudetyp", "Geb_AnzahlWohnungen", "Geb_Baujahr", "Geb_Energietraeger",
    "Whg_Gebaeudetyp", "Whg_Heizungsart", "Pers_Staatsangehoerigkeit",
    "Pers_ZahlStaatsang", "Pers_Religion", "Fam_Groesse", "Fam_TypNachKindern",
])
def test_sparse_independent_tables_meet_both_margins_after_ipf_runs_out(topic):
    # Two large cells each report a single category. After 1,000 iterations
    # almost three cases are still in the second category instead of the first.
    catalog = build_topic_specs_for_level("100m") + build_new_topic_specs("100m", tiers=(1, 2, 3))
    spec = next(s for s in catalog if s.name == topic)
    parent = pd.DataFrame(0.0, index=[0], columns=spec.parent_cat_cols)
    parent["PID"] = "P"
    parent.loc[0, spec.parent_cat_cols[:2]] = [303., 297.]
    child = pd.DataFrame(0.0, index=range(3), columns=spec.child_cat_cols)
    child["PID"] = "P"
    child[spec.child_row_total_col] = [300., 300., 0.]
    child.loc[0, spec.child_cat_cols[0]] = 300.
    child.loc[1, spec.child_cat_cols[1]] = 300.

    fitted = downscale_topic(parent, child, parent_id_col="PID", child_parent_id_col="PID",
                             spec=spec, **DOWNSCALE_KW).to_numpy()
    np.testing.assert_allclose(fitted.sum(axis=0)[:2], [303., 297.], atol=1e-10, rtol=0)
    np.testing.assert_allclose(fitted.sum(axis=1), [300., 300., 0.], atol=1e-10, rtol=0)
    assert (fitted >= 0).all() and not fitted[2].any() and not fitted[:, 2:].any()
    # The 100 m stage writes float32. Keep the local mix except for the required transfer.
    stored = fitted.astype(np.float32).astype(float)
    np.testing.assert_allclose(stored[:2, :2], [[300., 0.], [3., 297.]], atol=1e-5, rtol=1e-6)


def test_residuals_move_only_surpluses_and_leave_good_squares_alone(caplog, monkeypatch):
    spec = next(s for s in build_topic_specs_for_level("100m") if s.name == "Energietraeger")
    parent = pd.DataFrame(0.0, index=range(2), columns=spec.parent_cat_cols)
    parent["PID"] = ["A", "B"]
    parent.loc[0, spec.parent_cat_cols[:4]] = [97., 94., 103., 106.]
    parent.loc[1, spec.parent_cat_cols[:4]] = [100.00001, 99.99999, 100., 100.]
    child = pd.DataFrame(0.0, index=range(8), columns=spec.child_cat_cols)
    child["PID"] = ["A"] * 4 + ["B"] * 4
    child[spec.child_row_total_col] = 100.
    child[spec.child_cat_cols[:4]] = np.tile(np.eye(4) * 100., (2, 1))

    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    result = downscale_topics_parallel(
        parent, child, parent_id_col="PID", child_parent_id_col="PID", specs=[spec],
        max_workers=1, n_chunks=2, rake_max_iter=1,
    )[spec.name].to_numpy()
    # A has two surpluses. Each row gives up only its excess and splits it 1:2.
    np.testing.assert_allclose(result[:4, :4], [[97., 0., 1., 2.], [0., 94., 2., 4.],
                                               [0., 0., 100., 0.], [0., 0., 0., 100.]], atol=1e-8)
    # B also hit the limit, but its error is below the report tolerance.
    np.testing.assert_allclose(result[4:, :4], np.eye(4) * 100., rtol=0, atol=1e-8)
    assert "rebalanced 1" in caplog.text


def test_impute_orphan_rows_scales_signal_to_total():
    df = pd.DataFrame({
        "is_orphan":  [False, False, True, True],
        "cat_a_100m": [60.0, 30.0, 1.0, 0.0],
        "cat_b_100m": [20.0, 10.0, 1.0, 0.0],
        "tot_adj":    [80.0, 40.0, 10.0, 6.0],
    })
    spec = TopicSpec(
        name="tiny", parent_cat_cols=["x", "y"],
        child_cat_cols=["cat_a_100m", "cat_b_100m"],
        child_row_total_col="tot_adj",
    )
    impute_orphan_rows_100m(df, specs=[spec], orphan_flag_col="is_orphan", verbose=False)
    # orphan with signal: scaled 1:1 -> 5/5
    np.testing.assert_allclose(df.loc[2, ["cat_a_100m", "cat_b_100m"]].values.astype(float), [5.0, 5.0])
    # orphan without signal: prior from non-orphans (90:30 = 3:1) -> 4.5/1.5
    np.testing.assert_allclose(df.loc[3, ["cat_a_100m", "cat_b_100m"]].values.astype(float), [4.5, 1.5], rtol=1e-5)


# --- own_weight_col: a weight per row that replaces the blend weight --------------------

def _own_weight_frames(weights):
    """One square with margins 50/50; row 0 holds its own values (10, 0), row 1 has none."""
    parent = pd.DataFrame({"PID": ["P"], "a_p": [50.0], "b_p": [50.0]})
    child = pd.DataFrame({"PID": ["P", "P"], "a": [10.0, 0.0], "b": [0.0, 0.0],
                          "t": [10.0, 90.0]})
    spec = TopicSpec(name="own", parent_cat_cols=["a_p", "b_p"], child_cat_cols=["a", "b"],
                     child_row_total_col="t", alpha=0.85, blend=TrustBlend(w_min=0.4, t_pc=5.0))
    if weights is not None:
        child["w"] = weights
        spec = dataclasses.replace(spec, own_weight_col="w")
    return parent, child, spec


def _own_run(weights, **kw):
    parent, child, spec = _own_weight_frames(weights)
    kw = {"max_workers": 1, "n_chunks": 1, **kw}
    return downscale_topics_parallel(parent, child, parent_id_col="PID", child_parent_id_col="PID",
                                     specs=[spec], **kw)["own"]


def test_own_weight_of_zero_or_missing_column_gives_the_same_bits():
    plain = _own_run(None)
    zeros = _own_run([0.0, 0.0])
    assert plain.to_numpy().tobytes() == zeros.to_numpy().tobytes()


def test_own_weight_keeps_the_own_values_of_the_row():
    plain = _own_run(None)
    weighted = _own_run([0.999, 0.0])
    assert weighted["a"].iloc[0] >= 9.9
    assert weighted.to_numpy().tobytes() != plain.to_numpy().tobytes()
    np.testing.assert_allclose(weighted.sum(axis=0).to_numpy(), [50.0, 50.0], atol=1e-6)
    np.testing.assert_allclose(weighted.sum(axis=1).to_numpy(), [10.0, 90.0], atol=1e-6)


def test_own_weight_only_changes_rows_that_have_one():
    # the second row keeps its blend weight: its weight cell is irrelevant when it is 0 in both runs
    a = _own_run([0.999, 0.0])
    b = _own_run([0.999, np.nan])
    assert a.to_numpy().tobytes() == b.to_numpy().tobytes()


def test_own_weight_nan_counts_as_zero():
    assert _own_run(None).to_numpy().tobytes() == _own_run([np.nan, np.nan]).to_numpy().tobytes()


def test_own_weight_gives_the_same_result_with_one_and_with_many_chunks():
    parent = pd.DataFrame({"PID": [f"P{i}" for i in range(6)], "a_p": [50.0] * 6, "b_p": [50.0] * 6})
    child = pd.DataFrame({"PID": [f"P{i}" for i in range(6) for _ in range(2)],
                          "a": [10.0, 0.0] * 6, "b": [0.0, 0.0] * 6, "t": [10.0, 90.0] * 6,
                          "w": [0.999, 0.0] * 6})
    spec = TopicSpec(name="own", parent_cat_cols=["a_p", "b_p"], child_cat_cols=["a", "b"],
                     child_row_total_col="t", own_weight_col="w")
    common = dict(parent_id_col="PID", child_parent_id_col="PID", specs=[spec], max_workers=1)
    one = downscale_topics_parallel(parent, child, n_chunks=1, **common)["own"]
    many = downscale_topics_parallel(parent, child, n_chunks=4, **common)["own"]
    assert one.to_numpy().tobytes() == many.to_numpy().tobytes()
    assert (one["a"].iloc[::2] >= 9.9).all()


def test_missing_own_weight_column_names_topic_and_column():
    parent, child, spec = _own_weight_frames(None)
    spec = dataclasses.replace(spec, own_weight_col="nope")
    with pytest.raises(KeyError, match=r"\[own\].*nope"):
        downscale_topics_parallel(parent, child, parent_id_col="PID", child_parent_id_col="PID",
                                  specs=[spec], max_workers=1)


def test_a_topic_may_not_read_the_weight_column_another_topic_writes():
    from cleancensus.harmonization import _assert_parallel_safe
    first = TopicSpec(name="x", parent_cat_cols=["p1"], child_cat_cols=["w"], child_row_total_col="t")
    second = TopicSpec(name="y", parent_cat_cols=["p2"], child_cat_cols=["c"], child_row_total_col="t",
                       own_weight_col="w")
    with pytest.raises(ValueError, match="cannot run in one parallel batch"):
        _assert_parallel_safe([first, second], "PID")
