import hashlib
import json
from io import BytesIO
from pathlib import Path
from urllib import request
from urllib.parse import urlsplit

import pandas as pd
import pytest
from openpyxl import Workbook

from cleancensus.estimation.annual import prepare_year


DISTRICTS = ("03101", "03102", "03103", "03151", "03153", "03154", "03157", "03158")
BOUNDS = (0, 3, 6, 10, 15, 18, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 75)


def _keys(district):
    if district in DISTRICTS[:3]:
        return district + "0000000", district + "000", district
    return district + "5401001", district + "001", district + "001"


@pytest.fixture
def local(tmp_path):
    cities, ages = [], []
    for district in DISTRICTS:
        ars, ags, key = _keys(district)
        cities.append(dict(ars=ars, ags=ags, residents_2025_12_31=51, male_2025=34,
                           female_2025=17, residential_buildings_2025=6, dwellings_2025=21))
        for lower, upper in zip(BOUNDS, (*BOUNDS[1:], "")):
            ages.append(dict(ars=ars, ags=ags, source_key=key, age_min_inclusive=lower,
                             age_max_exclusive=upper, residents_2025=3, male_2025=2,
                             female_2025=1, female_derived_from_total=False))
    pd.DataFrame(cities).to_csv(tmp_path / "municipalities.csv", index=False)
    pd.DataFrame(ages).to_csv(tmp_path / "age_sex.csv", index=False)
    (tmp_path / "sources.json").write_text(json.dumps({"reference_date": "2025-12-31"}))
    return tmp_path


def test_year_replay(local, monkeypatch):
    monkeypatch.delattr(request, "urlopen")
    folder = prepare_year(local, 2025, "zgb")
    assert folder == local
    first = pd.read_csv(folder / "age_sex.csv", dtype=str)
    repeat = pd.read_csv(prepare_year(local, 2025, "zgb") / "age_sex.csv", dtype=str)
    assert first.equals(repeat)
    assert first.ars.iloc[0] == "031010000000"
    assert len(first) == 8 * 17


def test_missing_year(local, monkeypatch):
    old = b"Tabelle: 12411-02-03-5\n31.12.2025;03101;City;unter 3 Jahre;3;2;1\n"
    monkeypatch.setattr(request, "urlopen", lambda url, timeout: BytesIO(old))
    with pytest.raises(ValueError, match="2026"):
        prepare_year(local, 2026, "zgb")
    assert not list((local / "annual").rglob("sources.json"))


def test_invalid_local_controls_are_not_reused(local):
    ages = local / "age_sex.csv"
    frame = pd.read_csv(ages, dtype=str)
    frame.iloc[1:].to_csv(ages, index=False)
    with pytest.raises(ValueError, match="age"):
        prepare_year(local, 2025, "zgb")


def test_unknown_region(local):
    with pytest.raises(ValueError, match="region"):
        prepare_year(local, 2025, "other")


def _tables(*, territory="31.12.2025", excluded_total=0, national=False):
    book = Workbook()
    sheet = book.active
    sheet.title = "Onlineprodukt_Gemeinden31122025"
    sheet.append(["Gemeinden in Deutschland am 31.12.2025 (Jahr)"])
    sheet.append([])
    sheet.append(["Satzart", "Textkennzeichen", "Amtlicher Regionalschlüssel (ARS)", *[None] * 6,
                  "Bevölkerung auf Grundlage des Zensus 2022"])
    sheet.append([None, None, "Land", "RB", "Kreis", "VB", "Gem", None, None,
                  "insgesamt", "männlich", "weiblich"])
    sheet.append([None, None, f"Gebietsstand am {territory} (Jahr)", *[None] * 6,
                  "31.12.2025 (Jahr)"])
    sheet.append([])
    sheet.append(["60", "66", "03", "1", "51", "9501", "501", "Giebel", 1,
                  excluded_total, excluded_total, 0])
    ages = ["Tabelle: 12411-02-03-5", ";;;;Insgesamt;männlich;weiblich"]
    housing = ["Tabelle: 31231-02-01-5",
               ";;;Wohngebäude;;;;;;Wohnungen in Wohn- und Nichtwohngebäuden",
               ";;;Insgesamt;;;;;;Insgesamt"]
    labels = ["unter 3 Jahre", *[f"{a} bis unter {b} Jahre" for a, b in zip(BOUNDS[1:], BOUNDS[2:])],
              "75 Jahre und mehr"]
    districts = [f"{state:02}000" for state in range(1, 17)] if national else DISTRICTS
    for district in districts:
        ars, _, key = _keys(district) if not national else (district + "0000000", None, district)
        sheet.append(["60", "61" if district == key else "64", ars[:2], ars[2], ars[3:5],
                      ars[5:9], ars[9:], "Stadt", 1, 50, 34, 16])
        if district in ("02000", "11000"):
            key = district = district[:2]
        housing.append(f"31.12.2025;{key};Stadt;6;;;;;;21;;;;;;;;")
        for area in dict.fromkeys((district, key)):
            for label in labels:
                counts = "2;2;-" if label == "unter 3 Jahre" else "3;2;1"
                ages.append(f"31.12.2025;{area};Stadt;{label};{counts}")
            ages.append(f"31.12.2025;{area};Stadt;Insgesamt;50;34;16")
    if national:
        for label in labels:
            counts = "32;32;-" if label == "unter 3 Jahre" else "48;32;16"
            ages.append(f"31.12.2025;DG;Deutschland;{label};{counts}")
    stream = BytesIO()
    book.save(stream)
    return {
        "31122025_Auszug_GV.xlsx": stream.getvalue(),
        "12411-02-03-5_00.csv": "\n".join(ages).encode("latin-1"),
        "31231-02-01-5_00.csv": "\n".join(housing).encode("latin-1"),
    }


