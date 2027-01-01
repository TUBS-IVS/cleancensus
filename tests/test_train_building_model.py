"""The training step against numerical gradients, and a small training run from files to a model that can be read again."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("numba", reason="the training needs numba, the use of the trained nets does not")
from cleancensus.estimation import buildings as b  # noqa: E402
from tools import train_building_model as t  # noqa: E402


def test_gradients_match_numerical_differences():
    rng = np.random.default_rng(0)
    n = 30
    first = np.append(0, rng.integers(0, 5, n).cumsum())
    house, cell = rng.normal(size=(first[-1], 4)).astype(np.float32), rng.normal(size=(n, 6)).astype(np.float32)
    wanted, rows = rng.poisson(4, n).astype(np.float32), np.arange(n)
    w = dict(Wb=rng.normal(0, .5, (4, 7)), Wc=rng.normal(0, .5, (6, 7)), b1=np.zeros(7), W2=rng.normal(0, .5, (7, 5)), b2=np.zeros(5),
             w3=rng.normal(0, .3, 5), b3=np.full(1, .5))
    w = {k: v.astype(np.float32) for k, v in w.items()}

    def loss():
        d = {k: v.astype(float) for k, v in w.items()}
        x = np.maximum(house @ d["Wb"] + np.repeat(cell @ d["Wc"] + d["b1"], np.diff(first), axis=0), 0)
        each = np.exp(np.maximum(x @ d["W2"] + d["b2"], 0) @ d["w3"] + d["b3"])
        total = np.bincount(np.repeat(rows, np.diff(first)), each, minlength=n)
        some = total > 0
        return (total[some] - wanted[some] * np.log(total[some])).sum() / n

    *gradients, _ = t.step(house, cell, first, rows, wanted, *(w[k] for k in t.NAMES), 3)
    for name, gradient in zip(t.NAMES, gradients):
        at = np.unravel_index(np.abs(gradient.sum(0)).argmax(), w[name].shape)
        kept, e = w[name][at], 2e-4
        w[name][at] = kept + e
        high = loss()
        w[name][at] = kept - e
        low = loss()
        w[name][at] = kept
        assert gradient.sum(0)[at] == pytest.approx((high - low) / (2 * e), rel=.01, abs=1e-3), name


def town(folder, monkeypatch, epochs):
    """Files of an invented town of 500 cells with two buildings each. Small nets, so that the training takes seconds."""
    rng = np.random.default_rng(1)
    for name, value in (("HIDDEN", (12, 8)), ("EPOCHS", epochs), ("BATCH", 50), ("SEEDS", 2)):
        monkeypatch.setattr(t, name, value)
    x, y = (v.ravel() * 100 + 50 for v in np.meshgrid(np.arange(25), np.arange(20)))
    n = 2 * len(x)
    area = rng.choice([30., 100., 400.], n)
    houses = pd.DataFrame(dict(oid=np.arange(n), x=np.tile(x, 2), y=np.tile(y, 2), footprint_m2=area, perimeter_m=4 * np.sqrt(area), levels=np.nan,
                               height=np.nan, use=1, addressed=True, kind=1, flats=np.nan, poi=0))
    lives = np.where(area >= 40, area / 50, 0)
    key = b.cell_key(houses.x, houses.y)
    cells = pd.DataFrame({"key": np.unique(key), "address_points": 2, **dict.fromkeys(b.LAND_USE, 0.)})
    census = pd.Series(lives).groupby(key).sum().rename_axis("key").reset_index(name="residents").assign(part=0)
    houses.to_parquet(folder / "a-buildings.parquet")
    cells.to_parquet(folder / "a-cells.parquet")
    census.to_parquet(folder / "census.parquet")
    return houses, cells, census, lives, key


def test_populated_cells_without_a_building_count_as_errors(tmp_path, monkeypatch, capsys):
    *_, census, _, key = town(tmp_path, monkeypatch, epochs=2)
    absent = pd.DataFrame({"key": [b.cell_key(4050, 50), b.cell_key(4150, 50), b.cell_key(25050, 50)], "residents": [60., 0., 500.], "part": 0})
    pd.concat([census, absent]).assign(part=lambda d: d.key % 5).to_parquet(tmp_path / "census.parquet")
    *_, lost, keys, _ = t.read(tmp_path)
    assert lost.residents.to_dict() == {absent.key[0]: 60.}               # the last one lies in a block of 10 km without any building
    assert "500 residents in blocks without any building are left out" in capsys.readouterr().out
    estimate, residents = np.full(len(keys), 2.), np.full(len(keys), 2.)
    assert t.errors(keys, residents, estimate)["per km2"] == 0
    everybody = t.errors(np.append(keys, lost.index), np.append(residents, lost.residents), np.append(estimate, 0.))
    assert everybody["per cell"] == pytest.approx(100 * 2 * 60 / (residents.sum() + 60), abs=.01)   # missing there, too many elsewhere
    monkeypatch.setattr("sys.argv", ["train", "test", str(tmp_path), "--threads", "2"])
    t.main()
    said = [line for line in capsys.readouterr().out.splitlines() if line.startswith("part")]
    assert len(said) == 10 and sum("every populated cell" in line for line in said) == 5


def test_a_model_trained_from_files_can_be_read_and_used(tmp_path, monkeypatch):
    houses, cells, _, lives, key = town(tmp_path, monkeypatch, epochs=40)
    area = houses.footprint_m2.to_numpy()
    monkeypatch.setattr("sys.argv", ["train", "final", str(tmp_path), str(tmp_path / "model.npz"), "--threads", "2"])
    t.main()
    model = b.Model(tmp_path / "model.npz")
    found = model.residents(houses, cells.set_index("key")[b.LAND_USE], cells.set_index("key").address_points)
    assert len(model.nets) == 2 and model.about["buildings"] == int((area >= b.LEAST_AREA).sum())
    # Only the sum of a cell is known to the training. Who lives in which of its buildings follows from cells that hold other buildings.
    by_cell = pd.Series(found).groupby(key).sum() - pd.Series(lives).groupby(key).sum()
    assert by_cell.abs().mean() < .5
    assert found[area == 400].mean() > 2 * found[area == 100].mean() > 2 * found[area == 30].mean()
