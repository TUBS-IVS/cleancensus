"""Compute the grid of Greater Braunschweig for 31 December 2025.

    python -m cleancensus.estimation.greater_braunschweig INPUTS OUT
    python -m cleancensus.estimation.greater_braunschweig INPUTS CONTROL --without-trend
    python -m cleancensus.estimation.greater_braunschweig.compare OUT REGISTERS.csv CONTROL

The first line makes the grid in about four minutes, the second a control with the household sizes of 2022. The third
compares the districts with registers of 2025, which the estimate itself never reads.
"""
import argparse
import json
import shutil
import time
from pathlib import Path

from cleancensus.config import CLEANCENSUS_2022

from .. import households as h
from . import checks, districts, households, residents
from .inputs import Inputs

YEAR = 2025
STUDY = ("Greater Braunschweig 2025. Residents per building from nets tested on unseen 10 km blocks of Germany, new and lost "
         "homes tied to the official dwellings since census day, ages by ageing and moving.")


def code():
    """Checksums of the modules behind the estimate, without ``bs2025.py``, which stores the accepted run afterwards."""
    folder = Path(h.__file__).parent
    paths = sorted(path for path in folder.rglob("*.py") if path.name != "bs2025.py")
    return {path.relative_to(folder).as_posix(): h.sha256(path) for path in paths}


def run(inputs, out, *, trend=True):
    """One estimate. ``trend=False`` keeps the household sizes of 2022 and only serves as a control."""
    start = time.perf_counter()
    said = lambda text: print(f"{time.perf_counter() - start:6.0f} s  {text}", flush=True)
    inputs.check()
    out.mkdir(parents=True)
    cells, prior, values, about, notes = residents.estimate(inputs)
    links, zones = residents.districts(inputs, cells)
    links.to_parquet(out / "district_weights.parquet", index=False, compression="zstd")
    said(f"residents of {len(cells)} cells, {int((~about.has_reference_2022).sum())} of them new")
    fitted = households.fit(inputs, cells, prior, values, about, links, zones, trend=trend)
    meta = dict(baseline_version=CLEANCENSUS_2022, household_anchor="anchored-change" if trend else "anchored-fixed",
                release_status="draft", release_blockers=["modelled_geography"], territory_status="modelled",
                coverage_status="regional", study=STUDY, registers_by_age=notes,
                inputs_sha256={name: entry["sha256"] for name, entry in inputs.listed.items()}, code_sha256=code(),
                reference_candidate=dict(sha256=inputs.listed["cells/census_2022.parquet"]["sha256"],
                                         reference="CleanCensus 2022, regional extraction"))
    targets = inputs.parquet("towns/age_targets.parquet")
    _, controls = h._balance(fitted, targets[targets.ars.isin(fitted[h.ARS])], "cleancensus_2022")
    annual = out / "annual"
    h.export_year(fitted, annual, YEAR, controls=controls, metadata=meta)
    del fitted
    said("private households")
    grouped, _ = districts.regional.prepare_cells(annual, YEAR)
    keys, minors = households.with_minors(inputs, grouped, h.sha256(annual / "cells_100m.parquet"))
    del grouped
    final = districts.finish(inputs, annual, out, keys, minors, links, zones, meta)
    shutil.copyfile(inputs.path("cells/decisions.csv"), out / "decisions.csv")
    said(f"districts, solved by {final['solver']['paths']}, {final['household_controls']} household controls")
    checks.audit(inputs, out)
    if trend:
        checks.feasible(out)
    said("checks passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", type=Path, help="folder with the tables of inputs.json")
    parser.add_argument("out", type=Path, help="new folder")
    parser.add_argument("--without-trend", action="store_true", help="control: household sizes by age as in 2022")
    options = parser.parse_args()
    run(Inputs(options.inputs), options.out, trend=not options.without_trend)


if __name__ == "__main__":
    main()
