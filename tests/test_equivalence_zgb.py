"""The equivalence gate must fail on every output that is not the reference."""
import numpy as np
import pandas as pd
import pytest

from tools import equivalence_zgb


def reference():
    return pd.DataFrame({"GITTER_ID_100m": list("abc"), "GITTER_ID_1km": ["k"]*3,
                         "v": [1., 2., 3.], "w": [5., np.nan, 5.]})


@pytest.fixture
def gate(tmp_path, monkeypatch, capsys):
    def run(new, *options, ref=None):
        paths = [tmp_path / "new.parquet", tmp_path / "ref.parquet"]
        for frame, path in zip((new, reference() if ref is None else ref), paths):
            frame.to_parquet(path, index=False)
        monkeypatch.setattr("sys.argv", ["equivalence_zgb.py", "--new", str(paths[0]),
                                         "--ref", str(paths[1]), *options])
        code = equivalence_zgb.main()
        return code, capsys.readouterr().out
    return run


def test_identical_files_pass_including_shared_gaps(gate):
    code, text = gate(reference())
    assert code == 0 and text.endswith("PASS\n")


def test_new_column_in_the_candidate_is_allowed(gate):
    assert gate(reference().assign(extra=1.))[0] == 0


@pytest.mark.parametrize("values", [[1., np.nan, 3.], [np.nan]*3])
def test_value_that_became_missing_fails(gate, values):
    code, text = gate(reference().assign(v=values))
    assert code == 1 and "[FAIL] v" in text and "PASS" not in text


def test_gap_that_became_a_value_fails(gate):
    assert gate(reference().assign(w=5.))[0] == 1


def test_difference_above_the_tolerance_fails(gate):
    assert gate(reference().assign(v=[1., 2., 3.01]))[0] == 1
    assert gate(reference().assign(v=[1., 2., 3.01]), "--atol", "0.1")[0] == 0


def test_missing_column_fails(gate):
    code, text = gate(reference().drop(columns="w"))
    assert code == 1 and "'w'" in text


def test_number_stored_as_text_fails(gate):
    code, text = gate(reference().assign(v=["1", "2", "3"]))
    assert code == 1 and "'v'" in text


def test_no_shared_numeric_column_fails(gate):
    ids = reference()[["GITTER_ID_100m", "GITTER_ID_1km"]]
    assert gate(ids, ref=ids)[0] == 1


def test_reversed_100m_rows_fail_unless_sorted(gate):
    ref = reference().assign(v=7., w=7.)
    code, text = gate(ref.iloc[::-1], ref=ref)
    assert code == 1 and "GITTER_ID_100m" in text
    assert gate(reference().iloc[::-1], "--sort-key", "GITTER_ID_100m")[0] == 0
