import numpy as np
import pandas as pd
import pytest


def test_separate_people_only_at_zero_households():
    from tools.variant_d_evaluate import residual_people, AGE
    ref = pd.DataFrame(0., index=list("abcde"), columns=AGE)
    ref["M0"] = [1.4, .45, 2.2, 0., 4.]
    ref["F8"] = [1.2, 1.2, 1.3, 0., 7.]
    ref["persons"] = ref[AGE].sum(axis=1)
    ref["households"] = [0, 0, 0, 0, 1]
    result = residual_people(ref)
    assert result.persons.sum() == 8
    assert (result.loc[["d", "e"]] == 0).all().all()
    assert (result[AGE].sum(axis=1) == result.persons).all()
    assert result[AGE].mask(ref[AGE].gt(0), 0).sum().sum() == 0
    assert (result.loc[:"c", "persons"].sub(ref.loc[:"c", "persons"]).abs() < 1).all()
    assert (result[AGE].sum().sub(ref.loc[:"c", AGE].sum()).abs() < 1).all()
    pd.testing.assert_frame_equal(result, residual_people(ref.iloc[::-1]).loc[ref.index])
    with pytest.raises(ValueError):
        residual_people(ref.assign(persons=1))


def test_overlay_never_counts_a_person_twice():
    from tools.variant_d_evaluate import add_residual, AGE
    hh = pd.DataFrame(0., index=["A", "B"], columns=["persons", "households", *AGE])
    hh.loc["A", ["persons", "households", "M0"]] = 1
    rest = hh.drop(columns="households").iloc[::-1].copy()
    with pytest.raises(ValueError):
        add_residual(hh, rest)
    rest.index = ["A", "B"]
    filled = add_residual(hh, rest)
    assert filled.persons.sum() == 2 and filled.households.sum() == 1
    assert hh.persons.sum() == 1
    with pytest.raises(ValueError):
        add_residual(hh, rest.iloc[:1])


def test_exchange_preserves_entire_donors_in_each_square():
    from tools.variant_d_evaluate import placement, FEATURES
    ref = pd.DataFrame(0., index=list("abc"), columns=FEATURES)
    ref["parent"] = ["X", "X", "Y"]
    ref["persons"] = [1., 4., 7.]
    households = ref[FEATURES].copy().assign(persons=[4, 1, 7], vehicles=[3, 0, 2])
    chosen = placement(ref, households, 1234)
    assert chosen.tolist() == [1, 0, 2]
    assert households.iloc[chosen].vehicles.tolist() == [0, 3, 2]
    with pytest.raises(ValueError):
        placement(ref, households.rename(index={"c": "z"}), 1234)


def test_mobility_repeated_donors_and_boundaries():
    from tools.variant_d_evaluate import mobility, CARS, BIKES, EMPLOYED
    hh = pd.DataFrame({"H_ID": [2, 1], "number_of_cars": [7, 0], "number_of_bicycles": [3, 5]})
    people = pd.DataFrame({"H_ID": [2, 1, 1, 2], "HP_ALTER": [15, 16, 60, 35],
                           "HP_SEX": [1, 1, 2, 2], "P_TAET": [1, 8, 1, 7]})
    result = mobility(hh, people)
    assert result.loc[2, EMPLOYED].sum() == 0
    assert result.loc[1, [EMPLOYED[0], EMPLOYED[-1]]].tolist() == [1, 1]
    assert result.loc[[2, 1, 2], CARS].sum().tolist() == [1, 0, 0, 2]
    assert result.loc[1, BIKES[-1]] == 1
    with pytest.raises(ValueError):
        mobility(hh.assign(number_of_cars=-1), people)


