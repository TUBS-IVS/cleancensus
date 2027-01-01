"""The folder of input tables, checked against inputs.json before anything is computed."""
import json
from pathlib import Path

import pandas as pd

from .. import households as h

BRAUNSCHWEIG, SALZGITTER, WOLFSBURG = "031010000000", "031020000000", "031030000000"
LISTED = Path(__file__).with_name("inputs.json")


class Inputs:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.listed = json.loads(LISTED.read_bytes())

    def check(self):
        wrong = [name for name, entry in self.listed.items()
                 if not self.path(name).is_file() or h.sha256(self.path(name)) != entry["sha256"]]
        if wrong:
            raise ValueError(f"Missing or changed inputs: {', '.join(wrong)}")

    def path(self, name):
        if name not in self.listed:
            raise KeyError(f"{name} is not listed in inputs.json")
        return self.folder / name

    def csv(self, name, **options):
        text = {key: str for key in ("ars", "target_ars", "state", "block", h.ARS)}
        return pd.read_csv(self.path(name), dtype=text, float_precision="round_trip", **options)

    def parquet(self, name, **options):
        return pd.read_parquet(self.path(name), **options)
