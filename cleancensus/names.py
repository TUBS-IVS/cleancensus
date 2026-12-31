"""Single source of truth for cleancensus artifact file names.

Public output schema is FIXED: ``zensus2022_grid_{level}_de_{tag}.parquet``. A finished release names its files after
itself instead, e.g. ``cleancensus_2022_100m.parquet`` (tags that start with ``RELEASE``).
work_dir intermediates use a stage-numbered scheme (``NN_<stage>_<level>.parquet``).
Every renamed file keeps a legacy alias so existing artifacts, gate references and
downstream consumers still resolve — callers read "new name first, then aliases" via
:func:`resolve`.
"""
from __future__ import annotations

from pathlib import Path

# canonical level spellings
LEVELS = ("10km", "1km", "100m")
RELEASE = "cleancensus_"


_INT_LEVEL = {10: "10km", 1: "1km", 100: "100m"}


def _lvl(level) -> str:
    """Normalise a level to '10km'/'1km'/'100m'.

    Accepts the canonical strings, the resolution strings ('1000m'/'10000m'), or the
    integer shorthands 10->10km, 1->1km, 100->100m.
    """
    if isinstance(level, bool):  # guard: bool is an int subclass
        raise ValueError(f"unknown level {level!r}; expected one of {LEVELS}")
    if isinstance(level, int):
        if level not in _INT_LEVEL:
            raise ValueError(f"unknown level {level!r}; expected one of {LEVELS}")
        return _INT_LEVEL[level]
    s = {"1000m": "1km", "10000m": "10km"}.get(str(level), str(level))
    if s not in LEVELS:
        raise ValueError(f"unknown level {level!r}; expected one of {LEVELS}")
    return s


def _file(tag: str, release: str, other: str, ending: str, subset: bool = False) -> str:
    """``<tag>_<release>.<ending>`` for a finished release, ``<other>.<ending>`` for every other run."""
    stem = f"{tag}_{release}" if tag.startswith(RELEASE) else other
    return f"{stem}{'_SUBSET' if subset else ''}.{ending}"


def canonical_input(level) -> str:
    """Canonical prepared-input filename for a level."""
    return f"zensus2022_grid_{_lvl(level)}_de_prepared.parquet"


def conflicts(tag: str, *, subset: bool = False) -> str:
    """Cells whose persons and household sizes contradict each other."""
    return _file(tag, "conflicts", f"person_household_conflicts_{tag}", "parquet", subset)


def consistency(tag: str, *, subset: bool = False) -> str:
    """Report of the accounting rules that hold in the finished cell files."""
    return _file(tag, "consistency", f"consistency_{tag}", "csv", subset)


def manifest(tag: str) -> str:
    """Settings, version, run times and file sizes of a run."""
    return _file(tag, "manifest", f"run_manifest_{tag}", "json")


def output(level, tag: str, *, subset: bool = False) -> str:
    """Final output filename. Schema is fixed; subset gets a ``_SUBSET`` suffix."""
    return _file(tag, _lvl(level), f"zensus2022_grid_{_lvl(level)}_de_{tag}", "parquet", subset)


def denoise_model(tag: str, *, subset: bool = False) -> str:
    """The model of the denoise stage, kept next to the outputs of the run."""
    return _file(tag, "denoise_model", f"denoise_model_{tag}", "npz", subset)


def denoise_report(tag: str, *, subset: bool = False) -> str:
    """The report of the denoise stage, kept next to the outputs of the run."""
    return _file(tag, "denoise_report", f"denoise_report_{tag}", "json", subset)


# work_dir intermediates: NN_<stage>_<level>.parquet
_WORK_NUM = {
    "merge": "01", "totals": "02", "ages": "03", "gemeinde": "04",
    "gender": "05", "topics8": "06", "aggs": "07", "regiostar": "08",
    "denoise": "09",
}


def work(stage: str, level=None) -> str:
    """work_dir intermediate filename for a stage (optionally per level)."""
    num = _WORK_NUM[stage]
    if level is None:
        return f"{num}_{stage}.parquet"
    return f"{num}_{stage}_{_lvl(level)}.parquet"


# historical (notebook-era) names, keyed by the NEW name -> list of old names
_LEGACY: dict[str, list[str]] = {
    "01_merge_10km.parquet":  ["merged_10km_gitter.parquet"],
    "01_merge_1km.parquet":   ["merged_1km_gitter.parquet"],
    "01_merge_100m.parquet":  ["merged_100m_gitter.parquet"],
    "02_totals_10km.parquet": ["totals_10km.parquet"],
    "02_totals_1km.parquet":  ["totals_1km.parquet"],
    "02_totals_100m.parquet": ["totals_100m.parquet"],
    "03_ages_10km.parquet":   ["df10_with_single_years.parquet", "df10_with_single_years.pickle"],
    "03_ages_1km.parquet":    ["df1_with_single_years.parquet", "df1_with_single_years.pickle"],
    "03_ages_100m.parquet":   ["df100_with_single_years.parquet"],
    "04_gemeinde_100m.parquet": ["cells_100m_with_gemeinde.parquet"],
    "05_gender_100m.parquet": ["cells_100m_with_gender_backfilled.parquet"],
    "06_topics8_1km.parquet": ["cells_1km_with_binneds.parquet"],
    "06_topics8_100m.parquet": ["cells_100m_with_gender_backf_binneds_happyorphans.parquet"],
    "07_aggs_100m.parquet":   ["cells_100m_with_gender_backf_binneds_happyorphans_with_aggs.parquet"],
    "08_regiostar_100m.parquet": ["cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet"],
}


def legacy_aliases(new_name: str) -> list[str]:
    """Historical filenames for a current work_dir name (for read-fallback)."""
    return list(_LEGACY.get(new_name, []))


def resolve(dir_path, new_name: str) -> Path:
    """First existing path among [new_name, *legacy_aliases] in dir_path.

    Returns ``dir_path/new_name`` (the path to write) if none exist yet.
    """
    d = Path(dir_path)
    for cand in (new_name, *legacy_aliases(new_name)):
        p = d / cand
        if p.exists():
            return p
    return d / new_name
