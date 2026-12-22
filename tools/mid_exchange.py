"""Apply the C exchange heuristic to archived MiD households in memory on the source host."""
import argparse
import base64
import inspect
import io
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from tools.bs_extract import AGE_STARTS, CELL, TARGET, aggregate_mid
from tools.synpop_pilot import COST, FEATURES, ROOT, evaluate, improve


def exchange(ref, assigned, seed):
    rng = np.random.default_rng(seed)
    revised = assigned.copy()
    for parent, positions in assigned.groupby(assigned.index.map(ref.parent), sort=True).indices.items():
        local = ref[ref.parent.eq(parent)]
        where = local.index.get_indexer(assigned.index[positions])
        rows = assigned.iloc[positions].to_numpy(dtype=float)
        selected = improve(rows, where, local[FEATURES].to_numpy(), COST, rng)
        revised.iloc[positions] = rows[selected]
    out = []
    for frame in (assigned, revised):
        sums = frame.assign(households=1).groupby(level=0).sum().reindex(ref.index, fill_value=0)
        out.append(sums)
    if not out[0].households.equals(out[1].households):
        raise ValueError("Cell counts changed")
    pd.testing.assert_frame_equal(out[0].groupby(ref.parent).sum(), out[1].groupby(ref.parent).sum())
    return out


def on_host(blob, seed):
    import sys
    ref = pd.read_parquet(io.BytesIO(base64.b64decode(blob)))
    work = Path.home() / "prod100_sumo_20261219/prod-sumo/eqasim-bs/eqasim-data/popsim_work_allfeat_opt"
    rows = []
    for batch, part in ref.groupby("batch"):
        if not batch.startswith("batch_") or not batch[6:].isdigit():
            raise ValueError(batch)
        path = work / batch
        exp = pd.read_csv(path / "output/final_expanded_household_ids.csv")
        exp = exp[exp.ZENSUS100m.isin(part.index)]
        unique = exp.drop_duplicates("H_ID").copy()
        unique["ZENSUS100m"] = unique.H_ID
        people = pd.read_csv(path / "data/seed_persons.csv", usecols=["H_ID", "HP_ALTER", "HP_SEX"])
        households = pd.read_csv(path / "data/seed_households.csv", usecols=["H_ID", "H_GR", "haustyp"])
        stats = aggregate_mid(unique, people, households)
        rows.append(stats.loc[exp.H_ID, FEATURES].set_axis(exp.ZENSUS100m))
    before, after = exchange(ref, pd.concat(rows), seed)
    output = pd.concat([before.assign(arm="before"), after.assign(arm="after")]).rename_axis(CELL)
    sys.stdout.buffer.write(output.reset_index().to_parquet(index=False))


def main(host, seed):
    if host.startswith("-"):
        raise ValueError("Invalid host")
    folder = ROOT / f"synpop-{seed}"
    ref = pd.read_parquet(folder / "reference.parquet")
    source = pd.read_parquet(TARGET / "mid.parquet")
    ref["batch"] = source[source.arm.eq("base")].set_index(CELL).batch.loc[ref.index]
    payload = base64.b64encode(ref.to_parquet())
    script = ("import base64, io, pandas as pd, numpy as np\nfrom pathlib import Path\n"
              f"FEATURES={FEATURES!r}\nCOST=np.array({COST.tolist()!r})\n"
              f"AGE_STARTS={AGE_STARTS!r}\nCELL={CELL!r}\n")
    for func in (aggregate_mid, improve, exchange, on_host):
        script += inspect.getsource(func) + "\n"
    script += f"on_host({payload!r}, {seed})"
    command = "OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ~/miniforge3/envs/eqasim/bin/python -B -"
    proc = subprocess.run(["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", host, command],
                          input=script.encode(), stdout=subprocess.PIPE, check=True, timeout=600)
    data = pd.read_parquet(io.BytesIO(proc.stdout))
    arms = [data.loc[data.arm.eq(arm)].drop(columns="arm").set_index(CELL).loc[ref.index]
            for arm in ("before", "after")]
    pd.testing.assert_frame_equal(arms[0], pd.read_parquet(folder / "mid.parquet"), check_dtype=False)
    arms[1].to_parquet(folder / "mid_exchange.parquet")
    compare = {name: pd.read_parquet(folder / f"{name}.parquet") for name in
               ["mid", "mid_exchange", "C", "C_age", "original", "random_size",
                "C_fractional", "C_age_fractional", "original_fractional"]}
    summary = evaluate(compare, ref, folder)
    print(summary.query("level == '100m' and arm == 'mid_exchange'").round(3).to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--seed", type=int, default=1234)
    args = parser.parse_args()
    main(args.host, args.seed)
