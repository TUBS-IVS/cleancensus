import json

import pandas as pd
import pytest

from cleancensus.estimation.controls import load_controls


@pytest.fixture
def source(tmp_path):
    (tmp_path / "sources.json").write_text(json.dumps({"reference_date": "2025-12-31"}))
    keys = dict(ars="031010000000", ags="03101000")
    pd.DataFrame([dict(**keys, residents_2025_12_31=252811, male_2025=125171,
                       female_2025=127640, residential_buildings_2025=44108,
                       dwellings_2025=146216)]).to_csv(tmp_path / "municipalities.csv", index=False)
    bounds = [0, 3, 6, 10, 15, 18, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 75]
    male, female = [7000] * 16 + [13171], [0] + [8000] * 15 + [7640]
    rows = pd.DataFrame(dict(**keys, source_key="03101", age_min_inclusive=bounds,
                             age_max_exclusive=bounds[1:] + [None], male_2025=male,
                             female_2025=female, residents_2025=[m + f for m, f in zip(male, female)],
                             female_derived_from_total=[True] + [False] * 16))
    rows.to_csv(tmp_path / "age_sex.csv", index=False)
    return tmp_path, rows


def test_year_and_keys(source):
    folder, _ = source
    city = load_controls(folder, 2025)
    assert city.ars.unique().tolist() == ["031010000000"]
    assert city.ags.unique().tolist() == ["03101000"]
    assert len(city) == 34
    assert city.residents.sum() == 252811
    assert city.residents.dtype.kind in "iu"
    assert city.loc[city.derived, ["sex", "residents"]].values.tolist() == [["female", 0]]
    with pytest.raises(ValueError):
        load_controls(folder, 2024)


@pytest.mark.parametrize("change", ["duplicate", "missing", "key", "ars", "age", "sum", "fraction"])
def test_invalid_controls(source, change):
    folder, rows = source
    if change == "duplicate":
        rows = pd.concat([rows, rows.iloc[:1]])
    elif change == "missing":
        rows = rows.iloc[:-1]
    elif change == "key":
        rows.loc[0, "source_key"] = "3101"
    elif change == "ars":
        rows.loc[1, "ars"] = "031010000001"
    elif change == "age":
        rows.loc[16, "age_max_exclusive"] = 100
    elif change == "sum":
        rows.loc[0, ["residents_2025", "male_2025"]] += 1
    else:
        rows["female_2025"] = rows.female_2025 + 0.1
    rows.to_csv(folder / "age_sex.csv", index=False)
    with pytest.raises(ValueError):
        load_controls(folder, 2025)
