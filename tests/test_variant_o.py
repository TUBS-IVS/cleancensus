"""Tests for whole-household diary linkage."""
import numpy as np
import pandas as pd
import pytest

from tools import variant_o as o


def test_chronology_allows_midnight_but_excludes_overlap_unknown_and_open_chains():
    trips = pd.DataFrame(dict(H_ID=[1, 1, 2, 2, 3, 4], P_ID=1, W_ID=[1, 2, 1, 2, 1, 1],
                              W_FOLGETAG=[0, 1, 0, 0, 0, 0], W_SO1=[1, 809, 1, 809, 1, 1],
                              W_SZS=[21, 23, 8, 8, 99, 14], W_SZM=[0, 50, 0, 5, 0, 0],
                              W_AZS=[22, 0, 9, 10, 15, 15], W_AZM=[0, 15, 0, 0, 0, 0],
                              W_ZWECK=[4, 8, 4, 8, 8, 4]))
    result = o.diaries(trips)
    assert result.valid.tolist() == [True, False, False, True]
    assert result.closed.tolist() == [True, True, True, False]
    assert trips.arrive.iloc[1] == 1455


def test_unreported_diaries_are_never_zero_trip_days():
    ok = o.reported(np.array([0, 1, 803, 804, 2, 0]), np.array([0, 1, 0, 0, 1, 0]),
                    np.array([0, 0, 0, 0, 0, 1]))
    assert ok.tolist() == [True, True, False, False, False, False]


def test_cell_swaps_raise_exact_support_without_moving_workers_or_breaking_roles():
    pool = [(0, 25), (10, 26)]
    donors = o.catalog(pool, [(), ()], 42)
    rows = [(0, 26), (10, 25)]
    new = o.repair(rows, [(), ()], [1, 1], donors)
    assert new == [(10, 26), (0, 25)]
    assert o.repair(rows, [(), ()], [0, 1], donors) == rows
    assert o.repair(rows, [(1, 0), (1, 0)], [1, 1], donors) == rows
    worker = [(0, 25), (1, 26)]
    assert o.repair(worker, [(), ()], [0, 0], o.catalog([(0, 26), (1, 25)], [(), ()], 2)) == worker


def test_link_preserves_whole_household_member_bijection_and_exact_tier():
    pool = [(0, 25), (0, 25), (3, 12)]
    table = o.catalog(pool, [(), (), ()], 5)
    rows = [(0, 25), (0, 25), (0, 26), (0, 27), (1, 25), (0, 5), (0, 35)]
    selected, tiers = o.assign(rows, [()]*len(rows), table)
    assert set(selected[:2]) == {0, 1}
    assert tiers.tolist() == [0, 0, 1, 2, -1, -1, -1]
    assert np.all(selected[4:] == -1)
    assert o.pair_members((0, 26), (25, 0), 1) == (1, 0)
    with pytest.raises(ValueError):
        o.pair_members((0, 26), (25, 0), 0)


def test_integrity_rejects_repaired_rows_that_change_margins():
    rows = [(0, 26), (10, 25)]
    new = [(10, 26), (0, 25)]
    o.verify(rows, new, [0, 0])
    with pytest.raises(AssertionError):
        o.verify(rows, new, [0, 1])
    with pytest.raises(AssertionError):
        o.verify(rows, [(0, 25), (10, 26)], [0, 0])
    with pytest.raises(AssertionError):
        o.verify(rows, [(26,), (0, 10, 25)], [0, 0])


def test_nonworkers_only_and_no_unmatched_instance_in_reconstruction():
    q = np.zeros((1, 40), np.int8)
    q[0, 25] = 1
    a = pd.DataFrame(dict(donor_id=[11]), index=[4])
    delta = pd.DataFrame(np.zeros((1, 20)), index=[4])
    delta.iloc[0, [5, 6]] = [-1, 1]
    with pytest.raises(ValueError):
        o.rebuild(q, pd.Index([11]), a, delta)
    with pytest.raises(ValueError):
        o.rebuild(q, pd.Index([12]), a, None)


