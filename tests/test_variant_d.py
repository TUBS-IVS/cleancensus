import numpy as np
import pandas as pd
import pytest


def test_controls_only_adjust_selected_rows_and_their_parents():
    from tools.variant_d import adjust_controls

    data = pd.DataFrame({"n": [2, 0, 7], "age": [5, 3, 10], "s1": [0, 0, 4], "s2": [2, 0, 3],
                         "b1": [1, 0, 2], "b2": [1, 0, 5], "other": [5, 0, 4]},
                        index=["a", "b", "c"])
    km = data.sum().to_frame("P").T
    targets = pd.DataFrame({"parent": ["P", "P"], "quota": [0, 2], "age": [3., 5.1],
                            "s1": [0., 1.], "s2": [0., 3.], "b1": [0., 0.], "b2": [0., 0.]},
                           index=["b", "a"])
    geo = pd.Series("P", index=data.index)
    def adjust(t):
        return adjust_controls(data, km, geo, t, ["age"], ["s1", "s2"], ["b1", "b2"])
    x, y = adjust(targets)
    np.testing.assert_allclose(x.loc["a"], [2, 5.1, .5, 1.5, 1, 1, 5])
    np.testing.assert_allclose(x.loc["b"], 0)
    np.testing.assert_allclose(x.loc["c"], data.loc["c"])
    np.testing.assert_allclose(y.loc["P"], x.sum())
    assert data.loc["b", "age"] == 3
    with pytest.raises(ValueError):
        adjust(targets.assign(parent="Z"))
    with pytest.raises(ValueError):
        adjust(targets.assign(quota=2))
    with pytest.raises(ValueError):
        adjust(targets.assign(s1=-1))


def test_inputs_are_bound_to_actual_archive():
    from tools.joint_pilot import ROOT
    from tools.variant_d import process_inputs
    if not (ROOT / "combined/cells.parquet").exists():
        pytest.skip("Braunschweig pilot input is unavailable")
    x = process_inputs()
    assert len(x) == 5132 and x.index.is_unique
    assert x.quota.sum() == 136610
    assert x.batch.nunique() == 19
    assert x.loc[x.quota.eq(0), "persons"].sum() == pytest.approx(3126.1795125)


def test_remote_code_compiles_without_cli():
    from tools.variant_d import remote_code
    script = remote_code(b"test", None, 1, True)
    compile(script, "<remote>", "exec")
    assert "def main()" not in script



def test_prepare_uses_ten_employment_columns_even_with_one_row(tmp_path):
    from tools.variant_d import prepare, AGE_COLS, FINE, COARSE

    source = tmp_path / "source"
    data = source / "data"
    data.mkdir(parents=True)
    (source / "configs").mkdir()
    geo = pd.DataFrame({FINE: ["a"], COARSE: ["p"]})
    geo.to_csv(data / "geo_cross_walk.csv", index=False)
    sizes = [f"{i}_Person" for i in range(1, 7)]
    buildings = [f"building_type_{i}" for i in range(3)]
    employment = [f"EMPLOYED_{i}" for i in range(10)]
    for level in (FINE, COARSE):
        fields = ["HH", *AGE_COLS, *sizes, *buildings, *employment]
        frame = pd.DataFrame(1, index=geo[level], columns=fields)
        frame.add_suffix("_" + level).to_csv(data / f"control_totals_{level}.csv")
    part = pd.DataFrame(1., index=["a"], columns=[*sizes, *buildings, *AGE_COLS])
    assert prepare(source, tmp_path / "dest", part.assign(parent="p", quota=1)) == (1, 1, 1)
    result = pd.read_csv(tmp_path / "dest/data/control_totals_ZENSUS100m.csv")
    assert result.filter(regex="^[1-6]_Person").sum(axis=1).item() == pytest.approx(1)