def test_validate_expansion_does_not_hide_unfilled_quotas():
    from tools.variant_d_evaluate import validate_expansion
    ref = pd.DataFrame({"parent": ["P", "P"], "quota": [2, 1]}, index=list("ab"))
    rows = pd.DataFrame({"ZENSUS1km": ["P"]*3, "ZENSUS100m": list("aab"),
                         "household_id": [12, 14, 16]})
    validate_expansion(ref, rows)
    with pytest.raises(ValueError, match="quota"):
        validate_expansion(ref, rows.iloc[:2])
    with pytest.raises(ValueError, match="parent"):
        validate_expansion(ref, rows.assign(ZENSUS1km="X"))



def test_remote_evaluation_is_self_contained():
    from tools.variant_d_evaluate import scoring_script
    script = scoring_script(b"new", b"old", "cleancensus-d-example", 1234)
    module = {}
    exec(script.split("\nserver_score(", 1)[0], module)
    assert "placement" in module and "server_score" in module
    assert "from tools" not in script
    compile(script, "<remote>", "exec")


def test_separate_population_can_be_exported_without_household_ids():
    from tools.variant_d_evaluate import people_table, AGE
    counts = pd.DataFrame(0, index=["a", "b"], columns=AGE)
    counts.loc["a", "M9"] = 2
    counts.loc["a", "F0"] = 1
    counts["persons"] = counts.sum(axis=1)
    result = people_table(counts)
    assert len(result) == 3 and result.person_id.is_unique
    assert set(result.GITTER_ID_100m) == {"a"}
    assert sorted(result.age_group) == [0, 9, 9]
    assert set(result.sex) == {"M", "F"}
    assert "household_id" not in result



def test_changed_donor_files_rejected(tmp_path):
    from tools.variant_d_evaluate import verify_donors
    for name in ("source", "trial"):
        data = tmp_path / name
        data.mkdir()
        for filename in ("seed_persons.csv", "seed_households.csv"):
            (data / filename).write_text("unchanged")
    verify_donors(tmp_path / "source", tmp_path / "trial")
    (tmp_path / "trial/seed_persons.csv").write_text("changed")
    with pytest.raises(ValueError, match="seed_persons"):
        verify_donors(tmp_path / "source", tmp_path / "trial")


def test_input_fingerprint_includes_targets_and_reference():
    from tools.variant_d_evaluate import fingerprint
    assert len({fingerprint(a, b) for a, b in [(b"one", b"two"), (b"onet", b"wo"),
                                               (b"two", b"two"), (b"one", b"three")]}) == 4


def test_c_controls_checked_per_cell():
    from tools.variant_d_evaluate import check_quota
    values = pd.DataFrame({"households": [1., 2.]}, index=["a", "b"])
    check_quota(values, pd.Series([2, 1], index=["b", "a"]))
    with pytest.raises(ValueError, match="quota"):
        check_quota(values, pd.Series([1, 2], index=["b", "a"]))


def test_mobility_references_are_labeled():
    from tools.variant_d_evaluate import mobility_metrics, CARS, BIKES, EMPLOYED
    frame = pd.DataFrame(1, index=["a"], columns=CARS+BIKES+EMPLOYED)
    ref = pd.DataFrame({"parent": ["P"]}, index=["a"])
    report = mobility_metrics({"D": frame}, frame, ref)
    assert report.reference.eq("archived_integer_controls").all()



def test_protected_exchange_never_moves_employment_between_cells():
    from tools.variant_d_evaluate import placement, FEATURES, EMPLOYED
    ref = pd.DataFrame(0., index=list("abc"), columns=FEATURES)
    ref["parent"] = "P"
    ref["persons"] = [5., 1., 3.]
    assigned = ref[FEATURES].copy().assign(persons=[1, 3, 5])
    assigned[EMPLOYED] = 0
    assigned.loc["b", EMPLOYED[0]] = 1
    selected = placement(ref, assigned, 1234, protect=True)
    assert selected.tolist() == [2, 1, 0]
    np.testing.assert_array_equal(assigned.iloc[selected][EMPLOYED], assigned[EMPLOYED])