def test_balance_keeps_the_same_household_signature_and_moves_toward_regional_mix():
    q = [(5,)]*40+[(1, 25)]*10
    donors = [(5,), (5,), (1, 25)]
    library = o.catalog(donors, [()]*3, 42)
    selected, levels = o.assign(q, [()]*len(q), library)
    days = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 1]])
    balanced = o.balance(q, [()]*len(q), library, levels, days, [.1, .56, .17, .17], 42)
    assert (balanced[40:] == 2).all()
    assert (balanced[:40] == 0).sum() < (selected[:40] == 0).sum()
    assert np.all(balanced >= 0)


def test_capacity_fallback_respects_observed_peak_and_prefers_same_ownership():
    slots = [(5,), (5,)]
    library = o.resources_catalog(slots, [(1, 1), (2, 1)], [(1, 0), (1, 1)],
                                  [(0, 1), (1, 0), (1, 1), (2, 1)], 88)
    chosen, _ = o.assign([(5,)]*4, [(0, 1), (1, 0), (1, 1), (2, 1)], library)
    assert chosen.tolist() == [-1, 0, 0, 1]



def test_persist_keeps_missing_slots_separate_from_a_reported_day_without_trips(tmp_path):
    people = pd.DataFrame(dict(H_ID=[1001.], P_ID=[1], code=[5], legs=[0]))
    path = tmp_path / "linked"
    o.persist(path, [0, 0], [(5,), (6,)], np.array([0, -1]), np.array([0, -1]), people,
              [(0, 0)], [(0, 0)], [(), ()], pd.Index([1001]))
    records = pd.read_parquet(path / "members.parquet")
    assert str(records.H_ID.dtype) == "Int64"
    assert records.legs.iloc[0] == 0
    assert pd.isna(records.legs.iloc[1]) and pd.isna(records.H_ID.iloc[1])



def test_family_swap_requires_complete_support_and_preserves_every_cell_and_worker():
    # Move a child out of an unsupported household to live with two adults.
    rows = [(0, 25), (5, 6, 27)]
    wanted = [(5, 25), (0, 6, 27)]
    table = o.catalog(wanted, [(), ()], 1)
    target = np.array([[0, 1]])
    for control in (None, target):
        new = o.family_repair(rows, [(), ()], [0, 0], table, control)
        assert new == wanted
        o.verify(rows, new, [0, 0], family=True)
    assert o.family_repair(rows, [(), ()], [0, 0], table, np.array([[1, 0]])) == rows
    assert o.family_repair(rows, [(), ()], [0, 1], table, None) == rows
    incomplete = o.catalog([wanted[0]], [()], 1)
    assert o.family_repair(rows, [(), ()], [0, 0], incomplete, None) == rows
    with pytest.raises(AssertionError):
        o.verify(rows, [(0, 5), (6, 25, 27)], [0, 0], family=True)


def test_capacity_fallback_interleaves_eligible_templates_in_random_order():
    population = [(5,)]*40
    table = o.resources_catalog(population, [(3, 0)]*40, [(1, 0)]*20+[(0, 0)]*20, [(2, 0)], 8)
    selected, _ = o.assign([(5,)]*12, [(2, 0)]*12, table)
    assert selected.min() < 20 <= selected.max()



def test_audit_catches_wrong_cell_and_changed_work_status_even_at_same_size():
    members = pd.DataFrame(dict(slot=[0, 0, 1], rank=[0, 1, 0], target_code=[1, 25, 6]))
    cells = np.array([0, 1])
    q, summary = o.recount(members, cells, 2)
    assert summary[:, 26].tolist() == [1, 0]
    with pytest.raises(AssertionError):
        o.recount(members, cells[::-1], 2, (q, summary))
    members.loc[1, "target_code"] = 5
    with pytest.raises(AssertionError):
        o.recount(members, cells, 2, (q, summary))



def test_check_grid_rejects_moved_counts_with_identical_city_totals():
    pytest.importorskip("numba")  # variant_o_pilot imports tools.variant_n, which needs it
    from tools.variant_o_pilot import check_grid, AGE, SIZES
    frame = pd.DataFrame(np.zeros((2, 26)), columns=AGE+SIZES)
    frame.loc[0, ["M0", "size1"]] = 1
    check_grid(frame.copy(), frame)
    with pytest.raises(AssertionError):
        check_grid(frame.iloc[::-1].reset_index(drop=True), frame)


def test_distribution_error_is_half_the_absolute_gap_and_rejects_missing_values():
    pytest.importorskip("numba")  # variant_o_pilot imports tools.variant_n, which needs it
    from tools.variant_o_pilot import distance
    assert distance([50, 30, 20], [40, 35, 25]) == pytest.approx(10.)
    with pytest.raises(ValueError):
        distance([40, 35, 0], [40, 35, 25])


