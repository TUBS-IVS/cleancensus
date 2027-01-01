"""Tags, overlaps and land use of the map reader. Reading an extract itself needs osmium and is not tested here."""

import numpy as np
import pandas as pd
import shapely as sh

from cleancensus.estimation.buildings import LAND_USE, cell_key
from tools import read_osm_buildings as r


def test_numbers_and_uses_are_read_strictly():
    assert [r.number(t, 100) for t in ("3", "2,5", "4 m")] == [3, 2.5, 4]
    assert all(np.isnan(r.number(t, 100)) for t in (None, "", "2-3", "0", "101", "about 3"))
    assert r.use_of({"building": "house"}) == ("house", 1)
    assert r.use_of({"building": "yes"})[1] == -1 and r.use_of({"building": "garage"})[1] == 0
    assert r.use_of({"building": "yes", "building:use": "apartments"}) == ("apartments", 1)
    assert r.use_of({"building": "house", "building:use": "residential;retail"})[1] == -1


def test_building_sites_count_as_residential_land():
    assert r.AREAS["construction"] == r.AREAS["brownfield"] == "residential"
    assert set(r.AREAS.values()) | {"grounds"} == set(LAND_USE)


def test_shared_ground_goes_to_the_building_with_a_known_use():
    frame = pd.DataFrame(dict(oid=[5, 7, 9], use=[-1, 1, 1]))
    shapes = np.array([sh.box(0, 0, 10, 10), sh.box(5, 0, 15, 10), sh.box(6, 1, 7, 2)], dtype=object)
    left, outline = r.without_overlaps(frame, shapes)
    assert dict(zip(left.oid, sh.area(outline))) == {7: 100, 5: 50}  # the small one lies inside number 7 and disappears


def test_the_smallest_area_decides_about_a_point():
    cells = np.array([cell_key([50], [50])[0], cell_key([150], [50])[0]])
    areas = np.array([sh.box(0, 0, 100, 100), sh.box(0, 0, 40, 100), sh.box(500, 500, 600, 600)], dtype=object)
    shares = pd.DataFrame(r.land_shares(cells, areas, np.array([LAND_USE.index(k) for k in ("residential", "industrial", "military")])), columns=LAND_USE)
    assert np.allclose(shares.loc[0, ["residential", "industrial"]].astype(float), [.6, .4]) and np.allclose(shares.loc[1], 0)