def test_download_and_offline_replay(tmp_path, monkeypatch):
    files = _tables()
    monkeypatch.setattr(request, "urlopen",
                        lambda url, timeout: BytesIO(files[Path(urlsplit(url).path).name]))
    folder = prepare_year(tmp_path, 2025, "zgb")
    assert folder.is_relative_to(tmp_path / "annual")
    sources = json.loads((folder / "sources.json").read_text(encoding="utf-8"))
    assert sources["reference_date"] == "2025-12-31"
    assert {meta["sha256"] for meta in sources["inputs"].values()} == {
        hashlib.sha256(data).hexdigest() for data in files.values()
    }
    municipalities = pd.read_csv(folder / "municipalities.csv", dtype={"ars": str})
    assert set(municipalities.ars) == {_keys(k)[0] for k in DISTRICTS}
    assert municipalities.residents_2025_12_31.sum() == 400
    assert municipalities.dwellings_2025.sum() == 168
    assert sources["uninhabited_ars"] == ["031519501501"]
    detail = pd.read_csv(folder / "age_sex.csv", dtype={"source_key": str})
    assert detail.loc[detail.female_derived_from_total, "female_2025"].tolist() == [0] * 8
    assert detail.source_key.iloc[0] == "03101"
    monkeypatch.delattr(request, "urlopen")
    assert prepare_year(tmp_path, 2025, "zgb") == folder
    with (folder / "age_sex.csv").open("a") as out:
        out.write("\n")
    with pytest.raises(ValueError, match="checksum"):
        prepare_year(tmp_path, 2025, "zgb")


def _write_raw(root, **kwargs):
    raw = root / "annual" / "raw" / "2025"
    raw.mkdir(parents=True)
    for name, data in _tables(**kwargs).items():
        (raw / name).write_bytes(data)
    return raw


@pytest.mark.parametrize(("change", "error"), [
    ("district", "03151"),
    ("territory", "territory.*2025"),
    ("housing", "31231.*2025"),
    ("uninhabited", "031519501501"),
])
def test_reject_inconsistent_official_data(tmp_path, change, error):
    raw = _write_raw(tmp_path, territory="31.12.2024" if change == "territory" else "31.12.2025",
                     excluded_total=int(change == "uninhabited"))
    if change == "district":
        path = raw / "12411-02-03-5_00.csv"
        path.write_bytes(path.read_bytes().replace(b"03151;Stadt;unter 3 Jahre;2;2;-",
                                                  b"03151;Stadt;unter 3 Jahre;3;2;1"))
    if change == "housing":
        path = raw / "31231-02-01-5_00.csv"
        path.write_bytes(path.read_bytes().replace(b"31.12.2025", b"31.12.2024"))
    with pytest.raises(ValueError, match=error):
        prepare_year(tmp_path, 2025, "zgb")
    assert not list(tmp_path.rglob("sources.json"))


def test_changed_input_creates_new_snapshot(tmp_path):
    raw = _write_raw(tmp_path)
    first = prepare_year(tmp_path, 2025, "zgb")
    path = raw / "31231-02-01-5_00.csv"
    path.write_bytes(path.read_bytes().replace(b";21;", b";22;"))
    second = prepare_year(tmp_path, 2025, "zgb")
    assert first != second
    assert pd.read_csv(first / "municipalities.csv").dwellings_2025.sum() == 168
    assert pd.read_csv(second / "municipalities.csv").dwellings_2025.sum() == 176


def test_national_request_uses_state_rows_once_and_skips_local_zgb(local):
    _write_raw(local, national=True)
    folder = prepare_year(local, 2025, "de")
    data = pd.read_csv(folder / "age_sex.csv", dtype=str)
    assert len(data) == 16 * 17
    assert data.residents_2025.astype(int).sum() == 800
    assert set(data.loc[data.ags.isin(["02000000", "11000000"]), "source_key"]) == {"02000", "11000"}


def test_missing_headings_are_not_guessed(tmp_path):
    path = _write_raw(tmp_path) / "12411-02-03-5_00.csv"
    path.write_bytes(path.read_bytes().replace(";;;;Insgesamt;männlich;weiblich\n".encode("latin-1"), b""))
    with pytest.raises(ValueError, match="headings"):
        prepare_year(tmp_path, 2025, "zgb")


def test_replay_checks_origin(tmp_path):
    _write_raw(tmp_path)
    manifest = prepare_year(tmp_path, 2025, "zgb") / "sources.json"
    sources = json.loads(manifest.read_text(encoding="utf-8"))
    sources["inputs"] = {}
    manifest.write_text(json.dumps(sources), encoding="utf-8")
    with pytest.raises(ValueError, match="inputs"):
        prepare_year(tmp_path, 2025, "zgb")


def test_prior_geography_does_not_change_requested_year(tmp_path):
    root = tmp_path / "source"
    _write_raw(root)
    audit = tmp_path / "S01" / "universe_audit.csv"
    audit.parent.mkdir()
    audit.write_text("ars,groups,sex,complete,date,total\n031519990001,0,all,True,2022-05-15,33\n")
    folder = prepare_year(root, 2025, "zgb")
    data = pd.read_csv(folder / "municipalities.csv", dtype=str)
    assert data.residents_2025_12_31.astype(int).sum() == 400
    assert data.change.isna().all()
    sources = json.loads((folder / "sources.json").read_text(encoding="utf-8"))
    assert sources["baseline_comparison"] == "unavailable_ars_changed"