def test_training_weights_already_count_valid_responses_and_exclude_braunschweig(tmp_path):
    folder = tmp_path / "srv"
    folder.mkdir()
    pd.DataFrame(dict(level=["kreis"]*3, code=["03101", "03102", "03103"],
                      n_weighted=[100, 25, 75], share_trips_invalid=[0, .5, 0],
                      trips_0=[0, 1, 0], trips_1_2=[0, 0, 1],
                      trips_3_4=[0, 0, 0], trips_5plus=[1, 0, 0])).to_csv(
                          folder / "srv2023_trip_classes_by_kreis.csv", index=False)
    train, city = o.survey(tmp_path)
    np.testing.assert_allclose(train, [.25, .75, 0., 0.])
    np.testing.assert_array_equal(city, [0, 0, 0, 1])


FAMILY_SUFFIX = "Typ_der_Kernfamilie_nach_Kindern_{}-Gitter"


def family_level(level, keys, parent, couples, mothers, total):
    """One census table of the family topic. Every category not named stays blank."""
    from cleancensus.topics import build_new_topic_specs
    spec = build_new_topic_specs("100m", names=["Fam_TypNachKindern"])[0]
    fields = [c.replace("_100m-", f"_{level}-") for c in spec.child_cat_cols]
    frame = pd.DataFrame(np.nan, index=range(len(keys)), columns=fields)
    frame.insert(0, f"GITTER_ID_{level}", keys)
    if parent is not None:
        frame.insert(1, *parent)
    frame["Ehep_mind_1Kind_unter18_"+FAMILY_SUFFIX.format(level)] = couples
    frame["Mutter_mind_1Kind_unter18_"+FAMILY_SUFFIX.format(level)] = mothers
    frame["Insgesamt_Familie_"+FAMILY_SUFFIX.format(level)] = total
    return frame


def family_inputs(folder, monkeypatch):
    pytest.importorskip("numba")  # variant_o_pilot imports tools.variant_n, which needs it
    from tools import joint_pilot, variant_o_pilot
    for module in (joint_pilot, variant_o_pilot):
        monkeypatch.setattr(module, "TARGET", folder)
    top = family_level("10km", ["T"], None, [20.], [5.], [25.])
    middle = family_level("1km", ["K"], ("GITTER_ID_10km", ["T"]), [20.], [5.], [25.])
    # The mothers of the second cell and all families of the third one are suppressed.
    fine = family_level("100m", list("abc"), None, [10., 8., np.nan], [3., np.nan, np.nan], [13., 9., 3.])
    for level, frame in (("10km", top), ("1km", middle), ("100m", fine)):
        frame.to_parquet(folder / f"raw_{level}.parquet", index=False)
    cells = fine.fillna(0)
    cells.insert(1, "GITTER_ID_1km", "K")
    cells.to_parquet(folder / "cells.parquet", index=False)
    pd.DataFrame({"GITTER_ID_1km": ["K"], "GITTER_ID_10km": ["T"]}).to_parquet(
        folder / "parents.parquet", index=False)
    return variant_o_pilot


def test_family_targets_fill_suppressed_cells_from_the_higher_grid_levels(tmp_path, monkeypatch):
    pilot = family_inputs(tmp_path, monkeypatch)
    result = pilot.family_targets(list("abc"))
    # Reading the dashes as zero would give 3 and 18.
    np.testing.assert_allclose(result[["single", "multiple"]].sum(), [5., 20.], rtol=1e-6)
    np.testing.assert_allclose(result.sum(axis=1), [13., 9., 3.], rtol=1e-4)
    assert result.index.tolist() == list("abc")


def test_family_targets_reject_a_topic_without_harmonised_total(tmp_path, monkeypatch):
    pilot = family_inputs(tmp_path, monkeypatch)
    raw = pd.read_parquet(tmp_path / "cells.parquet")
    with pytest.raises(ValueError, match="not harmonised"):
        pilot.check_harmonised(raw)
    raw["Insgesamt_Familie_"+FAMILY_SUFFIX.format("100m")+"_adj"] = [13., 9., 3.]
    with pytest.raises(ValueError, match="not harmonised"):
        pilot.check_harmonised(raw)
