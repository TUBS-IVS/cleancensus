"""The README figures must weight ratios by their own base and never drop suppressed cells."""
import numpy as np
import pandas as pd
import pytest

from tools import make_hero_figure as hero


def tenure_cells():
    """Two 1 km bins. The first has one cell of tenants whose quote was suppressed."""
    return pd.DataFrame({
        "GITTER_ID_100m": ["CRS3035RES100mN3000000E4000000", "CRS3035RES100mN3000100E4000000",
                           "CRS3035RES100mN3000000E4001000"],
        "Einwohner_Bevoelkerungszahl_100m-Gitter": [10., 1000., 40.],
        "Eigentuemerquote_Eigentuemerquote_100m-Gitter": [80., np.nan, 50.],
        "EigentuemerHH_Tenure_100m-Gitter": [8., 2., 10.],
        "MieterHH_Tenure_100m-Gitter": [2., 28., 10.],
    })


@pytest.fixture
def hero_images(tmp_path, monkeypatch):
    """Draw the hero figure from a tiny file and collect every grid handed to imshow."""
    grids = []
    imshow = hero.plt.Axes.imshow
    monkeypatch.setattr(hero.plt.Axes, "imshow",
                        lambda ax, grid, **kw: grids.append(grid) or imshow(ax, grid, **kw))
    monkeypatch.setattr(hero, "OUT", tmp_path / "hero.png")
    monkeypatch.setattr(hero, "MAX_MB", 0.)

    def draw(cells):
        cells.to_parquet(tmp_path / "cells.parquet", index=False)
        hero.main(tmp_path / "cells.parquet")
        return grids
    return draw


def test_hero_ownership_counts_households_including_cells_without_a_quote(hero_images):
    grids = hero_images(tenure_cells())
    # 10 of 40 households own their home; the cell with the published quote alone says 80 %.
    np.testing.assert_allclose(grids[1], [[25., 50.]])


def test_hero_fallback_for_large_files_draws_the_same_percent_grid(hero_images):
    grids = hero_images(tenure_cells())
    assert len(grids) == 4
    np.testing.assert_array_equal(grids[3], grids[1])


def test_hero_stops_without_tenure_columns(hero_images):
    cells = tenure_cells().drop(columns=["MieterHH_Tenure_100m-Gitter"])
    with pytest.raises(ValueError, match="derived_tenure"):
        hero_images(cells)
